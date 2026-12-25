"""Paints what lies beyond each arena: a panorama with clouds, stars and a distant skyline.
python3 skies.py [id ...] -> public/assets/sky/<id>.webp (4096 x 2048), and /tmp/pa-sky/<id>.exr to light arenas.py's bake.
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image

import kit
from kit import G, lin

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../")
OUT, TMP = ROOT + "public/assets/sky/", "/tmp/pa-sky/"
RANGE = 4.0                   # a stored 1.0 means this much light (square-rooted into 8 bits)


class Nodes:
    """Short-hand for building shader trees."""

    def __init__(self, nt):
        self.nt = nt

    def n(self, kind, inputs=(), out=0, **props):
        d = self.nt.nodes.new(kind)
        for k, v in props.items():
            setattr(d, k, v)
        for i, v in (inputs.items() if isinstance(inputs, dict) else enumerate(inputs)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, d.inputs[i])
            else:
                d.inputs[i].default_value = v
        return d.outputs[out]

    def m(self, op, a, b=0.0, c=None):
        return self.n("ShaderNodeMath", (a, b, c) if c is not None else (a, b), operation=op)

    def mix(self, t, a, b, mode="MIX"):
        col = lambda c: (*c, 1) if isinstance(c, (tuple, list, np.ndarray)) and len(c) == 3 else c
        return self.n("ShaderNodeMix", {0: t, 6: col(a), 7: col(b)}, 2, data_type="RGBA", blend_type=mode, clamp_factor=True)

    def step(self, x, lo, hi):
        return self.n("ShaderNodeMapRange", (x, lo, hi, 0.0, 1.0), interpolation_type="SMOOTHSTEP")

    def noise(self, v, scale, detail=6, rough=.55, warp=0.0):
        return self.n("ShaderNodeTexNoise", {"Vector": v, "Scale": scale, "Detail": detail, "Roughness": rough, "Distortion": warp})


def sky(th, o):
    w = bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    N = Nodes(w.node_tree)
    m = N.m
    d = N.n("ShaderNodeTexCoord", out=0)
    sep = w.node_tree.nodes.new("ShaderNodeSeparateXYZ")
    w.node_tree.links.new(d, sep.inputs[0])
    x, y, z = sep.outputs
    top, hor, gnd = (lin(th[k]) for k in ("sky_top", "sky_horizon", "sky_ground"))
    up = m("MAXIMUM", z, 0.0)
    t = m("POWER", up, o.get("gradient", .5))
    c = N.mix(t, hor, top)
    c = N.mix(N.step(m("MULTIPLY", z, -1.0), 0.0, .25), c, gnd if not o.get("void") else tuple(hor * .5 + top * .5))
    dot = lambda v: m("ADD", m("ADD", m("MULTIPLY", x, float(v[0])), m("MULTIPLY", y, float(v[1]))), m("MULTIPLY", z, float(v[2])))
    s = Vector(o["sun"]).normalized()
    sd = m("MAXIMUM", dot(s), 0.0)
    suncol = lin(th["sun"])
    if o.get("nebula"):
        for k, (col, scale, lo, seed) in enumerate(o["nebula"]):
            v = N.n("ShaderNodeVectorMath", (d, (seed, seed * 2.3, 1.7)), operation="ADD")
            f = N.noise(v, scale, 9, .6, .6)
            c = N.mix(m("MULTIPLY", N.step(f, lo, lo + .28), .9), c, tuple(lin(col) * o.get("nebk", 1.0)), "SCREEN")
    if o.get("stars"):
        for scale, size, k in ((90, .055, 1.6), (45, .06, 3.2), (17, .035, 7.0)):
            v = N.n("ShaderNodeTexVoronoi", {"Vector": d, "Scale": scale}, 0)
            hue = N.n("ShaderNodeTexVoronoi", {"Vector": d, "Scale": scale}, 1)
            dot_ = m("MULTIPLY", N.step(v, size, size * .2), k * o["stars"])
            dot_ = m("MULTIPLY", dot_, N.step(z, .02, .3))
            c = N.mix(1.0, c, N.mix(1.0, N.mix(.3, (1, 1, 1), hue), N.n("ShaderNodeCombineColor", (dot_, dot_, dot_)), "MULTIPLY"), "ADD")
    if o.get("moon"):
        mv = Vector(o["moon"]).normalized()
        md = dot(mv)
        r = math.cos(math.radians(o.get("moon_r", 5)))
        pit = N.noise(d, 14, 7, .6)
        face = N.mix(N.step(pit, .42, .66), tuple(lin(o["moon_col"]) * 2.6), tuple(lin(o["moon_col"]) * 1.2))
        c = N.mix(m("MULTIPLY", m("POWER", m("MAXIMUM", md, 0.0), 60.0), .35), c, tuple(lin(o["moon_col"]) * .55), "ADD")
        c = N.mix(N.step(md, r - .0004, r + .0002), c, face)
    # clouds on a flat layer overhead
    cl = o.get("clouds")
    if cl:
        if cl.get("sea"):                                # clouds below as well
            up = m("ABSOLUTE", z)
        k = m("ADD", up, .12)
        p = N.n("ShaderNodeCombineXYZ", (m("DIVIDE", x, k), m("DIVIDE", y, k), cl.get("seed", 1.0)))
        f = N.noise(p, cl.get("scale", .9), 11, .56, .25)
        f2 = N.noise(N.n("ShaderNodeVectorMath", (p, tuple(s * .09)), operation="ADD"), cl.get("scale", .9), 11, .56, .25)
        a = N.step(f, cl["cover"], cl["cover"] + .2)
        lit = N.step(m("SUBTRACT", f, f2), -.05, .07)
        col = N.mix(lit, tuple(lin(cl["dark"])), tuple(lin(cl["light"]) * cl.get("k", 1.0)))
        col = N.mix(m("MULTIPLY", m("POWER", sd, 6.0), .8), col, tuple(suncol * 1.6), "ADD")
        a = m("MULTIPLY", a, N.step(up, .0, .16))
        if cl.get("sea"):
            a = m("MAXIMUM", a, m("MULTIPLY", N.step(m("MULTIPLY", z, -1.0), .0, .12), .85))
        c = N.mix(m("MULTIPLY", a, cl.get("a", .9)), c, col)
    if o.get("glow", 1):
        c = N.mix(m("MULTIPLY", m("POWER", sd, 9.0), .45 * o.get("glow", 1)), c, tuple(suncol), "ADD")
        c = N.mix(m("MULTIPLY", m("POWER", sd, 120.0), 1.2 * o.get("glow", 1)), c, tuple(suncol), "ADD")
        c = N.mix(N.step(sd, .99965, .9998), c, tuple(suncol * 14))
    for v, r, col in o.get("suns", []):
        q = m("MAXIMUM", dot(Vector(v).normalized()), 0.0)
        c = N.mix(m("MULTIPLY", m("POWER", q, 200.0), .7), c, tuple(lin(col)), "ADD")
        c = N.mix(N.step(q, math.cos(math.radians(r)) - .00005, math.cos(math.radians(r)) + .00005), c, tuple(lin(col) * 7))
    c = N.mix(1.0, c, tuple(np.ones(3) * o.get("power", 1.0)), "MULTIPLY")
    bg = w.node_tree.nodes["Background"]
    w.node_tree.links.new(c, bg.inputs[0])


def matter(name, col, haze, far, glow=None, windows=None, snow=None, rough=.7, metal=0):
    """A surface that fades into the haze with distance; `windows` (colour, share lit, size) lights up a facade."""
    mt = bpy.data.materials.new(name)
    mt.use_nodes = True
    N = Nodes(mt.node_tree)
    b = mt.node_tree.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    geo = N.n("ShaderNodeNewGeometry")
    nz = N.n("ShaderNodeNewGeometry", out=1)
    f = N.noise(geo, .06, 6)
    base = N.mix(f, tuple(lin(col) * .55), tuple(lin(col) * 1.3))
    if snow:
        zz = mt.node_tree.nodes.new("ShaderNodeSeparateXYZ")
        mt.node_tree.links.new(geo, zz.inputs[0])
        nn = mt.node_tree.nodes.new("ShaderNodeSeparateXYZ")
        mt.node_tree.links.new(nz, nn.inputs[0])
        k = N.m("ADD", N.m("DIVIDE", zz.outputs[2], snow[1]), N.m("MULTIPLY", N.m("SUBTRACT", f, .5), 1.2))
        base = N.mix(N.m("MULTIPLY", N.step(k, .75, 1.05), N.step(nn.outputs[2], .25, .6)), base, tuple(lin(snow[0])))
    mt.node_tree.links.new(base, b.inputs["Base Color"])
    if glow:
        b.inputs["Emission Color"].default_value = (*lin(glow[0]), 1)
        b.inputs["Emission Strength"].default_value = glow[1]
    if windows:
        sep = mt.node_tree.nodes.new("ShaderNodeSeparateXYZ")
        mt.node_tree.links.new(geo, sep.inputs[0])
        wcol, share, size = windows[:3]
        a = N.m("ADD", sep.outputs[0], sep.outputs[1])
        cu, cv = N.m("DIVIDE", a, size), N.m("DIVIDE", sep.outputs[2], size * 1.5)
        cell = N.n("ShaderNodeCombineXYZ", (N.m("FLOOR", cu), N.m("FLOOR", cv), 0.0))
        rn = N.n("ShaderNodeTexWhiteNoise", {"Vector": cell}, 0)
        pane = N.m("MULTIPLY", N.m("LESS_THAN", N.m("ABSOLUTE", N.m("SUBTRACT", N.m("FRACT", cu), .5)), .24), N.m("LESS_THAN", N.m("ABSOLUTE", N.m("SUBTRACT", N.m("FRACT", cv), .5)), .32))
        on = N.m("MULTIPLY", N.m("MULTIPLY", N.m("LESS_THAN", rn, share), pane), windows[3] if len(windows) > 3 else 2.5)
        hue = N.n("ShaderNodeTexWhiteNoise", {"Vector": cell}, 1)
        mt.node_tree.links.new(N.mix(.25, tuple(lin(wcol)), hue, "MULTIPLY"), b.inputs["Emission Color"])
        mt.node_tree.links.new(on, b.inputs["Emission Strength"])
    dist = N.n("ShaderNodeCameraData", out=2)
    em = N.n("ShaderNodeEmission", {0: (*haze, 1), 1: 1.0})
    k = N.m("SUBTRACT", 1.0, N.m("EXPONENT", N.m("DIVIDE", dist, -float(far))))
    mt.node_tree.links.new(N.n("ShaderNodeMixShader", (k, b.outputs[0], em)), mt.node_tree.nodes["Material Output"].inputs[0])
    return mt


class Scene(kit.Model):
    """Far things, in metres round the arena, made of kit.py's shapes."""

    def __init__(self, id):
        super().__init__(id, sum(map(ord, id)))
        self.names = []
        self.jit = 0

    def add(self, name, *a, **k):
        self.names.append(name)
        matter(name, *a, **k)

    def finish(self):
        if not self.names:
            return
        me = bpy.data.meshes.new("far")
        self.bm.to_mesh(me)
        for n in self.names:
            me.materials.append(bpy.data.materials[n])
        ob = bpy.data.objects.new("far", me)
        bpy.context.collection.objects.link(ob)
        kit._active(ob)
        bpy.ops.object.shade_smooth_by_angle(angle=.6)

    def round(self, n, near, far, fn, seed=1, arc=(0, 360), front=None):
        r = random.Random(seed)
        for i in range(n):
            a = arc[0] + (arc[1] - arc[0]) * (i + r.random() * .8) / n
            d = near + (far - near) * r.random() ** .8
            fn(math.cos(math.radians(a)) * d, math.sin(math.radians(a)) * d, d, r)

    def hills(self, mat, dist, height, seed, base=-20, peaks=3, segs=220, rough=.5):
        """A closed ridge all round."""
        r = np.random.RandomState(seed)
        a = np.linspace(0, math.tau, segs, endpoint=False)
        h = np.zeros(segs)
        for o in range(6):
            f = peaks * 2 ** o
            h += np.sin(a * f + r.rand() * 7) * np.sin(a * (f + 1 + o) + r.rand() * 7) * rough ** o
        h = height * (.55 + .45 * h / np.abs(h).max())
        rows = []
        for k, (dd, hh) in enumerate(((-.22, 0), (-.12, .35), (-.04, .8), (0, 1), (.08, .6))):
            j = 1 + .06 * r.randn(segs) * (0 < k < 3)
            q = dist * (1 + dd * j)
            rows.append([(math.cos(t) * w, base + (g * hh * (1 + .12 * r.randn() * (0 < k < 3))), math.sin(t) * w) for t, w, g in zip(a, q, h)])
        rows = [row + [row[0]] for row in rows]
        self.sheet(rows, mat, .5)


