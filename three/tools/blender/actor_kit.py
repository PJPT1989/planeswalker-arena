"""Everything that moves: planeswalkers, weapons, pickups. Built on kit.Model (metres, y up, facing
+z, right hand at -x) with softly bending joints, sculpted heads and hands that grip.

`save` writes public/assets/actors/<name>.bin: a header (bones, named points, two levels of detail)
and 32-byte vertices: position, texture place, normal, layer, colour + ambient occlusion,
(roughness, metalness, flag), four bones and their weights. src/actors.js reads it.
"""
import gzip
import json
import math
import os
import random

import bpy
import bmesh
import numpy as np
from mathutils import Vector

import kit

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../public/assets/actors/")
S2 = (-1, 1)
TEAM, GLOW, TEAMGLOW, HAIR, SKIN, EYE = 1, 2, 3, 4, 5, 6
cos = lambda d: math.cos(math.radians(d))
sin = lambda d: math.sin(math.radians(d))
g2 = lambda x, y, sx, sy: np.exp(-(x / sx) ** 2 - (y / sy) ** 2)
step = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


class Actor(kit.Model):
    def __init__(self, name, seed=1):
        kit.MATS.clear()
        kit.MATS["none"] = ("#ff00ff", "plain", .5, 0, 0)
        super().__init__(name, seed)
        self.jit = .03
        self.skins = [("rigid", 0)]
        for a in (("team", "#ffffff", "cloth", .8, 0, TEAM), ("teamp", "#ffffff", "plain", .35, .2, TEAM), ("tglow", "#ffffff", "plain", .4, 0, TEAMGLOW), ("black", "#141216", "plain", .5, 0, 0)):
            self.mat(*a)

    def mat(self, name, col, tex="plain", rough=.6, metal=0, flag=0):
        kit.MATS[name] = (col, tex, rough, metal, flag)
        self.names = list(kit.MATS)
        return name

    # which bones move the parts that follow -------------------------------------------------------

    def bone(self, name, parent=None, at=(0, 0, 0)):
        super().bone(name, parent, at)
        self._skin("rigid", self.cur)
        return self

    def _skin(self, *s):
        if s not in self.skins:
            self.skins.append(s)
        self.cur = self.skins.index(s)
        return self

    def _id(self, n):
        return next(k for k, b in enumerate(self.bones) if b[0] == n)

    def chain(self, names, r=.06):
        """Parts that bend from bone to bone, softly within `r` metres of each joint."""
        return self._skin("chain", tuple(self._id(n) for n in names), r if isinstance(r, tuple) else (r,) * (len(names) - 1))

    def skirt(self, top, bottom, k=.8):
        """Cloth below the belt: follows the legs more the lower it hangs."""
        return self._skin("skirt", top, bottom, k)

    def weights(self, sk, p):
        n = len(p)
        idx, w = np.zeros((n, 4), int), np.zeros((n, 4))
        w[:, 0] = 1
        J = np.array([b[2:5] for b in self.bones], float)
        if sk[0] == "rigid":
            idx[:, 0] = sk[1]
        elif sk[0] == "chain":
            ids, rs = sk[1], sk[2]
            run = np.ones(n)
            W = np.zeros((n, len(ids)))
            for k in range(1, len(ids)):
                a = J[ids[k]]
                d = (J[ids[k + 1]] - a) if k + 1 < len(ids) else a - J[ids[k - 1]]
                if k + 1 < len(ids):
                    e = a - J[ids[k - 1]]
                    d = d / np.linalg.norm(d) + e / max(np.linalg.norm(e), 1e-6)
                d = d / np.linalg.norm(d)
                t = step(-rs[k - 1], rs[k - 1], (p - a) @ d)
                W[:, k - 1] = run * (1 - t)
                run = run * t
            W[:, -1] = run
            o = np.argsort(-W, 1)[:, :4]
            m = o.shape[1]
            idx[:, :m] = np.array(ids)[o]
            w[:, :m] = np.take_along_axis(W, o, 1)
        else:
            top, bottom, k = sk[1:]
            t = step(top, bottom, p[:, 1]) * k
            s = step(-.1, .1, p[:, 0])
            idx[:, 0], idx[:, 1], idx[:, 2] = self._id("pelvis"), self._id("thighL"), self._id("thighR")
            w[:, 0], w[:, 1], w[:, 2] = 1 - t, t * s, t * (1 - s)
        return idx, w / w.sum(1, keepdims=True)

    # shapes ---------------------------------------------------------------------------------------

    def grid(self, P, mat, close_u=False, caps=False, pick=None):
        """A smooth skin through rows of points; `pick(centre)` may name another material per face."""
        bm = bmesh.new()
        V = [[bm.verts.new(p) for p in r] for r in P]
        n = len(V[0])
        for a, b in zip(V, V[1:]):
            for k in range(n if close_u else n - 1):
                bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
        if caps:
            bm.faces.new(V[0])
            bm.faces.new(V[-1])
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        names = [pick(*f.calc_center_median()) if pick else None for f in bm.faces]
        at = sum(q[0] for q in self.parts)
        self._add(bm, mat)
        if any(names):
            self.bm.faces.ensure_lookup_table()
            for i, nm in enumerate(names):
                if nm:
                    self.bm.faces[at + i].material_index = self.names.index(nm)

    def lock(self, pts, w, mat, flat=.45, segs=6, up=None):
        """A strand of hair (or a strap, a leaf): thick in the middle, pointed at the end."""
        n = len(pts)
        self.tube(pts, [w * (.55 + .45 * math.sin(math.pi * min(1, (i / (n - 1)) * 1.1 + .15))) if i < n - 1 else w * .08 for i in range(n)], mat, segs, flat, up)

    # people ---------------------------------------------------------------------------------------

    def body(self, w=1.0, x=.3):
        """Bones of anything on two legs. x: half the shoulder width."""
        B = self.bone
        B("pelvis", "root", (0, 1.0, 0)); B("spine", "pelvis", (0, 1.14, 0)); B("chest", "spine", (0, 1.3, 0)); B("head", "chest", (0, 1.62, .0))
        for s, n in zip(S2, "RL"):
            B("arm" + n, "chest", (s * x * .76, 1.472, 0)); B("fore" + n, "arm" + n, (s * (x + .09), 1.22, -.01)); B("hand" + n, "fore" + n, (s * (x + .13), .97, .03))
            B("thigh" + n, "pelvis", (s * .11 * w, .98, 0)); B("shin" + n, "thigh" + n, (s * .125 * w, .53, .015)); B("foot" + n, "shin" + n, (s * .13 * w, .1, -.01))
        self.w, self.x = w, x
        return self

    def leg(self, mat, boot, r=1.0, top=.42, cuff=None, sole="black", knee=None):
        for s, n in zip(S2, "RL"):
            w = self.w
            self.chain(("pelvis", "thigh" + n, "shin" + n, "foot" + n), (.07, .06, .035))
            X = lambda t: s * (.1 + .03 * t) * w
            self.tube([(X(0), 1.03, 0), (X(.05), .95, 0), (X(.2), .8, .01), (X(.5), .64, .02), (X(.7), .53, .025), (X(.8), .44, .012), (X(.9), .34, -.004), (X(1), .2, -.004), (X(1), .1, 0)],
                      [v * r for v in (.105, .112, .108, .088, .072, .068, .073, .052, .046)], mat, 14)
            self.tube([(X(.8), top + .02, .01), (X(.85), top - .03, .006), (X(.9), .3, -.004), (X(1), .17, -.004), (X(1), .07, 0)], [v * r for v in (.088, .084, .082, .062, .064)], boot, 14)
            if cuff:
                self.tube([(X(.8), top + .035, .01), (X(.8), top - .012, .009)], .094 * r, cuff, 14)
            if knee:
                self.chain(("thigh" + n, "shin" + n), .03)
                self.loft([((X(.7), .46, .065), .045, .02), ((X(.7), .53, .085), .062, .035), ((X(.7), .6, .07), .045, .02)], knee, 10)
            self.bone("foot" + n)
            x = X(1)
            self.loft([((x, .018, .055), .056, .135), ((x, .05, .05), .057, .132), ((x + s * -.002, .085, .025), .05, .1), ((x, .125, -.004), .05, .056), ((x, .17, -.006), .055, .058)], boot, 14, 2.4)
            self.loft([((x, 0, .055), .056, .137), ((x, .022, .055), .061, .142)], sole, 14, 2.5)

    def arm(self, sleeve, fore=None, r=1.0, hand="skin", glove=None, sides="RL", bare=False, cuff=None):
        for n in sides:
            s = -1 if n == "R" else 1
            x = self.x
            self.chain(("chest", "arm" + n, "fore" + n, "hand" + n), (.06, .05, .03))
            A, E, W = (s * x * .76, 1.472, 0), (s * (x + .09), 1.22, -.01), (s * (x + .13), .97, .03)
            L = lambda a, b, t: tuple(p + (q - p) * t for p, q in zip(a, b))
            self.tube([(s * x * .34, 1.42, -.004), (s * x * .56, 1.452, -.003), (s * x * .78, 1.468, -.002), L(A, E, .17), L(A, E, .5), L(A, E, .8), E], [v * r for v in (.05, .07, .08, .08, .067, .055, .053)], sleeve, 14)
            self.tube([L(A, E, .82), E, L(E, W, .25), L(E, W, .6), L(E, W, .92), L(E, W, 1.0)], [v * r for v in (.052, .053, .056, .045, .034, .032)], fore or sleeve, 14)
            if glove:
                self.tube([L(E, W, .3), L(E, W, .34), L(E, W, .65), L(E, W, 1.0)], [v * r for v in (.066, .062, .052, .038)], glove, 14)
            if cuff:
                self.tube([L(E, W, .27), L(E, W, .37)], .069 * r, cuff, 14)
            self.hand(n, glove or hand, r)

    def hand(self, n, mat, r=1.0):
        """A fist closed round something 3 cm thick that points forward (+z) once the arm is raised."""
        s = -1 if n == "R" else 1
        self.bone("hand" + n)
        x, y, z = s * (self.x + .13), .97, .03
        k = r * .5 + .5
        with self.at((x, y, z), (0, 0, 0), k):
            # the hand hangs down; the palm faces the thigh (-s x), the thumb forward
            self.loft([((0, .01, 0), .024, .03), ((s * .003, -.03, .002), .019, .038), ((s * .004, -.07, .002), .018, .043), ((s * .002, -.095, .0), .014, .04)], mat, 10, 2.6)
            for i in range(4):
                fz = .032 - i * .0215
                q = (1, 1.06, 1.0, .85)[i]
                self.tube([(s * .004, -.085, fz), (-s * .002, -.085 - .034 * q, fz), (-s * .026, -.085 - .046 * q, fz), (-s * .047, -.085 - .028 * q, fz), (-s * .044, -.08, fz)], [.0125, .012, .0112, .0105, .008], mat, 7)
            self.tube([(-s * .004, -.02, .034), (-s * .02, -.045, .052), (-s * .042, -.068, .046), (-s * .054, -.08, .028)], [.015, .0145, .0125, .008], mat, 7)

    def torso(self, mat, w=1.0, bust=0, waist=1.0, hips=1.0, pick=None):
        """Chest, belly and hips in one skin."""
        self.chain(("pelvis", "spine", "chest"), .08)
        self.prof = np.array([(.93, .165 * hips, .115, -.004), (1.0, .172 * hips, .122, -.004), (1.08, .155 * (hips + waist) / 2, .112, .0), (1.16, .145 * waist, .102, .004), (1.24, .158 * (waist + w) / 2, .112, .008), (1.33, .182 * w, .125, .008), (1.41, .192 * w, .126, .004), (1.465, .184 * w, .114, -.003), (1.505, .16 * w, .098, -.008), (1.537, .122 * w, .083, -.011), (1.566, .083, .069, -.012), (1.6, .06, .058, -.008)])
        self.bust = bust
        rows = [[self.wrap(y, 360 * k / 26) for k in range(26)] for y in self.prof[:, 0]]
        self.grid(rows, mat, True, True, pick)

    def wrap(self, y, ang, off=0, flare=0):
        """The spot on the body at height y, `ang` degrees round from the front (towards +x), `off` out from the skin."""
        P = self.prof
        a, d, z = (float(np.interp(y, P[:, 0], P[:, k])) for k in (1, 2, 3))
        if y < .93:
            a, d = a + flare * (.93 - y), d + flare * (.93 - y)
        c, s = sin(ang), cos(ang)
        m = (abs(c) ** 2.35 + abs(s) ** 2.35) ** (-1 / 2.35)
        px, pz = c * m * a, s * m * d
        if y > .93:
            if s > 0:
                pz += self.bust * .045 * float(g2(abs(px) - .078, y - 1.375, .055, .06)) + (.012 - .008 * self.bust) * float(g2(abs(px) - .08, y - 1.4, .07, .05))
            else:
                pz -= .012 * float(g2(abs(px) - .085, y - 1.44, .06, .07)) - .012 * float(g2(px, y - 1.35, .025, .15))
        return (px + c * off, y, pz + z + s * off)

    def wear(self, mat, y1, y0, off=.012, gap=0, flare=.0, thick=.008, n=33, rows=9, fold=0, folds=9, at=180, low=0, hem=None, hemw=.03, soft=None, dip=0):
        """Clothing round the body from height y1 down to y0, with an opening `gap` degrees either side of the front.
        fold: how deep it creases further down; low: how much longer at the back; dip: how much lower the front's top is."""
        if soft or y0 < .9:
            self.skirt(*(soft or (1.02, .62)))
        else:
            self.chain(("pelvis", "spine", "chest"), .08)
        G, close = [], gap <= 0
        for j in range(rows):
            t = j / (rows - 1)
            r = []
            for i in range(n):
                a = gap + (360 - 2 * gap) * i / (n - 1)
                top = y1 - dip * max(0, cos(a)) ** 3
                y = top + (y0 - low * (1 - cos(a)) / 2 - top) * t
                f = fold * t * math.sin(math.radians(a) * folds) if fold else 0
                r.append(self.wrap(y, a, off + f, flare))
            G.append(r)
        if close:
            for r in G:
                r[-1] = r[0]
        self.sheet(G, mat, thick)
        if hem:
            k = hemw / max(y1 - y0, .01)
            self.sheet([[tuple(p + (q - p) * f for p, q in zip(a, b)) for a, b in zip(G[-2], G[-1])] for f in (1 - k * (rows - 1), 1.004)], hem, thick + .005)
        return G

    def belt(self, mat="leather", y=1.05, h=.05, off=.02, buckle=None, thick=.012, tilt=0):
        self.chain(("pelvis", "spine", "chest"), .08)
        self.sheet([[(lambda p: (p[0], p[1] + tilt * p[0], p[2]))(self.wrap(y + d, 10 * i, off)) for i in range(37)] for d in (h / 2, 0, -h / 2)], mat, thick)
        if buckle:
            x, yy, z = self.wrap(y, 0, off + thick)
            self.box((x, yy, z), (h * 1.15, h * 1.2, .012), buckle, .004)
            self.box((x, yy, z + .006), (h * .6, h * .6, .008), "black", .002)

    def strap(self, mat, a, b, w=.035, off=.018, n=14, thick=.008):
        """A band over the body between (height, angle) places."""
        self.chain(("pelvis", "spine", "chest"), .08)
        rows = [[], []]
        for i in range(n):
            t = i / (n - 1)
            for r, d in zip(rows, (w / 2, -w / 2)):
                r.append(self.wrap(a[0] + (b[0] - a[0]) * t + d, a[1] + (b[1] - a[1]) * t + d * 60, off))
        self.sheet(rows, mat, thick)

    def pauldron(self, n, mat, trim=None, k=1.0, layers=1, spike=None, tilt=26):
        s = -1 if n == "R" else 1
        self.bone("arm" + n)
        c = (s * (self.x * .76 + .03), 1.482, 0)
        for j in range(layers):
            q, d = k * (1 - .1 * j), -.035 * j * k
            self.lathe(c, [(0, .088 * k), (.05 * q, .08 * k), (.088 * q, .05 * k + d * .2), (.108 * q, .005 + d), (.113 * q, -.03 * k + d), (.105 * q, -.032 * k + d)], mat, 20, rot=(0, 0, -s * tilt))
            if trim:
                self.lathe(c, [(.111 * q, -.014 * k + d), (.119 * q, -.02 * k + d), (.119 * q, -.034 * k + d), (.108 * q, -.038 * k + d)], trim, 20, rot=(0, 0, -s * tilt))
        if spike:
            for i in range(3):
                a = -35 + i * 35
                x, y = c[0] + s * (.05 + .03 * abs(i - 1)) * k, c[1] + .075 * k - .015 * abs(i - 1)
                self.tube([(x, y, sin(a) * .06 * k), (x + s * .035, y + .05, sin(a) * .075 * k), (x + s * .05, y + .1, sin(a) * .08 * k)], [.018 * k, .012 * k, .001], spike, 7)

    def collar(self, mat, h=.09, r=.085, gap=40, out=.03, back=1.0, lining=None):
        self.chain(("chest", "head"), .06)
        for off, m in ((0, mat), (-.005, lining))[:2 if lining else 1]:
            self.sheet([[((r + out * t + off) * sin(a) * 1.05, 1.545 + h * t * (1 + (back - 1) * (1 - cos(a)) / 2), (r + out * t + off) * cos(a) * .95 - .012) for a in np.linspace(gap, 360 - gap, 25)] for t in np.linspace(0, 1, 5)], m, .007)

    def head(self, skin="skin", lips="lips", iris="iris", brow="brow", jaw=1.0, nose=1.0, long=1.0, cheek=1.0, chin=1.0, brows=1.0, lip=1.0, eyes=1.0, neck=1.0, age=0, glow=False, ears=1, beard=None, slant=0, lash=True):
        """A sculpted face. C is the middle of the skull; the numbers are metres."""
        self.chain(("chest", "head"), .03)
        self.tube([(0, 1.55, -.012), (0, 1.62, -.008), (0, 1.7, .0)], [.062 * neck, .054 * neck, .056 * neck], skin, 16)
        self.bone("head")
        C = self.C = np.array([0, 1.795, .012])
        nu, nv = 54, 44
        rows = []
        for j in range(nv + 1):
            v = -math.pi / 2 + math.pi * j / nv
            v += .22 * math.sin(2 * v) * -.5
            row = []
            for i in range(nu):
                q = math.tau * i / nu
                q = q + .42 * math.sin(q)                      # more points in front
                d = np.array([math.sin(q) * math.cos(v), math.sin(v), math.cos(q) * math.cos(v)])
                row.append(d)
            rows.append(row)
        D = np.array(rows)
        # the warp above gathers points at q = pi: turn so that is the front
        D[..., 2] *= -1
        dx, dy, dz = D[..., 0], D[..., 1], D[..., 2]
        fr, low = np.clip(dz, 0, 1), np.clip(-dy, 0, 1)
        x = dx * .083 * (1 - (.30 / jaw) * low ** 1.7) * (1 + .03 * np.clip(dy, 0, 1))
        y = dy * np.where(dy > 0, .128, .142 * long)
        z = dz * np.where(dz > 0, .098, .112)
        z = np.where(dz < 0, z * (1 - .5 * low ** 1.4), z)
        z += .016 * low * fr
        front = step(.02, .4, dz)
        F = lambda x0, y0, sx, sy: g2(np.abs(x) - x0, y - y0, sx, sy) * front
        cx = lambda y0, sx, sy: g2(x, y - y0, sx, sy) * front
        ey = .004
        dzv = -.0125 * F(.033, ey, .02, .014) + .0075 * brows * F(.03, .033, .03, .010) - .004 * cx(.03, .010, .012)
        t = np.clip((.022 - y) / .058, 0, 1)
        dzv += nose * np.where((y < .024) & (y > -.05), (.005 + .023 * t ** 1.15) * np.where(y < -.034, np.clip((y + .05) / .016, 0, 1) ** .8, 1), 0) * np.exp(-(x / (.0095 + .003 * t)) ** 2) * front
        dzv += .0085 * nose * F(.0125, -.034, .0065, .0065)
        dzv += lip * (.0072 * cx(-.0625, .021, .0055) + .0082 * cx(-.0745, .017, .006)) - .0075 * cx(-.0682, .026, .0022) + .003 * cx(-.068, .035, .022)
        dzv += .011 * chin * cx(-.112, .022, .017) - .0035 * cx(-.092, .02, .006)
        dzv += .0075 * cheek * F(.052, -.014, .02, .016) - .0055 * cheek * F(.05, -.056, .017, .024)
        dzv -= age * (.004 * F(.036, -.05, .006, .02) + .003 * F(.034, -.016, .016, .004))
        z = z + dzv
        x = x + np.sign(x) * (.004 * cheek * g2(np.abs(x) - .066, y + .012, .02, .02) + .006 * (jaw - .9) * g2(np.abs(x) - .06, y + .075, .03, .03)) * step(-.3, .3, dz)
        P = np.stack([x, y, z], -1) + C
        self.face = lambda a, b: self._front(P, a, b)

        self.P = P
        self.grid(P, skin, True, False)
        if beard:
            self.patch(beard, lambda a: (-.043 if a < 26 else -.052) if a < 34 else -.05 + .075 * step(40, 84, a), .0035, 92)
            self.patch(beard, lambda a: -.0905, .0055, 40)
        if lip:
            for pts, r, d in (([(-.0225, -.0672), (-.013, -.0632), (-.005, -.0605), (0, -.0615), (.005, -.0605), (.013, -.0632), (.0225, -.0672)], (.0006, .0024, .0034, .0032, .0034, .0024, .0006), .0012), ([(-.0205, -.069), (-.012, -.0733), (0, -.0755), (.012, -.0733), (.0205, -.069)], (.0006, .0036, .0046, .0036, .0006), .001)):
                self.tube([(a, C[1] + b, self.face(a, b) - r_ * .55) for (a, b), r_ in zip(pts, r)], [q * (.6 + .4 * lip) for q in r], lips, 10)
        for s in S2:
            ex, eyy = s * .0325, C[1] + ey
            ez = self.face(ex, ey) - .0065
            R = .0142 * eyes
            self.ball((ex, eyy, ez), R, "eyewhite", 14, 10)
            tilt = s * slant
            f = 0 if not glow else 1
            self.ball((ex - s * .0006, eyy, ez + R * .52), (R * .56, R * .56, R * .56), iris, 12, 8)
            if not glow:
                self.ball((ex - s * .0006, eyy, ez + R * .86), (R * .27, R * .27, R * .24), "black", 8, 6)
            for up, a0, a1, m in ((1, 24, 100, skin), (-1, -28, -100, skin)):
                rowsL = []
                for e in np.linspace(a0, a1, 6):
                    r = []
                    for a in np.linspace(-88, 88, 11):
                        q = e * (1 - .32 * (abs(a) / 88) ** 2) + tilt * a / 88 * 8
                        rr = R * 1.13
                        r.append((ex + rr * 1.12 * sin(a) * cos(q * .98), eyy + rr * sin(q), ez + rr * cos(a) * cos(q)))
                    rowsL.append(r)
                self.sheet(rowsL, m, .0016)
                if up > 0 and lash:
                    self.tube([(p[0], p[1], p[2] + .0012) for p in rowsL[0]], [.0004, .0011, .0014, .0015, .0015, .0015, .0015, .0015, .0014, .0011, .0004], "black", 5)
            if brow:
                pts = [(s * a, C[1] + b + slant * a * .1, self.face(s * a, b) + .0008) for a, b in ((.012, .028), (.022, .0335), (.034, .0365), (.046, .0335), (.055, .027))]
                self.tube(pts, [.0028, .0036, .0034, .0026, .001], brow, 6, .8)
            if ears:
                e = ears
                with self.at((s * .079, C[1] - .012, .0), (0, s * -18, 0)):
                    if ears == 1:
                        self.loft([((0, -.03, .004), .005, .008), ((s * .004, -.014, .002), .008, .014), ((s * .009, .008, -.003), .008, .02), ((s * .011, .024, -.006), .007, .017), ((s * .009, .033, -.005), .004, .008)], skin, 10)
                    else:                                    # an elf's
                        self.tube([(0, -.02, .005), (s * .012, .0, -.002), (s * .035, .03, -.02), (s * .062, .066, -.045), (s * .078, .1, -.06)], [.008, .017, .019, .012, .002], skin, 8, .5)

    def patch(self, mat, line, off, side, low=-.15):
        """Something lying on the face (a beard): from `line(degrees from the front)` down to the throat."""
        P, C = self.P, self.C
        rows = []
        for a in np.linspace(-side, side, 41):
            r = []
            az = np.degrees(np.arctan2(P[:, :, 0], P[:, :, 2] - C[2]))
            col = []
            for j in range(1, P.shape[0] - 1):               # where this column of the head crosses the angle
                o = np.argsort(az[j]); col.append([np.interp(a, az[j][o], P[j][o, k]) for k in range(3)])
            col = np.array(col); y = col[:, 1] - C[1]
            top = line(abs(a))
            for t in np.linspace(0, 1, 9):
                q = top + (low - top) * t
                p = np.array([np.interp(q, y, col[:, k]) for k in range(3)])
                k = off * min(1, t * 6 + .1)
                r.append((p[0] + sin(a) * k, p[1], p[2] + cos(a) * k))
            rows.append(r)
        self.sheet(rows, mat, .002)

    def _front(self, P, a, b):
        """How far forward the face reaches at (a, b)."""
        Q = P.reshape(-1, 3) - self.C
        Q = Q[Q[:, 2] > 0]
        d = (Q[:, 0] - a) ** 2 + (Q[:, 1] - b) ** 2
        k = np.argsort(d)[:4]
        w = 1 / (d[k] + 1e-7)
        return float((Q[k, 2] * w).sum() / w.sum() + self.C[2])

    def scalp(self, mat, line=lambda a: .062, thick=1.09, back=-.075, rough=.006, lift=0):
        """Hair lying on the skull: everything above `line(side)` in front and `back` behind."""
        C = self.C
        rows = []
        for j in range(15):
            r = []
            for i in range(37):
                a = math.tau * i / 36
                f = (1 + math.cos(a)) / 2                    # 1 in front
                y0 = back + (line(abs(math.sin(a))) - back) * step(.28, .78, f)
                v0 = math.asin(max(-.95, min(.95, y0 / .13)))
                v = v0 + (math.pi / 2 - v0) * j / 14
                k = thick + rough * 8 * math.sin(i * 2.4) * .12 * math.cos(v)
                edge = 1 - .075 * (1 - step(0, .16, j / 14))
                r.append((math.sin(a) * math.cos(v) * .084 * k * edge, C[1] + math.sin(v) * .131 * (k if v > 0 else 1) + lift * max(0, math.sin(v)), C[2] + math.cos(a) * math.cos(v) * (.099 if math.cos(a) > 0 else .115) * k * edge))
            rows.append(r)
        self.sheet(rows, mat, .004)

    def flow(self, mat, n, a0, a1, length, w=.02, wave=.01, out=.03, back=0.0, flat=.4, y0=.06, seed=3, segs=6, curl=0, lean=0):
        """n strands of hair falling from round the head between angles a0..a1 (0 is the front)."""
        C, R = self.C, random.Random(seed)
        for i in range(n):
            a = a0 + (a1 - a0) * (i + .5) / n + R.uniform(-3, 3)
            L = (length(a) if callable(length) else length) * R.uniform(.88, 1.08)
            sx, cz = sin(a), cos(a)
            r0 = (.088, .1 if cz > 0 else .116)
            pts = []
            ph = R.random() * 6
            for k in range(8):
                t = k / 7
                fall = L * t
                rr = 1.0 + out * math.sin(min(1, t * 1.4) * math.pi / 2) / .1
                pts.append((sx * r0[0] * rr * (1 - .25 * t * back) + wave * math.sin(ph + t * 7) * t + lean * t, C[1] + y0 - fall + .03 * math.sin(t * math.pi) * (1 - t), C[2] + cz * r0[1] * rr - back * .06 * t + wave * math.cos(ph + t * 6) * t * (1 + curl)))
            self.lock(pts, w * R.uniform(.85, 1.15), mat, flat, segs, (sx, .2, cz))

    def cape(self, mat, lining=None, top=1.56, bottom=.32, w0=.17, w1=.36, z0=-.12, z1=-.3, folds=5, depth=.022, wrap=.09, hem=None, tatter=0, segs=25, amount=1.0):
        """A cloak in three bones, falling in folds from the shoulders."""
        if not any(b[0] == "cape1" for b in self.bones):
            self.bone("cape1", "chest", (0, 1.5, -.1)); self.bone("cape2", "cape1", (0, 1.12, -.17)); self.bone("cape3", "cape2", (0, .74, -.23))
        self.chain(("chest", "cape1", "cape2", "cape3"), (.05, .16, .16))
        R = random.Random(5)
        jag = [R.uniform(0, tatter) for _ in range(segs)]

        def rows(off):
            out = []
            for j in range(14):
                t = j / 13
                y = top + (bottom - top) * t
                w = w0 + (w1 - w0) * (1 - (1 - t) ** 1.8)
                r = []
                for i in range(segs):
                    u = -1 + 2 * i / (segs - 1)
                    f = depth * (.25 + .75 * t) * math.sin(u * math.pi * folds + .6) * amount
                    r.append((u * w, y - .03 * u * u * (1 - t) + (jag[i] if j == 13 else 0), z0 + (z1 - z0) * t ** .8 + wrap * u * u * (1 - .35 * t) + f + off))
                out.append(r)
            return out
        self.sheet(rows(0), mat, .012)
        if lining:
            self.sheet(rows(.0075), lining, .004)
        if hem:
            R1 = rows(-.001)
            self.sheet([[(a[0], a[1] + h, a[2]) for a in R1[-1]] for h in (.055, .012)], hem, .019)

    # finishing ------------------------------------------------------------------------------------

    def save(self, scale=1.0, ao=.35, ground=False, lod=.3, deg=50):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.collection.objects.link(ob)
        for n in self.names:
            me.materials.append(kit._material(n))
        bone, bright = [], []
        for n, b, k in self.parts:
            bone += [b] * n
            bright += [k] * n
        me.attributes.new("bone", "INT", "FACE").data.foreach_set("value", np.array(bone, np.int32))
        me.attributes.new("bright", "FLOAT", "FACE").data.foreach_set("value", np.array(bright, np.float32))
        kit._active(ob)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(deg))
        kit._bake(ob, ao, ground)
        kit._wear(me)
        info = {"scale": scale, "bones": self.bones, "points": {k: [round(float(x), 4) for x in v] for k, v in self.points.items()}, "lods": []}
        blob = b""
        for ratio in (1, lod):
            if ratio < 1:
                mod = ob.modifiers.new("d", "DECIMATE")
                mod.ratio = ratio
                dg = bpy.context.evaluated_depsgraph_get()
                me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
            data, d = self._out(me)
            d["at"] = len(blob)
            blob += data
            info["lods"].append(d)
        os.makedirs(OUT, exist_ok=True)
        head = json.dumps(info, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        with open(OUT + self.name + ".bin", "wb") as f:
            f.write(gzip.compress(len(head).to_bytes(4, "little") + head + blob, 9, mtime=0))
        print(f"{self.name:14} {info['lods'][0]['tris']:6} / {info['lods'][1]['tris']} triangles, {len(self.bones)} bones, {os.path.getsize(OUT + self.name + '.bin') // 1024} KB", flush=True)
        bpy.data.objects.remove(ob)

    def _out(self, me):
        me.calc_loop_triangles()
        T = len(me.loop_triangles)

        def get(col, attr, w, dt=np.float32):
            a = np.empty(len(col) * w, dt)
            col.foreach_get(attr, a)
            return a.reshape(-1, w) if w > 1 else a
        tl = get(me.loop_triangles, "loops", 3, np.int32).ravel()
        tp = np.repeat(get(me.loop_triangles, "polygon_index", 1, np.int32), 3)
        lv = get(me.loops, "vertex_index", 1, np.int32)[tl]
        co, no, fn = get(me.vertices, "co", 3)[lv], get(me.corner_normals, "vector", 3)[tl], get(me.polygons, "normal", 3)[tp]
        mat = get(me.polygons, "material_index", 1, np.int32)[tp]
        skin = get(me.attributes["bone"].data, "value", 1, np.int32)[tp]
        bright = get(me.attributes["bright"].data, "value", 1)[tp]
        wear = get(me.attributes["wear"].data, "value", 1)[lv]
        ao = get(me.color_attributes["ao"].data, "color", 4)[lv, 0]
        swap = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)
        co, no, fn = swap(co), swap(no), swap(fn)
        a = np.abs(fn)
        k = np.where(a[:, 1] > np.maximum(a[:, 0], a[:, 2]) * 1.3, 1, np.where(a[:, 0] > a[:, 2], 0, 2))
        uv = np.where((k == 1)[:, None], co[:, (0, 2)], np.where((k == 0)[:, None], co[:, (2, 1)], co[:, (0, 1)]))
        spec = [kit.MATS[n] for n in self.names]
        flag = np.array([s[4] for s in spec])[mat]
        col = np.array([kit.lin(s[0]) for s in spec])[mat] * bright[:, None]
        soft = np.where((flag == SKIN) | (flag == EYE), .12, 1)
        col *= (1 + np.clip(wear * .9, -.25, .4) * soft)[:, None]
        rgba = np.concatenate([np.clip(col, 0, 1) ** (1 / 2.2), np.clip(ao, .12, 1)[:, None]], 1)
        bi, bw = np.zeros((len(co), 4), int), np.zeros((len(co), 4))
        for i, sk in enumerate(self.skins):
            sel = skin == i
            if sel.any():
                bi[sel], bw[sel] = self.weights(sk, co[sel])
        lo, hi = co.min(0), co.max(0)
        ext = float(max(hi - lo).max()) / 65535 or 1
        rec = np.zeros(len(co), np.dtype([("p", "<u2", 3), ("x", "<u2"), ("n", "i1", 3), ("l", "u1"), ("uv", "<i2", 2), ("c", "u1", 4), ("m", "u1", 4), ("bi", "u1", 4), ("bw", "u1", 4)]))
        rec["p"] = np.round((co - lo) / ext)
        rec["n"] = np.round(no * 127)
        rec["l"] = np.array([kit.LAYERS.index(s[1]) for s in spec])[mat]
        rec["uv"] = np.round(uv * 2048)
        rec["c"] = np.round(rgba * 255)
        rec["m"][:, 0] = np.round(np.array([s[2] for s in spec])[mat] * 255)
        rec["m"][:, 1] = np.round(np.array([s[3] for s in spec])[mat] * 255)
        rec["m"][:, 2] = flag
        rec["bi"], rec["bw"] = bi, np.round(bw * 255)
        uniq, inv = np.unique(rec, return_inverse=True)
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


def run(models):
    """python3 file.py [name ...] builds the named models, or all."""
    import sys
    pick = sys.argv[1:]
    for name, fn in models.items():
        if pick and name not in pick:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m = Actor(name, seed=sum(map(ord, name)))
        m.save(**(fn(m) or {}))
