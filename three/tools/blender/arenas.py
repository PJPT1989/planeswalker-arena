"""The ten arenas: which surface goes where, what dresses each one, and its light.
python3 arenas.py [id ...]      (needs `pip install bpy numpy scipy pillow`; run gen_textures.py and skies.py first)
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np

from arena_kit import Arena, ROOT, cornice, plinth, rim
from kit import lin

S2 = (-1, 1)
cos, sin = lambda a: math.cos(math.radians(a)), lambda a: math.sin(math.radians(a))


# --- the common part ------------------------------------------------------------------------------

def structure(m, tex, stairs=None, bevel=.05, flat=()):
    """Every visible box, ramp and step. tex: (pattern, colour or None) -> name or (name, tint) or dict(all, top, sides)."""
    def look(b):
        t = tex.get((b["pat"], b["col"])) or tex[(b["pat"], None)]
        return t if isinstance(t, dict) else {"all": t}
    pair = lambda t: t if isinstance(t, tuple) else (t, "#ffffff")
    for b in m.d["boxes"]:
        if not b["vis"] or b["src"] == "stairs":
            continue
        t = look(b)
        a = pair(t["all"])
        m.slab(b["c"], b["s"], b["b"], *a, bevel=0 if a[0] in flat else bevel, sides=pair(t["sides"]) if "sides" in t else None, top=pair(t["top"]) if "top" in t else None)
    for s in m.d["stairs"]:
        t = pair(stairs or look(s)["all"])
        a, b = np.array(s["a"]), np.array(s["b"])
        n = max(2, math.ceil(abs(b[1] - a[1]) / .32))
        f = (b - a) * [1, 0, 1]
        L = np.linalg.norm(f)
        z = f / L
        B = [np.cross([0, 1, 0], z), [0, 1, 0], z]
        for i in range(n):
            y = a[1] + (b[1] - a[1]) * (i + 1) / n
            low = max(a[1] - .3, y - 1.3)
            c = a + f * (i + .5) / n
            m.slab([c[0], (y + low) / 2, c[2]], [s["w"], y - low, L / n + .02], B, *t, bevel=.03, uv_local=False)


def walls(m, base=None, top=None, pil=None, minh=2.6, mint=0, where=lambda b: True):
    """Mouldings along the foot and head of every wall, and pilasters between."""
    for b in m.d["boxes"]:
        s, B, c = b["s"], b["b"], np.array(b["c"])
        if not b["vis"] or b["src"] != "solid" or s[1] < minh or min(s[0], s[2]) > 3.2 or max(s[0], s[2]) < 1.2 or not where(b):
            continue
        long = 0 if s[0] > s[2] else 2
        ax, out = np.array(B[long]), np.array(B[2 - long])
        y0, y1 = c[1] - s[1] / 2, c[1] + s[1] / 2
        for sg in S2:
            o = out * sg
            f = c + o * s[2 - long] / 2
            a, e = f - ax * s[long] / 2, f + ax * s[long] / 2
            at = lambda p, y: np.array([p[0], y, p[2]])
            if base:
                for p, q in edge(m, at(a, y0), at(e, y0), o, .5):
                    m.sweep(base[1], p, q, base[0], o)
            if top:
                for p, q in edge(m, at(a, y1), at(e, y1), o, -.35):
                    m.sweep([(x, y - max(v for _, v in top[1])) for x, y in top[1]], p, q, top[0], o)
            if pil and s[1] > pil.get("minh", 5):
                for p, q in edge(m, at(a, y0), at(e, y0), o, .6):
                    L = np.linalg.norm(q - p)
                    n = round(L / pil["every"])
                    if n < 1:
                        continue
                    for i in range(n + 1 if pil.get("ends") else n):
                        t = (i + (0 if pil.get("ends") else .5)) / n
                        g = p + (q - p) * t
                        pilaster(m, g, o, s[1] - (.0 if not top else .1), **{k: v for k, v in pil.items() if k in ("mat", "w", "d", "cap")})


def edge(m, a, b, out, lift, step=.4):
    """The stretches of a wall edge with the wall behind them and open air in front."""
    a, b, out = np.array(a, float), np.array(b, float), np.array(out, float)
    n = max(2, int(np.linalg.norm(b - a) / step))
    t = (np.arange(n) + .5) / n
    p = a + (b - a) * t[:, None]
    ok = ~m.inside(p + out * .15 + [0, lift, 0]) & m.inside(p - out * .1 + [0, lift, 0])
    res, i = [], 0
    while i < n:
        j = i
        while j < n and ok[j]:
            j += 1
        if j > i and (j - i) / n * np.linalg.norm(b - a) > .6:
            res.append((a + (b - a) * i / n, a + (b - a) * j / n))
        i = max(j, i + 1)
    return res


def pilaster(m, p, out, h, mat="stone", w=.9, d=.22, cap="trim"):
    yaw = math.degrees(math.atan2(out[0], out[2]))
    with m.at(p, (0, yaw, 0)):
        for i in range(max(1, round(h / 3))):
            k = h / max(1, round(h / 3))
            m.box((0, k * (i + .5), d / 2), (w, k - .01, d), mat, .03)
        m.box((0, .35, d * .6), (w * 1.18, .7, d * 1.5), mat, .05)
        m.box((0, h - .3, d * .7), (w * 1.2, .5, d * 1.7), cap, .06, taper=(1.12, 1.25))
        m.box((0, h - .75, d * .6), (w * 1.08, .16, d * 1.3), cap, .03)


def rims(m, mat, prof, where=lambda b: True, mins=1.5, under=None):
    """An edging along the free edges of floors and platforms."""
    for b in m.d["boxes"]:
        s, B, c = b["s"], b["b"], np.array(b["c"])
        if not b["vis"] or b["src"] not in ("solid", "ramp") or min(s[0], s[2]) < mins or not where(b) or abs(B[1][1]) < .6:
            continue
        if b["src"] == "ramp" and abs(B[1][1]) > .999:
            continue                                     # the filling under a ramp
        up = np.array(B[1]) * s[1] / 2
        for ax, sd in ((0, 2), (2, 0)):
            if b["src"] == "ramp" and ax == 0:
                continue                                 # the ends of a ramp meet floors
            for sg in S2:
                o = np.array(B[sd]) * sg
                f = c + up + o * s[sd] / 2
                a, e = f - np.array(B[ax]) * s[ax] / 2, f + np.array(B[ax]) * s[ax] / 2
                for p, q in m.runs(a, e, o):
                    m.sweep(prof, p, q, mat, o)


def rail(m, a, b, mat, post=None, h=.95, every=1.8, r=.045, bars=2):
    a, b = np.array(a, float), np.array(b, float)
    n = max(1, round(np.linalg.norm(b - a) / every))
    m.rod(a + [0, h, 0], b + [0, h, 0], r, mat, 8)
    for k in range(1, bars):
        m.rod(a + [0, h * k / bars, 0], b + [0, h * k / bars, 0], r * .55, mat, 6)
    for i in range(n + 1):
        p = a + (b - a) * i / n
        m.lathe(p, [(.0, 0), (r * 1.9, 0), (r * 1.9, .05), (r * .9, .1), (r * .8, h * .5), (r * 1.2, h * .55), (r * .8, h * .6), (r * .8, h), (r * 1.7, h + .02), (r * 1.7, h + .08), (0, h + .12)], post or mat, 8)


def column(m, c, r, h, shaft, cap, flutes=0, base=None, segs=16, order="ring"):
    """A turned column with base and capital; `flutes` cuts grooves."""
    base = base or cap
    x, y, z = c
    m.lathe(c, [(0, 0), (r * 1.42, 0), (r * 1.42, .14), (r * 1.3, .2), (r * 1.34, .27), (r * 1.2, .34), (r * 1.02, .42)], base, segs)
    if flutes:
        bm_r = []
        n = max(2, round(h / 1.5))
        for i in range(n + 1):
            t = i / n
            bm_r.append(((x, y + .4 + (h - .95) * t, z), r * (1 - .1 * t)))
        _fluted(m, bm_r, flutes, shaft)
    else:
        n = max(1, round((h - .9) / 2))
        m.lathe(c, [(r * (1 - .08 * i / n), .4 + (h - .95) * i / n) for i in range(n + 1)], shaft, segs)
    q = r * .92
    if order == "ring":
        m.lathe(c, [(q, h - .62), (q * 1.12, h - .58), (q * 1.12, h - .5), (q * 1.02, h - .46), (q * 1.06, h - .32), (q * 1.38, h - .14), (q * 1.5, h - .1), (q * 1.5, h), (0, h)], cap, segs)
    else:                                                # a square plate on a bell
        m.lathe(c, [(q, h - .62), (q * 1.1, h - .56), (q * 1.02, h - .5), (q * 1.08, h - .36), (q * 1.45, h - .16)], cap, segs)
        m.box((x, y + h - .08, z), (r * 3, .17, r * 3), cap, .03)


def _fluted(m, rings, n, mat):
    import bmesh
    bm = bmesh.new()
    rows = []
    for (x, y, z), r in rings:
        row = []
        for i in range(n * 3):
            a = math.tau * i / (n * 3)
            k = r * (.9 if i % 3 == 1 else 1)
            row.append(bm.verts.new((x + math.cos(a) * k, y, z + math.sin(a) * k)))
        rows.append(row)
    for p, q in zip(rows, rows[1:]):
        for i in range(n * 3):
            bm.faces.new((p[i], q[i], q[(i + 1) % (n * 3)], p[(i + 1) % (n * 3)]))
    m._add(bm, mat, keep=True)


def lamps(m, k=1.0, watts=70):
    """The lamps the rules know of (the torches bring their own)."""
    for l in m.d["lights"]:
        c = l["c"]
        if any(abs(t["c"][0] - c[0]) < .1 and abs(t["c"][2] - c[2]) < .1 for t in m.d["torches"]):
            continue
        m.lamp(c, l["col"], l["e"] * l["r"] * watts / 14 * k, .4)


def brazier(m, c, col, metal, glow, watts=110, h=1.1, coals=True):
    x, y, z = c
    m.lathe(c, [(0, 0), (.24, 0), (.24, .06), (.1, .14), (.055, .24), (.05, h * .55), (.085, h * .6), (.05, h * .66), (.05, h * .86), (.12, h * .92), (.1, h)], metal, 10)
    m.lathe(c, [(.09, h - .02), (.26, h + .08), (.33, h + .26), (.35, h + .3), (.31, h + .3), (.25, h + .16), (0, h + .12)], metal, 12)
    for i in range(3):
        a = i * 120 + 15
        m.tube([(x + .06 * cos(a), y + h * .9, z + .06 * sin(a)), (x + .22 * cos(a), y + h * .98, z + .22 * sin(a)), (x + .34 * cos(a), y + h + .2, z + .34 * sin(a)), (x + .4 * cos(a), y + h + .42, z + .4 * sin(a))], [.02, .022, .02, .008], metal, 5)
    if coals:
        for i in range(7):
            a, r = i * 51, .15 if i else 0
            m.ball((x + r * cos(a), y + h + .24, z + r * sin(a)), (.085, .06, .085), glow, 6, 4)
    m.points.setdefault("fire", []).append((x, y + h + .3, z))
    if watts:
        m.lamp((x, y + h + .75, z), col, watts, .15)


def banner(m, p, out, w, h, mat, pole, trim=None, sway=.08):
    """Cloth hanging from a pole on a wall."""
    yaw = math.degrees(math.atan2(out[0], out[2]))
    with m.at(p, (0, yaw, 0)):
        m.rod((-w * .62, 0, .22), (w * .62, 0, .22), .035, pole, 8, 9)
        for s in S2:
            m.ball((s * w * .64, 0, .22), .07, pole, 8, 6)
            m.box((s * w * .5, 0, .1), (.05, .05, .24), pole, .01)
        rows = [[(x * w / 2, -h * t, .22 + sway * math.sin(x * 4 + t * 3) * t - (0 if t < .99 else .0)) for x in np.linspace(-1, 1, 7)] for t in np.linspace(0, .86, 7)]
        rows.append([(x * w / 2, -h * (1 - abs(x) * .14), .22 + sway * math.sin(x * 4 + 3)) for x in np.linspace(-1, 1, 7)])
        m.sheet(rows, mat, .02)
        if trim:
            m.sheet([[(x, y, z + .012) for x, y, z in r] for r in rows[5:7]], trim, .03)
            m.sheet([[(x, y, z + .012) for x, y, z in r] for r in rows[0:2]], trim, .03)


def half_turn(m):
    return (m.at(), m.at((0, 0, 0), (0, 180, 0)))


def quarters(m):
    return [m.at((0, 0, 0), (0, k * 90, 0)) for k in range(4)]


def crate(m, c, s, wood, metal, yaw=0):
    """Dresses a solid box as a crate: frames and corner plates."""
    with m.at(c, (0, yaw, 0)):
        x, y, z = (v / 2 for v in s)
        for a in S2:
            for b in S2:
                m.box((a * x, 0, b * z), (.16, s[1] + .04, .16), wood, .02)
                m.box((0, a * y * .97, b * z), (s[0] + .06, .16, .12), wood, .02)
                m.box((a * x, b * y * .97, 0), (.12, .16, s[2] + .06), wood, .02)
                for t in S2:
                    m.box((a * x, t * (y - .08), b * z), (.22, .22, .22), metal, .025)


# --- Ghirapur Foundry -----------------------------------------------------------------------------

def foundry(m):
    m.mat("brass", tint="#d2a24e", metal=1, rough=.28); m.mat("dbrass", tint="#8a6433", metal=1, rough=.42); m.mat("copper", tint="#b9683c", metal=1, rough=.34)
    m.mat("iron", tint="#3d3733", metal=1, rough=.5); m.mat("stone", "plain", "#c9ac86"); m.mat("wood", "planks", "#c79a6a"); m.mat("aether", "glow", "#4fd8ff", glow=9); m.mat("warm", "glow", "#ffb45e", glow=5)
    structure(m, {(1, None): "inlayfloor", (2, None): "sandblock", (6, "#524238"): ("brassplate", "#d8c0a8"), (6, None): "brassplate", (3, None): "brassplate", (5, None): "planks", (7, None): ("marble", "#e6cda6")}, bevel=.04)
    walls(m, ("stone", plinth(.7, .22)), ("stone", cornice(.8, .5)), dict(mat="stone", cap="brass", w=1.1, d=.35, every=10, ends=True), minh=10)
    rims(m, "brass", rim(.34, .09), lambda b: b["c"][1] > 1 or b["src"] == "ramp")
    for q in quarters(m):
        with q:
            for i in range(6):
                x = -25 + 10 * i
                with m.at((x, 9.6, -31.55)):              # the great wheels in the walls, light behind them
                    m.lathe((0, 0, 0), [(0, .02), (2.5, .02), (2.5, .0)], "dbrass", 32, "z")
                    m.lathe((0, 0, 0), [(.0, .05), (1.5, .05)], "warm", 24, "z")
                    m.ring((0, 0, .1), 2.55, .17, "brass", "z", 36, 8)
                    m.ring((0, 0, .12), 1.6, .07, "brass", "z", 28, 6)
                    m.gear((0, 0, .2), 1.05, .16, "copper", 14, spokes=6)
                    for k in range(8):
                        a = k * 45 + 22.5
                        m.tube([(1.62 * cos(a), 1.62 * sin(a), .12), (2.05 * cos(a + 9), 2.05 * sin(a + 9), .17), (2.45 * cos(a), 2.45 * sin(a), .12)], [.05, .035, .05], "brass", 6)
                        m.ring((2.05 * cos(a + 22.5), 2.05 * sin(a + 22.5), .13), .27, .035, "brass", "z", 14, 5)
            m.rod((-31.4, 2.3, -31.1), (31.4, 2.3, -31.1), .13, "aether", 10)
            for i in range(17):
                x = -30 + i * 3.75
                m.lathe((x, 2.3, -31.1), [(.15, -.16), (.23, -.14), (.23, .14), (.15, .16)], "brass", 12, "x")
                m.box((x, 2.3, -31.35), (.12, .34, .42), "dbrass", .02)
            m.sweep([(0, -.16), (.14, -.12), (.14, .12), (0, .16)], (-31.5, 6.9, -31.55), (31.5, 6.9, -31.55), "brass", (0, 0, 1))
            m.sweep([(0, -.2), (.18, -.14), (.18, .14), (0, .2)], (-31.5, 12.3, -31.55), (31.5, 12.3, -31.55), "brass", (0, 0, 1))
            rail(m, (-17.8, 6, -27.05), (17.8, 6, -27.05), "brass", "dbrass", .95, 1.8, .05, 1)
            for i in range(10):                           # scrolls between the posts
                x = -16 + i * 3.56
                m.ring((x, 6.48, -27.05), .3, .025, "brass", "z", 16, 5)
                for s in S2:
                    m.ring((x + s * .5, 6.34, -27.05), .17, .02, "brass", "z", 12, 5)
            # brackets under the catwalk and the balcony
            for x in (-10, 0, 10):
                for s in S2:
                    m.tube([(x + s * .25, 4.1, -27.4), (x + s * .9, 4.75, -27.4), (x + s * 1.7, 5.15, -27.4)], [.09, .07, .05], "copper", 6)
                    m.ring((x + s * .75, 4.98, -27.4), .2, .03, "brass", "z", 12, 5)
            # a rib from each wall towards the middle, holding the great lamp
            pts = [(0, 13.5, -31.5), (0, 17.5, -27), (0, 20, -19), (0, 20.8, -10), (0, 20.6, -2)]
            m.tube(pts, [.55, .5, .42, .34, .26], "brass", 8)
            m.tube([(p[0], p[1] - 1.1, p[2] + .2) for p in pts[:4]] + [(0, 20.2, -4)], [.2, .18, .16, .14, .1], "dbrass", 6)
            for k in range(9):
                t = k / 9 * 3.6
                i = int(t)
                p = np.array(pts[i]) * (1 - t + i) + np.array(pts[i + 1]) * (t - i)
                m.ring((0, p[1] - .55, p[2] + .1), .34, .05, "brass", "x", 14, 5)
    for c in m.d["columns"]:
        if c["r"] > 1:                                    # a boiler
            x, y, z = c["c"]
            r = c["r"]
            m.lathe(c["c"], [(0, 0), (r * 1.12, 0), (r * 1.12, .3), (r * .98, .4), (r, .5), (r, 1.05), (r * 1.04, 1.08), (r * 1.04, 1.2), (r, 1.23), (r, 2.1), (r * 1.04, 2.13), (r * 1.04, 2.25), (r * .98, 2.28), (r * .85, 2.75), (r * .5, 3.05), (r * .2, 3.15), (0, 3.15)], "copper", 24)
            for k in range(24):
                for h in (1.14, 2.19):
                    m.ball((x + r * 1.05 * cos(k * 15), h, z + r * 1.05 * sin(k * 15)), .045, "brass", 6, 4)
            for k in range(3):
                a = k * 120 + 40
                m.lathe((x + r * cos(a), 1.65, z + r * sin(a)), [(.3, -.05), (.3, .1), (.24, .12), (.22, .06), (0, .06)], "brass", 16, "z", rot=(0, 90 - a, 0))
                m.lathe((x + r * cos(a), 1.65, z + r * sin(a)), [(0, .075), (.21, .075), (.21, .06)], "warm" if k else "aether", 16, "z", rot=(0, 90 - a, 0))
            m.tube([(x, 3.05, z), (x, 3.9, z), (x + .5, 4.4, z), (x + 1.2, 4.5, z)], [.16, .16, .16, .2], "brass", 10)
        else:
            column(m, c["c"], c["r"], c["h"], "copper", "brass", 10 if c["r"] > .5 else 0, "dbrass", 14)
            if c["r"] > .5:
                m.lathe(c["c"], [(c["r"] * 1.05, 2.4), (c["r"] * 1.16, 2.45), (c["r"] * 1.16, 2.6), (c["r"] * 1.05, 2.65)], "aether", 14)
    m.ring((0, 3.13, 0), 4.5, .07, "aether", "y", 48, 6, flat=.5)
    m.ring((0, 3.11, 0), 4.75, .1, "brass", "y", 48, 6, flat=.4); m.ring((0, 3.11, 0), 4.25, .1, "brass", "y", 48, 6, flat=.4)
    m.lathe((0, 3.1, 0), [(0, .035), (1.5, .035), (1.62, .01), (1.62, 0)], "copper", 28)
    for k in range(4):                                    # cogs in the sides of the hub
        with m.at((0, 0, 0), (0, k * 90, 0)):
            for s in S2:
                m.gear((s * 4.4, 1.35, 7.08), 1.05, .2, "brass", 18, hub="copper", rot=(0, 0, s * 7))
                m.gear((s * 5.9, 2.15, 7.05), .55, .16, "copper", 10, hub="brass")
    m.lathe((0, 20.4, 0), [(0, .9), (.5, .8), (.6, .4), (1.7, .1), (2.0, -.1), (1.7, -.25), (.5, -.3), (.3, -.6)], "brass", 28)
    m.ball((0, 19.0, 0), (.85, 1.0, .85), "aether", 18, 12)
    for k in range(6):
        a = k * 60
        m.tube([(.4 * cos(a), 19.9, .4 * sin(a)), (1.15 * cos(a), 19.4, 1.15 * sin(a)), (1.0 * cos(a), 18.5, 1.0 * sin(a)), (.25 * cos(a), 17.8, .25 * sin(a))], [.06, .055, .05, .05], "brass", 6)
    m.lamp((0, 17.4, 0), "#8fe4ff", 500, .8)
    for b in m.d["boxes"]:
        if b["pat"] == 5:
            crate(m, b["c"], b["s"], "wood", "dbrass", math.degrees(math.atan2(b["b"][2][0], b["b"][2][2])))
    for t in m.d["torches"]:
        x, y, z = t["c"]
        m.lathe(t["c"], [(0, 0), (.3, 0), (.3, .1), (.12, .2), (.07, .4), (.07, 1.5), (.14, 1.6), (.3, 1.7), (.3, 1.78), (.1, 1.8)], "brass", 12)
        m.ball((x, y + 2.05, z), (.26, .32, .26), "aether", 12, 8)
        for k in range(4):
            a = 45 + k * 90
            m.tube([(x + .28 * cos(a), y + 1.75, z + .28 * sin(a)), (x + .4 * cos(a), y + 2.05, z + .4 * sin(a)), (x + .2 * cos(a), y + 2.4, z + .2 * sin(a)), (x, y + 2.55, z)], .025, "brass", 5)
        m.lamp((x, y + 2.05, z), t["col"], 120, .3)
    lamps(m)
    return dict(sun=dict(power=3.6, col="#ffe2b8"), sky=1.0)


# --- shared pieces for the other planes ---------------------------------------------------------------

def arch_window(m, w, h, glass, frame, lead="lead", deep=.12, sill=True, mullions=1, bars=2, rose=False):
    """A pointed window in the plane z = 0, its foot at the origin."""
    n = 7
    s = h - w * .75                                      # where the arch begins
    pts = [(-w / 2, 0), (w / 2, 0), (w / 2, s)]
    arc = [(w / 2 - w * (1 - math.cos(t)), s + w * .87 * math.sin(t)) for t in np.linspace(0, math.pi / 3, n)]
    out = [(-w / 2, 0), (-w / 2, s)] + [(-x, y) for x, y in arc[1:]] + [(x, y) for x, y in arc[-2::-1]] + [(w / 2, 0)]
    if isinstance(glass, str):
        m.poly(out, .03, glass, "z", (0, 0, .02))
    else:                                                # stained glass: a jigsaw of colours
        top = max(y for _, y in out)
        for i in range(6):
            for j in range(3):
                y0, y1 = top * i / 6, top * (i + 1) / 6
                half = lambda y: w / 2 if y <= s else max(.02, w / 2 - w * (1 - math.sqrt(max(0, 1 - ((y - s) / (w * .87)) ** 2 * .75))))
                a, b = half(y0), half(y1)
                x0, x1 = -1 + j * 2 / 3, -1 + (j + 1) * 2 / 3
                m.poly([(x0 * a, y0), (x1 * a, y0), (x1 * b, y1), (x0 * b, y1)], .03, glass[m.rnd.randrange(len(glass))], "z", (0, 0, .02))
    m.tube([(x, y, .05) for x, y in out], .07 if w < 1.8 else .1, frame, 6)
    m.rod((-w / 2, 0, .05), (w / 2, 0, .05), .06, frame, 6)
    for i in range(1, mullions + 1):
        x = -w / 2 + w * i / (mullions + 1)
        m.rod((x, 0, .05), (x, h - .1 - abs(x) * .8, .05), .035, lead, 5)
    for i in range(1, bars + 1):
        m.rod((-w / 2, s * i / bars, .05), (w / 2, s * i / bars, .05), .025, lead, 5)
    if rose:
        m.ring((0, s + w * .18, .05), w * .26, .035, lead, "z", 16, 5)
    if sill:
        m.box((0, -.1, deep * .8), (w * 1.25, .16, deep * 2.6), frame, .03)


def tree(m, c, h, spread, bark="bark", leaves="leaves", n=60, seed=0, droop=0):
    r = random.Random(seed + int(c[0] * 13 + c[2] * 7))
    x, y, z = c
    m.tube([(x, y - .1, z), (x + .05, y + h * .25, z), (x - .08, y + h * .55, z + .06), (x + .1, y + h * .8, z)], [h * .085, h * .06, h * .05, h * .025], bark, 9)
    for k in range(5):
        a = k * 72 + r.uniform(-15, 15)
        m.tube([(x + .1 * cos(a), y - .06, z + .1 * sin(a)), (x + h * .12 * cos(a), y + .03, z + h * .12 * sin(a)), (x + h * .2 * cos(a), y - .08, z + h * .2 * sin(a))], [h * .05, h * .032, .01], bark, 6)
    tips = []
    for k in range(7):
        a, e = k * 51 + r.uniform(-14, 14), r.uniform(.15, .85)
        L = spread * r.uniform(.55, .85)
        b = (x + .02, y + h * r.uniform(.45, .7), z)
        t = (x + L * cos(a), b[1] + L * e, z + L * sin(a))
        m.tube([b, ((b[0] + t[0]) / 2, (b[1] + t[1]) / 2 + .15, (b[2] + t[2]) / 2), t], [h * .03, h * .02, .02], bark, 6)
        tips.append(t)
    tips.append((x, y + h, z))
    for i in range(n):
        t = tips[i % len(tips)]
        s = spread * r.uniform(.55, .85)
        d = [r.gauss(0, .34) * spread * .8 for _ in range(3)]
        m.card((t[0] + d[0], t[1] + d[1] * .6 - droop * r.random(), t[2] + d[2]), s, s, r.uniform(0, 360), r.uniform(-50, 50), 0, leaves)


def rubble(m, c, n, r, mat, size=.35, seed=0):
    q = random.Random(seed + int(c[0] * 7 + c[2] * 3))
    for _ in range(n):
        a, d = q.random() * 360, r * math.sqrt(q.random())
        k = size * q.uniform(.4, 1.2)
        m.rock((c[0] + d * cos(a), c[1] + k * .25, c[2] + d * sin(a)), k, mat, .4, 1, (1, .65, .9))


def candle(m, c, h=.3, r=.04, wax="wax", flame="flame"):
    x, y, z = c
    m.lathe(c, [(0, 0), (r * 1.3, 0), (r, .03), (r * .95, h), (0, h - .01)], wax, 8)
    m.ball((x, y + h + .06, z), (r * .55, .07, r * .55), flame, 6, 5)


# --- Tenth District Plaza -------------------------------------------------------------------------------

def plaza(m):
    m.mat("stone", tint="#8f8288"); m.mat("dstone", tint="#5d535e"); m.mat("iron", tint="#3a363c", metal=1, rough=.45); m.mat("gold", tint="#d8ab54", metal=1, rough=.3); m.mat("lead", tint="#2a2630", rough=.5)
    m.mat("wood", "planks", "#a88a70"); m.mat("awn", "cloth", "#e8dcc4"); m.mat("lit", "glow", "#ffb45a", glow=3.2); m.mat("dim", "glow", "#c8803c", glow=1.3); m.mat("lamp", "glow", "#ffc878", glow=10); m.mat("slate", "slate"); m.mat("fig", tint="#a4a8b0", rough=.45)
    guild = [m.mat(n, "cloth", c) for n, c in (("g0", "#b0281f"), ("g1", "#2f62b8"), ("g2", "#237a42"), ("g3", "#c79a2c"), ("g4", "#6d2f86"))]
    structure(m, {(1, "#6b666b"): "cobble", (1, None): "slate", (2, "#47404d"): "citybrick", (2, None): ("gothic", "#c8b8b8"), (7, None): ("marble", "#a89aa0"), (5, None): "planks"}, bevel=.04)
    walls(m, ("stone", plinth(1.1, .28)), ("stone", cornice(1.0, .7)), None, minh=14)
    for k, q in enumerate(quarters(m)):
        with q:
            for i in range(9):
                x = -32 + i * 8
                for row in range(2):
                    with m.at((x, 2.8 + row * 5.4, -37.98)):
                        arch_window(m, 1.9, 3.3, "lit" if (i * 3 + row + k) % 4 else "dim", "stone", bars=3)
                with m.at((x + 4, 0, -38)):               # a buttress pier with a pinnacle over the roof
                    m.box((0, 8.6, .35), (1.3, 17.2, .8), "stone", .05)
                    m.box((0, 2.2, .55), (1.7, 4.4, 1.2), "stone", .06, taper=(1, .75))
                    m.box((0, 14.9, .5), (1.6, .4, 1.1), "stone", .05)
                    m.box((0, 18.9, .1), (1.1, 1.8, 1.1), "stone", .05)
                    m.lathe((0, 19.8, .1), [(.75, 0), (.6, .15), (.12, 2.4), (.2, 2.5), (.2, 2.65), (0, 2.9)], "dstone", 6)
                if (i + k) % 2:
                    banner(m, (x + 4, 11.6, -37.35), (0, 0, 1), 1.5, 5.6, guild[(i + k) % 5], "iron", "gold")
            m.sweep(cornice(.45, .4), (-37.8, 7.2, -38), (37.8, 7.2, -38), "stone", (0, 0, 1))
            for i in range(26):                           # a parapet of little arches
                m.box((-37 + i * 2.96, 18.45, -38.1), (1.5, .9, .5), "stone", .05)
    # the fountain
    m.lathe((0, 0, 0), [(5.05, 0), (5.3, 0), (5.3, .14), (5.1, .22), (5.08, .4), (5.22, .46), (5.22, .56), (4.6, .56), (4.55, .47)], "stone", 40)
    m.lathe((0, 0, 0), [(1.7, .4), (1.7, .7), (1.35, .85), (1.25, 2.6), (1.5, 2.75), (1.5, 2.95), (1.1, 3.1)], "stone", 20)
    m.lathe((0, 3.0, 0), [(.3, -.1), (1.2, .1), (2.3, .42), (2.42, .5), (2.3, .5), (1.2, .22), (0, .15)], "stone", 32)
    m.points["pool"] = [(-4.55, -4.55, 4.55, 4.55, .5, 0)]
    for k in range(8):
        a = k * 45
        m.ball((2.45 * cos(a), 3.38, 2.45 * sin(a)), (.17, .2, .17), "gold", 8, 6)
    # the founder: a robed figure holding up a ring of light
    m.loft([((0, 3.1, 0), .62, .6), ((0, 3.6, 0), .5, .46), ((0, 4.6, 0), .34, .28), ((0, 5.15, 0), .42, .26), ((0, 5.45, 0), .36, .22), ((0, 5.62, 0), .12, .12)], "fig", 18)
    m.ball((0, 5.85, .02), (.17, .23, .2), "fig", 12, 8)
    m.loft([((0, 5.55, -.06), .26, .2), ((0, 5.85, -.08), .25, .23), ((0, 6.12, -.04), .13, .14), ((0, 6.2, -.04), .02, .02)], "fig", 12)
    for s in S2:
        m.tube([(s * .36, 5.4, 0), (s * .72, 5.6, .1), (s * .78, 6.2, .14), (s * .62, 6.75, .1)], [.13, .12, .1, .07], "fig", 9)
        m.sheet([[(s * (.3 + .45 * t), 5.45 + .22 * t - u * (1.5 - .5 * t), -.05 + .1 * math.sin(u * 5 + t * 3)) for t in np.linspace(0, 1, 5)] for u in np.linspace(0, 1, 5)], "fig", .04)
    m.ring((0, 7.0, .1), .78, .06, "gold", "z", 32, 8); m.ring((0, 7.0, .1), .66, .035, "lamp", "z", 32, 6)
    m.lamp((0, 7.0, .3), "#ffcf80", 90, .5)
    for q in half_turn(m):
        with q:
            for cx, cz in ((18, -18), (-18, -18)):
                with m.at((cx, 0, cz)):
                    for side in range(4):
                        with m.at((0, 0, 0), (0, side * 90, 0)):
                            for i in range(3):
                                if i == 1 and side in (0, 2):
                                    with m.at((0, .02, 7.02)):        # a door under a gable
                                        arch_window(m, 1.7, 3.0, "wood", "stone", sill=False, mullions=1, bars=2)
                                        m.box((0, .08, .5), (2.4, .16, 1.0), "stone", .03)
                                else:
                                    with m.at((-4 + i * 4, 2.4, 7.02)):
                                        arch_window(m, 1.4, 2.7, "lit" if (i + side) % 3 else "dim", "stone", bars=2)
                            m.sweep(cornice(.5, .32), (-7, 6.45, 7), (7, 6.45, 7), "stone", (0, 0, 1))
                            m.sweep(plinth(.6, .16), (-7, 0, 7), (7, 0, 7), "stone", (0, 0, 1))
                            m.box((7, 3.2, 7), (.7, 6.4, .7), "stone", .06, rot=(0, 45, 0))
                    m.box((0, 7.65, 0), (2.0, 1.2, 2.0), "dstone", .06); m.box((0, 8.3, 0), (2.3, .16, 2.3), "stone", .03)
                    for s in S2:
                        m.lathe((s * .5, 8.35, 0), [(.26, 0), (.22, .7), (.28, .75), (.28, .9), (.16, .9)], "dstone", 10)
            # the bridge: balustrade and an arch below
            for s in S2:
                rail(m, (-11, 7, -18 + s * 1.5), (11, 7, -18 + s * 1.5), "iron", "iron", .8, 1.1, .04, 1)
                m.tube([(x, 6.2 - 1.5 * (abs(x) / 11.2) ** 2.4, -18 + s * 1.45) for x in np.linspace(-11, 11, 17)], .2, "stone", 6)
            m.box((0, 5.9, -18), (1.1, .9, 3.3), "stone", .08)
            m.lathe((0, 5.5, -18), [(.02, -.7), (.16, -.6), (.2, -.3), (.1, -.05), (.04, .1)], "lamp", 8); m.lamp((0, 4.6, -18), "#ffb868", 60)
            for px, pz, g in ((30, -12, 2), (-30, -22, 0)):  # market stalls
                for s in S2:
                    for t in S2:
                        m.rod((px + s * 1.45, 0, pz + t * .8), (px + s * 1.45, 2.55, pz + t * .8), .05, "wood", 6)
                n = 8
                for j in range(n):
                    x0, x1 = -1.75 + 3.5 * j / n, -1.75 + 3.5 * (j + 1) / n
                    m.sheet([[(px + x, 2.95 - abs(u) * .42 - (.12 if abs(u) > 1 else 0), pz + u * 1.05) for x in (x0, x1)] for u in (-1.12, -1, -.5, 0, .5, 1, 1.12)], guild[g] if j % 2 else "awn", .02)
                q2 = random.Random(int(px * 3 + pz))
                for j in range(14):
                    m.ball((px + q2.uniform(-1.2, 1.2), 1.29, pz + q2.uniform(-.55, .55)), q2.uniform(.08, .13), ("g0", "g3", "g2")[j % 3], 8, 6)
                m.box((px, .6, pz + .83), (3.02, .1, .06), "iron", .01); m.box((px, .6, pz - .83), (3.02, .1, .06), "iron", .01)
    for t in m.d["torches"]:
        x, y, z = t["c"]
        m.lathe(t["c"], [(0, 0), (.32, 0), (.32, .12), (.2, .2), (.13, .5), (.07, .62), (.06, 2.6), (.12, 2.68), (.06, 2.76), (.05, 3.0), (0, 3.0)], "iron", 10)
        m.lathe((x, 3.0, z), [(.05, 0), (.2, .06), (.3, .5), (.33, .52)], "iron", 6); m.lathe((x, 3.0, z), [(0, .1), (.17, .1), (.26, .48), (0, .48)], "lamp", 6)
        m.lathe((x, 3.5, z), [(.36, 0), (.3, .08), (.06, .3), (.05, .42), (0, .5)], "iron", 6)
        m.lamp((x, 3.1, z), t["col"], 420, .2)
    lamps(m, 1.4)
    for x in (-19, 19):
        for z in (-19, 19):
            m.lamp((x, 19, z), "#8c9cff", 1500, 4)
    return dict(sun=dict(power=2.6, col="#ffb08a"), sky=2.2)


# --- Thraben Cathedral ----------------------------------------------------------------------------------

def cathedral(m):
    m.mat("stone", tint="#8d8a92"); m.mat("dstone", tint="#5a5762"); m.mat("lead", tint="#23222a", rough=.5); m.mat("iron", tint="#38353a", metal=1, rough=.5); m.mat("gold", tint="#c9a04c", metal=1, rough=.32)
    m.mat("wood", "planks", "#8a6a55"); m.mat("dwood", "planks", "#5c463a"); m.mat("wax", tint="#efe2c4", rough=.5); m.mat("flame", "glow", "#ffb050", glow=9); m.mat("red", "cloth", "#6d1820")
    glass = [m.mat("w" + n, "glow", c, glow=k) for n, c, k in (("b", "#2f55ff", 1.9), ("r", "#e02a30", 1.6), ("y", "#ffc040", 1.5), ("g", "#28b070", 1.3), ("v", "#8a3cd8", 1.6), ("w", "#dfe8ff", 1.2))]
    structure(m, {(1, "#3d3842"): ("flagstone", "#a8a0a8"), (1, None): "flagstone", (7, None): ("marble", "#a6a6b2"), (2, "#3d3842"): ("gothic", "#a098a0"), (2, None): "gothic", (5, None): "planks"}, bevel=.03)
    walls(m, ("stone", plinth(.9, .3)), ("stone", cornice(.9, .6)), None, minh=12)
    walls(m, ("dstone", plinth(.35, .14)), None, None, minh=2.6, where=lambda b: b["c"][1] < 0)
    for c in m.d["columns"]:                              # clustered shafts, one column seen from every side
        x, y, z = c["c"]
        column(m, c["c"], c["r"] * .86, c["h"], "stone", "stone", 0, segs=14, order="plate")
        for a in range(0, 360, 90):
            m.rod((x + .5 * cos(a), .4, z + .5 * sin(a)), (x + .5 * cos(a), c["h"] - .5, z + .5 * sin(a)), .12, "stone", 8, 2)
    for s in S2:
        for i in range(12):                               # arches between the columns, and slim shafts above the gallery
            z = -36 + i * 6
            m.tube([(s * 8, 3.5 + 1.0 * math.sin(math.radians(min(a, 180 - a)) * 1.0) ** .6, z + 3 - 2.6 * cos(a)) for a in range(0, 181, 18)], .16, "stone", 6)
        for i in range(12):
            z = -37 + i * 6
            with m.at((s * 8, 5, z)):
                m.lathe((0, 0, 0), [(.42, 0), (.42, .3), (.3, .4), (.26, 5.4), (.36, 5.6), (.42, 5.8)], "stone", 10)
            m.tube([(s * 8, 10.8, z), (s * 6.8, 13.0, z), (s * 4, 14.9, z), (0, 16.6, z)], [.3, .3, .28, .26], "stone", 7)      # ribs of a vault that lost its roof
            m.tube([(s * 8, 10.8, z), (s * 10.4, 12.6, z), (s * 13.4, 13.3, z)], [.24, .22, .2], "stone", 7)
        rail(m, (s * 8, 5, -44), (s * 8, 5, 36), "stone", "stone", .95, 1.0, .07, 1)
        for i in range(7):
            with m.at((s * 13.39, 7.4, -36 + i * 12), (0, -s * 90, 0)):
                arch_window(m, 2.6, 6.2, glass, "stone", mullions=2, bars=5, rose=True)
        for i in range(8):                                # wall shafts between the windows
            with m.at((s * 13.4, 0, -42 + i * 12), (0, -s * 90, 0)):
                m.box((0, 6.6, .2), (1.0, 13.2, .5), "stone", .06); m.lathe((0, 13.3, .3), [(.2, -.9), (.55, 0), (.55, .15), (0, .15)], "stone", 10)
            m.lamp((s * 11, 9.5, -36 + i * 12), ("#4a68ff", "#ff5a50", "#ffc860", "#50d090")[i % 4], 26, .8)
    m.tube([(0, 16.6, -37), (0, 16.6, 29)], .24, "stone", 7)
    # the rose window over the altar
    with m.at((0, 11.0, -43.38)):
        for j, (r0, r1, n) in enumerate(((.0, .7, 8), (.8, 1.75, 12), (1.85, 2.9, 16))):
            for i in range(n):
                a0, a1 = 360 * i / n + 1.5, 360 * (i + 1) / n - 1.5
                m.poly([(r0 * cos(a0), r0 * sin(a0)), (r1 * cos(a0), r1 * sin(a0)), (r1 * 1.02 * cos((a0 + a1) / 2), r1 * 1.02 * sin((a0 + a1) / 2)), (r1 * cos(a1), r1 * sin(a1)), (r0 * cos(a1), r0 * sin(a1))][(0 if r0 else 1):], .03, glass[(i * (j + 1) + j) % 6], "z")
            m.ring((0, 0, .06), r1 + .05, .06, "stone", "z", 40, 6)
        m.ring((0, 0, .05), 3.1, .2, "stone", "z", 48, 8)
        for i in range(16):
            m.rod((.75 * cos(i * 22.5), .75 * sin(i * 22.5), .06), (3 * cos(i * 22.5), 3 * sin(i * 22.5), .06), .035, "lead", 5)
    m.lamp((0, 10.5, -39), "#9fb0ff", 260, 1.5)
    for z in (-43.4, 43.4):                               # great arch at both ends
        d = 1 if z < 0 else -1
        m.tube([(5.2 * cos(a), 6.5 + 8 * sin(a) ** .85, z + d * .1) for a in range(0, 181, 12)], .34, "stone", 8)
        for s in S2:
            m.box((s * 5.2, 3.3, z + d * .15), (.8, 6.6, .7), "stone", .06)
    with m.at((0, 0, 43.38), (0, 180, 0)):                # the shut west doors
        arch_window(m, 5.2, 6.4, "wood", "stone", mullions=1, bars=4, sill=False)
        for s in S2:
            m.ring((s * .5, 2.2, .14), .2, .035, "iron", "z", 14, 6)
    # altar
    m.box((0, 2.63, -41), (3.7, .14, 1.7), "stone", .04)
    m.sheet([[(x * .55, y, -40.27 + .02 * math.cos(x * 9)) for x in np.linspace(-1, 1, 7)] for y in (2.7, 2.3, 1.75)], "red", .03); m.box((0, 2.72, -41), (1.12, .03, 1.5), "red", .01)
    m.ring((0, 3.55, -41.3), .42, .05, "gold", "z", 28, 8); m.box((0, 3.1, -41.3), (.09, .8, .09), "gold", .02); m.lathe((0, 2.7, -41.3), [(.3, 0), (.3, .05), (.08, .12), (.05, .3)], "gold", 14)
    for i in range(7):
        x = -1.5 + i * .5
        if i != 3:
            candle(m, (x, 2.7, -41.2), .3 + .1 * ((i * 5) % 3), .04)
    m.lamp((0, 3.4, -40.2), "#ffb060", 90)
    for x, y, z in ((-7.2, 1.5, -35), (7.2, 1.5, -35), (-7.2, 1.5, -42.5), (7.2, 1.5, -42.5), (-13, 0, 38), (13, 0, 38)):          # banks of candles
        for i in range(9):
            candle(m, (x + (i % 3 - 1) * .16, y, z + (i // 3 - 1) * .16), .25 + .13 * ((i * 7) % 4), .045)
        m.lamp((x, y + .9, z), "#ffa850", 36, .2)
    for b in m.d["boxes"]:                                # pews
        if b["pat"] == 5 and b["s"][1] < 1:
            x, y, z = b["c"]
            m.box((x, .98, z - .3), (4.6, .22, .09), "wood", .02); m.box((x, .5, z + .42), (4.4, .07, .3), "wood", .015)
            for s in S2:
                m.box((x + s * 2.33, .55, z), (.12, 1.2, .95), "dwood", .03); m.ball((x + s * 2.33, 1.22, z - .3), .1, "dwood", 8, 6)
        if b["pat"] == 7 and abs(b["s"][1] - 1.0) < .01:  # tombs in the crypt
            x, y, z = b["c"]
            m.box((x, y + .56, z), (1.6, .16, 2.8), "stone", .04)
            m.loft([((x, y + .62, z), .34, 1.05), ((x, y + .8, z), .26, .95), ((x, y + .88, z), .1, .5)], "dstone", 12); m.ball((x, y + .82, z - 1.0), (.17, .15, .2), "dstone", 10, 6)
    for i, z in enumerate((-22, -6, 10)):                  # iron crowns of candles over the nave
        m.rod((0, 7.6, z), (0, 16.5, z), .025, "iron", 5, 4)
        m.ring((0, 7.2, z), 1.5, .055, "iron", "y", 28, 6); m.ring((0, 7.75, z), .7, .04, "iron", "y", 20, 6)
        for k in range(10):
            a = k * 36
            candle(m, (1.5 * cos(a), 7.24, z + 1.5 * sin(a)), .2, .04)
            if k % 2 == 0:
                m.rod((1.5 * cos(a), 7.2, z + 1.5 * sin(a)), (0, 8.8, z), .018, "iron", 4, 3)
        m.lamp((0, 7.4, z), "#ffb468", 210, .7)
    for x in S2:
        for z in (-28, 2, 20):
            banner(m, (x * 13.3, 4.05, z), (-x, 0, 0), 1.5, 2.8, "red", "iron", "gold")
    for i in range(5):                                    # ribs of the crypt
        z = 15.5 + i * 6.4
        m.tube([(-8.1, -3.9, z), (-7.6, -2.0, z), (-5.8, -1.25, z)], .2, "dstone", 6); m.tube([(8.1, -3.9, z), (7.6, -2.0, z), (5.8, -1.25, z)], .2, "dstone", 6)
    for t in m.d["torches"]:
        brazier(m, t["c"], t["col"], "iron", "flame", 100)
    for z in (14, 20, 26, 32, 38):
        m.lamp((0, -1.9, z), "#ffa858", 190, .5)
    for z in (-34, -12, 10, 30):
        m.lamp((0, 13, z), "#8fa6ff", 650, 3)
    lamps(m, 2.2)
    return dict(sun=dict(power=1.3, col="#9fb6ff"), sky=4.5)


# --- Skyclash Ruins -------------------------------------------------------------------------------------

def skyruins(m):
    m.mat("rock", "cliff"); m.mat("ruin", tint="#c0b69e"); m.mat("moss", "grass", "#c0d090"); m.mat("glow", "glow", "#ffb84c", glow=5); m.mat("bark", tint="#6b523a", rough=.95); m.mat("leaves", "leaf", "#c8d89a"); m.mat("vine", tint="#4c6a2c", rough=.9)
    structure(m, {(4, None): dict(all="cliff", top="grass", sides="cliff"), (2, None): "ruinblock", (7, None): "ruinblock"}, bevel=.06)
    r = random.Random(4)
    isles = [((0, -4, 0), 13, 13, 13), ((24, -1, -24), 3.5, 3.5, 5), ((-24, -1, 24), 3.5, 3.5, 5)] + [((s * 0, 0, s * -34), 8, 7, 9) for s in S2] + [((s * 34, -7, 0), 7, 8, 9) for s in S2]
    for (x, y, z), hx, hz, deep in isles:                 # torn rock hanging below each island
        top = y + {13: 4, 3.5: 2, 8: 4, 7: 4}[hx]
        for k in range(int(5 + hx * 1.6)):
            a, d = r.random() * 360, math.sqrt(r.random()) * .74
            q = hx * r.uniform(.28, .5) * (1.15 - d * .5)
            k = r.uniform(.9, 1.7) * (1.25 - d * .7)
            m.rock((x + hx * d * cos(a), min(y - q * .35, top - .4 - q * k), z + hz * d * sin(a)), q, "rock", .5, 2, (1, k, 1))
        k = deep / hx * 1.05
        m.rock((x, min(y - deep * .4, top - .4 - hx * .62 * k), z), hx * .62, "rock", .5, 3, (1, k, 1))
        n = int(4 * (hx + hz) / 1.3)                       # a crumbled brim round the edge
        for k in range(n):
            t = k / n * 4
            i, f = int(t), (t % 1) * 2 - 1
            px, pz = ((f * hx, -hz), (hx, f * hz), (-f * hx, hz), (-hx, -f * hz))[i]
            q = r.uniform(.45, 1.0)
            m.rock((x + px * 1.0, top - q * .72 - r.random() * .5, z + pz * 1.0), q, "rock", .5, 1, (1, .9, 1))
        for k in range(int(hx * 1.2)):                     # roots and vines over the side
            a = r.choice((0, 90, 180, 270)) + r.uniform(-40, 40)
            c = max(abs(cos(a)), abs(sin(a)))
            px, pz = hx * cos(a) / c * 1.03, hz * sin(a) / c * 1.03
            L = r.uniform(1.5, 4.5)
            m.tube([(x + px * .97, top + .04, z + pz * .97), (x + px * 1.03, top - .3, z + pz * 1.03), (x + px * 1.05, top - L * .6, z + pz * 1.05), (x + px * 1.02, top - L, z + pz * 1.02)], [.05, .06, .04, .01], "vine", 5)
    for c in m.d["columns"]:
        x, y, z = c["c"]
        column(m, c["c"], c["r"] * .95, c["h"], "ruin", "ruin", 10, segs=12, order="plate")
        rubble(m, c["c"], 7, 1.6, "ruin", .32)
    for b in m.d["boxes"]:                                # broken tops on the walls
        if b["pat"] == 2:
            x, y, z = b["c"]
            sx, sy, sz = b["s"]
            for k in range(5):
                m.box((x + r.uniform(-.42, .42) * sx, y + sy / 2 + .12, z + r.uniform(-.42, .42) * sz), (r.uniform(.4, .8), r.uniform(.2, .5), r.uniform(.4, .7)), "ruin", .05, (0, r.uniform(-8, 8), r.uniform(-4, 4)))
            rubble(m, (x, y - sy / 2, z), 9, 2.4, "ruin", .3)
    rims(m, "ruin", rim(.3, .1), lambda b: b["src"] == "ramp")
    for q in half_turn(m):
        with q:
            m.ring((0, .0, 0), 3.6, .16, "ruin", "y", 36, 6, 170, 5, .5); m.ring((0, .015, 0), 2.9, .05, "glow", "y", 36, 5, 170, 5, .4)
            for k in range(6):
                a = k * 30 + 15
                m.box((3.25 * cos(a), .03, 3.25 * sin(a)), (.12, .05, .5), "glow", 0, (0, 90 - a, 0))
            tree(m, (-9.8, 0, 9.2), 5.5, 2.6, n=70); tree(m, (5.8, 4, -29.6), 4.2, 2.1, n=54, seed=3); tree(m, (39, -3, -6), 4.6, 2.3, n=54, seed=5)
            # an arch over the north way
            for s in S2:
                m.box((s * 2.9, 5.6, -28.5), (.9, 3.2, .9), "ruin", .07); m.box((s * 2.9, 7.3, -28.5), (1.2, .3, 1.2), "ruin", .05)
            m.tube([(2.9 * cos(a), 7.4 + 2.1 * sin(a), -28.5) for a in range(0, 150, 14)], .42, "ruin", 6)
            for p in ((-6.5, 0, 4), (8, 0, 6), (3, 4, -31), (-6, 4, -31.5), (30, -3, 3), (36, -3, 5.5)):
                rubble(m, p, 4, .9, "rock", .3)
    m.lamp((0, 2, 0), "#ffb450", 70, .6)
    return dict(sun=dict(power=4, col="#fff2dc"), sky=1.0, probe=(2.4, 2.2), bounds=((-44, -8, -44), (44, 16, 44)))


# --- Furnace Core -----------------------------------------------------------------------------------------

def furnace(m):
    m.mat("porc", "porcelain", "#efe6d4", rough=.25); m.mat("pporc", tint="#e6dcc6", rough=.28); m.mat("iron", tint="#38343a", metal=1, rough=.38); m.mat("oil", tint="#0c0a0b", rough=.08); m.mat("sinew", tint="#6d1a18", rough=.4); m.mat("vein", "glow", "#ff3a20", glow=6); m.mat("ember", "glow", "#ff7a2a", glow=8)
    structure(m, {(8, "#5c5c61"): "phymetal", (8, None): ("phymetal", "#c0b8b8"), (3, "#292629"): ("phymetal", "#d0b8b0"), (3, "#dbd6cc"): "porcelain", (3, "#afaba3"): "porcelain", (3, None): ("steelplate", "#b8b0b4"), (7, None): "porcelain"}, bevel=.05)
    m.points["pool"] = [(-8, -8, 8, 8, -2.5, 1)]
    walls(m, ("iron", plinth(.8, .3)), ("iron", cornice(1.0, .7)), None, minh=12)
    rims(m, "pporc", rim(.36, .1), lambda b: b["c"][1] > 1 or b["src"] == "ramp" or b["s"][0] < 3)
    for (x, z, sx, sz, w) in ((-3, -3, 1, 1, 0), (3, -3, -1, 1, 0), (3, 3, -1, -1, 0), (-3, 3, 1, -1, 0)):
        for k in range(3):
            m.lamp((x * 1.5 * (1 if k != 1 else .6), -1.4, z * 1.5 * (1 if k != 2 else .6)), "#ff5a20", 210, 1.0)
    for q in quarters(m):
        with q:
            # teeth round the pit
            for i in range(11):
                x = -7.4 + i * 1.48
                if abs(x) > 1.7:
                    m.tube([(x, -.1, -8.05), (x, .1, -7.75), (x, -.5, -7.2), (x, -1.5, -7.0)], [.24, .24, .15, .01], "pporc", 7)
            m.sweep([(-.3, 0), (.12, 0), (.16, -.12), (.12, -.5), (-.3, -.5)], (-7.9, .04, -8), (-1.35, .04, -8), "iron", (0, 0, 1)); m.sweep([(-.3, 0), (.12, 0), (.16, -.12), (.12, -.5), (-.3, -.5)], (1.35, .04, -8), (7.9, .04, -8), "iron", (0, 0, 1))
            for i in range(7):                            # ribs up the walls
                x = -27 + i * 9
                for d in (0, .55):
                    m.tube([(x + d * 1.6 + math.sin(t * math.pi) * 1.1, t * 15.2, -31.2 + math.sin(t * math.pi) * (1.0 - d * .5)) for t in np.linspace(0, 1, 12)], [(.42 - .2 * t) * (1 - d * .45) for t in np.linspace(0, 1, 12)], "pporc", 8)
                for j in range(5):
                    y = 2.4 + j * 2.4
                    m.tube([(x + 1.0, y, -31.2), (x + 3.6, y - .5, -30.85), (x + 6.4, y - .4, -30.85), (x + 9, y, -31.2)] if i < 6 else [(x, y, -31.3), (x + 1.4, y, -31.1), (x + 2.5, y, -31.3)], [.1, .13, .13, .1] if i < 6 else .1, "sinew", 6)
            m.rod((-31.5, 1.6, -31.25), (31.5, 1.6, -31.25), .1, "vein", 8); m.rod((-31.5, 12.2, -31.25), (31.5, 12.2, -31.25), .1, "vein", 8)
            for i in range(6):                            # glowing hearts in the walls
                x = -22.5 + i * 9
                m.lathe((x, 8.0, -31.45), [(1.35, 0), (1.2, .25), (.95, .3), (.9, .12)], "iron", 20, "z"); m.lathe((x, 8.0, -31.45), [(0, .1), (.92, .1)], "vein", 16, "z")
                for a in range(0, 360, 60):
                    m.tube([(x + 1.25 * cos(a), 8 + 1.25 * sin(a), -31.25), (x + .8 * cos(a), 8 + .8 * sin(a), -31.0), (x + .2 * cos(a), 8 + .2 * sin(a), -31.1)], [.1, .08, .02], "pporc", 6)
                m.lamp((x, 8.0, -30.3), "#ff4a28", 50, .6)
            for i in range(13):                           # spines along the ring walkway
                x = -21 + i * 3.5
                if abs(x) > 2.6:
                    m.tube([(x, 4.95, -22.1), (x, 5.3, -21.9), (x, 5.95, -22.15)], [.13, .11, .01], "pporc", 6)
                    m.rod((x - 1.75, 5.05, -22.02), (x + 1.75, 5.05, -22.02), .06, "sinew", 6)
            m.ring((26, 10.06, -26), 3.4, .06, "vein", "y", 32, 5)
            for a in range(0, 360, 45):
                m.tube([(26 + 3.9 * cos(a), 9.9, -26 + 3.9 * sin(a)), (26 + 4.4 * cos(a), 10.2, -26 + 4.4 * sin(a)), (26 + 4.2 * cos(a), 10.9, -26 + 4.2 * sin(a))], [.14, .11, .01], "pporc", 6)
            for x in (-20, -7, 7, 20):                    # pipes under the walkway
                m.tube([(x, 4.1, -22.5), (x, 3.9, -26), (x, 3.4, -30), (x, .4, -31.1)], .16, "iron", 8)
            m.tube([(-10, 15.8, -31), (-7, 18.5, -24), (-3, 19.2, -14), (0, 18.2, -4)], [.5, .45, .36, .2], "pporc", 9)
            m.tube([(10, 15.8, -31), (7, 18.5, -24), (3, 19.2, -14), (0, 18.2, -4)], [.5, .45, .36, .2], "pporc", 9)
    m.ball((0, 17.6, 0), (2.4, 1.6, 2.4), "sinew", 18, 12)
    for a in range(0, 360, 45):
        m.tube([(1.0 * cos(a), 18.9, 1.0 * sin(a)), (2.7 * cos(a), 17.8, 2.7 * sin(a)), (2.1 * cos(a), 16.2, 2.1 * sin(a)), (.5 * cos(a), 15.0, .5 * sin(a))], [.16, .18, .13, .02], "pporc", 7)
    m.ball((0, 16.3, 0), (.9, .7, .9), "vein", 14, 10); m.lamp((0, 14.6, 0), "#ff6a40", 420, 1.2)
    for c in m.d["columns"]:
        x, y, z = c["c"]
        r, h = c["r"], c["h"]
        m.lathe(c["c"], [(r * 1.6, 0), (r * 1.6, .1), (r * 1.1, .4), (r * .8, 1.0), (r * .72, h * .5), (r * .85, h - .9), (r * 1.2, h - .3), (r * 1.7, h)], "pporc" if h < 4.21 and r > .42 else "iron", 12)
        for a in range(0, 360, 60):
            m.tube([(x + r * 1.5 * cos(a), y + .05, z + r * 1.5 * sin(a)), (x + r * .98 * cos(a + 20), y + h * .3, z + r * .98 * sin(a + 20)), (x + r * .98 * cos(a + 60), y + h * .7, z + r * .98 * sin(a + 60)), (x + r * 1.6 * cos(a + 80), y + h, z + r * 1.6 * sin(a + 80))], .06, "sinew", 5)
    for b in m.d["boxes"]:
        if b["s"][1] == 2.4:
            x, y, z = b["c"]
            with m.at((x, 0, z), (0, 45, 0)):
                for a in S2:
                    for c in S2:
                        m.tube([(a * 1.55, 0, c * 1.55), (a * 1.62, 1.3, c * 1.62), (a * 1.35, 2.55, c * 1.35), (a * .8, 3.0, c * .8)], [.2, .17, .13, .02], "pporc", 7)
                m.lathe((0, 2.4, 0), [(1.0, 0), (.9, .12), (.7, .14), (.68, .05), (0, .05)], "iron", 18); m.lathe((0, 2.42, 0), [(0, .06), (.66, .06)], "vein", 16)
            m.lamp((x, 3.2, z), "#ff4a28", 60, .5)
    r = random.Random(3)
    for i in range(26):                                   # pools of oil
        a, d = r.random() * 360, r.uniform(12, 29)
        x, z = d * cos(a), d * sin(a)
        if not m.inside([[x, .3, z]])[0]:
            m.lathe((x, .0, z), [(0, .02), (r.uniform(.4, 1.1), .016), (1.15, .0)], "oil", 14, squash=(1, r.uniform(.6, 1)))
    lamps(m, 1.2)
    for x in (-22, 0, 22):
        for z in (-22, 22):
            m.lamp((x, 13, z), "#ffd9a0", 900, 3)
    return dict(sun=dict(power=2, col="#e6d8a4"), sky=3.4)


# --- Nyx Spires --------------------------------------------------------------------------------------------

def nyx(m):
    m.mat("marble", tint="#e2deee", rough=.35); m.mat("gold", tint="#e6b752", metal=1, rough=.24); m.mat("rock", "cliff", "#6a5f96"); m.mat("star", "glow", "#aebcff", glow=5); m.mat("sun", "glow", "#ffd070", glow=7); m.mat("red", "cloth", "#b02a24"); m.mat("blue", "cloth", "#2a50b8"); m.mat("bronze", tint="#8a6a3c", metal=1, rough=.4); m.mat("flame", "glow", "#ffb860", glow=8)
    structure(m, {(7, "#333361"): "nightmarble", (7, "#c7c2d6"): ("marble", "#dcd6ea"), (7, None): ("marble", "#b8b2cc")}, bevel=.05)
    walls(m, ("marble", plinth(.6, .2)), None, None, minh=8)
    rims(m, "gold", rim(.24, .06), lambda b: b["c"][1] > 0 and min(b["s"][0], b["s"][2]) > 2 or b["src"] == "ramp" or b["s"][2] > 50)
    r = random.Random(8)
    for h, q in enumerate(half_turn(m)):
        team = ("red", "blue")[h]
        with q:
            for (x, z, s) in ((0, -40, 9), (3, -14, 8), (-4, -56, 7), (4, -28, 7.5), (19, -30, 3.2)):
                m.rock((x, -.9 - s * .72 if x != 19 else -1.0 - s * .72, z), s, "rock", .5, 3, (1 if x != 19 else .85, .62, 1.15 if x != 19 else .85))
            for k in range(12):
                m.rock((r.uniform(-9, 9), -8.5 - r.random() * 3, r.uniform(-60, -4)), r.uniform(1.5, 3.4), "rock", .5, 2, (1, r.uniform(1, 2), 1))
            for s in S2:                                  # lines of light down both edges
                m.beam((s * 11.75, .02, -61.8), (s * 11.75, .02, 0), .1, .05, "star"); m.beam((s * 11.45, .015, -61.8), (s * 11.45, .015, 0), .3, .04, "gold")
                for t in S2:                              # corner pillars of the tower
                    column(m, (s * 6.4, 0, -52 + t * 6.4), .55, 12.9, "marble", "gold", 14, "marble", 18)
                    m.lathe((s * 6.4, 12.9, -52 + t * 6.4), [(.3, 0), (.5, .1), (.2, .3), (.2, .4)], "gold", 12); m.ball((s * 6.4, 13.75, -52 + t * 6.4), .45, "sun", 14, 10); m.ring((s * 6.4, 13.75, -52 + t * 6.4), .7, .035, "gold", "x" if t > 0 else "z", 24, 5)
            for side, (px, pz, yaw) in enumerate(((0, -45.6, 0), (6.4, -52, 90), (-6.4, -52, -90), (0, -58.4, 180))):
                with m.at((px, 0, pz), (0, yaw, 0)):
                    m.sweep(cornice(.6, .45), (-6.3, 11.4, 0), (6.3, 11.4, 0), "marble", (0, 0, 1)); m.sweep([(0, 0), (.06, 0), (.06, .3), (0, .3)], (-6.2, 10.9, 0), (6.2, 10.9, 0), "gold", (0, 0, 1))
                    for i in range(24):                   # a meander along the frieze
                        x = -5.75 + i * .5
                        m.box((x, 10.55, .03), (.3, .05, .06), "gold", .01); m.box((x - .13, 10.4, .03), (.05, .3, .06), "gold", .01); m.box((x + .1, 10.25, .03), (.22, .05, .06), "gold", .01)
                    if side == 0:                         # over the gate: the sun of the plane
                        m.ring((0, 8.0, .1), 1.6, .1, "gold", "z", 40, 8); m.ring((0, 8.0, .1), 1.25, .05, "sun", "z", 36, 6)
                        m.lathe((0, 8.0, .02), [(0, .16), (.55, .12), (.6, .02)], "gold", 20, "z")
                        for k in range(16):
                            a = k * 22.5
                            m.tube([(.62 * cos(a), 8 + .62 * sin(a), .08), ((1.1 if k % 2 else 1.2) * cos(a), 8 + (1.1 if k % 2 else 1.2) * sin(a), .08)], [.07, .01], "gold", 5)
                        for s in S2:
                            m.box((s * 2.3, 2.1, .1), (.5, 4.2, .5), "marble", .05); banner(m, (s * 4.3, 9.4, .12), (0, 0, 1), 1.4, 5.4, team, "gold", "gold")
                        m.box((0, 4.35, .15), (5.4, .5, .7), "marble", .05); m.box((0, 4.65, .15), (5.7, .12, .85), "gold", .03)
                        m.poly([(-2.9, 4.7), (2.9, 4.7), (0, 5.9)], .5, "marble", "z", (0, 0, .1)); m.ball((0, 5.1, .38), .22, "sun", 10, 8)
                    else:
                        for s in S2:
                            with m.at((s * 3.6, 5.6, .02)):
                                arch_window(m, 1.2, 3.0, "star", "marble", "gold", mullions=0, bars=1)
            for c in m.d["columns"]:
                if c["c"][2] < 0:
                    column(m, c["c"], c["r"] * .92, c["h"], "marble", "gold", 14, "marble", 18); m.ball((c["c"][0], c["h"] + .45, c["c"][2]), .38, "star", 12, 8)
            m.ring((0, 2.02, 0), 2.4, .05, "sun", "y", 40, 5, 180, 180); m.ring((0, 2.01, 0), 2.7, .09, "gold", "y", 40, 5, 180, 180, .4)
            for x, z in ((-10.4, -62 + 14), (10.4, -48), (-10.4, -8), (10.4, -8)):
                brazier(m, (x, 0, z), "#ffc070", "bronze", "flame", 80, 1.2)
            m.lathe((0, 0, -55), [(1.7, 0), (1.7, .06), (1.5, .1), (0, .1)], "gold", 32)
            for k in range(9):                            # bits of marble drifting off the edge
                m.box((r.choice(S2) * r.uniform(14, 19), r.uniform(-4, 6), r.uniform(-60, -4)), (r.uniform(.5, 1.6), r.uniform(.4, 1), r.uniform(.5, 1.6)), "marble", .06, (r.uniform(0, 90), r.uniform(0, 90), 0))
            m.lamp((0, 8, -52), "#ffd890", 200, .8); m.lamp((0, 9, -43), "#ffd890", 160, .6)
    lamps(m, 1.0)
    for z in range(-50, 51, 20):
        m.lamp((0, 15, z), "#b8b4ff", 900, 3)
    return dict(sun=dict(power=2, col="#c4c4ff"), sky=3.6, probe=(2.4, 2.0), bounds=((-26, -2, -66), (26, 18, 66)))


# --- Benalish Keeps ----------------------------------------------------------------------------------------

def keeps(m):
    m.mat("stone", tint="#c9bfa9"); m.mat("dstone", tint="#8d8472"); m.mat("wood", "planks", "#b08c68"); m.mat("dwood", "planks", "#7a5c44"); m.mat("iron", tint="#45434a", metal=1, rough=.5); m.mat("gold", tint="#dcae50", metal=1, rough=.3); m.mat("rock", "cliff", "#dcd4c4")
    m.mat("red", "cloth", "#b3271f"); m.mat("blue", "cloth", "#2553b4"); m.mat("white", "cloth", "#f0e8d8"); m.mat("bark", tint="#6e5238", rough=.95); m.mat("leaves", "leaf", "#b8cc88"); m.mat("lit", "glow", "#ffb860", glow=3); m.mat("flame", "glow", "#ffae50", glow=8); m.mat("hay", tint="#c9a850", rough=.95)
    structure(m, {(4, "#618542"): dict(all="grass", sides="cliff"), (4, "#2d506b"): ("sand", "#8a8468"), (4, "#736b52"): dict(all=("sand", "#a89878"), top=("sand", "#a89878")), (5, None): "planks", (4, None): "cliff", (2, "#665e54"): ("castle", "#b0a898"), (2, None): "castle", (7, None): ("marble", "#c8bca4")}, bevel=.05, flat=("grass", "sand"))
    m.points["pool"] = [(-30, -4.6, 30, 4.6, -.75, 0)]
    walls(m, ("stone", plinth(.9, .3)), None, None, minh=4.5, where=lambda b: b["pat"] == 2)
    r = random.Random(6)
    for h, q in enumerate(half_turn(m)):
        team = ("red", "blue")[h]
        with q:
            for i in range(30):                           # crags along the cliffs
                z = -68 + i * 2.35
                m.rock((30.4 + r.random(), r.uniform(0, 9), z), r.uniform(1.2, 2.8), "rock", .5, 2, (.6, r.uniform(.8, 1.5), 1))
                m.rock((31.2, 10 + r.random() * 2, z), r.uniform(1.6, 3.2), "rock", .5, 2, (1, r.uniform(.7, 1.6), 1))
            for i in range(26):
                x = -31 + i * 2.5
                m.rock((x, r.uniform(0, 9), -70.2), r.uniform(1.2, 2.8), "rock", .5, 2, (1, r.uniform(.8, 1.5), .6)); m.rock((x, 10.4 + r.random() * 2, -71.4), r.uniform(1.6, 3.2), "rock", .5, 2, (1, r.uniform(.7, 1.6), 1))
            # curtain wall: string course, arrow slits, corner turrets
            for (ax, az, bx, bz, ox, oz) in ((-21, -39, 21, -39, 0, 1), (-21, -67, -21, -39, -1, 0), (21, -67, 21, -39, 1, 0), (-19, -41, 19, -41, 0, -1), (-19, -65, -19, -41, 1, 0), (19, -65, 19, -41, -1, 0)):
                m.sweep(cornice(.5, .3), (ax, 7.4, az), (bx, 7.4, bz), "stone", (ox, 0, oz))
            for x in (-16, -12, -8, 8, 12, 16):
                m.box((x, 4.6, -38.97), (.22, 1.6, .1), "iron", .02); m.box((x, 5.5, -38.95), (.6, .16, .2), "stone", .03); m.box((x, 3.7, -38.95), (.6, .16, .2), "stone", .03)
            for s in S2:
                m.lathe((s * 21.4, 0, -38.6), [(1.9, 0), (1.9, .7), (1.65, .9), (1.6, 7.6), (1.95, 8.2), (1.95, 9.3), (1.6, 9.3)], "stone", 20); m.lathe((s * 21.4, 9.3, -38.6), [(2.15, 0), (1.2, 1.7), (.1, 3.9), (0, 3.9)], team, 20)
                m.rod((s * 21.4, 13.1, -38.6), (s * 21.4, 14.6, -38.6), .04, "gold", 6); m.sheet([[(s * 21.4 + t * 1.3, 14.5 - .55 * k * (1 - t * .8) - .06 * math.sin(t * 6), -38.6 + .12 * math.sin(t * 5)) for t in np.linspace(0, 1, 6)] for k in (0, 1)], team, .02)
                m.box((s * 3.35, 2.6, -38.8), (.9, 5.2, .7), "stone", .07); banner(m, (s * 6.2, 7.0, -38.95), (0, 0, 1), 1.7, 5.0, team, "gold", "gold")
                rail(m, (s * 12.1, .3, -8) if s > 0 else (17.9, .3, -8), (s * 12.1, .3, 0) if s > 0 else (17.9, .3, 0), "wood", "dwood", .85, 1.8, .06, 2)
            m.tube([(3.3 * cos(a), 4.6 + .95 * sin(a), -38.75) for a in range(0, 181, 15)], .36, "stone", 8)
            for i in range(9):                            # the raised portcullis
                m.box((-2.7 + i * .675, 4.75, -40), (.1, .9, .1), "iron", .02)
            m.box((0, 4.65, -40), (5.8, .1, .12), "iron", .02)
            for i in range(20):                           # bridge planks and piles
                m.box((15, .33, -7.8 + i * .4), (6.1, .05, .36), "wood", .015, (0, r.uniform(-1.2, 1.2), 0))
            for s in S2:
                for z in (-5.5, -2, 1.5):
                    m.rod((15 + s * 2.6, -2, z), (15 + s * 2.6, .2, z), .16, "dwood", 8)
            # the keep tower
            with m.at((0, 0, -55.48)):
                m.box((0, 6.2, .08), (3.4, 4.6, .16), "stone", .04); m.sheet([[(x, y, .22 + .03 * math.sin(x * 5 + y)) for x in np.linspace(-1.4, 1.4, 7)] for y in np.linspace(8.2, 4.3, 6)], "white", .02)
                m.ring((0, 6.5, .3), .8, .07, "gold", "z", 28, 6); m.lathe((0, 6.5, .24), [(0, .1), (.42, .06), (.45, 0)], "gold", 18, "z")
                for a in range(0, 360, 30):
                    m.tube([(.5 * cos(a), 6.5 + .5 * sin(a), .28), (.76 * cos(a), 6.5 + .76 * sin(a), .28)], [.06, .015], "gold", 5)
                arch_window(m, 3.0, 3.8, "dwood", "stone", "iron", mullions=1, bars=3, sill=False)
                for s in S2:
                    with m.at((s * 4.6, 5.4, .0)):
                        arch_window(m, 1.0, 2.2, "lit", "stone", "iron", bars=2)
                    with m.at((s * 4.6, 9.0, .0)):
                        arch_window(m, .9, 1.9, "lit", "stone", "iron", bars=1)
                m.sweep(cornice(.6, .45), (-7.2, 11.4, 0), (7.2, 11.4, 0), "stone", (0, 0, 1))
            m.lathe((0, 12, -61), [(3.4, 0), (3.4, 3.2), (3.8, 3.6), (3.8, 4.6), (3.3, 4.6)], "stone", 24); m.lathe((0, 16.6, -61), [(4.1, 0), (2.2, 3.2), (.1, 7.4), (0, 7.4)], team, 24); m.lathe((0, 23.8, -61), [(.1, 0), (.25, .3), (.1, .6), (0, 1.6)], "gold", 10)
            for x, y, z, k in ((-14, 0, -58, 0), (-13.2, 0, -59.4, 25), (13.5, 0, -61, 10)):
                m.box((x, .55, z), (1.1, 1.1, 1.1), "wood", .04, (0, k, 0))
            for x, z in ((12.5, -62.5), (14.4, -62.8), (-16.5, -62)):
                m.lathe((x, 0, z), [(0, 0), (.36, 0), (.45, .35), (.45, .75), (.36, 1.1), (0, 1.1)], "wood", 14); m.ring((x, .28, z), .43, .025, "iron", "y", 16, 4); m.ring((x, .82, z), .43, .025, "iron", "y", 16, 4)
            for i in range(3):
                m.lathe((-10 + i * 1.6, .55, -63.2), [(0, -.6), (.55, -.6), (.6, 0), (.55, .6), (0, .6)], "hay", 14, "x")
            for c in m.d["columns"]:
                if (c["c"][2] < 0) and c["pat"] == 5:
                    tree(m, c["c"], 6.4, 3.0, n=84)
            rubble(m, (-18, 0, -18.6), 12, 3.4, "stone", .4); rubble(m, (-14.6, 0, -24), 8, 1.8, "stone", .4)
            for i in range(16):
                m.rock((r.uniform(-29, 29), -.95, -4.4 + r.random() * 2.4), r.uniform(.2, .55), "rock", .4, 1, (1, .6, 1))
            m.box((-18, 9.4, -24.4), (.16, 6.4, .16), "wood", .02); m.sheet([[(-18 + t * 1.8, 12.4 - 1.1 * k - .08 * math.sin(t * 6), -24.4 + .15 * math.sin(t * 5)) for t in np.linspace(0, 1, 7)] for k in np.linspace(0, 1, 3)], team, .02)
    for t in m.d["torches"]:
        brazier(m, t["c"], t["col"], "iron", "flame", 130)
    lamps(m, .7)
    return dict(sun=dict(power=4, col="#fff2dc"), sky=1.0, probe=(2.6, 2.4), bounds=((-31, -2, -72), (31, 16, 72)))


# --- Orazca Temples ----------------------------------------------------------------------------------------

def temples(m):
    m.mat("stone", tint="#d3bd90"); m.mat("mstone", tint="#8f9468"); m.mat("gold", tint="#ecb93e", metal=1, rough=.22); m.mat("jade", tint="#2f9a78", rough=.25); m.mat("wood", "planks", "#9a7450"); m.mat("bark", tint="#5f4a34", rough=.95); m.mat("leaves", "leaf", "#9ac070"); m.mat("fern", tint="#3f7a34", rough=.8); m.mat("rope", tint="#a08a5c", rough=.95); m.mat("rock", "cliff", "#a8b088")
    m.mat("red", tint="#a8301f", rough=.7); m.mat("blue", tint="#2858a8", rough=.7); m.mat("flame", "glow", "#ffb040", glow=8); m.mat("sun", "glow", "#ffc850", glow=5)
    structure(m, {(4, "#4d753d"): dict(all="junglefloor", sides="cliff"), (4, None): ("cliff", "#b0b890"), (1, None): ("flagstone", "#c8cc9c"), (2, "#b89e73"): "templeblock", (2, None): ("templeblock", "#e6dcc8"), (5, None): "planks", (7, "#bfa881"): ("ruinblock", "#f0dcb4"), (7, None): ("ruinblock", "#e0cca4")}, bevel=.06, flat=("junglefloor",))
    m.points["pool"] = [(-9.5, -3.5, -4.5, -.5, -2.94, 0), (4.5, .5, 9.5, 3.5, -2.94, 0)]
    r = random.Random(9)
    for h, q in enumerate(half_turn(m)):
        team = ("red", "blue")[h]
        with q:
            # stepped mouldings on every tier, gold at the corners
            for (hx, hz, y) in ((13, 11, 3), (9, 7, 6), (5, 3, 9)):
                for (ax, az, bx, bz, ox, oz) in ((-hx, hz, hx, hz, 0, 1), (-hx, -hz, hx, -hz, 0, -1), (hx, -hz, hx, hz, 1, 0), (-hx, -hz, -hx, hz, -1, 0)):
                    cut = 2.6 if oz == 1 else 1.6 if ox else 0
                    segs = [((ax, az), (bx, bz))] if not cut else ([((ax, az), (-cut, az)), ((cut, az), (bx, bz))] if oz else [((ax, az), (ax, -cut)), ((ax, cut), (bx, bz))])
                    for a, b in segs:
                        m.sweep([(-.1, .03), (.22, .03), (.22, -.22), (.12, -.3), (.12, -.5), (0, -.55), (-.1, -.55)], (a[0], y, -46 + a[1]), (b[0], y, -46 + b[1]), "stone", (ox, 0, oz)); m.sweep(plinth(.4, .16), (a[0], y - 3, -46 + a[1]), (b[0], y - 3, -46 + b[1]), "stone", (ox, 0, oz))
                for s in S2:
                    for t in S2:
                        m.box((s * (hx - .05), y - .42, -46 + t * (hz - .05)), (.7, .75, .7), "gold", .08)
            # serpents down the front stair
            for s in S2:
                m.tube([(s * 2.9, 9.35, -43.4)] + [(s * (2.9 + .12 * math.sin(i * 1.3)), 9.3 - 9 * i / 13 + .1, -43 + 13 * i / 13) for i in range(14)], [.3] + [.32] * 14, "stone", 9)
                with m.at((s * 2.95, .55, -29.4), (0, 0, 0)):
                    m.loft([((0, -.5, 0), .5, .8), ((0, 0, .1), .55, .95), ((0, .45, .1), .42, .8), ((0, .62, 0), .15, .4)], "stone", 10, 2.6); m.box((0, -.12, .85), (.74, .07, .72), "gold", .02)
                    for t in S2:
                        m.ball((t * .42, .22, .6), .12, "jade", 8, 6); m.tube([(t * .3, .5, -.2), (t * .6, .95, -.6), (t * .5, 1.5, -1.0)], [.16, .12, .02], "gold", 6)
                        m.tube([(t * .22, -.1, .95), (t * .22, -.4, 1.05)], [.06, .01], "gold", 5)
            # the shrine
            with m.at((0, 9, -46)):
                for s in S2:
                    for t in S2:
                        m.box((s * 4.2, 1.7, t * 2.4), (.7, 3.4, .7), "stone", .06); m.box((s * 4.2, .3, t * 2.4), (.95, .6, .95), "gold", .06); m.box((s * 4.2, 3.1, t * 2.4), (.95, .5, .95), "gold", .06)
                m.box((0, 3.75, 0), (10.4, .6, 6.4), "stone", .08); m.box((0, 4.3, 0), (8.4, .55, 4.8), "stone", .08); m.box((0, 4.85, 0), (6, .6, 3.4), "gold", .1); m.box((0, 5.4, 0), (3.6, .5, 2.2), "stone", .06)
                for k in range(9):                        # the crest: a fan of gold rays round a sun
                    a = 18 + k * 18
                    m.box((1.75 * cos(a), 5.9 + 1.75 * sin(a), 0), (1.1, .3, .16), "gold", .03, (0, 0, a), taper=(1, 1))
                m.ring((0, 5.9, 0), 1.15, .1, "gold", "z", 32, 8, 180); m.ball((0, 6.05, 0), (.8, .8, .3), "sun", 16, 12)
                for s in S2:
                    m.sheet([[(s * 3.0 + x, 3.4 - 2.4 * t, 3.05 + .08 * math.sin(x * 5 + t * 4)) for x in np.linspace(-.5, .5, 5)] for t in np.linspace(0, 1, 5)], team, .02)
            for x, z in ((-3.9, -31), (3.9, -31), (-12, -36.2), (12, -36.2)):
                brazier(m, (x, 0 if abs(x) < 5 else 3, z), "#ffb050", "gold", "flame", 110, 1.0)
            for b in m.d["boxes"]:                        # the golden idol
                if b["s"] == [3, 2.4, 3] and b["c"][2] < 0:
                    x, _, z = b["c"]
                    m.sweep([(-.1, 0), (.15, 0), (.15, -.3), (-.1, -.4)], (x - 1.5, 2.42, z + 1.5), (x + 1.5, 2.42, z + 1.5), "gold", (0, 0, 1))
                    m.loft([((x, 2.4, z), .95, .8), ((x, 2.9, z), 1.05, .85), ((x, 3.6, z), .75, .6), ((x, 3.95, z), .8, .55)], "gold", 14, 2.6); m.box((x, 4.55, z), (1.1, 1.1, .95), "gold", .15); m.box((x, 5.35, z - .1), (1.9, .55, .3), "gold", .06, taper=1.3)
                    for s in S2:
                        m.box((x + s * .26, 4.7, z + .48), (.26, .16, .08), "jade", .03); m.tube([(x + s * .85, 3.8, z), (x + s * 1.2, 3.3, z + .3), (x + s * .5, 3.0, z + .75)], [.2, .18, .14], "gold", 8); m.lathe((x + s * .68, 4.5, z), [(.24, -.05), (.24, .05), (.08, .05), (.08, -.05)], "jade", 12, "x")
                    m.box((x, 4.28, z + .48), (.6, .12, .08), "red", .02)
            for c in m.d["columns"]:
                x, y, z = c["c"]
                if z >= 0:
                    continue
                if c["pat"] == 5:                         # kapok trees with buttress roots
                    for k in range(6):
                        a = k * 60 + r.uniform(-10, 10)
                        m.poly([(0, 0), (1.9, 0), (1.1, .35), (.55, 1.3), (0, 2.6)], .16, "bark", "z", (x, 0, z), .03, (0, a, 0))
                    m.tube([(x, 0, z), (x + .1, 3, z), (x - .1, 6, z), (x, 8.6, z)], [.62, .52, .44, .3], "bark", 11)
                    for k in range(7):
                        a = k * 51 + r.uniform(-12, 12)
                        L = r.uniform(2.6, 4.2)
                        t = (x + L * cos(a), 8.8 + r.uniform(.3, 1.6), z + L * sin(a))
                        m.tube([(x, 7.4, z), (x + L * .5 * cos(a), 8.5, z + L * .5 * sin(a)), t], [.2, .14, .04], "bark", 6)
                        for _ in range(11):
                            s = r.uniform(2.0, 3.0)
                            m.card((t[0] + r.gauss(0, 1.0), t[1] + r.gauss(.1, .5), t[2] + r.gauss(0, 1.0)), s, s, r.uniform(0, 360), r.uniform(-60, 60), 0)
                        if k % 2:
                            m.tube([t, (t[0] + .1, t[1] - 2.2, t[2]), (t[0] - .1, t[1] - r.uniform(3, 5.5), t[2])], [.03, .03, .015], "fern", 5)
                else:
                    column(m, c["c"], c["r"] * .95, c["h"], "stone", "mstone", 0, segs=8, order="plate")
                    m.ring((x, y + c["h"] * .5, z), c["r"] * 1.0, .1, "gold", "y", 16, 5)
            # rope rail on the high bridge
            for s in S2:
                for i in range(6):
                    m.rod((s * 1.55, 2.9, -14.6 + i * 2.9), (s * 1.55, 3.95, -14.6 + i * 2.9), .06, "wood", 6)
                m.tube([(s * 1.55, 3.85 - .16 * abs(math.sin(math.pi * i / 4)), -14.6 + i * .725) for i in range(21)], .035, "rope", 5)
            for i in range(46):                           # ferns and broad leaves
                x, z = r.uniform(-33, 33), r.uniform(-65, -1)
                if m.inside([[x, .4, z]], 1.0)[0] or (abs(x) < 16 and z > -31) or (abs(x) < 5 and z > -32):
                    continue
                for k in range(8):
                    a, L = k * 45 + r.uniform(-15, 15), r.uniform(.7, 1.3)
                    m.sheet([[(x + L * t * cos(a) - sin(a) * w * .16 * math.sin(math.pi * min(1, t + .08)), .05 + L * (.95 * t - .85 * t * t), z + L * t * sin(a) + cos(a) * w * .16 * math.sin(math.pi * min(1, t + .08))) for w in (-1, 0, 1)] for t in np.linspace(.02, .98, 5)], "fern", .012)
            for i in range(34):                           # the rock wall of the valley, green with trees
                t = i / 34
                x, z = (-35.5, -66 + t * 2 * 66) if t < .5 else (-34 + (t - .5) * 2 * 68, -67.5)
                m.rock((x, r.uniform(-1, 3), z), r.uniform(3, 5), "rock", .5, 2, (.8, r.uniform(1, 1.9), .8))
                if i % 2:
                    for _ in range(9):
                        s = r.uniform(3, 5)
                        m.card((x + r.gauss(0, 1.6), r.uniform(4.5, 9), z + r.gauss(0, 1.6)), s, s, r.uniform(0, 360), r.uniform(-50, 50), 0)
    lamps(m, 1.0)
    return dict(sun=dict(power=3.8, col="#ffd49a"), sky=1.15, probe=(2.6, 2.2), bounds=((-34, -4, -66), (34, 15, 66)))


# --- Neon Spires -------------------------------------------------------------------------------------------

def neon(m):
    m.mat("steel", tint="#6c7280", metal=1, rough=.35); m.mat("dark", tint="#22222c", metal=.6, rough=.35); m.mat("conc", tint="#8a8a92"); m.mat("lacq", tint="#8c1f22", rough=.22); m.mat("tile", "slate", "#5a6488"); m.mat("wood", "planks", "#80604a"); m.mat("black", tint="#101016", rough=.15)
    m.mat("pink", "glow", "#ff2f9a", glow=5); m.mat("cyan", "glow", "#22d8ff", glow=4.5); m.mat("paper", "glow", "#ffbe70", glow=1.5); m.mat("violet", "glow", "#8a4cff", glow=5); m.mat("white", "glow", "#e8f4ff", glow=3); m.mat("scr", "glow", "#1c3a66", glow=1.6)
    m.mat("red", "glow", "#ff3a28", glow=7); m.mat("blue", "glow", "#2f74ff", glow=9); m.mat("leaves", "leaf", "#ffb0d8"); m.mat("bark", tint="#3f3238", rough=.9)
    structure(m, {(1, None): "asphalt", (3, "#737380"): "concrete", (3, None): "steelplate", (7, None): "concrete"}, bevel=.04)
    walls(m, ("dark", plinth(.6, .16)), None, None, minh=8)
    rims(m, "dark", rim(.3, .08), lambda b: b["c"][1] > 1 or b["src"] == "ramp")
    r = random.Random(5)

    def sign(x, y, z, yaw, w, h, col, kind):
        """A shop sign: a box with tubes bent into made-up letters."""
        with m.at((x, y, z), (0, yaw, 0)):
            m.box((0, 0, 0), (w, h, .22), "black", .04);
            for a, b in (((-w / 2, -h / 2), (w / 2, -h / 2)), ((w / 2, -h / 2), (w / 2, h / 2)), ((w / 2, h / 2), (-w / 2, h / 2)), ((-w / 2, h / 2), (-w / 2, -h / 2))):
                m.rod((a[0] * .93, a[1] * .95, .14), (b[0] * .93, b[1] * .95, .14), .035, col, 6)
            n = max(1, round(max(w, h) / (min(w, h) * .8)))
            q = min(w, h) * .3
            for i in range(n):
                c = (0, (i - (n - 1) / 2) * h / n) if h > w else ((i - (n - 1) / 2) * w / n, 0)
                for _ in range(4):
                    t = r.randrange(5)
                    p = [((-1, .8), (1, .8)), ((-1, 0), (1, 0)), ((0, 1), (0, -1)), ((-.8, 1), (-.8, -1)), ((.8, .2), (-.6, -1))][t]
                    m.rod((c[0] + p[0][0] * q, c[1] + p[0][1] * q, .14), (c[0] + p[1][0] * q, c[1] + p[1][1] * q, .14), .035, kind, 6)

    def lantern(x, y, z, k=1.0, lit=0):
        m.lathe((x, y, z), [(.1 * k, -.42 * k), (.27 * k, -.3 * k), (.34 * k, 0), (.27 * k, .3 * k), (.1 * k, .42 * k)], "paper", 14)
        for yy in (-.42, .42):
            m.lathe((x, y + yy * k, z), [(0, -.05 * k), (.14 * k, -.05 * k), (.14 * k, .05 * k), (0, .05 * k)], "dark", 10)
        for a in (-.2, 0, .2):
            m.ring((x, y + a * k, z), (.335 if a == 0 else .305) * k, .012 * k, "lacq", "y", 16, 4)
        if lit:
            m.lamp((x, y, z), "#ffb060", lit, .3 * k)
    for h, q in enumerate(half_turn(m)):
        team = ("red", "blue")[h]
        with q:
            # street walls: storeys of windows, pipes, air units, signs
            for s in S2:
                X = s * 23.98
                for i in range(15):
                    z = -62 + i * 4.3
                    m.box((X - s * .1, 8, z + 2.15), (.3, 16, .34), "dark", .03)
                    for y in (2.4, 6.0, 9.6, 13.2):
                        k = r.random()
                        mt = "paper" if k < .32 else "scr" if k < .62 else "black"
                        m.box((X, y, z), (.12, 1.9, 2.7), mt, .02)
                        for a in (-.7, 0, .7):
                            m.box((X - s * .08, y, z + a * 1.3), (.08, 2.0, .06), "dark", .01)
                        m.box((X - s * .1, y - 1.05, z), (.4, .12, 3.0), "steel", .02)
                        if k > .8:
                            m.box((X - s * .35, y - .7, z + .5), (.6, .6, .9), "conc", .05); m.lathe((X - s * .66, y - .7, z + .5), [(0, 0), (.24, 0), (.24, .02)], "dark", 12, "x")
                    if i % 3 == 1:
                        sign(X - s * .95, 9.2 if i % 2 else 11, z + 2.15, 0, 1.3, 4.2, ("pink", "cyan", "violet")[i % 3], ("cyan", "white", "pink")[(i // 3) % 3])
                for y in (4.25, 11.6):
                    m.rod((X - s * .3, y, -63.6), (X - s * .3, y, 0), .07, "steel", 6, 4)
                    m.rod((X - s * .45, y + .2, -63.6), (X - s * .45, y + .2, 0), .045, "dark", 6, 4)
                m.beam((X - s * .06, 15.6, -63.5), (X - s * .06, 15.6, 0), .12, .16, ("pink", "cyan")[s > 0])
                m.beam((s * 12.42, 5.03, -57.9), (s * 12.42, 5.03, 0), .1, .06, "cyan" if s < 0 else "pink")
                rail(m, (s * 18.9, 5, -57.8), (s * 18.9, 5, -36.2), "steel", "dark", 1.0, 2.4, .035, 3); rail(m, (s * 18.9, 5, -31.8), (s * 18.9, 5, 0), "steel", "dark", 1.0, 2.4, .035, 3)
                for i in range(7):                        # lanterns under the sky walk
                    lantern(s * 15.7, 3.75, -54 + i * 8, .8, 34)
                for i in range(5):                        # cables over the street
                    z = -58 + i * 13
                    m.tube([(s * 23.8, 13.4, z), (s * 12, 11.6 - .3 * i, z + 1), (0, 11.0 - .3 * i, z + 2)], .025, "dark", 4)
                    lantern(s * 6, 10.9 - .3 * i, z + 1.5, 1.2, 44)
            # the base: eaves like a pagoda, the team's crest in neon
            with m.at((0, 0, -53)):
                for y, k in ((10.9, 1.0), (13.4, .72), (15.7, .46)):
                    hx, hz = 14.0 * k, 11.0 * k
                    for (a, b, o) in (((-1, 1), (1, 1), (0, 1)), ((1, 1), (1, -1), (1, 0)), ((1, -1), (-1, -1), (0, -1)), ((-1, -1), (-1, 1), (-1, 0))):
                        rows = []
                        for d, up in ((1.0, 0), (.9, .32), (.78, .75), (.62, 1.3)):
                            rows.append([((a[0] + (b[0] - a[0]) * t) * hx * d, y + up + .75 * abs(2 * t - 1) ** 3.5 * (d - .55) * 2.2, (a[1] + (b[1] - a[1]) * t) * hz * d) for t in np.linspace(0, 1, 13)])
                        m.sheet(rows, "tile", .12)
                        m.tube([(x, yy - .06, z) for x, yy, z in rows[0]], .1, "lacq", 6); m.tube([(x * 1.004, yy - .24, z * 1.004) for x, yy, z in rows[0]], .035, "pink" if k != .72 else "cyan", 5)
                    m.box((0, y + 1.6, 0), (hx * 1.2, 1.9, hz * 1.2), "lacq", .06)
                    for s in S2:
                        for i in range(-2, 3):
                            m.box((i * hx * .22, y + 1.7, s * hz * .605), (hx * .14, .9, .06), "paper", .02)
                m.lathe((0, 18.6, 0), [(.5, 0), (.2, .4), (.3, .8), (.12, 1.2), (.2, 1.6), (.05, 2.0), (0, 3.4)], "steel", 12); m.ball((0, 19.6, 0), .22, team, 10, 8)
                with m.at((0, 0, 9.42)):                   # the front
                    m.box((0, 6.9, .1), (8.4, 2.6, .3), "black", .06)
                    m.ring((0, 6.9, .3), .95, .06, team, "z", 32, 6); m.ring((0, 6.9, .3), .62, .04, "white", "z", 28, 6)
                    for a in range(0, 360, 60):
                        m.rod((.62 * cos(a), 6.9 + .62 * sin(a), .3), (.95 * cos(a + 30), 6.9 + .95 * sin(a + 30), .3), .035, team, 6)
                    for s in S2:
                        for j in range(3):
                            m.rod((s * 1.5, 6.3 + j * .6, .3), (s * (3.8 - j * .4), 6.3 + j * .6, .3), .045, ("pink", "white", "cyan")[j], 6)
                        m.box((s * 2.75, 2.0, .15), (.5, 4.0, .5), "lacq", .05); m.rod((s * 2.55, .2, .42), (s * 2.55, 3.6, .42), .045, team, 6)
                        lantern(s * 4.2, 4.2, .9, 1.5, 70); m.rod((s * 4.2, 4.8, .9), (s * 4.2, 5.7, .9), .02, "dark", 4)
                    m.box((0, 3.75, .2), (7.0, .4, .7), "lacq", .06); m.box((0, 4.3, .2), (8.0, .3, .9), "lacq", .06); m.rod((-2.4, 3.48, .42), (2.4, 3.48, .42), .045, team, 6)
            for x in np.linspace(-10, 10, 6):              # light strips inside the base
                m.beam((x, 4.62, -61), (x, 4.62, -53), .1, .06, "white"); m.lamp((x, 3.8, -57), "#bfe0ff", 22, .5)
            m.beam((-11.5, .06, -61.4), (11.5, .06, -61.4), .1, .08, team); m.beam((-11.5, .06, -44.6), (-2.7, .06, -44.6), .1, .08, team); m.beam((2.7, .06, -44.6), (11.5, .06, -44.6), .1, .08, team)
            m.lamp((0, 7.8, -56), "#9fd0ff", 160, .8); m.lamp((0, 3, -57), "#ff5a48" if h == 0 else "#4a86ff", 130, .6)
            for c in m.d["columns"]:
                x, y, z = c["c"]
                if z < 0:
                    rr = c["r"]
                    m.lathe(c["c"], [(rr * 1.6, 0), (rr * 1.6, .25), (rr, .4), (rr, c["h"] - .5), (rr * 1.5, c["h"] - .2), (rr * 1.5, c["h"])], "conc", 12); m.ring((x, 1.4, z), rr * 1.02, .03, "cyan" if x < 0 else "pink", "y", 18, 5); m.ring((x, 3.3, z), rr * 1.02, .03, "cyan" if x < 0 else "pink", "y", 18, 5)
            for b in m.d["boxes"]:                        # vending machines for cover
                if b["s"] == [2.4, 1.8, 1.2] and b["c"][2] < 0:
                    x, y, z = b["c"]
                    with m.at((x, 0, z), (0, math.degrees(math.atan2(b["b"][2][0], b["b"][2][2])), 0)):
                        for s in S2:
                            for t in S2:
                                m.box((t * .6, .98, s * .61), (1.02, 1.3, .05), "scr", .02); m.box((t * .6, 1.55, s * .63), (.9, .2, .04), ("pink", "cyan")[t > 0], .01)
                                for k in range(3):
                                    for j in range(5):
                                        m.lathe((t * .6 - .38 + j * .19, .52 + k * .3, s * .64), [(0, 0), (.045, 0), (.045, .17), (0, .17)], ("paper", "white", "violet")[(j + k) % 3], 6)
                        m.lamp((0, 1.2, 1.3), "#80b0ff", 16, .3)
            for x, z in ((-20.8, -14), (20.8, -46)):       # cherry trees in tubs
                m.box((x, .3, z), (1.8, .6, 1.8), "conc", .08); tree(m, (x, .5, z), 3.6, 1.5, n=46)
            m.beam((-5.9, 5.05, -5.9), (5.9, 5.05, -5.9), .12, .08, "pink")
    lamps(m, 1.0)
    return dict(sun=dict(power=.9, col="#b0bcff"), sky=2.2, probe=(2.2, 2.0), bounds=((-24, 0, -64), (24, 14, 64)))


# --- Necropolis Trench --------------------------------------------------------------------------------------

def necropolis(m):
    m.mat("lime", tint="#e8dabb"); m.mat("dlime", tint="#b49c74"); m.mat("gold", tint="#f0bd42", metal=1, rough=.2); m.mat("lapis", tint="#1f3f96", rough=.25); m.mat("turq", tint="#28a0a0", rough=.3); m.mat("rock", "cliff", "#f0c890"); m.mat("sandy", "sand"); m.mat("red", "cloth", "#b03020"); m.mat("blue", "cloth", "#2450b0"); m.mat("sun", "glow", "#ffcf60", glow=6); m.mat("flame", "glow", "#ffae50", glow=8); m.mat("bark", tint="#8a6c48", rough=.95); m.mat("palm", tint="#6a8a3a", rough=.75); m.mat("ob", "hieroglyph")
    structure(m, {(4, "#d9b373"): dict(all="sand", sides=("sandblock", "#e6d0a8")), (4, None): ("cliff", "#f0cc98"), (1, "#997a52"): ("flagstone", "#d8b888"), (1, None): ("marble", "#e8d8b4"), (7, "#264da6"): ("marble", "#3a62c0"), (7, None): ("marble", "#e8d8b4"), (2, "#f2bf4d"): ("marble", "#ffd070"), (2, None): "hieroglyph"}, bevel=.05, flat=("sand",))
    walls(m, ("lime", plinth(.7, .24)), ("lime", cornice(.7, .5)), None, minh=6)
    rims(m, "lime", rim(.3, .1), lambda b: b["pat"] == 7 and b["s"][1] < 1 or (b["pat"] == 1 and b["c"][1] > 5))
    r = random.Random(12)

    def palm(x, z, h, y=0):
        a0 = r.random() * 360
        P = [(x + (t ** 2) * 1.0 * cos(a0), y + h * t, z + (t ** 2) * 1.0 * sin(a0)) for t in np.linspace(0, 1, 9)]
        m.tube(P, [.26, .2, .18, .17, .165, .16, .155, .15, .17], "bark", 9)
        for k in range(8):
            m.ring((P[k][0], P[k][1] + .15, P[k][2]), .19 - .006 * k, .03, "bark", "y", 10, 4)
        t = P[-1]
        for k in range(13):
            a, L, e = k * 27.7 + r.uniform(-8, 8), r.uniform(2.0, 2.9), r.uniform(.2, 1.0)
            mid = [(t[0] + L * u * cos(a), t[1] + L * (e * u - (.75 + .4 * e) * u * u), t[2] + L * u * sin(a)) for u in np.linspace(0, 1, 9)]
            m.tube(mid, [.04, .035, .03, .03, .025, .02, .02, .015, .01], "palm", 4)
            for s in S2:
                m.sheet([[(p[0] - sin(a) * s * w, p[1] - w * .55, p[2] + cos(a) * s * w) for w in (0, .5 * math.sin(math.pi * min(1, .12 + i / 9)))] for i, p in enumerate(mid)], "palm", .012)
        for k in range(5):
            m.ball((t[0] + .2 * cos(k * 72), t[1] - .18, t[2] + .2 * sin(k * 72)), .11, "gold" if k % 2 else "bark", 7, 5)

    def guardian(x, y, z, yaw, k, eye):
        """A seated beast with a crown, paws forward."""
        with m.at((x, y, z), (0, yaw, 0), k):
            m.box((0, .2, 0), (1.5, .4, 3.4), "lime", .05); m.loft([((0, .4, -.5), .5, 1.0), ((0, .8, -.5), .52, 1.0), ((0, 1.15, -.45), .38, .8)], "lime", 12, 2.4)
            m.loft([((0, .5, .5), .42, .4), ((0, 1.1, .5), .44, .42), ((0, 1.65, .55), .3, .32)], "lime", 12)
            for s in S2:
                m.box((s * .3, .55, 1.15), (.28, .3, 1.1), "lime", .08); m.box((s * .3, .5, 1.7), (.32, .22, .26), "gold", .06)
                m.ball((s * .5, .7, -1.0), (.24, .4, .5), "lime", 10, 7)
            m.box((0, 1.98, .62), (.52, .62, .56), "lime", .12); m.box((0, 1.95, .5), (.95, .85, .4), "lapis", .08, taper=.72)
            for j in range(4):
                m.box((0, 1.65 + j * .2, .48), (.98 - j * .06, .06, .44), "gold", .02)
            m.box((0, 1.85, .95), (.26, .3, .26), "lime", .07)
            for s in S2:
                m.ball((s * .15, 2.05, .9), (.06, .045, .04), eye, 8, 5); m.box((s * .2, 2.42, .5), (.12, .3, .1), "gold", .03)
            m.box((0, 2.42, .55), (.34, .3, .34), "gold", .05, taper=1.35)
    for h, q in enumerate(half_turn(m)):
        team = ("red", "blue")[h]
        with q:
            # painted niches along the trench
            for s in S2:
                for i in range(7):
                    z = -30 + i * 4.4
                    m.box((s * 3.96, -1.85, z), (.12, 2.0, 1.5), "lapis", .02); m.box((s * 3.92, -.78, z), (.2, .16, 1.8), "gold", .02); m.box((s * 3.92, -2.9, z), (.24, .2, 1.8), "lime", .03)
                    m.ring((s * 3.88, -1.5, z), .3, .035, "gold", "x", 20, 6); m.ball((s * 3.9, -1.5, z), (.05, .16, .16), "sun", 10, 8)
                    for t in S2:
                        m.tube([(s * 3.88, -1.6, z + t * .32), (s * 3.88, -1.5, z + t * .6), (s * 3.88, -1.95, z + t * .66)], [.05, .06, .015], "gold", 5)
                    m.lamp((s * 3.4, -1.5, z), "#ffbe60", 9, .3)
                m.sweep([(-.1, .02), (.16, .02), (.16, -.24), (-.1, -.3)], (s * 4, .02, -34), (s * 4, .02, -20.1), "lime", (-s, 0, 0)); m.sweep([(-.1, .02), (.16, .02), (.16, -.24), (-.1, -.3)], (s * 4, .02, -15.9), (s * 4, .02, 0), "lime", (-s, 0, 0))
            # the tomb's front
            with m.at((0, 0, -45.4)):
                for s in S2:
                    m.lathe((s * 3.1, 0, .55), [(.8, 0), (.8, .2), (.62, .3), (.62, .5), (.52, .7), (.62, 1.4), (.56, 4.6)], "lime", 18); m.lathe((s * 3.1, 4.6, .55), [(.56, 0), (.66, .1), (.6, .2), (.95, 1.2), (1.02, 1.5), (.8, 1.55)], "gold", 18)
                    for j in range(4):
                        m.ring((s * 3.1, 1.7 + j * .8, .55), .6 - j * .012, .05, ("lapis", "gold", "turq", "gold")[j], "y", 20, 6)
                    m.box((s * 3.1, 6.35, .5), (1.3, .5, 1.3), "lime", .05); banner(m, (s * 6.6, 6.8, .05), (0, 0, 1), 1.7, 4.8, team, "gold", "gold")
                m.box((0, 6.9, .4), (8.4, .7, 1.5), "lime", .06); m.sweep(cornice(.8, .6), (-4.4, 7.2, 1.1), (4.4, 7.2, 1.1), "lime", (0, 0, 1)); m.box((0, 5.0, .1), (5.2, .5, .25), "lapis", .03)
                m.ball((0, 6.95, 1.2), (.42, .42, .14), "sun", 16, 12); m.ring((0, 6.95, 1.2), .5, .05, "gold", "z", 28, 6)
                for s in S2:                              # wings on the lintel
                    for j in range(7):
                        m.tube([(s * .5, 6.95, 1.18), (s * (1.2 + j * .28), 7.12 - j * .06, 1.2), (s * (1.9 + j * .28), 6.95 - j * .1, 1.18)], [.05, .06, .02], ("gold", "lapis", "gold", "turq")[j % 4], 5)
                    m.box((s * 2.2, 1.8, .1), (.4, 3.6, .3), "gold", .04)
            for s in S2:
                guardian(s * 5.2, 0, -40.5, 0, 1.15, "sun"); guardian(s * 6.5, 0, -32.2, 0, .8, "turq") if s > 0 else None
            # coffins inside
            for b in m.d["boxes"]:
                if b["col"] == "#264da6" and b["c"][2] < 0:
                    x, y, z = b["c"]
                    m.loft([((x, 1.2, z), .6, 1.3), ((x, 1.4, z), .55, 1.25), ((x, 1.62, z), .3, .95)], "gold", 14, 2.6); m.ball((x, 1.62, z - .95), (.26, .2, .28), "gold", 12, 8); m.box((x, 1.5, z - .98), (.75, .22, .55), "lapis", .06)
                    for j in range(4):
                        m.box((x, 1.42, z - .4 + j * .42), (1.14, .1, .08), ("turq", "lapis")[j % 2], .02)
            # obelisk
            m.box((16, 2.2, -4), (3.6, .4, 3.6), "lime", .06); m.box((16, 2.6, -4), (2.6, .5, 2.6), "lime", .06)
            with m.at((16, 2.8, -4)):
                for j in range(6):
                    w0, w1 = 1.7 - j * .18, 1.7 - (j + 1) * .18
                    m.box((0, 1 + j * 2, 0), (w0, 2.0, w0), "ob", .04, taper=w1 / w0)
                m.lathe((0, 12, 0), [(.46, 0), (0, 1.1)], "gold", 4, rot=(0, 45, 0)); m.box((0, 11.9, 0), (.75, .2, .75), "gold", .03)
            for x, z, hh in ((-24, -8, 5.6), (-26.5, -10.5, 4.4), (25, -12, 5.8), (27.5, -45, 5.0), (-27, -48, 5.4), (24.5, -14.5, 4.2)):
                palm(x, z, hh)
            for x, z in ((-13.2, -30), (-15.4, -32.4), (25, -33), (22.4, -24), (11, -12), (-10, -8)):
                rubble(m, (x, 0, z), 6, 1.5, "rock", .4)
            for x, z in ((-7.5, -58), (7.5, -58), (-24, -41.5), (-23.2, -40.6), (-20.6, -39.4)):   # jars
                k = r.uniform(.8, 1.2)
                m.lathe((x, 0, z), [(0, 0), (.2 * k, 0), (.4 * k, .4 * k), (.42 * k, .7 * k), (.2 * k, 1.0 * k), (.24 * k, 1.12 * k), (.18 * k, 1.12 * k), (.14 * k, 1.0 * k)], ("lapis", "lime", "turq")[int(k * 10) % 3], 16); m.ring((x, .62 * k, z), .43 * k, .025, "gold", "y", 18, 4)
            for i in range(12):                           # sand blown against the walls
                m.ball((-29.5 + r.random(), -.25, -58 + i * 4.8), (1.6 + r.random(), .6 + r.random() * .5, 2.6), "sandy", 14, 8)
            for x, z in ((-8.6, -44), (8.6, -44), (-5, -21), (5, -21)):
                brazier(m, (x, 0, z), "#ffb058", "gold", "flame", 80, 1.1)
            m.lamp((0, 5, -54), "#ffc070", 220, .8)
    for t in m.d["torches"]:
        brazier(m, t["c"], t["col"], "gold", "flame", 120)
    lamps(m, 1.0)
    return dict(sun=dict(power=4.4, col="#ffe2ac"), sky=1.0, probe=(2.4, 2.0), bounds=((-31, -4, -64), (31, 14, 64)))


ALL = {k: v for k, v in list(globals().items()) if k in ("foundry", "plaza", "cathedral", "skyruins", "furnace", "nyx", "keeps", "temples", "neon", "necropolis")}


def main():
    theme = {t["id"]: t["theme"] for t in json.load(open(ROOT + "src/data.json"))["MAPS"]}
    args = sys.argv[1:]
    quick = "--quick" in args
    ids = [a for a in args if not a.startswith("--")] or list(ALL)
    for id in ids:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m = Arena(id)
        kw = ALL[id](m)
        th = theme[id]
        e, a = math.radians(th["sun_elev"]), math.radians(th["sun_az"])
        kw["sun"]["dir"] = kw["sun"].get("dir") or (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
        sky = f"/tmp/pa-sky/{id}.exr"
        m.save(W=1024, samples=16 if quick else kw.pop("samples", 96), sky_image=sky if os.path.exists(sky) else None, sky_col=th["sky_horizon"], **{k: v for k, v in kw.items() if k != "samples"})


if __name__ == "__main__":
    main()