def spire(m, x, z, w, h, body, roof, r, segs=6, tiers=3, y0=-40):
    y = y0
    for t in range(tiers):
        k = w * (1 - t * .24)
        q = (h - y0) * (.5, .3, .2)[t] if tiers == 3 else (h - y0) / tiers
        m.box((x, y + q / 2, z), (k, q, k), body, .4, (0, r.random() * 20, 0))
        m.box((x, y + q, z), (k * 1.1, k * .08, k * 1.1), body, .2)
        y += q
        if t < tiers - 1 and r.random() < .7:
            for s in (-1, 1):
                for u in (-1, 1):
                    m.lathe((x + s * k * .45, y, z + u * k * .45), [(k * .09, 0), (k * .09, k * .35), (0, k * .85)], roof, 5)
    m.lathe((x, y, z), [(k * .62, 0), (k * .3, k * .8), (0, k * 2.2)], roof, segs)


# --- each plane's horizon -------------------------------------------------------------------------

def foundry(m, hz):
    m.add("sand", "#c9a06a", hz, 900); m.add("brass", "#c98f3e", hz, 900, metal=.6, rough=.35); m.add("dome", "#4f9c96", hz, 900, rough=.4); m.add("aether", "#50d0ff", hz * .5, 2500, glow=("#4fd0ff", 2.2)); m.add("hill", "#a07a50", hz, 900)
    m.hills("hill", 1500, 330, 5)

    def tower(x, z, d, r):
        w, h = r.uniform(16, 34), r.uniform(45, 150)
        n = r.choice((8, 10, 12))
        m.lathe((x, -30, z), [(w * .62, 0), (w * .5, h * .35), (w * .56, h * .37), (w * .44, h * .42), (w * .38, h * .8), (w * .52, h * .84), (w * .5, h * .9)], "sand", n)
        m.lathe((x, -30, z), [(w * .57, h * .355), (w * .63, h * .37), (w * .57, h * .39)], "brass", n)
        if r.random() < .55:
            m.lathe((x, -30 + h * .9, z), [(w * .46, 0), (w * .5, w * .16), (w * .4, w * .42), (w * .16, w * .62), (w * .03, w * .75), (0, w * 1.3)], r.choice(("dome", "brass")), 14)
        else:
            for k in range(3):
                q = w * (.9 - k * .24)
                m.lathe((x, -30 + h * .95 + k * w * .5, z), [(q * .5, -1), (q * .56, 0), (q * .5, 1)], "brass", 20, rot=(r.uniform(-15, 15), 0, r.uniform(-15, 15)))
            m.lathe((x, -30 + h * .9, z), [(w * .06, 0), (0, w * 2)], "brass", 6)
    m.round(64, 170, 700, tower, 3)
    for k in range(4):                                    # streams of aether winding through the sky
        a0 = k * 1.7
        m.tube([(math.cos(a0 + t * .16) * (420 + 60 * math.sin(t)), 190 + 40 * math.sin(t * .9 + k * 2) + k * 30, math.sin(a0 + t * .16) * (420 + 60 * math.sin(t))) for t in np.linspace(0, 11, 60)], [3.2 * math.sin(math.pi * i / 59) + .3 for i in range(60)], "aether", 6)
    return dict(clouds=dict(cover=.50, light="#fff3dc", dark="#c89a78", scale=.8, seed=3, k=1.3), power=1.0)


