extends Node
## Writes what the three.js version needs from the Godot game: the data tables and, for every
## arena, its solids, stairs, pads, pickups and the baked navigation mesh with its links.
##   godot --headless --path . res://three/tools/dump_arenas.tscn
## -> three/src/data.json, three/arenas/<id>.json


class Recorder extends Arena:
	var out := {"boxes": [], "ramps": [], "stairs": [], "columns": [], "decos": [], "customs": [], "hedrons": [],
		"lights": [], "torches": [], "lavas": [], "portals": [], "links": []}
	var src := "solid"

	func _solid(c: Vector3, s: Vector3, bs: Basis, col: Color, pat: int, sc: float, collide := true, visible := true) -> void:
		out.boxes.append({"c": c, "s": s, "b": [bs.x, bs.y, bs.z], "col": col, "pat": pat, "sc": sc, "src": src, "vis": visible})
		super._solid(c, s, bs, col, pat, sc, collide, visible)

	func _ramp(a: Vector3, b: Vector3, w: float, col: Color, pat: int, th: float, sc: float, visible: bool) -> void:
		if visible:
			out.ramps.append({"a": a, "b": b, "w": w, "col": col, "pat": pat, "th": th, "sc": sc})
		var was := src
		if visible:
			src = "ramp"
		super._ramp(a, b, w, col, pat, th, sc, visible)
		src = was

	func _stairs(a: Vector3, b: Vector3, w: float, col: Color, pat: int, sc: float) -> void:
		out.stairs.append({"a": a, "b": b, "w": w, "col": col, "pat": pat, "sc": sc})
		src = "stairs"
		super._stairs(a, b, w, col, pat, sc)
		src = "solid"

	func _column(base: Vector3, r: float, h: float, col: Color, pat: int, segs: int, cap_col: Color) -> void:
		out.columns.append({"c": base, "r": r, "h": h, "col": col, "pat": pat, "cap": cap_col.a > 0.0, "cap_col": cap_col})
		super._column(base, r, h, col, pat, segs, cap_col)

	func deco(c: Vector3, s: Vector3, col: Color, glow := false, yaw := 0.0, pat := P_PLAIN) -> void:
		for p in ([[c, yaw], [_mp(c), yaw + PI]] if mirror else [[c, yaw]]):
			out.decos.append({"c": p[0], "s": s, "col": col, "glow": glow, "yaw": p[1], "pat": pat})
		super.deco(c, s, col, glow, yaw, pat)

	func custom(at: Vector3, yaw: float, fn: Callable) -> void:
		for p in ([[at, yaw], [_mp(at), yaw + PI]] if mirror else [[at, yaw]]):
			out.customs.append({"c": p[0], "yaw": p[1]})
		super.custom(at, yaw, fn)

	func hedron(c: Vector3, size: float, col: Color, glow_col: Color, spin := 0.2) -> void:
		for p in ([c, _mp(c)] if mirror else [c]):
			out.hedrons.append({"c": p, "r": size, "col": col, "glow": glow_col, "spin": spin})
		super.hedron(c, size, col, glow_col, spin)

	func light(pos: Vector3, col: Color, energy := 2.0, range := 14.0) -> void:
		for p in ([pos, _mp(pos)] if mirror else [pos]):
			out.lights.append({"c": p, "col": col, "e": energy, "r": range})
		super.light(pos, col, energy, range)

	func torch(pos: Vector3, col: Color, lit := true) -> void:
		for p in ([pos, _mp(pos)] if mirror else [pos]):
			out.torches.append({"c": p, "col": col, "lit": lit})
		super.torch(pos, col, lit)

	func lava(x0: float, z0: float, x1: float, z1: float, y: float, col: Color) -> void:
		for r in ([[x0, z0, x1, z1], [-x1, -z1, -x0, -z0]] if mirror else [[x0, z0, x1, z1]]):
			out.lavas.append({"r": r, "y": y, "col": col})
		super.lava(x0, z0, x1, z1, y, col)

	func tele(pos: Vector3, face: float, dest: Vector3, yaw: float, col := Color(0.6, 0.35, 1.0)) -> void:
		for p in ([[pos, face], [_mp(pos), face + PI]] if mirror else [[pos, face]]):
			out.portals.append({"c": p[0], "face": p[1], "col": col})
		super.tele(pos, face, dest, yaw, col)

	func _link(a: Vector3, b: Vector3) -> void:
		out.links.append([a, b])
		super._link(a, b)


func conv(v):
	if v is Color: return "#" + v.to_html(false)
	if v is Vector3: return [snappedf(v.x, 0.0001), snappedf(v.y, 0.0001), snappedf(v.z, 0.0001)]
	if v is Vector4: return [v.x, v.y, v.z, v.w]
	if v is AABB: return [conv(v.position), conv(v.end)]
	if v is Dictionary:
		var o := {}
		for k in v: o[str(k)] = conv(v[k])
		return o
	if v is Array:
		var a := []
		for x in v: a.append(conv(x))
		return a
	return v


func save(path: String, v, indent := "") -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify(v, indent, false))
	f.close()


func _ready() -> void:
	var d := {}
	var m: Dictionary = (load("res://scripts/data.gd") as Script).get_script_constant_map()
	for k in m:
		d[k] = conv(m[k])
	d["MAPS"] = conv(Maps.LIST)
	save("res://three/src/data.json", d, " ")
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://three/arenas"))
	for mp in Maps.LIST:
		var a := Recorder.new(mp)
		add_child(a)
		a.build()
		var nm := a.nav_region.navigation_mesh
		var o := a.out
		o["id"] = mp.id
		o["pads"] = a.pads
		o["teles"] = a.teles
		o["items"] = a.items
		o["spawns"] = a.spawns
		o["flags"] = a.flags
		o["kill_y"] = a.kill_y
		o["hazards"] = a.hazards
		var polys := []
		for i in nm.get_polygon_count():
			polys.append(Array(nm.get_polygon(i)))
		o["nav"] = {"v": Array(nm.get_vertices()), "p": polys}
		save("res://three/arenas/%s.json" % mp.id, conv(o))
		print("%s: %d boxes, %d columns, %d nav polygons, %d links" % [mp.id, o.boxes.size(), o.columns.size(), polys.size(), o.links.size()])
		a.queue_free()
		await get_tree().process_frame
	get_tree().quit()
