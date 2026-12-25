"""What arenas.py builds with. An arena is two kinds of geometry:

* structure: the solid boxes, ramps and stairs of the rules (three/arenas/<id>.json, written by
  dump_arenas.gd), as bevelled faces that carry a light map;
* props: everything that dresses it, made of kit.py's shapes, with the light baked per corner.

`Arena.save` bakes sky light, lamps and one bounce of sun with Cycles (the sun itself stays live in
the game, so it can cast moving shadows), plus a grid of light probes for whatever moves, and writes
  public/assets/arenas/<id>.bin   geometry and probes (src/arena.js reads it)
  public/assets/arenas/<id>.webp  the light map
Coordinates are the game's: metres, y up.
"""
import gzip
import json
import math
import os
import time

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image
from scipy import ndimage as nd

import kit
from kit import G, lin

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../")
OUT = ROOT + "public/assets/arenas/"
TEX = ROOT + "public/assets/textures/"
# how many metres one picture covers
SIZE = {"brassplate": 4, "inlayfloor": 6, "sandblock": 3.6, "gothic": 4.2, "castle": 4.5, "citybrick": 3, "cobble": 3, "marble": 5, "flagstone": 4, "planks": 2.4, "slate": 3.6,
        "grass": 3, "cliff": 7, "ruinblock": 4, "phymetal": 4.5, "porcelain": 4, "nightmarble": 6, "junglefloor": 4, "templeblock": 4.8, "asphalt": 5, "concrete": 5, "steelplate": 3,
        "sand": 6, "hieroglyph": 4.8, "lava": 6, "cloth": 1.2, "plain": 2, "glow": 1, "leaf": 1, "glass": 1}
LIGHT = 4.0                   # stored light 1.0 means this much (square-rooted into 8 bits)


def average(tex):
    if tex in ("glow", "leaf", "glass"):
        return np.array([.3, .4, .15]) if tex == "leaf" else np.ones(3) * .5
    a = np.asarray(Image.open(TEX + tex + "_a.webp").convert("RGB").resize((64, 64)), float) / 255
    return (a ** 2.2).mean((0, 1))