def plaza(m, hz):
    m.add("stone", "#6a5a6c", hz, 500, windows=("#ffb35c", .22, 3.2, 2.0)); m.add("roof", "#3a3450", hz, 500); m.add("gold", "#c79a4a", hz, 700, metal=.7, rough=.3); m.add("dark", "#4a4058", hz, 420, windows=("#ffc070", .3, 4.0, 1.6))
    m.round(120, 90, 330, lambda x, z, d, r: spire(m, x, z, r.uniform(16, 34), r.uniform(18, 50) + d * .18, "stone", "roof", r), 4)
    m.round(46, 330, 900, lambda x, z, d, r: spire(m, x, z, r.uniform(40, 90), r.uniform(120, 330), "dark", "roof", r), 8)
    for a, h in ((35, 420), (150, 520), (262, 380)):
        x, z = math.cos(math.radians(a)) * 760, math.sin(math.radians(a)) * 760
        spire(m, x, z, 120, h, "dark", "gold", random.Random(a), 8)
    return dict(clouds=dict(cover=.47, light="#ffb08a", dark="#5a4470", scale=.8, seed=5, k=1.0), stars=.35, power=1.15, gradient=.42)


def cathedral(m, hz):
    m.add("hill", "#141a22", hz, 700); m.add("pine", "#0e1418", hz, 500); m.add("stone", "#2c2c38", hz, 700, windows=("#ffb050", .10, 3, 2.2)); m.add("roof", "#1a1a26", hz, 700)
    m.hills("hill", 900, 330, 7, -40); m.hills("hill", 420, 60, 9, -40)

    def pine(x, z, d, r):
        h = r.uniform(18, 38)
        for k in range(4):
            m.lathe((x, -12 + h * k * .2, z), [(h * (.2 - k * .042), 0), (0, h * .36)], "pine", 7)
    m.round(420, 70, 330, pine, 3)
    m.round(9, 240, 520, lambda x, z, d, r: spire(m, x, z, r.uniform(20, 40), r.uniform(70, 150), "stone", "roof", r), 5)
    return dict(stars=.8, moon=(.2, 1.0, .5), moon_col="#f6f1da", moon_r=6.5, clouds=dict(cover=.52, light="#66708c", dark="#10131f", scale=.75, seed=8, k=.8, a=.85), glow=0, power=1.5, gradient=.45)


