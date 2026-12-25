"""Shared helpers for the Blender model scripts (plain python3 with `pip install bpy`).

Models are written in the game's coordinates: metres, x to the side, y up, facing +z (so a
soldier's right hand is at -x). Every part gets a material (MATS: colour, texture layer, roughness,
metalness, flag) and hangs on one bone; src/anim.js moves the bones. `Model.save` bakes ambient
occlusion, brightens worn edges and writes a compact gzipped file that src/models.js reads.
"""
import gzip
import json
import math
import os
import random

import bpy  # must come first: it provides bmesh and mathutils
import bmesh
import numpy as np
from mathutils import Matrix, Vector

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../public/assets/models/")
# layers of the detail textures (tools/gen_textures.py makes them in this order)
LAYERS = ["plain", "ashlar", "rubble", "shingle", "planks", "plaster", "thatch", "porcelain", "ribbed", "sinew", "bark", "cloth", "rock", "leather"]
TEAM, GLOW, TEAMGLOW, TEAMSOFT, GLASS = 1, 2, 3, 4, 5
MATS = {
    # Dominaria
    "steel": ("#c3c8d2", "plain", .34, 1, 0), "dsteel": ("#767c88", "plain", .42, 1, 0), "gold": ("#e3b04e", "plain", .3, 1, 0), "iron": ("#4b4c52", "plain", .55, .9, 0),
    "leather": ("#7a4c2b", "leather", .7, 0, 0), "dleather": ("#46301f", "leather", .75, 0, 0), "skin": ("#dca47e", "plain", .6, 0, 0), "hair": ("#5b3a20", "plain", .7, 0, 0),
    "blond": ("#d8b468", "plain", .65, 0, 0), "white": ("#ece5d6", "cloth", .85, 0, 0), "cloth": ("#9c8a6a", "cloth", .9, 0, 0), "dcloth": ("#574a3c", "cloth", .9, 0, 0),
    "team": ("#ffffff", "cloth", .8, 0, TEAM), "teamp": ("#ffffff", "plain", .4, .3, TEAM), "wood": ("#85603c", "planks", .8, 0, 0), "dwood": ("#54391f", "planks", .85, 0, 0),
    "shaft": ("#8d6b43", "plain", .7, 0, 0), "horse": ("#8b5836", "plain", .55, 0, 0), "whorse": ("#efeae0", "plain", .55, 0, 0), "mane": ("#3a2618", "plain", .8, 0, 0),
    "wmane": ("#d9cfb8", "plain", .8, 0, 0), "feather": ("#f6f2ea", "plain", .7, 0, 0), "hoof": ("#2c2420", "plain", .6, 0, 0), "hay": ("#d6b159", "thatch", .95, 0, 0),
    "stone": ("#c9bfac", "ashlar", .85, 0, 0), "dstone": ("#9a9184", "ashlar", .88, 0, 0), "rubble": ("#a89f90", "rubble", .9, 0, 0), "trimstone": ("#ddd4c1", "plain", .8, 0, 0),
    "plaster": ("#e6d8ba", "plaster", .9, 0, 0), "roof": ("#5a6070", "shingle", .75, 0, TEAMSOFT), "thatch": ("#c49a55", "thatch", .95, 0, 0), "copper": ("#5fa595", "plain", .5, .5, 0),
    "window": ("#ffc766", "plain", .4, 0, GLOW), "ember": ("#ff7a2a", "plain", .5, 0, GLOW), "magic": ("#79c8ff", "plain", .3, 0, GLOW), "void": ("#17130f", "plain", .95, 0, 0),
    "dirt": ("#6d5539", "plain", .95, 0, 0), "sack": ("#c2a878", "cloth", .95, 0, 0), "leafy": ("#4f7a2e", "plain", .85, 0, 0), "flower": ("#d85a62", "plain", .8, 0, 0),
    # Phyrexia
    "porc": ("#ede6d8", "porcelain", .26, 0, 0), "porcd": ("#c9bda8", "porcelain", .34, 0, 0), "oil": ("#15110f", "plain", .12, .25, 0), "black": ("#29242a", "ribbed", .4, .7, 0),
    "gun": ("#5a555e", "ribbed", .38, .9, 0), "sinew": ("#7a1f1d", "sinew", .42, 0, 0), "dsinew": ("#571517", "sinew", .45, 0, 0), "bone": ("#d5c6a5", "plain", .55, 0, 0),
    "claw": ("#38323a", "plain", .25, .8, 0), "blade": ("#a9a4a8", "plain", .25, 1, 0), "ichor": ("#3fe07c", "plain", .3, 0, GLOW), "redglow": ("#ff4a30", "plain", .4, 0, GLOW),
    "pteam": ("#ffffff", "porcelain", .35, .1, TEAM), "tglow": ("#ffffff", "plain", .4, 0, TEAMGLOW), "vat": ("#23b866", "plain", .08, 0, GLASS), "slag": ("#3d3431", "rock", .85, 0, 0),
    # nature
    "bark": ("#6e5238", "bark", .95, 0, 0), "boulder": ("#a39d92", "rock", .9, 0, 0), "vein": ("#ffc23c", "plain", .28, 1, 0), "crystal": ("#54c8ff", "plain", .12, 0, GLASS), "crystalg": ("#9fe6ff", "plain", .2, 0, GLOW),
}