class Arena(kit.Model):
    def __init__(self, id):
        super().__init__(id, seed=sum(map(ord, id)))
        self.d = json.load(open(ROOT + f"arenas/{id}.json"))
        self.id = id
        self.mats = {}            # prop materials: name -> (texture, tint, metal, rough or None, glow strength)
        self.names = []
        self.quads = []           # structure: dicts of corners, normals, uv, chart
        self.charts = []
        self.lamps = []
        self.jit = .06
        self.solid = [(np.array(b["c"]), np.array(b["s"]) / 2, np.array(b["b"])) for b in self.d["boxes"]]
        self.solid += [(np.array(c["c"]) + [0, c["h"] / 2, 0], np.array([c["r"] * .8, c["h"] / 2, c["r"] * .8]), np.eye(3)) for c in self.d["columns"]]

    def mat(self, name, tex="plain", tint="#ffffff", metal=0, rough=None, glow=0):
        self.mats[name] = (tex, tint, metal, rough, glow)
        self.names.append(name)
        return name

    # --- where things are ---

    def inside(self, p, grow=0.0):
        """True where the points (n, 3) lie in a solid."""
        p = np.atleast_2d(p).astype(float)
        hit = np.zeros(len(p), bool)
        for c, h, b in self.solid:
            q = np.abs((p - c) @ b.T)
            hit |= (q < h + grow - 1e-6).all(1)
        return hit

    def runs(self, a, b, out, step=.4, lift=0.06, grow=0.0):
        """The stretches of the edge a-b with nothing in front of them (towards `out`) and nothing on top."""
        a, b, out = np.array(a, float), np.array(b, float), np.array(out, float)
        n = max(2, int(np.linalg.norm(b - a) / step))
        t = (np.arange(n) + .5) / n
        p = a + (b - a) * t[:, None]
        ok = ~self.inside(p + out * .12 + [0, lift, 0], grow) & ~self.inside(p + out * .12 - [0, lift, 0], grow) & ~self.inside(p - out * .05 + [0, lift, 0], grow)
        res, i = [], 0
        while i < n:
            if ok[i]:
                j = i
                while j < n and ok[j]:
                    j += 1
                if (j - i) / n * np.linalg.norm(b - a) > .5:
                    res.append((a + (b - a) * i / n, a + (b - a) * j / n))
                i = j
            i += 1
        return res

    # --- structure ---

    def face(self, c, u, v, n, hu, hv, tex, tint, bevel, local=False):
        """One side of a box: centre c, half sizes along unit vectors u and v; the picture runs on in the world, or `local`ly."""
        c, u, v, n = (np.array(k, float) for k in (c, u, v, n))
        b = min(bevel, hu * .4, hv * .4)
        s = SIZE[tex]
        nu, nv = max(1, math.ceil(hu * 2 / 16)), max(1, math.ceil(hv * 2 / 16))
        for i in range(nu):                              # long sides in pieces: finer charts pack better
            for j in range(nv):
                u0, u1, v0, v1 = -hu + 2 * hu * i / nu, -hu + 2 * hu * (i + 1) / nu, -hv + 2 * hv * j / nv, -hv + 2 * hv * (j + 1) / nv
                b = float(b)
                bu0, bu1, bv0, bv1 = b if i == 0 else 0, b if i == nu - 1 else 0, b if j == 0 else 0, b if j == nv - 1 else 0
                L, R, D, T = (int(k > 0) for k in (bu0, bu1, bv0, bv1))
                P, N, S = [], [], []
                for (a, d) in ((u0 + bu0, v0 + bv0), (u1 - bu1, v0 + bv0), (u1 - bu1, v1 - bv1), (u0 + bu0, v1 - bv1)):
                    P.append(c + u * a + v * d); N.append(n); S.append((a, d))
                for (a, d, eu, ev) in ((u0, v0, -L, -D), (u1, v0, R, -D), (u1, v1, R, T), (u0, v1, -L, T)):
                    m = n + u * eu + v * ev
                    k = .3 * b
                    P.append(c + u * (a - eu * k) + v * (d - ev * k) - n * (k if eu or ev else 0)); N.append(m / np.linalg.norm(m)); S.append((a, d))
                S = np.array(S)
                w = np.stack([np.array(P) @ u if not local else S[:, 0], np.array(P) @ v if not local else S[:, 1]], 1) / s
                w -= np.round(w.mean(0))
                chart = len(self.charts)
                self.charts.append((u1 - u0, v1 - v0))
                idx = [(0, 1, 2, 3)] + ([(4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3)] if b > 0 else [])
                self.quads.append({"p": np.array(P), "n": np.array(N), "uv": w, "l": S - [u0, v0], "chart": chart, "tex": tex, "tint": tint, "i": idx})

    def slab(self, c, s, basis, tex, tint="#ffffff", bevel=.05, sides=None, uv_local=False, skip=(), top=None):
        """A structure box; `sides` may give another (texture, tint) for the sides, `top` for the top."""
        c, h, B = np.array(c, float), np.array(s, float) / 2, np.array(basis, float)
        level = abs(B[1][1]) > .999
        square = level and max(abs(B[0][0]), abs(B[0][2])) > .999
        for ax in range(3):
            for sg in (-1, 1):
                n = B[ax] * sg
                name = {(1, 1): "top", (1, -1): "bottom"}.get((ax, sg), "side")
                if name in skip:
                    continue
                if ax == 1:                              # tops: picture laid along x and z
                    u, hu, v, hv = B[0], h[0], B[2] * -sg, h[2]
                    if square:
                        i = 0 if abs(B[0][0]) > .5 else 2
                        u, hu = (np.array([1., 0, 0]), h[0] if i == 0 else h[2])
                        v, hv = (np.array([0, 0, -1.]) * sg, h[2] if i == 0 else h[0])
                else:
                    v, hv = B[1], h[1]
                    o = 2 if ax == 0 else 0
                    u, hu = np.cross(v, n), h[o]
                fc = c + n * h[ax]
                # nothing to see where another solid covers it all
                k = [(-.96, .96, max(2, int(q / .5) + 1)) for q in (hu, hv)]
                g = np.stack(np.meshgrid(np.linspace(*k[0]) * hu, np.linspace(*k[1]) * hv), -1).reshape(-1, 2)
                pts = fc + n * .03 + g[:, :1] * u + g[:, 1:] * v
                cov = self.inside(pts)
                if cov.all():
                    continue
                if name == "bottom" and level and self.ground is not None and fc[1] <= self.ground + .01:
                    continue
                t = (tex, tint)
                if name == "top" and top:
                    t = top
                elif name != "top" and sides:
                    t = sides
                rot = not square and ax != 1
                self.face(fc, u, v, n, hu, hv, t[0], t[1], bevel, rot or uv_local or (ax == 1 and not square))

    ground = 0.0

    # --- props: kit.py's shapes land here through _add ---

    def lamp(self, p, col, watts, size=.25):
        self.lamps.append((p, col, watts, size))

    # --- finishing ---

    def pack(self, W):
        """Places every chart in a W x W light map at the finest scale that fits."""
        ch = np.array(self.charts)
        lo, hi = 1.0, 40.0
        best = None
        for _ in range(12):
            d = (lo + hi) / 2
            wh = np.ceil(ch * d).astype(int) + 3
            rot = wh[:, 1] > wh[:, 0]
            wh2 = np.where(rot[:, None], wh[:, ::-1], wh)
            order = np.lexsort((-wh2[:, 0], -wh2[:, 1]))
            x = y = row = 0
            pos = np.zeros((len(ch), 2), int)
            ok = wh2[:, 0].max() <= W
            for i in order:
                w, h = wh2[i]
                if x + w > W:
                    x, y, row = 0, y + row, 0
                if y + h > W:
                    ok = False
                    break
                pos[i] = x, y
                x += w
                row = max(row, h)
            if ok:
                best, lo = (d, pos, wh2, rot), d
            else:
                hi = d
        return best

    def save(self, W=1024, samples=96, sky=1.0, sun=None, sky_image=None, probe=(2.0, 1.6), preview=None, sky_col=None, bounds=None):
        t0 = time.time()
        d, pos, wh, rot = self.pack(W)
        # --- meshes for Blender ---
        S = _merge(self.quads)
        l = S["l"] * d + 1.5
        r = rot[S["chart"]]
        l = np.where(r[:, None], l[:, ::-1], l) + pos[S["chart"]]
        S["lm"] = l / W
        struct = _object("struct", S["p"], S["i"], S["n"])
        uv = struct.data.uv_layers.new(name="lm")
        vi = np.empty(len(struct.data.loops), np.int32)
        struct.data.loops.foreach_get("vertex_index", vi)
        uv.data.foreach_set("uv", (S["lm"][vi]).astype(np.float32).ravel())
        keys = sorted({(q["tex"], q["tint"]) for q in self.quads})
        for k in keys:
            struct.data.materials.append(_surface(average(k[0]) * lin(k[1])))
        struct.data.polygons.foreach_set("material_index", np.array([keys.index((self.quads[q]["tex"], self.quads[q]["tint"])) for q in S["quad"]], np.int32))
        props = self._props()
        # --- light ---
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        cy = sc.cycles
        cy.device = "CPU"
        cy.samples = samples
        cy.max_bounces = cy.diffuse_bounces = 4
        cy.glossy_bounces = 0
        cy.caustics_reflective = cy.caustics_refractive = False
        cy.sample_clamp_indirect = 6
        cy.use_adaptive_sampling = False
        sc.render.bake.margin = 3
        sc.render.bake.use_clear = True
        world(sky_image, sky, sky_col)
        sun_ob = None
        if sun:
            data = bpy.data.lights.new("sun", "SUN")
            data.energy, data.color, data.angle = sun["power"], lin(sun["col"]), math.radians(2)
            sun_ob = bpy.data.objects.new("sun", data)
            sun_ob.rotation_euler = G(*(-np.array(sun["dir"]))).to_track_quat("-Z", "Y").to_euler()
            bpy.context.collection.objects.link(sun_ob)
        for p, col, watts, size in self.lamps:
            data = bpy.data.lights.new("lamp", "POINT")
            data.energy, data.color, data.shadow_soft_size = watts, lin(col), size
            ob = bpy.data.objects.new("lamp", data)
            ob.location = G(*p)
            bpy.context.collection.objects.link(ob)
        lo, hi = bounds or (S["p"].min(0), S["p"].max(0))
        lo, hi = np.array(lo, float), np.array(hi, float)
        n = np.maximum(2, np.ceil((hi - lo) / [probe[0], probe[1], probe[0]]).astype(int) + 1)
        grid = lo + np.stack(np.meshgrid(np.arange(n[0]), np.arange(n[1]), np.arange(n[2]), indexing="ij"), -1).reshape(-1, 3) * (hi - lo) / (n - 1)
        blocked = self.inside(grid, .05)
        cubes, cw = _probes(grid)

        def bake():
            n0 = cy.samples
            _image(struct, W)
            a = _bake(struct, W)
            cy.samples = max(8, n0 * 2 // 3)               # corners share their light, so they need fewer samples
            c = _bake_corners(props) if props else None
            cy.samples = n0
            sc.render.bake.margin = 0
            e = _bake(cubes, cw)
            sc.render.bake.margin = 3
            return a, c, e
        A = bake()
        if sun_ob:                                       # take the direct sun out again: the game adds it live
            w = sc.world
            sc.world = bpy.data.worlds.new("dark")
            sc.world.color = (0, 0, 0)
            for ob in bpy.data.objects:
                if ob.type == "LIGHT" and ob is not sun_ob:
                    ob.hide_render = True
            for m in bpy.data.materials:
                if m.get("glow"):
                    m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0
            cy.samples = max(16, samples // 4)
            sc.render.bake.use_pass_indirect = False
            B = bake()
            sc.render.bake.use_pass_indirect = True
            sc.world = w
            A = [None if a is None else np.maximum(a - b, 0) for a, b in zip(A, B)]
        lm, pc, pr = A
        lm = self._smooth(lm, pos, wh)
        # --- write ---
        os.makedirs(OUT, exist_ok=True)
        Image.fromarray(_enc(lm)).save(OUT + self.id + ".webp", quality=90, method=6)
        sh = _sh(pr, blocked, n)
        blob, head = b"", {"light": LIGHT, "struct": [], "props": [], "probe": {"lo": lo.round(3).tolist(), "hi": hi.round(3).tolist(), "n": n.tolist()}}
        head["probe"]["at"], blob = len(blob), blob + sh.tobytes()
        b2, head["box"], head["struct"] = _pack_struct(S, self.quads, len(blob))
        blob += b2
        if props:
            b3, head["props"] = self._pack_props(props, pc, head["box"], len(blob))
            blob += b3
        head["points"] = {k: np.round(v, 3).tolist() for k, v in self.points.items()}
        h = json.dumps(head, separators=(",", ":")).encode()
        h += b" " * (-len(h) % 4)
        with open(OUT + self.id + ".bin", "wb") as f:
            f.write(gzip.compress(len(h).to_bytes(4, "little") + h + blob, 9, mtime=0))
        tris = sum(g["count"] // 3 for g in head["struct"] + head["props"])
        print(f"{self.id}: {len(self.charts)} charts at {d:.1f} px/m, {tris} triangles, probes {n.tolist()}, bin {os.path.getsize(OUT + self.id + '.bin') // 1024} KB, light {os.path.getsize(OUT + self.id + '.webp') // 1024} KB, {time.time() - t0:.0f} s", flush=True)

    def _smooth(self, lm, pos, wh):
        """Takes the grain out inside each chart, without mixing charts."""
        out = lm.copy()
        for (x, y), (w, h) in zip(pos, wh):
            a = lm[y:y + h, x:x + w]
            m = nd.median_filter(a, (3, 3, 1), mode="nearest")
            out[y:y + h, x:x + w] = nd.gaussian_filter(m, (.8, .8, 0), mode="nearest")
        return out

    def _props(self):
        if not len(self.bm.faces):
            return None
        me = bpy.data.meshes.new("props")
        self.bm.to_mesh(me)
        ob = bpy.data.objects.new("props", me)
        bpy.context.collection.objects.link(ob)
        for n in self.names:
            tex, tint, metal, rough, glow = self.mats[n]
            me.materials.append(_surface(average(tex) * lin(tint) if not glow else lin(tint) * .5, lin(tint) if glow else None, glow))
        br = []
        for n, b, k in self.parts:
            br += [k] * n
        me.attributes.new("bright", "FLOAT", "FACE").data.foreach_set("value", np.array(br, np.float32))
        kit._active(ob)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(38))
        me.color_attributes.new("light", "FLOAT_COLOR", "CORNER")
        me.color_attributes.active_color_index = 0
        me.color_attributes.render_color_index = 0
        return ob

    def _pack_props(self, ob, light, box, base):
        me = ob.data
        me.calc_loop_triangles()

        def get(col, attr, w, dt=np.float32):
            a = np.empty(len(col) * w, dt)
            col.foreach_get(attr, a)
            return a.reshape(-1, w) if w > 1 else a
        tl = get(me.loop_triangles, "loops", 3, np.int32).ravel()
        tp = np.repeat(get(me.loop_triangles, "polygon_index", 1, np.int32), 3)
        lv = get(me.loops, "vertex_index", 1, np.int32)
        co, no = get(me.vertices, "co", 3)[lv], get(me.corner_normals, "vector", 3)
        # one light value per place and direction
        key = np.concatenate([np.round(co * 200), np.round(no * 4)], 1).astype(np.int32)
        _, inv = np.unique(key, axis=0, return_inverse=True)
        inv = inv.ravel()
        cnt = np.bincount(inv).astype(float)
        light = np.stack([np.bincount(inv, light[:, k]) / cnt for k in range(3)], 1)[inv]
        co, no, light = co[tl], no[tl], light[tl]
        fn = get(me.polygons, "normal", 3)[tp]
        mat = get(me.polygons, "material_index", 1, np.int32)[tp]
        bright = get(me.attributes["bright"].data, "value", 1)[tp]
        sw = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)
        co, no, fn = sw(co), sw(no), sw(fn)
        ax = np.abs(fn).argmax(1)
        uv = np.where((ax == 1)[:, None], co[:, (0, 2)], np.where((ax == 0)[:, None], co[:, (2, 1)], co[:, (0, 1)]))
        blob, groups = b"", []
        texs = [self.mats[n][0] for n in self.names]
        for tex in dict.fromkeys(texs):
            sel = np.isin(mat, [i for i, t in enumerate(texs) if t == tex])
            if not sel.any():
                continue
            m = mat[sel]
            tint = np.array([lin(self.mats[n][1]) for n in self.names])[m] * (1 if tex == "glow" else bright[sel][:, None])
            metal = np.array([self.mats[n][2] for n in self.names])[m]
            rough = np.array([self.mats[n][3] or 0 for n in self.names])[m]
            glow = np.array([self.mats[n][4] for n in self.names])[m]
            t = uv[sel] / SIZE[tex]
            if tex == "leaf":                            # cards carry their own picture position in the light's place of uv
                t = self._card_uv(me, tl, sel)
            else:
                tr = t.reshape(-1, 3, 2)
                t = (tr - np.round(tr.mean(1, keepdims=True))).reshape(-1, 2) if tex not in ("plain", "glow") else t % 1 * 0 if tex == "glow" else (tr - np.floor(tr.mean(1, keepdims=True))).reshape(-1, 2)
            rec = np.zeros(sel.sum(), VERT)
            rec["p"] = _q(co[sel], box)
            rec["n"][:, :3] = np.round(no[sel] * 127)
            rec["uv"] = np.round(np.clip(t * 1024, -32767, 32767))
            rec["c"][:, :3] = np.round(np.clip(tint, 0, 1) ** (1 / 2.2) * 255)
            rec["c"][:, 3] = np.round(metal * 255) if tex != "glow" else np.clip(glow * 8, 0, 255)
            rec["l"][:, :3] = _enc(light[sel])
            rec["l"][:, 3] = np.round(rough * 255)
            b, g = _index(rec, base + len(blob))
            blob += b
            groups.append({"tex": tex, **g})
        return blob, groups

    def _card_uv(self, me, tl, sel):
        a = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers["card"].data.foreach_get("uv", a)
        return a.reshape(-1, 2)[tl][sel]

    def card(self, c, w, h, yaw=0, tilt=0, roll=0, mat="leaves", tile=0):
        """A flat picture of leaves."""
        bm = bmesh.new()
        L = bm.loops.layers.uv.new("card")
        v = [bm.verts.new((x * w / 2, y * h / 2, 0)) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f = bm.faces.new(v)
        for lp, q in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            lp[L].uv = q
        if "card" not in self.bm.loops.layers.uv:
            self.bm.loops.layers.uv.new("card")
        self._add(bm, mat, c, (tilt, yaw, roll), keep=True)


VERT = np.dtype([("p", "<u2", 3), ("pad", "<u2"), ("n", "i1", 4), ("uv", "<i2", 2), ("c", "u1", 4), ("l", "u1", 4)])      # 24 bytes; structure keeps its light map position in l


def _q(p, box):
    return np.round((p - np.array(box[0])) / (np.array(box[1]) - np.array(box[0])) * 65535)


def _index(rec, base):
    uniq, inv = np.unique(rec, return_inverse=True)
    inv = inv.ravel()
    first = np.full(len(uniq), len(inv))
    np.minimum.at(first, inv, np.arange(len(inv)))
    order = np.argsort(first)
    rank = np.empty_like(order)
    rank[order] = np.arange(len(order))
    idx = rank[inv]
    wide = len(uniq) > 65535
    ib = idx.astype("<u4" if wide else "<u2").tobytes()
    ib += b"\0" * (-len(ib) % 4)
    vb = uniq[order].tobytes()
    return vb + ib, {"at": base, "verts": len(uniq), "index": base + len(vb), "count": len(idx), "wide": wide}


def _merge(quads):
    P, N, U, L, C, I, Q = [], [], [], [], [], [], []
    n = 0
    for k, q in enumerate(quads):
        P.append(q["p"]); N.append(q["n"]); U.append(q["uv"]); L.append(q["l"]); C += [q["chart"]] * len(q["p"])
        for f in q["i"]:
            I.append([n + j for j in f]); Q.append(k)
        n += len(q["p"])
    return {"p": np.concatenate(P), "n": np.concatenate(N), "uv": np.concatenate(U), "l": np.concatenate(L), "chart": np.array(C), "i": I, "quad": np.array(Q)}


def _pack_struct(S, quads, base):
    box = [(S["p"].min(0) - 30).round(2).tolist(), (S["p"].max(0) + 30).round(2).tolist()]
    blob, groups = b"", []
    tex = np.array([quads[k]["tex"] for k in S["quad"]])
    I = np.array(S["i"])
    tint = np.array([lin(q["tint"]) for q in quads])
    vq = np.zeros(len(S["p"]), int)
    vq[I.ravel()] = np.repeat(S["quad"], 4)
    for t in dict.fromkeys(tex):
        f = I[tex == t]
        ix = f[:, (0, 1, 2, 0, 2, 3)].ravel()
        rec = np.zeros(len(ix), VERT)
        rec["p"] = _q(S["p"][ix], box)
        rec["n"][:, :3] = np.round(S["n"][ix] * 127)
        rec["uv"] = np.round(S["uv"][ix] * 1024)
        rec["c"][:, :3] = np.round(np.clip(tint[vq[ix]], 0, 1) ** (1 / 2.2) * 255)
        rec["l"] = np.round(S["lm"][ix] * 65535).astype("<u2").view("u1").reshape(-1, 4)
        b, g = _index(rec, base + len(blob))
        blob += b
        groups.append({"tex": str(t), **g})
    return blob, box, groups


def _object(name, p, faces, n=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([G(*v) for v in p], [], faces)
    if n is not None:
        vi = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", vi)
        me.normals_split_custom_set([G(*v) for v in np.asarray(n)[vi]])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def _surface(col, glow=None, power=0):
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*np.clip(col, 0, .85), 1)
    b.inputs["Roughness"].default_value = 1
    b.inputs["Specular IOR Level"].default_value = 0
    if glow is not None and power:
        b.inputs["Emission Color"].default_value = (*glow, 1)
        b.inputs["Emission Strength"].default_value = power
        m["glow"] = 1
    return m


def world(image=None, strength=1.0, col=None):
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = strength
    if image:
        t = nt.nodes.new("ShaderNodeTexEnvironment")
        t.image = bpy.data.images.load(image)
        nt.links.new(t.outputs[0], bg.inputs[0])
    elif col:
        bg.inputs[0].default_value = (*lin(col), 1)


def _image(ob, W):
    img = bpy.data.images.new("bake", W, W, float_buffer=True, alpha=False)
    for m in ob.data.materials:
        nt = m.node_tree
        t = nt.nodes.get("target") or nt.nodes.new("ShaderNodeTexImage")
        t.name = "target"
        t.image = img
        nt.nodes.active = t
    ob["img"] = img.name


def _bake(ob, W):
    if "img" not in ob:
        _image(ob, W)
    img = bpy.data.images[ob["img"]]
    kit._active(ob)
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"} if bpy.context.scene.render.bake.use_pass_indirect else {"DIRECT"}, target="IMAGE_TEXTURES")
    a = np.empty(W * W * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(W, W, 4)[..., :3].copy()


def _bake_corners(ob):
    kit._active(ob)
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"} if bpy.context.scene.render.bake.use_pass_indirect else {"DIRECT"}, target="VERTEX_COLORS")
    a = np.empty(len(ob.data.loops) * 4, np.float32)
    ob.data.color_attributes["light"].data.foreach_get("color", a)
    return a.reshape(-1, 4)[:, :3].copy()


def _probes(grid):
    """Six tiny squares at every grid point, looking along +-x, +-y, +-z; one light map pixel each."""
    n = len(grid)
    W = per = int(math.ceil(math.sqrt(n * 6)))
    dirs = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
    P, uv = [], []
    k = np.arange(n * 6)
    cx, cy = k % per, k // per
    D = np.tile(dirs, (n, 1))
    C = np.repeat(grid, 6, 0) + D * .01
    U = np.where(np.abs(D[:, 1:2]) > .5, np.array([[1., 0, 0]]), np.array([[0, 1., 0]]))
    V = np.cross(D, U)
    e = .008
    P = np.stack([C - U * e - V * e, C + U * e - V * e, C + U * e + V * e, C - U * e + V * e], 1).reshape(-1, 3)
    uv = np.stack([np.stack([cx, cy], 1), np.stack([cx + 1, cy], 1), np.stack([cx + 1, cy + 1], 1), np.stack([cx, cy + 1], 1)], 1).reshape(-1, 2) / W
    me = bpy.data.meshes.new("probes")
    B = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)
    me.from_pydata(B, [], np.arange(len(P)).reshape(-1, 4))
    me.uv_layers.new(name="lm").data.foreach_set("uv", uv.astype(np.float32).ravel())
    ob = bpy.data.objects.new("probes", me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(_surface(np.ones(3) * .5))
    for k in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow"):
        setattr(ob, k, False)
    return ob, W


def _sh(img, blocked, n):
    """Average colour and a direction of light for every probe: two RGBA8 grids."""
    per = img.shape[0]
    k = np.arange(n.prod() * 6)
    c = img[k // per, k % per].reshape(-1, 6, 3)
    c = c.reshape(*n, 6, 3)
    bad = blocked.reshape(*n)
    c = np.where(bad[..., None, None], 0, c)             # probes in a wall borrow from their neighbours
    w = (~bad).astype(float)
    for _ in range(4):
        cw = nd.uniform_filter(c * w[..., None, None], (3, 3, 3, 1, 1), mode="nearest")
        ww = nd.uniform_filter(w, 3, mode="nearest")
        fill = (w == 0) & (ww > 1e-6)
        c[fill] = cw[fill] / ww[fill][:, None, None]
        w[fill] = 1
    avg = c.mean(3)
    lum = c @ np.array([.3, .6, .1])
    m = np.maximum(lum.mean(-1), 1e-5)
    d = np.stack([(lum[..., 2 * i] - lum[..., 2 * i + 1]) / (2 * m) for i in range(3)], -1)      # light(n) = avg * (1 + d.n)
    out = np.zeros((*n, 8), np.uint8)
    out[..., :3] = _enc(avg)
    out[..., 4:7] = np.round(np.clip(d, -1, 1) * 127 + 128)
    return out.transpose(2, 1, 0, 3).copy()              # z, y, x order, as a 3D texture wants it


def _enc(a):
    return np.round(np.sqrt(np.clip(a / LIGHT, 0, 1)) * 255).astype(np.uint8)


# --- mouldings, beams and other shapes that follow the structure ----------------------------------

def _frame(a, b, out=None):
    """Matrix with z along a-b, x towards `out` (or sideways), origin at a."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized()
    x = Vector(out) if out is not None else Vector((0, 1, 0)).cross(z)
    if x.length < 1e-4:
        x = Vector((1, 0, 0))
    y = z.cross(x).normalized()
    x = y.cross(z).normalized()
    M = Matrix((x, y, z)).transposed().to_4x4()
    M.translation = a
    return M, (b - a).length


def sweep(self, prof, a, b, mat, out=None, piece=2.5, caps=True):
    """A 2D outline [(out, up)] drawn from a to b."""
    M, L = _frame(a, b, out)
    if M.col[1][1] < 0:                                  # keep `up` up
        M = M @ Matrix.Diagonal((-1, -1, 1, 1))
        prof = [(-x, y) for x, y in prof]
    n = max(1, round(L / piece))
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, L * i / n)) for x, y in prof] for i in range(n + 1)]
    m = len(prof)
    for p, q in zip(rings, rings[1:]):
        for k in range(m):
            bm.faces.new((p[k], p[(k + 1) % m], q[(k + 1) % m], q[k]))
    if caps:
        bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    self.stack.append(M)
    self._add(bm, mat)
    self.stack.pop()


def beam(self, a, b, w, h, mat, out=None, c=.12, piece=2.5):
    """A bevelled bar, w wide and h high, centred on a-b."""
    x, y, c = w / 2, h / 2, min(w, h) * c
    self.sweep([(-x + c, -y), (x - c, -y), (x, -y + c), (x, y - c), (x - c, y), (-x + c, y), (-x, y - c), (-x, -y + c)], a, b, mat, out, piece)


def rod(self, a, b, r, mat, segs=8, piece=2.5):
    self.sweep([(math.cos(t) * r, math.sin(t) * r) for t in (math.tau * k / segs for k in range(segs))], a, b, mat, None, piece)


def ring(self, c, r, t, mat, axis="z", segs=28, tube=6, arc=360, start=0, flat=1.0, rot=(0, 0, 0)):
    """A hoop of radius r and thickness t round `axis`."""
    pts = []
    n = max(3, round(segs * arc / 360))
    bm = bmesh.new()
    rings = []
    full = arc >= 359.9
    for i in range(n if full else n + 1):
        a = math.radians(start + arc * i / n)
        rr = []
        for k in range(tube):
            q = math.tau * k / tube
            d, o = r + math.cos(q) * t, math.sin(q) * t * flat
            u, v = math.cos(a) * d, math.sin(a) * d
            rr.append(bm.verts.new({"x": (o, u, v), "y": (u, o, v), "z": (u, v, o)}[axis]))
        rings.append(rr)
    for p, q in zip(rings, rings[1:] + ([rings[0]] if full else [])):
        for k in range(tube):
            bm.faces.new((p[k], p[(k + 1) % tube], q[(k + 1) % tube], q[k]))
    if not full:
        bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    self._add(bm, mat, c, rot)


def gear(self, c, r, t, mat, teeth=16, axis="z", hub=None, spokes=5, rot=(0, 0, 0)):
    """A cog wheel: toothed rim, spokes, hub."""
    turn = {"z": (0, 0, 0), "x": (0, 90, 0), "y": (90, 0, 0)}[axis]
    with self.at(c, rot):
        with self.at((0, 0, 0), turn):
            pts = []
            for i in range(teeth):
                for f, q in ((-.30, 1), (-.18, 1.13), (.18, 1.13), (.30, 1)):
                    a = math.tau * (i + f) / teeth
                    pts.append((math.cos(a) * r * q, math.sin(a) * r * q))
            bm = bmesh.new()
            n = len(pts)
            rows = [[bm.verts.new((x * k, y * k, z)) for x, y in pts] for k, z in ((1, -t / 2), (1, t / 2))]
            rows += [[bm.verts.new((math.cos(math.tau * (i + .0) / n) * r * .8, math.sin(math.tau * i / n) * r * .8, z)) for i in range(n)] for z in (t / 2, -t / 2)]
            for p, q in zip(rows, rows[1:] + rows[:1]):
                for i in range(n):
                    bm.faces.new((p[i], p[(i + 1) % n], q[(i + 1) % n], q[i]))
            self._add(bm, mat)
            for i in range(spokes):
                a = 360 * i / spokes
                self.box((math.cos(math.radians(a)) * r * .45, math.sin(math.radians(a)) * r * .45, 0), (r * .8, r * .13, t * .6), mat, .02, (0, 0, a))
            self.lathe((0, 0, 0), [(0, -t * .7), (r * .2, -t * .7), (r * .22, -t * .5), (r * .22, t * .5), (r * .2, t * .7), (0, t * .7)], hub or mat, 14, "z")


for f in (sweep, beam, rod, ring, gear):
    setattr(Arena, f.__name__, f)


# outlines (out from the wall, up), metres; the wall is at 0
def plinth(h=.45, d=.16):
    return [(-.05, 0), (d, 0), (d, h * .7), (d * .75, h * .78), (d * .35, h * .9), (d * .3, h), (-.05, h)]


def cornice(h=.5, d=.3):
    return [(-.05, 0), (d * .2, 0), (d * .25, h * .2), (d * .55, h * .34), (d * .6, h * .5), (d, h * .62), (d, h), (-.05, h)]


def rim(h=.3, d=.08):
    return [(-.12, .035), (d * .6, .035), (d, 0), (d, -h * .5), (d * .6, -h * .6), (d * .6, -h), (-.02, -h), (-.02, -.0), (-.12, .0)]