def skyruins(m, hz):
    m.add("rock", "#6b5f55", hz, 3600, snow=("#f4f6fa", 520)); m.add("hed", "#a89a80", hz, 1500); m.add("glow", "#ffb850", hz * .5, 4000, glow=("#ffb347", 2.5)); m.add("green", "#54734a", hz, 1200)
    m.hills("rock", 1700, 900, 11, -260, 5, 420, .62); m.hills("rock", 1200, 460, 15, -280, 7, 420, .6)

    def hed(x, z, d, r):
        s = r.uniform(9, 34)
        y = r.uniform(-60, 190)
        rot = (r.uniform(-25, 25), r.uniform(0, 90), r.uniform(-25, 25))
        with m.at((x, y, z), rot):
            m.lathe((0, 0, 0), [(0, -s * 2.1), (s, 0), (0, s * 2.1)], "hed", 4)
            m.lathe((0, 0, 0), [(s * 1.005, -s * .05), (s * 1.02, 0), (s * 1.005, s * .05)], "glow", 4)
            m.lathe((0, 0, 0), [(s * .5, s * 1.02), (s * .53, s * 1.04), (s * .47, s * 1.12)], "glow", 4)
    m.round(46, 150, 800, hed, 6)

    def isle(x, z, d, r):
        s, y = r.uniform(24, 70), r.uniform(-70, 60)
        m.rock((x, y - s * .55, z), s, "rock", .5, 3, (1, .75, 1))
        m.rock((x, y, z), s * .95, "green", .3, 2, (1, .16, 1))
    m.round(16, 220, 700, isle, 9)
    return dict(clouds=dict(cover=.52, light="#ffffff", dark="#93a9c4", scale=.8, seed=2, k=1.35, sea=True), void=1, power=1.0)