def G(x, y, z):
    """Game coordinates -> Blender coordinates."""
    return Vector((x, -z, y))


def lin(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return np.where(c < .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


class Model:
    """Collects simple bevelled parts into one mesh."""

    def __init__(self, name, seed=1):
        self.name = name
        self.names = list(MATS)
        self.bm = bmesh.new()
        self.bones = [["root", -1, 0, 0, 0]]
        self.cur = 0
        self.parts = []          # (faces, bone, brightness)
        self.points = {}         # named spots for effects: smoke, muzzle, ...
        self.rnd = random.Random(seed)
        self.jit = .05
        self.fine = 0            # split edges longer than this, so shading in corners stays in the corners
        self.stack = []          # moves applied to parts as they are added

    # --- bones and placement ---

    def bone(self, name, parent=None, at=(0, 0, 0)):
        """Declares a bone (first call) and hangs the parts that follow on it."""
        i = next((k for k, b in enumerate(self.bones) if b[0] == name), None)
        if i is None:
            p = next(k for k, b in enumerate(self.bones) if b[0] == (parent or "root"))
            self.bones.append([name, p, *[round(float(v), 4) for v in at]])
            i = len(self.bones) - 1
        self.cur = i
        return self

    def at(self, pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0):
        """`with m.at(...)`: everything inside is moved, turned (degrees about x, y, z) and scaled."""
        r = (Matrix.Rotation(math.radians(rot[1]), 4, "Y") @ Matrix.Rotation(math.radians(rot[0]), 4, "X") @ Matrix.Rotation(math.radians(rot[2]), 4, "Z"))
        s = scale if isinstance(scale, (tuple, list)) else (scale,) * 3
        M = Matrix.Translation(pos) @ r @ Matrix.Diagonal((*s, 1))
        return _Placed(self, M)

    def _add(self, bm, mat, c=(0, 0, 0), rot=(0, 0, 0), keep=False):
        r = (Matrix.Rotation(math.radians(rot[1]), 4, "Y") @ Matrix.Rotation(math.radians(rot[0]), 4, "X") @ Matrix.Rotation(math.radians(rot[2]), 4, "Z"))
        M = Matrix.Translation(c) @ r
        for s in reversed(self.stack):
            M = s @ M
        for v in bm.verts:
            p = M @ v.co
            v.co = G(*p)
        if not keep:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if all(e.is_manifold for e in bm.edges) and bm.calc_volume(signed=True) < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        for _ in range(4 if self.fine else 0):
            long = [e for e in bm.edges if e.calc_length() > self.fine and len(e.link_faces) == 2]
            if not long:
                break
            bmesh.ops.subdivide_edges(bm, edges=long, cuts=1, use_grid_fill=True)
        k = self.names.index(mat)
        for f in bm.faces:
            f.material_index = k
            f.smooth = True
        me = bpy.data.meshes.new("tmp")
        bm.to_mesh(me)
        self.parts.append((len(me.polygons), self.cur, 1 + self.rnd.uniform(-self.jit, self.jit)))
        bm.free()
        self.bm.from_mesh(me)
        bpy.data.meshes.remove(me)

    # --- shapes ---

    def box(self, c, size, mat, bevel=.02, rot=(0, 0, 0), taper=1.0, segs=1):
        """Box centred at c; taper (one number or x, z) scales the top."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        tx, tz = taper if isinstance(taper, tuple) else (taper, taper)
        for v in bm.verts:
            up = v.co.y > 0
            v.co = Vector((v.co.x * size[0] * (tx if up else 1), v.co.y * size[1], v.co.z * size[2] * (tz if up else 1)))
        if bevel > 0:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * .4), segments=segs, affect="EDGES", profile=.6)
        self._add(bm, mat, c, rot)

    def lathe(self, c, prof, mat, segs=14, axis="y", rot=(0, 0, 0), arc=360.0, start=0.0, squash=(1, 1), thick=0):
        """Turns [(radius, along axis)] round `axis`; squash scales the two cross directions."""
        bm = bmesh.new()
        full = arc >= 359.9
        n = segs if full else segs + 1
        if thick:                                        # an open shell gets an inside
            prof = list(prof) + [(max(r - thick, 0), a) for r, a in reversed(prof)] + [prof[0]]
        rings = []
        for r, a in prof:
            ring = []
            for i in range(n):
                t = math.radians(start + arc * i / segs)
                u, w = math.cos(t) * r * squash[0], math.sin(t) * r * squash[1]
                ring.append(bm.verts.new({"x": (a, u, w), "y": (u, a, w), "z": (u, w, a)}[axis]))
            rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            for i in range(segs):
                k = (i + 1) % n
                bm.faces.new((a[i], a[k], b[k], b[i]))
        if thick and not full:
            for i in (0, n - 1):
                m = len(rings) - 1
                for j in range(m // 2):
                    q = [rings[j][i], rings[j + 1][i], rings[m - j - 2][i], rings[m - j - 1][i]]
                    if len(set(q)) == 4:
                        try:
                            bm.faces.new(q)
                        except ValueError:
                            pass
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        k = "xyz".index(axis)                            # an open shell must face away from its axis (and up)
        out = 0
        for f in bm.faces:
            p, q = f.calc_center_median(), f.normal.copy()
            p[k] = 0
            out += (q.dot(p) + .3 * max((r for r, _ in prof)) * (q[k] if prof[-1][1] > prof[0][1] else -q[k])) * f.calc_area()
        if out < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        self._add(bm, mat, c, rot, keep=True)

    def ball(self, c, r, mat, segs=10, rings=6, rot=(0, 0, 0)):
        """Ellipsoid; r is a number or (x, y, z)."""
        rx, ry, rz = r if isinstance(r, (tuple, list)) else (r, r, r)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1)
        for v in bm.verts:
            v.co = Vector((v.co.x * rx, v.co.z * ry, v.co.y * rz))
        self._add(bm, mat, c, rot)

    def tube(self, pts, r, mat, segs=7, flat=1.0, up=None):
        """Tapered tube through points; r is a number or one per point; flat squeezes one direction."""
        bm = bmesh.new()
        P = [Vector(p) for p in pts]
        n = len(P)
        rings = []
        up = Vector(up) if up else None
        for i, p in enumerate(P):
            t = (P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized()
            if up is None or abs(up.dot(t)) > .99:
                up = Vector((0, 1, 0)) if abs(t.y) < .9 else Vector((0, 0, 1))
            s = t.cross(up).normalized()
            up = s.cross(t).normalized()
            rr = r[i] if isinstance(r, (list, tuple)) else r
            rings.append([bm.verts.new(p + (s * math.cos(q) * flat + up * math.sin(q)) * max(rr, 1e-3)) for q in (math.tau * k / segs for k in range(segs))])
        for a, b in zip(rings, rings[1:]):
            for k in range(segs):
                bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
        bm.faces.new(rings[0])
        bm.faces.new(rings[-1])
        self._add(bm, mat)

    def loft(self, sections, mat, segs=12, power=2.0, caps=True):
        """Skin over rings [(centre, rx, rz)] stacked roughly along y; power > 2 squares them."""
        bm = bmesh.new()
        rings = []
        for c, rx, rz in sections:
            ring = []
            for k in range(segs):
                a = math.tau * k / segs
                ca, sa = math.cos(a), math.sin(a)
                q = (abs(ca) ** power + abs(sa) ** power) ** (-1 / power)
                ring.append(bm.verts.new((c[0] + ca * q * rx, c[1], c[2] + sa * q * rz)))
            rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            for k in range(segs):
                bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
        if caps:
            bm.faces.new(rings[0])
            bm.faces.new(rings[-1])
        self._add(bm, mat)

    def poly(self, pts, thick, mat, axis="z", c=(0, 0, 0), bevel=0, rot=(0, 0, 0)):
        """Flat plate: outline points extruded along `axis`. x: (z, y), y: (x, z), z: (x, y)."""
        bm = bmesh.new()
        h = thick / 2

        def at(p, o):
            return {"x": (o, p[1], p[0]), "y": (p[0], o, p[1]), "z": (p[0], p[1], o)}[axis]
        a = [bm.verts.new(at(p, -h)) for p in pts]
        b = [bm.verts.new(at(p, h)) for p in pts]
        n = len(pts)
        bm.faces.new(a)
        bm.faces.new(b)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
        if bevel > 0:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, thick * .4), segments=1, affect="EDGES")
        self._add(bm, mat, c, rot)

    def sheet(self, rows, mat, thick=.02):
        """Cloth or membrane through a grid of points (rows of equal length), made two-sided."""
        bm = bmesh.new()
        P = np.array(rows, float)
        du = np.gradient(P, axis=1) if P.shape[1] > 1 else np.zeros_like(P)
        dv = np.gradient(P, axis=0)
        n = np.cross(du, dv)
        n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
        A = [[bm.verts.new(p) for p in r] for r in P + n * thick / 2]
        B = [[bm.verts.new(p) for p in r] for r in P - n * thick / 2]
        h, w = P.shape[:2]
        for i in range(h - 1):
            for j in range(w - 1):
                bm.faces.new((A[i][j], A[i][j + 1], A[i + 1][j + 1], A[i + 1][j]))
                bm.faces.new((B[i][j], B[i + 1][j], B[i + 1][j + 1], B[i][j + 1]))
        edge = [(0, j) for j in range(w)] + [(i, w - 1) for i in range(1, h)] + [(h - 1, j) for j in range(w - 2, -1, -1)] + [(i, 0) for i in range(h - 2, 0, -1)]
        for a, b in zip(edge, edge[1:] + edge[:1]):
            bm.faces.new((A[a[0]][a[1]], B[a[0]][a[1]], B[b[0]][b[1]], A[b[0]][b[1]]))
        self._add(bm, mat)

    def rock(self, c, r, mat, rough=.25, subdiv=2, squash=(1, 1, 1)):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1)
        ds = [(Vector([self.rnd.gauss(0, 1) for _ in range(3)]).normalized(), self.rnd.uniform(.55, .95)) for _ in range(9)]
        for v in bm.verts:                               # planes cut off the ball make facets
            p = v.co.copy()
            for d, h in ds:
                k = p.dot(d) - h
                if k > 0:
                    p -= d * k
            p *= 1 + self.rnd.uniform(-rough, rough) * .25
            v.co = Vector((p.x * squash[0], p.y * squash[1], p.z * squash[2])) * r
        self._add(bm, mat, c)

    # --- finishing ---

    def save(self, height=None, ao=.8, ground=True, lod=.3, deg=40, grime=0.0):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.collection.objects.link(ob)
        for n in self.names:
            me.materials.append(_material(n))
        bone, bright = [], []
        for n, b, k in self.parts:
            bone += [b] * n
            bright += [k] * n
        me.attributes.new("bone", "INT", "FACE").data.foreach_set("value", np.array(bone, np.int32))
        me.attributes.new("bright", "FLOAT", "FACE").data.foreach_set("value", np.array(bright, np.float32))
        _active(ob)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(deg))
        _bake(ob, ao, ground)
        _wear(me)
        info = {"bones": self.bones, "points": {k: [round(float(x), 3) for x in v] for k, v in self.points.items()}, "lods": []}
        blob = b""
        for ratio in (1, lod):
            if ratio < 1:
                mod = ob.modifiers.new("d", "DECIMATE")
                mod.ratio = ratio
                dg = bpy.context.evaluated_depsgraph_get()
                me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
            data, d = _pack(me, self.names, grime)
            d["at"] = len(blob)
            blob += data
            info["lods"].append(d)
        os.makedirs(OUT, exist_ok=True)
        head = json.dumps(info, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        with open(OUT + self.name + ".bin", "wb") as f:
            f.write(gzip.compress(len(head).to_bytes(4, "little") + head + blob, 9, mtime=0))
        print(f"{self.name:24} {info['lods'][0]['tris']:6} / {info['lods'][1]['tris']} triangles, {len(self.bones)} bones, {os.path.getsize(OUT + self.name + '.bin') // 1024} KB", flush=True)
        bpy.data.objects.remove(ob)


class _Placed:
    def __init__(self, m, M):
        self.m, self.M = m, M

    def __enter__(self):
        self.m.stack.append(self.M)
        return self.m

    def __exit__(self, *_):
        self.m.stack.pop()


def _active(ob):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def _material(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def _bake(ob, distance, ground):
    """Ambient occlusion into the vertex colours, with the ground below."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 40
    if sc.world is None:
        sc.world = bpy.data.worlds.new("w")
    sc.world.light_settings.distance = distance
    plane = None
    if ground:
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -.01))
        plane = bpy.context.object
    ca = ob.data.color_attributes.new("ao", "FLOAT_COLOR", "POINT")
    ob.data.color_attributes.active_color = ca
    ob.data.color_attributes.render_color_index = 0
    _active(ob)
    bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
    if plane:
        bpy.data.objects.remove(plane)