def furnace(m, hz):
    m.add("porc", "#cfc6ae", hz, 520, rough=.35); m.add("iron", "#2c2a28", hz, 520, windows=("#ff5a24", .12, 5, 2.5)); m.add("fire", "#ff5020", hz * .4, 1500, glow=("#ff5a1e", 4)); m.add("hill", "#3a342a", hz, 520)
    m.hills("hill", 900, 260, 3, -40)

    def horn(x, z, d, r):
        h, w, lean = r.uniform(50, 190), r.uniform(6, 16), r.uniform(-1, 1)
        a = math.atan2(z, x) + math.pi / 2
        m.tube([(x + math.cos(a) * lean * h * .4 * t * t, -30 + h * t, z + math.sin(a) * lean * h * .4 * t * t) for t in np.linspace(0, 1, 12)], [w * (1 - t) ** .7 + .3 for t in np.linspace(0, 1, 12)], "porc", 8)
    m.round(80, 110, 560, horn, 5)

    def stack(x, z, d, r):
        h, w = r.uniform(50, 150), r.uniform(12, 30)
        m.lathe((x, -30, z), [(w, 0), (w * .8, h * .3), (w * .55, h * .5), (w * .5, h * .9), (w * .7, h)], "iron", 12)
        m.lathe((x, -30, z), [(w * .6, h * .99), (0, h * 1.0)], "fire", 12)
        for k in range(3):
            m.lathe((x, -30 + h * (.3 + k * .22), z), [(w * .72, -2), (w * .85, 0), (w * .72, 2)], "porc", 12)
    m.round(44, 130, 520, stack, 7)
    return dict(clouds=dict(cover=.40, light="#c9b070", dark="#2e2a1c", scale=.7, seed=9, k=.9, a=.95), power=1.25, gradient=.4, glow=.5)


def nyx(m, hz):
    m.add("marble", "#b9b4d4", hz, 1100, rough=.4); m.add("gold", "#e8b95a", hz * .5, 2500, glow=("#ffcf70", 1.2)); m.add("star", "#ffffff", hz * .3, 9000, glow=("#cfe0ff", 9)); m.add("line", "#8fb0ff", hz * .3, 9000, glow=("#7f9cff", 1.3)); m.add("rock", "#2c2850", hz, 900)

    def temple(x, z, d, r):
        s, y = r.uniform(12, 26), r.uniform(-60, 120)
        with m.at((x, y, z), (0, r.uniform(0, 90), 0), s):
            m.rock((0, -.9, 0), 1.25, "rock", .5, 2, (1, .8, .8))
            m.box((0, 0, 0), (2, .15, 1.4), "marble", .02)
            for i in range(5):
                for q in (-1, 1):
                    m.lathe((-.8 + i * .4, .07, q * .55), [(.08, 0), (.065, .9)], "marble", 8)
            m.box((0, 1.05, 0), (2, .16, 1.4), "marble", .02)
            m.poly([(-1.05, 1.13), (1.05, 1.13), (0, 1.6)], 1.4, "marble", "z")
            m.ball((0, .5, 0), .16, "gold", 8, 6)
    m.round(13, 170, 620, temple, 4)
    # constellations of our own: a bow, a bull, a ship, a crown
    figs = [[(0, 0), (1, 2), (3, 3), (5, 2), (6, 0), (3, .6), (0, 0)], [(0, 3), (1, 2), (2, 2.4), (3, 2), (4, 3), (3, 2), (3, .6), (2, -.6), (1, .6), (1, 2)], [(0, 1), (1, 0), (4, 0), (5, 1), (0, 1), (2.4, 1), (2.4, 4), (4.4, 1.8), (2.4, 1.6)], [(0, 0), (0, 2), (1.2, 1), (2, 2.6), (2.8, 1), (4, 2), (4, 0), (0, 0)]]
    for k, f in enumerate(figs * 2):
        a, e = k * 45 + 12, 24 + (k * 17) % 22
        D = 1500
        pts = []
        for x, y in f:
            u, v = math.radians(a + (x - 2.5) * 4.6), math.radians(e + (y - 1.5) * 4.6)
            pts.append((math.cos(u) * math.cos(v) * D, math.sin(v) * D, math.sin(u) * math.cos(v) * D))
        for p in pts:
            m.ball(p, 7.5, "star", 8, 6)
        for p, q in zip(pts, pts[1:]):
            m.tube([p, q], 1.1, "line", 5)
    return dict(stars=1.0, nebula=[("#5a35b0", 1.3, .48, 1.0), ("#2a62c0", 1.9, .52, 4.0), ("#c05090", 2.6, .60, 7.0)], nebk=.55, void=1, glow=0, power=1.6)


def keeps(m, hz):
    m.add("far", "#6d7f94", hz, 4200, snow=("#ffffff", 560)); m.add("green", "#55803a", hz, 1500); m.add("green2", "#6f963f", hz, 1500); m.add("tree", "#33582a", hz, 1300); m.add("stone", "#c3b89f", hz, 1400); m.add("roof", "#39548a", hz, 1400)
    m.hills("far", 2200, 1050, 21, -60, 5, 420, .62); m.hills("green", 1000, 260, 4, -30, 3, 260, .42); m.hills("green2", 560, 105, 6, -30, 4, 260, .4)

    def tree(x, z, d, r):
        s = r.uniform(5, 10)
        for k in range(3):
            m.ball((x + r.uniform(-.5, .5) * s, 2 + s * (.5 + .4 * k), z + r.uniform(-.5, .5) * s), s * (1 - .2 * k), "tree", 8, 6)
    m.round(330, 75, 380, tree, 5)
    for a, d in ((20, 520), (170, 640), (290, 470)):
        x, z = math.cos(math.radians(a)) * d, math.sin(math.radians(a)) * d
        r = random.Random(a)
        for k in range(6):
            q = k * math.tau / 6
            h = r.uniform(50, 80)
            m.lathe((x + math.cos(q) * 34, 12, z + math.sin(q) * 34), [(9, 0), (8, h), (10, h + 2), (10, h + 6)], "stone", 10)
            m.lathe((x + math.cos(q) * 34, 18 + h, z + math.sin(q) * 34), [(10, 0), (0, 22)], "roof", 10)
        m.box((x, 50, z), (44, 76, 44), "stone", 1); m.lathe((x, 88, z), [(14, 0), (13, 46), (16, 48), (0, 88)], "stone", 10)
    return dict(clouds=dict(cover=.53, light="#ffffff", dark="#a9b8cc", scale=.95, seed=6, k=1.35), power=1.0)


def temples(m, hz):
    m.add("jungle", "#3d6b35", hz, 900); m.add("jungle2", "#2f5a30", hz, 900); m.add("stone", "#b79c6c", hz, 1000); m.add("gold", "#ffcf60", hz * .6, 2000, glow=("#ffc850", .8), metal=.5); m.add("far", "#6c7f6a", hz, 2600)
    m.hills("far", 1700, 760, 31, -40, 7, 420, .55); m.hills("jungle", 760, 230, 12, -30, 5, 300, .5)

    def tree(x, z, d, r):
        s, y = r.uniform(7, 15), r.uniform(4, 14)
        m.ball((x, y, z), (s, s * .7, s), r.choice(("jungle", "jungle2")), 9, 6)
        m.ball((x + s * .5, y + s * .35, z), (s * .7, s * .5, s * .7), "jungle", 8, 5)
    m.round(520, 66, 330, tree, 2)

    def pyr(x, z, d, r):
        w = r.uniform(50, 110)
        for k in range(5):
            q = w * (1 - k * .17)
            m.box((x, w * .11 * (k + .5) - 6, z), (q, w * .115, q), "stone", .5, taper=.94)
        m.box((x, w * .62 - 6, z), (w * .2, w * .16, w * .2), "gold", .5)
    m.round(6, 260, 620, pyr, 8)
    return dict(clouds=dict(cover=.49, light="#ffe0ac", dark="#b98a78", scale=.8, seed=4, k=1.25), power=1.05, gradient=.45)