def _wear(me):
    """How much each vertex sticks out (+) or lies in a fold (-)."""
    n = len(me.vertices)
    co, no = np.empty(n * 3, np.float32), np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    me.vertices.foreach_get("normal", no)
    co, no = co.reshape(-1, 3), no.reshape(-1, 3)
    e = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", e)
    a, b = e.reshape(-1, 2).T
    d = co[b] - co[a]
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
    s, c = np.zeros(n), np.zeros(n)
    np.add.at(s, a, -(d * no[a]).sum(1))
    np.add.at(s, b, (d * no[b]).sum(1))
    np.add.at(c, a, 1)
    np.add.at(c, b, 1)
    me.attributes.new("wear", "FLOAT", "POINT").data.foreach_set("value", (s / np.maximum(c, 1)).astype(np.float32))


def _pack(me, names, grime):
    """One vertex per distinct corner: position, normal, texture position in metres, colour + AO, material."""
    me.calc_loop_triangles()
    T = len(me.loop_triangles)

    def get(col, attr, w, dt=np.float32):
        a = np.empty(len(col) * w, dt)
        col.foreach_get(attr, a)
        return a.reshape(-1, w) if w > 1 else a
    tl = get(me.loop_triangles, "loops", 3, np.int32).ravel()
    tp = np.repeat(get(me.loop_triangles, "polygon_index", 1, np.int32), 3)
    lv = get(me.loops, "vertex_index", 1, np.int32)[tl]
    co = get(me.vertices, "co", 3)[lv]
    no = get(me.corner_normals, "vector", 3)[tl]
    fn = get(me.polygons, "normal", 3)[tp]
    mat = get(me.polygons, "material_index", 1, np.int32)[tp]
    bone = get(me.attributes["bone"].data, "value", 1, np.int32)[tp]
    bright = get(me.attributes["bright"].data, "value", 1)[tp]
    wear = get(me.attributes["wear"].data, "value", 1)[lv]
    ao = get(me.color_attributes["ao"].data, "color", 4)[lv, 0]
    swap = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)
    co, no, fn = swap(co), swap(no), swap(fn)
    # texture position: u level, v up the slope, so courses of stone and shingles lie flat
    flat = np.abs(fn[:, 1]) > .92
    u = np.cross(np.array([0, 1, 0.]), fn)
    u[flat] = (1, 0, 0)
    u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6)
    axis = np.where(np.abs(u[:, 0]) > np.abs(u[:, 2]), 0, 2)      # round walls: along the nearer axis, stretched to fit
    side = u[np.arange(len(u)), axis]
    v = np.cross(fn, u)
    uv = np.stack([co[np.arange(len(u)), axis] / np.where(np.abs(side) < .3, 1, side), (co * v).sum(1)], 1)
    uv[flat] = co[flat][:, (0, 2)]
    spec = [MATS[n] for n in names]
    col = np.array([lin(s[0]) for s in spec])[mat] * bright[:, None]
    metal = np.array([s[3] for s in spec])[mat]
    col *= (1 + np.clip(wear * .9, -.25, .45))[:, None]
    if grime:
        k = np.clip(1 - co[:, 1] / 2.2, 0, 1) ** 2 * grime * (co[:, 1] > .02)
        col = col * (1 - k[:, None]) + col * np.array([.55, .46, .34]) * k[:, None]
    rgba = np.concatenate([np.clip(col, 0, 1) ** (1 / 2.2), np.clip(ao, .12, 1)[:, None]], 1)
    lo, hi = co.min(0), co.max(0)
    ext = float(max(hi - lo).max()) / 65535 or 1
    rec = np.zeros(len(co), np.dtype([("p", "<u2", 3), ("b", "u1"), ("f", "u1"), ("n", "i1", 3), ("l", "u1"), ("uv", "<i2", 2), ("c", "u1", 4), ("m", "u1", 4)]))
    rec["p"] = np.round((co - lo) / ext)
    rec["b"] = bone
    rec["f"] = np.array([s[4] for s in spec])[mat]
    rec["n"] = np.round(no * 127)
    rec["l"] = np.array([LAYERS.index(s[1]) for s in spec])[mat]
    rec["uv"] = np.round(uv * 512)
    rec["c"] = np.round(rgba * 255)
    rec["m"][:, 0] = np.round(np.array([s[2] for s in spec])[mat] * 255)
    rec["m"][:, 1] = np.round(metal * 255)
    uniq, inv = np.unique(rec, return_inverse=True)
    # vertices in the order they are first used compress and draw better
    first = np.full(len(uniq), len(inv))
    np.minimum.at(first, inv, np.arange(len(inv)))
    order = np.argsort(first)
    rank = np.empty_like(order)
    rank[order] = np.arange(len(order))
    idx = rank[inv]
    small = len(uniq) < 65536
    ib = idx.astype("<u2" if small else "<u4").tobytes()
    ib += b"\0" * (-len(ib) % 4)
    return uniq[order].tobytes() + ib, {"verts": len(uniq), "tris": T, "wide": not small, "lo": [round(float(x), 5) for x in lo], "hi": [round(float(x), 5) for x in hi], "step": ext}


def run(models, fine=0):
    """python3 file.py [name ...] builds the named models, or all."""
    import sys
    pick = sys.argv[1:]
    for name, fn in models.items():
        if pick and not any(name.startswith(p) for p in pick):
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m = Model(name, seed=sum(map(ord, name)))
        m.fine = fine
        kw = fn(m) or {}
        m.save(**kw)