def neon(m, hz):
    cols = [("#ff3fa0", "a"), ("#30d8ff", "b"), ("#ffc070", "c")]
    for c, n in cols:
        m.add("t" + n, "#2a2a3c", hz, 420, windows=(c, .34, 2.6, 2.4)); m.add("g" + n, c, hz * .4, 900, glow=(c, 5))
    m.add("dark", "#1c1c2a", hz, 420)

    def tower(x, z, d, r):
        w, h, k = r.uniform(14, 36), r.uniform(40, 110) + d * .3, r.choice("abc")
        rot = r.choice((0, 0, 15, 45))
        m.box((x, h / 2 - 30, z), (w, h, w * r.uniform(.6, 1.2)), "t" + k, .3, (0, rot, 0))
        if r.random() < .6:
            m.box((x, h - 30 + h * .08, z), (w * .6, h * .17, w * .5), "t" + r.choice("abc"), .3, (0, rot, 0))
        g = r.choice("abc")
        with m.at((x, 0, z), (0, rot, 0)):
            if r.random() < .6:
                for s in (-1, 1):
                    m.box((s * w * .51, h * .5 - 30, w * .3), (.7, h * .96, .7), "g" + g, 0)
            if r.random() < .5:
                y = h * r.uniform(.4, .8) - 30
                for s in (-1, 1):
                    m.box((0, y, s * w * .66), (w * .5, w * .9, .5), "g" + g, 0)
            if r.random() < .4:                          # upswept eaves
                for q in (.55, .85):
                    m.lathe((0, h * q - 30, 0), [(w * .5, 0), (w * .95, w * .12), (w * .97, w * .15), (w * .5, w * .12)], "dark", 4, rot=(0, 45, 0))
    m.round(150, 70, 620, tower, 7)
    return dict(clouds=dict(cover=.42, light="#8a4a8c", dark="#160f26", scale=.7, seed=7, k=.7, a=.9), stars=.25, glow=0, power=1.6, gradient=.35)


def necropolis(m, hz):
    m.add("dune", "#d0a262", hz, 1500); m.add("dune2", "#c08f52", hz, 1500); m.add("stone", "#d9bd88", hz, 1500); m.add("gold", "#ffd060", hz * .6, 2500, glow=("#ffd060", 1.2), metal=.6, rough=.3); m.add("blue", "#35589a", hz, 1500)
    m.hills("dune", 1300, 190, 14, -40, 4, 300, .35); m.hills("dune2", 640, 70, 18, -30, 5, 300, .35)
    for a, d, w in ((30, 720, 330), (75, 980, 420), (190, 680, 300), (285, 820, 380)):
        x, z = math.cos(math.radians(a)) * d, math.sin(math.radians(a)) * d
        m.lathe((x, -20, z), [(w * .7, 0), (w * .07, w * .57)], "stone", 4, rot=(0, a, 0)); m.lathe((x, -20, z), [(w * .072, w * .57), (0, w * .63)], "gold", 4, rot=(0, a, 0))

    def ob(x, z, d, r):
        h = r.uniform(40, 95)
        m.box((x, h / 2 - 10, z), (h * .1, h, h * .1), "stone", .3, taper=.6)
        m.lathe((x, h - 10, z), [(h * .043, 0), (0, h * .09)], "gold", 4, rot=(0, 45, 0))
    m.round(18, 130, 460, ob, 5)
    for a in (125, 335):                                  # a pair of seated giants
        x, z = math.cos(math.radians(a)) * 330, math.sin(math.radians(a)) * 330
        with m.at((x, -8, z), (0, 270 - a, 0), 1.6):
            m.box((0, 20, -8), (30, 40, 16), "stone", 1); m.box((0, 12, 6), (26, 24, 16), "stone", 1); m.box((0, 46, -4), (24, 22, 13), "stone", 2, taper=1.15)
            m.box((0, 66, -3), (13, 17, 13), "stone", 2); m.box((0, 67, -5), (20, 20, 10), "blue", 2, taper=.8); m.box((0, 79, -3), (12, 8, 11), "gold", 1, taper=1.2)
    return dict(clouds=dict(cover=.60, light="#fff0d0", dark="#e0b888", scale=.7, seed=12, k=1.2, a=.6), suns=[((-.75, .45, .18), 1.4, "#ffe6b0")], power=1.05)


ALL = {k: globals()[k] for k in ("foundry", "plaza", "cathedral", "skyruins", "furnace", "nyx", "keeps", "temples", "neon", "necropolis")}


def main():
    maps = {t["id"]: t["theme"] for t in json.load(open(ROOT + "src/data.json"))["MAPS"]}
    args = sys.argv[1:]
    W = 1024 if "--quick" in args else 4096
    os.makedirs(OUT, exist_ok=True); os.makedirs(TMP, exist_ok=True)
    for id in [a for a in args if not a.startswith("--")] or ALL:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        th = maps[id]
        e, a = math.radians(th["sun_elev"]), math.radians(th["sun_az"])
        sun = G(math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
        m = Scene(id)
        hz = lin(th["sky_horizon"]) * .8 + lin(th["fog"]) * .2
        o = ALL[id](m, hz)
        o["sun"] = sun
        m.finish()
        sky(th, o)
        sc = bpy.context.scene
        ld = bpy.data.lights.new("sun", "SUN")
        ld.energy, ld.color, ld.angle = 3 * th["sun_energy"], lin(th["sun"]), .02
        lo = bpy.data.objects.new("sun", ld)
        lo.rotation_euler = (-sun).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(lo)
        cd = bpy.data.cameras.new("c")
        cd.type, cd.panorama_type, cd.clip_end = "PANO", "EQUIRECTANGULAR", 20000
        cam = bpy.data.objects.new("c", cd)
        cam.location, cam.rotation_euler = (0, 0, 3), (math.pi / 2, 0, 0)          # the picture's middle looks along game -z
        sc.collection.objects.link(cam)
        sc.camera = cam
        r = sc.render
        r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage = "CYCLES", W, W // 2, 100
        c = sc.cycles
        c.device, c.samples, c.use_denoising, c.max_bounces, c.use_adaptive_sampling, c.adaptive_threshold = "CPU", 12, True, 2, True, .05
        sc.view_settings.view_transform = "Raw"
        r.image_settings.file_format = "OPEN_EXR"
        r.filepath = TMP + id + ".exr"
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(TMP + id + ".exr")
        img.colorspace_settings.name = "Non-Color"
        x = np.empty(W * W // 2 * 4, np.float32)
        img.pixels.foreach_get(x)
        x = x.reshape(W // 2, W, 4)[::-1, :, :3]
        x = grade(id, x)
        g = np.sqrt(np.clip(x / RANGE, 0, 1)) * 255
        g += np.random.RandomState(1).uniform(-.6, .6, g.shape[:2])[..., None]
        g = np.clip(np.round(g), 0, 255).astype(np.uint8)
        if id == "neon": g = adverts(g)
        Image.fromarray(g).save(OUT + id + ".webp", quality=84, method=5)
        print(id, os.path.getsize(OUT + id + ".webp") // 1024, "KB", "mean", x.mean((0, 1)).round(2), "max", x.max().round(1), flush=True)


def adverts(g):
    """The two big screens of the neon city are flat pink: gives them a picture, a striped sun over waves."""
    from scipy import ndimage
    a = g.astype(int); marks, _ = ndimage.label((a[..., 0] > 180) & (a[..., 1] < 100) & (a[..., 2] > 140))
    for i, s in enumerate(ndimage.find_objects(marks), 1):
        on = marks[s] == i; h, w = on.shape
        if on.sum() < 6000: continue
        y, x = np.mgrid[0:h, 0:w]; x = (x / w - .5) * w / h * 2; y = y / h * 2 - 1
        r = np.hypot(x, y + .25); sun = (r < .42) & ~((y > -.25) & (np.sin((y + .25) * 48) > .35))
        wave = (y > .32) & (np.sin((y - .32) * 34 + np.sin(x * 9) * 1.1) > .45); edge = (np.abs(x) > w / h - .05) | (np.abs(y) > .95)
        pic = np.zeros((h, w, 3)) + (52, 14, 62); pic[(np.abs(r - .56) < .025)] = (70, 170, 190); pic[sun] = (226, 92, 120); pic[wave] = (70, 190, 210); pic[edge] = (207, 64, 171)
        pic *= .85 + .15 * np.sin(np.arange(h) * 1.6)[:, None, None]
        g[s][on] = np.clip(pic, 0, 255).astype(np.uint8)[on]
    return g


def grade(id, x):
    """A last correction of colour and of the brightest spots."""
    k, top = {"plaza": ((.72, 1.12, 1.9), 16), "cathedral": ((1, 1, 1), 5), "neon": ((.9, 1, 1), 2.6)}.get(id, ((1, 1, 1), 16))
    return np.minimum(x * np.array(k, np.float32), top)


if __name__ == "__main__":
    main()
