"""The twelve planeswalkers, in outfits made up for this game. python3 walkers.py [name ...]"""
import json
import math
import os
import random

import numpy as np

from actor_kit import EYE, GLOW, HAIR, S2, SKIN, cos, run, sin

D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../src/data.json")))["WALKERS"]


def person(m, id, skin=None, lips=None, iris="#4a3020", hair=None, brow=None, glow_eyes=False):
    d = D[id]
    m.mat("skin", skin or d["skin"], "plain", .5, 0, SKIN)
    m.mat("lips", lips or "#a85a50", "plain", .38, 0, SKIN)
    m.mat("eyewhite", "#e9e4dc", "plain", .16, 0, EYE)
    m.mat("iris", "#%02x%02x%02x" % tuple(int(int(iris[i:i + 2], 16) * (.62 if glow_eyes else 1)) for i in (1, 3, 5)), "plain", .1, 0, GLOW if glow_eyes else EYE)
    m.mat("hair", hair or d["hair_col"], "plain", .5, 0, HAIR)
    m.mat("brow", brow or hair or d["hair_col"], "plain", .75, 0, EYE)
    m.mat("glow", d["glow"], "plain", .4, 0, GLOW)
    m.mat("brass", "#c9954a", "plain", .3, 1); m.mat("gold", "#efbf56", "plain", .22, 1); m.mat("steel", "#c2c7d0", "plain", .28, 1); m.mat("dsteel", "#6d717c", "plain", .38, 1); m.mat("iron", "#3f3d44", "plain", .45, .9)
    m.mat("leather", "#6b4227", "leather", .6); m.mat("dleather", "#35241b", "leather", .6); m.mat("white", "#e9e3d6", "cloth", .85)


def team_marks(m, sash=True, arm="L"):
    """The side a fighter is on must be plain to see: an armband and a sash with a tail."""
    if sash:
        m.belt("team", 1.065, .062, .026, thick=.012)
        m.skirt(1.02, .7, .7)
        G = [[(-.115 + (u - .5) * (.07 + .03 * t) - .01 * t, 1.06 - .36 * t, .135 + .035 * t + .008 * math.sin(u * 7 + t * 3)) for u in np.linspace(0, 1, 6)] for t in np.linspace(0, 1, 7)]
        m.sheet(G, "team", .008)
    if arm:
        s = -1 if arm == "R" else 1
        m.bone("arm" + arm)
        x = m.x
        a, b = ((s * (x * .76 + (x * .24 + .09) * t), 1.472 - .252 * t, -.005) for t in (.42, .62))
        m.tube([a, b], .083 * m.ar, "team", 16)


def chandra(m):
    person(m, "chandra", lips="#b85c4e", iris="#b06a1c", brow="#8a3410")
    m.mat("red", "#a5281a", "leather", .5); m.mat("dred", "#5d1712", "leather", .55); m.mat("pants", "#4b3428", "cloth", .85); m.mat("flame", "#ff7a1e", "plain", .5, 0, GLOW); m.mat("flamec", "#ffb63c", "plain", .5, 0, GLOW); m.mat("glass", "#ff9a3a", "plain", .08, .3)
    m.body(.95, .285); m.ar = .92
    m.torso("white", .9, .75, .92, .98); m.leg("pants", "dleather", .93, .5, "brass", knee="brass"); m.arm("red", "red", .92, glove="dleather", cuff="brass")
    m.wear("red", 1.555, 1.0, .02, 24, thick=.012, dip=.03); m.wear("red", 1.02, .6, .026, 40, .16, fold=.012, folds=7, low=.1, hem="brass", hemw=.025)
    for s in S2:                                          # lapels and clasps
        m.chain(("pelvis", "spine", "chest"), .08)
        m.sheet([[m.wrap(y, s * (22 + 16 * t * k), .034 - .008 * t) for t in np.linspace(0, 1, 4)] for y, k in ((1.54, .5), (1.46, 1.3), (1.38, 1), (1.28, .2))], "dred", .006)
        for y in (1.26, 1.19, 1.12):
            p = m.wrap(y, s * 21, .036); m.ball(p, (.012, .012, .008), "brass", 10, 6)
    m.belt("dleather", 1.03, .055, .034, "brass"); m.strap("dleather", (1.5, -38), (1.08, 48), .034, .034)
    for a, k in ((62, 0), (80, 1), (-70, 0)):
        p = m.wrap(1.0, a, .06); m.box((p[0], .985, p[2]), (.06, .085, .05), "leather", .012, (0, a, 0))
    m.pauldron("R", "brass", "gold", 1.0, 3); m.bone("armR"); m.ball((-.29, 1.56, .055), .02, "glow", 10, 8)
    team_marks(m)
    m.head(jaw=.94, nose=.85, cheek=1.1, chin=.95, lip=1.15, eyes=1.1, neck=.86)
    m.chain(("chest", "head"), .05)
    m.sheet([[(.093 * sin(a) * (1 + .1 * t), 1.6 - .06 * t + .008 * math.sin(a * .12), .088 * cos(a) * (1 + .15 * t) - .008) for a in range(0, 361, 15)] for t in np.linspace(-.6, 1, 6)], "team", .014)
    m.bone("head")
    m.scalp("hair", lambda s: .072 - .05 * s ** 3, 1.1, -.08, .012)
    r = random.Random(4)
    m.bone("hair", "head", (0, 1.9, -.03)); m.chain(("head", "hair"), .05)
    for i in range(44):                                   # hair that burns
        a, e = r.uniform(0, 360), r.uniform(5, 85)
        b = np.array([.082 * sin(a) * cos(e), .115 * sin(e), .098 * cos(a) * cos(e) - .01]) + m.C
        if b[2] > .06 and b[1] < 1.88:
            continue
        L = r.uniform(.1, .2) * (.6 + .6 * sin(e))
        d = np.array([.6 * sin(a) * cos(e), .75 + .4 * sin(e), .45 * cos(a) * cos(e) - .55])
        d /= np.linalg.norm(d)
        w = np.array([r.uniform(-.03, .03) for _ in range(3)])
        m.lock([tuple(b), tuple(b + d * L * .35 + w), tuple(b + d * L * .7 - w * .5 + (0, .01, 0)), tuple(b + d * L + (0, .03, -.02))], r.uniform(.016, .028), ("hair", "flame", "flame", "flamec")[i % 4], .7)
    m.bone("head")
    m.sheet([[(.0935 * sin(a), m.C[1] + .078 + h - .02 * (1 - cos(a)) / 2, .108 * cos(a) + m.C[2]) for a in range(0, 361, 12)] for h in (-.012, .012)], "dleather", .005)
    for s in S2:                                          # goggles pushed up on the brow
        with m.at((s * .034, m.C[1] + .082, m.C[2] + .104), (-14, s * 16, 0)):
            m.lathe((0, 0, 0), [(.021, -.01), (.029, -.008), (.03, .012), (.025, .017), (.022, .012)], "brass", 18, "z"); m.lathe((0, 0, 0), [(0, .012), (.014, .011), (.0225, .008)], "glass", 16, "z")
    m.points["fire"] = (0, 1.98, -.03)


def jace(m):
    person(m, "jace", iris="#59bfff", hair="#3a2a22", glow_eyes=True)
    m.mat("blue", "#1c3f92", "cloth", .82); m.mat("dblue", "#0f1f4c", "cloth", .85); m.mat("grey", "#a9b2cb", "cloth", .85); m.mat("pants", "#2a3150", "cloth", .85); m.mat("silver", "#c9d6ec", "plain", .25, 1)
    m.body(.96, .29); m.ar = .95
    m.torso("grey", .94, 0, .97, .95); m.leg("pants", "dleather", .96, .44, "silver"); m.arm("blue", "dblue", .95, glove="dleather", cuff="silver")
    m.wear("blue", 1.55, .56, .016, 16, .1, fold=.012, folds=9, thick=.012, rows=13, hem="silver", hemw=.018, low=.04)
    m.belt("dleather", 1.05, .06, .032, "silver"); m.strap("dleather", (1.52, 30), (1.09, -60), .03, .03)
    for s in S2:                                          # lines of light down the coat
        for k, (a0, a1, y0, y1) in enumerate(((22, 22, 1.45, 1.12), (22, 46, 1.4, 1.27), (46, 46, 1.27, 1.14))):
            pts = [m.wrap(y0 + (y1 - y0) * t, s * (a0 + (a1 - a0) * t), .031) for t in np.linspace(0, 1, 8)]
            m.chain(("pelvis", "spine", "chest"), .08); m.tube(pts, .0032, "glow", 5)
        m.skirt(1.02, .62); m.tube([m.wrap(1.0 - .42 * t, s * 19, .031 + .012 * math.sin(math.radians(19) * 9) * t, .1) for t in np.linspace(0, 1, 8)], .003, "glow", 5)
    team_marks(m)
    m.cape("blue", "dblue", 1.55, .2, .2, .4, -.115, -.3, 5, .024, .11, "team")
    m.head(jaw=.98, nose=1.0, cheek=.95, chin=1.05, lip=.9, neck=.95, slant=.05)
    m.scalp("hair", lambda s: .06 - .06 * s ** 2, 1.09, -.09, .01)
    m.flow("hair", 11, -58, 58, .062, .012, .008, .012, y0=.095)
    # the hood: a deep cowl round the face, open in front, its cloth bunched on the shoulders
    m.chain(("chest", "head"), .05)
    C = m.C
    G = []
    for j in range(17):
        t = j / 16
        r = []
        for i in range(29):
            a = -128 + 256 * i / 28                       # an arch over the head seen from the front
            k = 1.03 + .3 * t - .36 * t * t
            y = C[1] - .01 + (.165 if cos(a) > 0 else .26 + .02 * t) * cos(a) * (1.02 - .2 * max(0, t - .5)) + .035 * (1 - t) ** 2 * max(0, cos(a))
            x = .132 * sin(a) * k * (1 + .32 * max(0, -cos(a)) ** 1.3)
            z = C[2] + .128 - .3 * t ** .8 + (.03 * cos(a) if cos(a) > 0 else -.02 * cos(a)) * (1 - t) - .05 * t * max(0, cos(a))
            r.append((x * (1 - max(0, t - .75) * 1.6), y + .006 * math.sin(i * 1.7) * t, z + .005 * math.sin(i * 2.3) * t))
        G.append(r)
    m.sheet(G, "blue", .009); m.sheet([[(p[0] * .985, p[1] - .004, p[2] - .002) for p in r] for r in G[:12]], "dblue", .004); m.tube([(p[0], p[1], p[2] + .002) for p in G[0]], .0055, "silver", 7)
    m.sheet([[((.11 + .09 * t) * sin(a), 1.6 - .075 * t + .012 * math.sin(math.radians(a) * 5) * t, (.1 + .055 * t) * cos(a) - .012) for a in range(25, 336, 10)] for t in np.linspace(0, 1, 6)], "blue", .012)
    p = (0, C[1] + .1, C[2] + .112)
    m.bone("head"); m.poly([(0, .017), (.008, 0), (0, -.017), (-.008, 0)], .006, "glow", "z", p)
    for s in S2:                                          # marks of light on the cheeks
        m.tube([(s * a, C[1] + b, m.face(s * a, b) + .0008) for a, b in ((.03, -.03), (.036, -.042), (.036, -.058))], .0014, "glow", 5)


def liliana(m):
    person(m, "liliana", lips="#7a2038", iris="#a050e0", brow="#171016")
    m.mat("violet", "#3c1a50", "cloth", .55); m.mat("dviolet", "#1c0f26", "cloth", .6); m.mat("silver", "#cdc6d4", "plain", .22, 1); m.mat("veil", "#120d16", "cloth", .7); m.mat("lace", "#26142f", "leather", .5)
    m.body(.93, .27); m.ar = .84
    pick = lambda x, y, z: "skin" if y > 1.475 - .3 * max(0, z) and y > 1.44 else None
    m.torso("violet", .86, 1.0, .84, 1.02, pick); m.leg("dviolet", "dleather", .88, .5, "silver"); m.arm("skin", "lace", .82, glove="lace")
    for s, n in zip(S2, "RL"):                            # sleeves off the shoulder
        m.chain(("chest", "arm" + n), .06)
        m.tube([(s * .222, 1.455, 0), (s * .255, 1.405, -.002), (s * .287, 1.33, -.004), (s * .305, 1.27, -.006)], [.072, .078, .07, .058], "violet", 16)
    m.wear("lace", 1.36, 1.05, .008, 0, thick=.01, dip=-.02)
    for a in (-60, -30, 0, 30, 60):                       # boning of the bodice
        m.chain(("pelvis", "spine", "chest"), .08); m.tube([m.wrap(y, a * (.9 + .5 * (y - 1.05)), .02) for y in np.linspace(1.06, 1.36, 8)], .0036, "silver", 5)
    m.wear("violet", 1.09, .1, .016, 34, .22, fold=.03, folds=9, rows=15, n=49, low=.02, soft=(1.0, .5), hem="silver", hemw=.016)
    m.wear("dviolet", 1.07, .16, .008, 12, .17, fold=.02, folds=7, rows=13, soft=(1.0, .5))
    m.belt("silver", 1.075, .03, .026, tilt=0); m.bone("pelvis"); p = m.wrap(1.06, 0, .035); m.poly([(0, .04), (.03, .01), (0, -.06), (-.03, .01)], .012, "silver", "z", p, .003); m.ball((p[0], p[1], p[2] + .008), (.012, .017, .008), "glow", 10, 8)
    team_marks(m)
    m.head(jaw=.88, nose=.85, cheek=1.15, chin=.9, lip=1.3, eyes=1.1, neck=.8, slant=.12)
    m.collar("violet", .15, .11, 62, .09, 1.35, "dviolet"); m.collar("silver", .012, .108, 62, .004, 1.0)
    m.bone("chest")
    m.tube([(.085 * sin(a), 1.525 - .035 * max(0, cos(a)), .098 * cos(a) + .012) for a in range(-80, 81, 10)], .003, "silver", 5); p = (0, 1.468, .118); m.poly([(0, .02), (.014, 0), (0, -.022), (-.014, 0)], .008, "glow", "z", p, .002)
    m.bone("hair", "head", (0, 1.72, -.09))
    m.bone("head"); m.scalp("hair", lambda s: .07 - .03 * s ** 2, 1.1, -.09, .006)
    m.chain(("head", "hair"), .08); m.flow("hair", 38, 66, 294, lambda a: .42 + .14 * (1 - abs(cos(a / 2 + 90))), .026, .012, .035, .25, .4, .075)
    m.flow("hair", 5, 40, 66, .3, .017, .012, .02, 0, .5, .08); m.flow("hair", 5, 294, 320, .3, .017, .012, .02, 0, .5, .08)
    m.bone("head"); C = m.C
    for h, w in ((.074, .0045), (.086, .0025)):           # the circlet, rising to a point in front
        m.tube([(.0945 * sin(a), C[1] + h + .02 * max(0, cos(a)) ** 6, .111 * cos(a) + C[2]) for a in range(0, 361, 12)], w, "silver", 6)
    for s in S2:
        for k in range(3):
            a = s * (24 + k * 22); m.tube([(.095 * sin(a), C[1] + .08, .111 * cos(a) + C[2]), (.1 * sin(a), C[1] + .12 - k * .008, .114 * cos(a) + C[2]), (.112 * sin(a), C[1] + .155 - k * .022, .108 * cos(a) + C[2])], [.0045, .0035, .0006], "silver", 6)
    m.ball((0, C[1] + .1, C[2] + .114), (.008, .011, .006), "glow", 10, 8)


def gideon(m):
    person(m, "gideon", iris="#6a4a28", hair="#241812")
    m.mat("plate", "#e6e0d0", "plain", .28, .75); m.mat("under", "#7a3a20", "leather", .65); m.mat("cloth", "#e9e2cf", "cloth", .85); m.mat("fur", "#c79473", "plain", .5, 0, SKIN)
    m.body(1.12, .345); m.ar = 1.18
    m.torso("under", 1.18, 0, 1.1, 1.05); m.leg("under", "gold", 1.14, .5, "gold", knee="gold"); m.arm("skin", "skin", 1.18, glove="dleather", cuff="gold")
    for s, n in zip(S2, "RL"):                            # greaves and vambraces
        m.chain(("shin" + n, "foot" + n), .03); m.tube([(s * .138, .47, .03), (s * .142, .34, .014), (s * .146, .2, .008), (s * .146, .12, .008)], [.09, .096, .078, .07], "plate", 14)
        m.chain(("fore" + n, "hand" + n), .02); x = m.x
        m.tube([(s * (x + .1), 1.15, 0), (s * (x + .115), 1.06, .012), (s * (x + .127), .99, .026)], [.077, .068, .055], "plate", 14)
    m.wear("plate", 1.5, 1.12, .022, 0, thick=.016, dip=.03, rows=11, hem="gold", hemw=.022)
    m.chain(("pelvis", "spine", "chest"), .08)
    for s in S2:                                          # the sculpted cuirass and its sun
        m.tube([m.wrap(1.31 + .02 * math.cos(t * 3), s * (4 + 62 * t), .034) for t in np.linspace(0, 1, 9)], [.004, .008, .01, .011, .011, .01, .008, .006, .003], "gold", 6)
    p = m.wrap(1.4, 0, .04); m.lathe(p, [(0, .014), (.026, .01), (.032, 0)], "glow", 18, "z")
    for a in range(0, 360, 30):
        m.tube([(p[0] + .036 * cos(a), p[1] + .036 * sin(a), p[2]), (p[0] + (.072 if a % 60 else .056) * cos(a), p[1] + (.072 if a % 60 else .056) * sin(a), p[2] - .006)], [.0065, .001], "gold", 5)
    m.belt("dleather", 1.08, .065, .036, "gold")
    m.wear("cloth", 1.05, .6, .012, 0, .13, fold=.012, folds=11, soft=(1.02, .6), hem="gold", hemw=.016)
    for i in range(12):                                   # skirt of leather straps
        a = i * 30 + 15
        m.skirt(1.02, .62); m.sheet([[m.wrap(1.06 - .34 * t, a + u * 11, .034 + .01 * t, .16) for u in (-1, 0, 1)] for t in np.linspace(0, 1, 5)], "under", .012); q = m.wrap(.77, a, .05, .16); m.ball(q, (.013, .013, .013), "gold", 8, 6)
    m.pauldron("L", "plate", "gold", 1.32, 3); m.pauldron("R", "plate", "gold", 1.32, 3)
    team_marks(m, True, None)
    m.cape("cloth", "team", 1.54, .34, .2, .36, -.135, -.28, 4, .026, .08, "team")
    for s in S2:
        m.bone("chest"); m.lathe((s * .15, 1.51, .098), [(0, .016), (.02, .012), (.026, 0)], "gold", 14, "z")
    m.head(jaw=1.16, nose=1.12, cheek=1.05, chin=1.25, brows=1.35, lip=.8, neck=1.2, age=.2)
    m.scalp("hair", lambda s: .066 - .035 * s ** 2, 1.075, -.07, .016)
    m.flow("hair", 26, 0, 360, .05, .015, .012, .006, .1, .5, .1)
    m.bone("head"); C = m.C
    m.tube([(.215 * cos(a), C[1] + .03 + .215 * sin(a), C[2] - .13) for a in range(-40, 221, 10)], [.002] + [.0055] * 25 + [.002], "glow", 7)
    for k in range(9):
        a = -20 + k * 27.5; m.tube([(.225 * cos(a), C[1] + .03 + .225 * sin(a), C[2] - .13), ((.265 + .02 * (k % 2)) * cos(a), C[1] + .03 + (.265 + .02 * (k % 2)) * sin(a), C[2] - .13)], [.0055, .0008], "gold", 5)


def nissa(m):
    person(m, "nissa", lips="#9a6a50", iris="#66ff73", hair="#2f8f3c", brow="#1d5226", glow_eyes=True)
    m.mat("green", "#2b6b34", "leather", .6); m.mat("dgreen", "#1b3d22", "cloth", .8); m.mat("leaf", "#4f9a3a", "plain", .55); m.mat("bark", "#6e5233", "bark", .8); m.mat("flower", "#f0e6b0", "plain", .6)
    m.body(.92, .27); m.ar = .84
    m.torso("green", .86, .8, .86, 1.0, lambda x, y, z: "skin" if y > 1.49 else None); m.leg("dgreen", "bark", .88, .5, "leaf"); m.arm("skin", "skin", .82, glove="bark")

    def leaf(p, d, L, w, mat, up=(0, 0, 1)):
        d, u = np.array(d, float), np.array(up, float)
        d /= np.linalg.norm(d); s = np.cross(d, u); s /= np.linalg.norm(s); u = np.cross(s, d)
        m.sheet([[tuple(np.array(p) + d * L * t + s * k * w * math.sin(math.pi * min(1, .1 + t * .9)) ** .8 + u * (.18 * L * math.sin(t * 2.6) - .25 * w * abs(k))) for k in (-1, -.5, 0, .5, 1)] for t in np.linspace(0, 1, 6)], mat, .004)
    for j, (y, n) in enumerate(((1.47, 9), (1.4, 10), (1.33, 10), (1.26, 9), (1.19, 9), (1.12, 10))):     # a jerkin of overlapping leaves
        for i in range(n):
            a = 360 * (i + .5 * (j % 2)) / n; p, q = m.wrap(y, a, .012), m.wrap(y - .06, a, .026)
            m.chain(("pelvis", "spine", "chest"), .08); leaf(p, np.array(q) - p, .1, .046, ("leaf", "green", "leaf")[(i + j) % 3], (sin(a), 0, cos(a)))
    for i in range(15):                                   # a skirt of long leaves
        a = i * 24; L = .36 + .1 * ((i * 7) % 3) / 2 + .12 * (1 - cos(a)) / 2; p, q = m.wrap(1.06, a, .02), m.wrap(.8, a, .05, .2)
        m.skirt(1.02, .66); leaf(p, np.array(q) - p, L, .062, ("green", "leaf", "dgreen")[i % 3], (sin(a), 0, cos(a)))
    m.belt("bark", 1.06, .045, .034); team_marks(m)
    for n, s in (("R", -1), ("L", 1)):
        m.bone("arm" + n)
        for k in range(5):
            a = -60 + k * 30; leaf((s * .215, 1.555 - .004 * abs(k - 2), .02 * (k - 2)), (s * 1.0, -.45, sin(a) * .8), .15, .045, "leaf" if k % 2 else "green", (0, 1, 0))
        m.chain(("arm" + n, "fore" + n), .04)             # a vine winding down the arm
        m.tube([(s * (.235 + .055 * t) + .062 * math.cos(t * 15) * (1 - .25 * t), 1.46 - .26 * t, .062 * math.sin(t * 15) * (1 - .25 * t)) for t in np.linspace(0, 1, 26)], .0065, "bark", 5)
    m.head(jaw=.88, nose=.88, cheek=1.2, chin=.9, lip=1.05, eyes=1.12, neck=.8, slant=.18, ears=2)
    m.bone("hair", "head", (0, 1.72, -.1)); m.bone("head"); m.scalp("hair", lambda s: .072 - .02 * s ** 2, 1.1, -.09, .01)
    m.chain(("head", "hair"), .07); m.flow("hair", 30, 100, 260, .5, .025, .02, .04, .3, .45, .07, curl=.6)
    m.flow("hair", 6, 34, 60, .3, .014, .01, .014, 0, .6, .085); m.flow("hair", 6, 300, 326, .3, .014, .01, .014, 0, .6, .085)
    for s in S2:                                          # two braids brought forward
        m.tube([(s * (.09 + .012 * math.sin(k * 1.9)), 1.76 - k * .035, .045 + .025 * math.sin(k * .35) + .012 * math.cos(k * 1.9)) for k in range(12)], [.017, .02, .017, .02, .017, .02, .017, .02, .016, .015, .012, .003], "hair", 7)
    m.bone("head"); C = m.C
    for i in range(13):
        a = -96 + i * 16; leaf((.09 * sin(a), C[1] + .075, .106 * cos(a) + C[2]), (sin(a) * .8, .9, cos(a) * .3 - .4), .05, .012, "leaf", (sin(a), .3, cos(a)))
    m.tube([(.092 * sin(a), C[1] + .076, .108 * cos(a) + C[2]) for a in range(-104, 105, 13)], .0045, "bark", 6)
    for a in (-30, 0, 30):
        m.ball((.094 * sin(a), C[1] + .084, .112 * cos(a) + C[2]), .009, "glow" if a == 0 else "flower", 8, 6)


def ajani(m):
    person(m, "ajani", skin="#e4cda2", iris="#3f9ad8", hair="#f3ecd8", brow="#cdb98e")
    m.mat("fur", "#dfc698", "bark", .85); m.mat("muzzle", "#f6eedb", "bark", .8); m.mat("nose", "#3a2220", "plain", .35); m.mat("cream", "#eae2cf", "cloth", .85); m.mat("belt", "#7a4c2b", "leather", .6); m.mat("claw", "#3b2c26", "plain", .3)
    m.body(1.14, .355); m.ar = 1.24
    m.torso("fur", 1.2, 0, 1.08, 1.0); m.leg("belt", "belt", 1.15, .4, "gold"); m.arm("fur", "fur", 1.24, "fur", cuff="gold")
    for n, s in (("R", -1), ("L", 1)):
        m.chain(("fore" + n, "hand" + n), .02); x = m.x
        m.tube([(s * (x + .1), 1.15, 0), (s * (x + .115), 1.06, .012), (s * (x + .127), .99, .026)], [.079, .07, .056], "belt", 14); m.tube([(s * (x + .122), 1.02, .02), (s * (x + .125), 1.0, .024)], .064, "gold", 14)
    m.strap("belt", (1.52, -30), (1.1, 62), .06, .012); m.strap("belt", (1.52, 210), (1.1, 118), .06, .012); m.chain(("pelvis", "spine", "chest"), .08); p = m.wrap(1.34, 12, .03); m.lathe(p, [(0, .012), (.03, .01), (.044, 0)], "gold", 18, "z"); m.lathe(p, [(0, .02), (.014, .016), (.018, .008)], "glow", 12, "z")
    m.belt("belt", 1.05, .09, .024, "gold"); m.wear("cream", 1.03, .5, .02, 0, .12, fold=.016, folds=9, soft=(1.02, .6), hem="gold", hemw=.02); team_marks(m)
    m.pauldron("L", "gold", "belt", 1.4, 2); m.pauldron("R", "belt", "gold", 1.25, 1)
    m.cape("cream", None, 1.55, .5, .19, .33, -.14, -.27, 4, .024, .08, "team")
    m.head("fur", "muzzle", nose=.0, lip=0, jaw=1.25, chin=.6, cheek=.6, brows=1.5, neck=1.4, ears=0, eyes=1.15, slant=.14, brow=None)
    m.bone("head"); C = m.C
    m.loft([((0, C[1] - .098, C[2] + .06), .028, .035), ((0, C[1] - .078, C[2] + .078), .046, .055), ((0, C[1] - .05, C[2] + .09), .05, .06), ((0, C[1] - .028, C[2] + .09), .034, .052), ((0, C[1] - .01, C[2] + .08), .022, .036)], "muzzle", 18)
    m.tube([(0, C[1] + .035, C[2] + .094), (0, C[1] + .0, C[2] + .115), (0, C[1] - .025, C[2] + .146)], [.024, .022, .02], "fur", 12); m.loft([((0, C[1] - .045, C[2] + .148), .006, .005), ((0, C[1] - .033, C[2] + .15), .016, .011), ((0, C[1] - .022, C[2] + .147), .021, .013), ((0, C[1] - .014, C[2] + .143), .012, .008)], "nose", 12)
    m.tube([(0, C[1] - .045, C[2] + .151), (0, C[1] - .06, C[2] + .149)], .0018, "nose", 5)
    for s in S2:
        m.tube([(0, C[1] - .06, C[2] + .149), (s * .014, C[1] - .068, C[2] + .144), (s * .032, C[1] - .064, C[2] + .125), (s * .044, C[1] - .056, C[2] + .1)], .0018, "nose", 5)
        with m.at((s * .072, C[1] + .1, C[2] - .012), (-8, 0, -s * 26)):
            m.loft([((0, -.02, 0), .036, .02), ((0, .02, 0), .032, .016), ((0, .05, -.002), .018, .01), ((0, .066, -.003), .004, .004)], "fur", 12); m.loft([((0, -.01, .012), .022, .008), ((0, .02, .01), .019, .008), ((0, .046, .005), .008, .005)], "muzzle", 10)
        for k in range(3):
            m.tube([(s * .035, C[1] - .042 - k * .009, C[2] + .125), (s * .1, C[1] - .035 - k * .018, C[2] + .12), (s * .15, C[1] - .048 - k * .026, C[2] + .095)], [.0011, .0009, .0003], "hair", 4)
    r = random.Random(7)
    m.chain(("chest", "head"), .07)
    for i in range(150):                                  # the mane
        a = r.uniform(28, 332); e = r.uniform(-62, 80)
        b = np.array([.092 * sin(a) * cos(e), .125 * sin(e) - .01, .098 * cos(a) * cos(e) - .012]) + C
        L = r.uniform(.12, .2) * (1.25 if e < 0 else .9)
        d = np.array([sin(a) * cos(e) * .9, .35 * sin(e) - .55, cos(a) * cos(e) * .55 - .28]); d /= np.linalg.norm(d); o = np.array([sin(a) * cos(e), sin(e) * .8 + .15, cos(a) * cos(e)])
        m.lock([tuple(b * 1 - o * .01), tuple(b + o * .045 + d * L * .25), tuple(b + o * .055 + d * L * .65), tuple(b + o * .035 + d * L)], r.uniform(.02, .032), "hair" if i % 5 else "muzzle", .45, 6, tuple(o))
    # a double axe across the back
    m.bone("chest")
    with m.at((0, 1.3, -.235), (0, 0, 38)):
        m.tube([(0, -.55, 0), (0, .55, 0)], .017, "belt", 9); m.lathe((0, .57, 0), [(0, -.03), (.025, -.02), (.02, .03), (0, .05)], "gold", 10)
        for s in S2:
            m.poly([(s * .02, .3), (s * .1, .22), (s * .19, .14), (s * .215, .32), (s * .19, .52), (s * .1, .43), (s * .02, .37)], .016, "steel", "z", (0, 0, 0), .006); m.poly([(s * .02, .31), (s * .09, .27), (s * .12, .335), (s * .09, .4), (s * .02, .36)], .026, "gold", "z", (0, 0, 0), .005)


def teferi(m):
    person(m, "teferi", lips="#4a2a22", iris="#8cd9ff", hair="#e2e2dc", glow_eyes=True)
    m.mat("robe", "#eceaf0", "cloth", .8); m.mat("blue", "#2c62b2", "cloth", .75); m.mat("dblue", "#193b74", "cloth", .8); m.mat("sand", "#f2d68a", "plain", .4, 0, GLOW)
    m.body(1.0, .305); m.ar = 1.0
    m.torso("blue", 1.0, 0, 1.0, .98); m.leg("dblue", "leather", 1.0, .36, "gold"); m.arm("robe", "blue", 1.0, cuff="gold")
    m.wear("robe", 1.56, .3, .02, 20, .14, fold=.02, folds=8, rows=16, n=45, thick=.012, soft=(1.0, .5), hem="gold", hemw=.018)
    for s in S2:                                          # bands down the front of the robe
        for part, ys in (("t", (1.55, 1.0)), ("s", (1.02, .32))):
            m.chain(("pelvis", "spine", "chest"), .08) if part == "t" else m.skirt(1.0, .5)
            f = lambda y: .02 * (1.56 - y) / 1.26 * math.sin(math.radians(20) * 8)
            m.sheet([[m.wrap(y, s * a, .029 + f(y), .14) for a in (19, 24, 29)] for y in np.linspace(*ys, 12)], "blue", .007); m.tube([m.wrap(y, s * 30, .033 + f(y), .14) for y in np.linspace(*ys, 12)], .0035, "gold", 5)
    for n, s in (("R", -1), ("L", 1)):                    # wide sleeves
        m.chain(("arm" + n, "fore" + n, "hand" + n), .05); x = m.x
        m.sheet([[(s * (x + .09 + .04 * t) + (.058 + .035 * t) * cos(a), 1.23 - .19 * t - .04 * t * max(0, -sin(a)), (.058 + .035 * t) * sin(a) + .03 * t) for a in range(0, 361, 24)] for t in np.linspace(-.1, 1, 6)], "robe", .008); m.tube([(s * (x + .13) + .094 * cos(a), 1.04 - .04 * max(0, -sin(a)), .094 * sin(a) + .03) for a in range(0, 361, 24)], .006, "gold", 6)
    m.belt("blue", 1.08, .08, .032); m.bone("spine"); p = m.wrap(1.08, 0, .045); m.lathe(p, [(0, .012), (.03, .01), (.038, 0)], "gold", 18, "z"); m.lathe(p, [(0, .016), (.018, .014), (.02, .01)], "glow", 14, "z"); team_marks(m)
    m.sheet([[((.095 + .13 * t) * sin(a) * (1.1 - .1 * t), 1.59 - .1 * t ** 1.5, (.085 + .07 * t) * cos(a) - .012) for a in range(0, 361, 12)] for t in np.linspace(0, 1, 7)], "blue", .013); m.chain(("chest", "head"), .05); m.tube([(.225 * sin(a), 1.49, .155 * cos(a) - .012) for a in range(0, 361, 12)], .006, "gold", 6)
    # the wheel of hours on the back
    m.bone("wheel", "chest", (0, 1.52, -.24)); c = (0, 1.52, -.24)
    for r0, w, mat in ((.27, .011, "gold"), (.215, .006, "sand"), (.09, .008, "gold")):
        m.tube([(c[0] + r0 * cos(a), c[1] + r0 * sin(a), c[2]) for a in range(0, 361, 10)], w, mat, 7)
    for k in range(12):
        a = k * 30; r0, r1 = (.225, .32) if k % 3 == 0 else (.24, .295); m.tube([(c[0] + r0 * cos(a), c[1] + r0 * sin(a), c[2]), (c[0] + r1 * cos(a), c[1] + r1 * sin(a), c[2])], [.009, .003], "gold", 6)
        if k % 3 == 0:
            m.tube([(c[0] + .09 * cos(a), c[1] + .09 * sin(a), c[2]), (c[0] + .27 * cos(a), c[1] + .27 * sin(a), c[2])], .006, "gold", 6)
    m.ball(c, .035, "glow", 14, 10); m.bone("chest"); m.tube([(0, 1.5, -.12), (0, 1.52, -.23)], .02, "gold", 8)
    m.head(jaw=1.06, nose=1.12, cheek=1.05, chin=1.1, lip=1.35, brows=1.1, neck=1.05, beard="hair", age=.3, brow="hair")
    m.bone("head"); C = m.C
    for s in S2:
        m.tube([(s * .003, C[1] - .05, m.face(0, -.05) + .002), (s * .02, C[1] - .053, m.face(s * .02, -.053) + .003), (s * .033, C[1] - .072, m.face(s * .033, -.072) + .002)], [.004, .0055, .003], "hair", 6)
        m.tube([(s * .079, C[1] - .035, C[2] - .006), (s * .081, C[1] - .05, C[2] - .006)], .004, "gold", 6)


def sorin(m):
    person(m, "sorin", lips="#8a5a58", iris="#ff4030", hair="#dedee6", brow="#a8a8b4", glow_eyes=True)
    m.mat("coat", "#1a161b", "leather", .48); m.mat("red", "#8c1016", "cloth", .7); m.mat("silver", "#c4c4d0", "plain", .24, 1); m.mat("vest", "#4a1015", "cloth", .65); m.mat("pants", "#17141a", "cloth", .8)
    m.body(1.0, .305); m.ar = 1.0
    m.torso("vest", 1.02, 0, .96, .95); m.leg("pants", "coat", 1.0, .54, "silver", knee="silver"); m.arm("coat", "coat", 1.0, glove="dleather", cuff="silver")
    m.wear("coat", 1.56, 1.02, .022, 26, thick=.013, dip=.02); m.wear("coat", 1.05, .22, .026, 36, .2, fold=.022, folds=7, rows=14, n=41, soft=(1.0, .5), hem="silver", hemw=.012); m.wear("red", 1.04, .24, .015, 38, .2, fold=.022, folds=7, rows=14, n=41, soft=(1.0, .5), thick=.004)
    for s in S2:
        m.chain(("pelvis", "spine", "chest"), .08)
        m.sheet([[m.wrap(y, s * (24 + k * t), .038 - .008 * t) for t in np.linspace(0, 1, 4)] for y, k in ((1.55, 8), (1.47, 26), (1.36, 22), (1.24, 10), (1.12, 2))], "red", .006)
        for y in np.linspace(1.36, 1.08, 6):
            m.ball(m.wrap(y, s * 7, .008), (.008, .008, .005), "silver", 8, 6)
    m.belt("dleather", 1.04, .06, .036, "silver"); team_marks(m)
    m.pauldron("L", "dsteel", "silver", 1.1, 3, "silver"); m.pauldron("R", "coat", "silver", 1.0, 1)
    m.cape("coat", "red", 1.54, .16, .17, .4, -.13, -.33, 6, .024, .1, "team", .05)
    m.head(jaw=.98, nose=1.15, cheek=1.35, chin=1.1, lip=.85, brows=1.25, neck=.95, slant=.16, age=.5)
    m.collar("coat", .16, .115, 58, .06, 1.25, "red"); m.collar("silver", .01, .114, 58, .003)
    m.bone("hair", "head", (0, 1.72, -.09)); m.bone("head"); m.scalp("hair", lambda s: .078 - .02 * s, 1.09, -.09, .006)
    m.chain(("head", "hair"), .07); m.flow("hair", 34, 72, 288, .4, .024, .008, .025, .2, .4, .08); m.flow("hair", 4, 48, 70, .27, .014, .008, .015, 0, .5, .085); m.flow("hair", 4, 290, 312, .27, .014, .008, .015, 0, .5, .085)
    m.bone("chest")
    with m.at((.02, 1.34, -.25), (0, 0, -36)):            # an old sword on the back
        m.tube([(0, -.62, 0), (0, .3, 0)], .033, "dleather", 8, .4); m.box((0, .31, 0), (.07, .04, .035), "silver", .008); m.box((0, .36, 0), (.24, .028, .03), "silver", .009); m.tube([(0, .37, 0), (0, .53, 0)], .014, "red", 8); m.ball((0, .555, 0), .024, "glow", 10, 8)


def karn(m):
    person(m, "karn", iris="#b3e6ff", glow_eyes=True)
    m.mat("silver", "#b4bac8", "plain", .24, 1); m.mat("bright", "#dfe5f0", "plain", .16, 1); m.mat("dark", "#565b68", "ribbed", .4, 1); m.mat("seam", "#2b2e38", "ribbed", .5, .8)
    m.body(1.3, .395); m.ar = 1.3; x = m.x
    m.torso("seam", 1.2, 0, 1.02, 1.05)
    m.chain(("spine", "chest"), .05)
    m.loft([((0, 1.2, .0), .17, .125), ((0, 1.27, .005), .235, .165), ((0, 1.36, .012), .29, .195), ((0, 1.46, .005), .3, .19), ((0, 1.54, -.008), .24, .15), ((0, 1.58, -.01), .13, .1)], "silver", 26, 2.9)
    for s in S2:                                          # chest plates round a lit core
        m.poly([(s * .035, 1.52), (s * .19, 1.5), (s * .25, 1.42), (s * .22, 1.3), (s * .08, 1.265), (s * .1, 1.36), (s * .07, 1.42)], .04, "bright", "z", (0, 0, .192), .012)
        m.box((s * .13, 1.215, .105), (.13, .05, .06), "silver", .014, (0, s * 14, 0)); m.box((s * .12, 1.15, .1), (.11, .05, .05), "silver", .014, (0, s * 14, 0))
    p = (0, 1.375, .222); m.lathe(p, [(.05, -.03), (.066, -.01), (.066, .012), (.05, .02), (.046, .006)], "bright", 24, "z"); m.lathe(p, [(0, .012), (.03, .01), (.047, .002)], "glow", 20, "z")
    m.bone("pelvis"); m.loft([((0, .9, 0), .1, .1), ((0, .97, 0), .2, .135), ((0, 1.06, 0), .205, .14), ((0, 1.1, 0), .16, .12)], "silver", 20, 3); m.box((0, .95, .125), (.13, .15, .05), "bright", .016, taper=1.35)
    for s, n in zip(S2, "RL"):
        th, sh, ft = "thigh" + n, "shin" + n, "foot" + n
        m.chain(("pelvis", th, sh), .04); m.tube([(s * .14, .98, 0), (s * .15, .54, .015), (s * .155, .1, 0)], [.07, .062, .055], "seam", 14)
        m.bone(th); m.loft([((s * .143, .6, .012), .082, .085), ((s * .143, .68, .012), .1, .105), ((s * .14, .82, .006), .112, .12), ((s * .135, .93, 0), .1, .11)], "silver", 18, 2.8); m.box((s * .148, .77, .118), (.09, .2, .03), "bright", .012)
        m.bone(sh); m.loft([((s * .155, .1, 0), .072, .076), ((s * .155, .24, 0), .086, .09), ((s * .153, .4, .0), .104, .108), ((s * .15, .5, .01), .086, .09)], "silver", 18, 2.8); m.loft([((s * .15, .47, .095), .04, .02), ((s * .15, .545, .105), .064, .035), ((s * .15, .62, .085), .045, .018)], "bright", 14, 2.6); m.box((s * .155, .3, .105), (.07, .22, .025), "bright", .01)
        m.bone(ft); m.box((s * .158, .05, .055), (.16, .1, .3), "silver", .025, taper=(.85, .8)); m.box((s * .158, .1, .13), (.12, .05, .12), "bright", .015, (14, 0, 0))
        a, f, h = "arm" + n, "fore" + n, "hand" + n
        m.chain((a, f, h), .03); m.tube([(s * x * .8, 1.5, 0), (s * (x + .09), 1.22, -.01), (s * (x + .13), .98, .03)], [.07, .056, .048], "seam", 14)
        m.bone(a); m.ball((s * (x * .82 + .03), 1.5, 0), (.125, .13, .13), "silver", 20, 14); m.lathe((s * (x * .82 + .05), 1.52, 0), [(.04, .115), (.1, .085), (.135, .03), (.15, -.03), (.142, -.04)], "bright", 22, rot=(0, 0, -s * 30)); m.tube([(s * (x + .02), 1.42, 0), (s * (x + .06), 1.32, -.005), (s * (x + .08), 1.26, -.008)], [.088, .09, .072], "silver", 16)
        m.bone(f); m.tube([(s * (x + .092), 1.2, -.008), (s * (x + .1), 1.15, 0), (s * (x + .116), 1.06, .012), (s * (x + .128), .985, .027)], [.075, .098, .088, .062], "silver", 16); m.tube([(s * (x + .102), 1.14, .002), (s * (x + .104), 1.12, .004)], .106, "bright", 16); m.tube([(s * (x + .12), 1.03, .018), (s * (x + .121), 1.022, .02)], .081, "glow", 16)
        m.hand(n, "silver", 1.5)
        m.ball((s * (x + .09), 1.22, -.01), .066, "dark", 14, 10)
    team_marks(m, False, None)
    m.bone("spine"); m.sheet([[(.23 * sin(a), 1.115 + h, .165 * cos(a)) for a in range(0, 361, 12)] for h in (.03, -.03)], "team", .016)
    m.skirt(1.05, .7, .7); m.sheet([[(-.13 + (u - .5) * .11, 1.11 - .4 * t, .17 + .03 * t + .006 * math.sin(u * 7 + t * 3)) for u in np.linspace(0, 1, 6)] for t in np.linspace(0, 1, 7)], "team", .009)
    for n, s in (("L", 1),):
        m.bone("arm" + n); m.tube([(s * (x + .047), 1.36, -.002), (s * (x + .062), 1.31, -.004)], .097, "team", 16)
    m.chain(("chest", "head"), .03); m.tube([(0, 1.55, -.01), (0, 1.7, 0)], .068, "seam", 14)
    m.bone("head"); C = m.C = np.array([0, 1.795, .012]); y = C[1]
    m.loft([((0, y - .125, .035), .05, .062), ((0, y - .09, .03), .078, .09), ((0, y - .02, .012), .094, .112), ((0, y + .05, .004), .1, .116), ((0, y + .105, -.004), .078, .092), ((0, y + .13, -.008), .03, .04)], "silver", 24, 2.8)
    m.box((0, y + .03, .117), (.15, .028, .032), "bright", .01, (8, 0, 0)); m.box((0, y - .022, .13), (.03, .085, .03), "bright", .009, (-6, 0, 0), .7)
    m.box((0, y - .095, .11), (.1, .045, .035), "bright", .012, (-10, 0, 0), 1.15); m.box((0, y - .068, .116), (.062, .005, .02), "black", 0)
    for s in S2:
        m.box((s * .042, y + .002, .108), (.05, .03, .02), "black", .004); m.box((s * .042, y + .002, .1155), (.032, .011, .012), "iris", .003); m.box((s * .075, y - .05, .075), (.03, .1, .06), "bright", .012, (0, s * 32, s * 6)); m.lathe((s * .098, y - .005, -.005), [(0, .016), (.02, .014), (.03, 0)] if s > 0 else [(.03, 0), (.02, -.014), (0, -.016)], "dark", 16, "x")
    m.box((0, y + .115, 0), (.03, .045, .17), "bright", .012)


def vraska(m):
    person(m, "vraska", lips="#3c5a38", iris="#e6d94d", hair="#46743f", brow="#2f4a2c", glow_eyes=True)
    m.mat("purple", "#4d2452", "leather", .5); m.mat("dpurple", "#2a1430", "cloth", .75); m.mat("brown", "#33281b", "leather", .6); m.mat("scale", "#55834e", "porcelain", .4, 0, HAIR); m.mat("shirt", "#d8cba8", "cloth", .85)
    m.body(.95, .282); m.ar = .9
    m.torso("shirt", .9, .85, .88, 1.0, lambda x, y, z: "skin" if y > 1.47 else None); m.leg("brown", "dleather", .92, .56, "gold"); m.arm("purple", "purple", .9, glove="brown", cuff="gold")
    m.wear("purple", 1.55, 1.0, .02, 30, thick=.012, dip=.05); m.wear("purple", 1.03, .3, .026, 46, .22, fold=.022, folds=7, rows=13, n=41, soft=(1.0, .5), hem="gold", hemw=.016); m.wear("dpurple", 1.02, .32, .015, 48, .22, fold=.022, folds=7, rows=13, n=41, soft=(1.0, .5), thick=.004)
    m.wear("brown", 1.31, 1.06, .012, 0, thick=.01)       # a corset with laces
    for k in range(5):
        y = 1.27 - k * .045; m.chain(("pelvis", "spine", "chest"), .08); m.tube([m.wrap(y, -9, .024), m.wrap(y - .022, 0, .026), m.wrap(y - .045, 9, .024)], .003, "gold", 5); m.tube([m.wrap(y, 9, .024), m.wrap(y - .022, 0, .028), m.wrap(y - .045, -9, .024)], .003, "gold", 5)
    for s in S2:
        m.sheet([[m.wrap(y, s * (30 + k * t), .036 - .008 * t) for t in np.linspace(0, 1, 4)] for y, k in ((1.54, 6), (1.46, 24), (1.36, 20), (1.24, 4))], "gold", .005)
    m.belt("brown", 1.03, .055, .036, "gold"); m.strap("brown", (1.52, 34), (1.08, -52), .034, .034); team_marks(m); m.pauldron("L", "gold", "brown", .95, 2)
    m.collar("purple", .12, .105, 62, .06, 1.2, "dpurple")
    m.head(jaw=.9, nose=.92, cheek=1.35, chin=.95, lip=1.25, eyes=1.12, neck=.84, slant=.2)
    m.bone("head"); C = m.C; m.scalp("scale", lambda s: .078 - .02 * s, 1.07, -.08, .01)
    r = random.Random(11)
    m.bone("hair", "head", (0, 1.8, -.06)); m.chain(("head", "hair"), .08)
    for i in range(30):                                   # living tendrils
        a, e = 40 + 280 * ((i * .618) % 1), r.uniform(12, 72)
        b = np.array([.084 * sin(a) * cos(e), .12 * sin(e), .1 * cos(a) * cos(e) - .012]) + C
        o = np.array([sin(a) * cos(e), sin(e), cos(a) * cos(e) - .15]); side = np.cross(o, (0, 1, 0)); L = r.uniform(.24, .4); ph = r.random() * 6
        pts = [tuple(b + o * (.02 + .13 * math.sin(t * 1.5)) + np.array([0, -1, 0]) * L * t ** 1.6 + side * .035 * math.sin(ph + t * 7) * t + o * .03 * math.sin(ph + t * 5) * t) for t in np.linspace(0, 1, 11)]
        m.tube(pts, [.015, .0165, .016, .015, .014, .0125, .011, .0095, .008, .006, .002], "scale" if i % 3 else "hair", 8)
        if i % 4 == 0:
            m.ball(pts[-2], .0075, "gold", 8, 6)
    m.bone("head"); m.tube([(.093 * sin(a), C[1] + .078 + .012 * max(0, cos(a)) ** 8, .109 * cos(a) + C[2]) for a in range(-110, 111, 11)], .0055, "gold", 7); m.poly([(0, .018), (.011, 0), (0, -.02), (-.011, 0)], .008, "glow", "z", (0, C[1] + .09, C[2] + .114), .002)
    for s in S2:                                          # fine scales along the cheekbones
        for k in range(5):
            u, v = .046 + .006 * k, .012 - .009 * k; m.ball((s * u, C[1] + v, m.face(s * u, v) + .0002), (.0045, .0038, .0018), "scale", 6, 4)


def ral(m):
    person(m, "ral", iris="#7cc8ff", hair="#dcdce8", brow="#5a5a68", glow_eyes=True)
    m.mat("navy", "#2b3163", "cloth", .75); m.mat("dnavy", "#171a38", "cloth", .8); m.mat("brown", "#7a5230", "leather", .6); m.mat("copper", "#c87840", "plain", .28, 1); m.mat("glass", "#4aa8ff", "plain", .06, .2)
    m.body(.98, .298); m.ar = .97
    m.torso("white", .98, 0, .97, .95); m.leg("dnavy", "brown", .98, .5, "brass", knee="brass"); m.arm("navy", "navy", .97, glove="brown", cuff="brass")
    m.wear("navy", 1.555, 1.02, .02, 18, thick=.012); m.wear("navy", 1.04, .5, .024, 34, .15, fold=.014, folds=7, low=.1, hem="brass", hemw=.02)
    for s in S2:
        for k, y in enumerate((1.46, 1.37, 1.28, 1.19)):  # frogging across the coat
            m.chain(("pelvis", "spine", "chest"), .08); m.tube([m.wrap(y, s * a, .036) for a in np.linspace(19, 42 - k * 4, 6)], .0045, "brass", 6); m.ball(m.wrap(y, s * 20, .038), .009, "gold", 8, 6)
    m.belt("brown", 1.05, .065, .034, "brass"); m.strap("brown", (1.52, 28), (1.1, -58), .045, .034); m.strap("brown", (1.52, 152), (1.1, 238), .045, .034); team_marks(m)
    # the storm bottle on the back, wired to a coil on the right arm
    m.bone("chest"); c = (0, 1.34, -.21)
    m.lathe(c, [(0, -.17), (.07, -.17), (.078, -.15), (.078, -.11), (.062, -.1)], "brass", 20); m.lathe(c, [(.06, -.1), (.066, -.05), (.066, .06), (.055, .1), (.035, .12)], "glass", 20); m.lathe(c, [(.036, .11), (.05, .12), (.05, .15), (.03, .165), (.012, .2), (0, .205)], "brass", 20); m.tube([(c[0] + .022 * math.sin(k * 2.1), c[1] - .09 + k * .024, c[2] + .022 * math.cos(k * 3.1)) for k in range(9)], .007, "glow", 6)
    for a in range(0, 360, 90):
        m.tube([(c[0] + .07 * cos(a + 45), c[1] - .11, c[2] + .07 * sin(a + 45)), (c[0] + .074 * cos(a + 45), c[1] + .02, c[2] + .074 * sin(a + 45)), (c[0] + .05 * cos(a + 45), c[1] + .13, c[2] + .05 * sin(a + 45))], .006, "copper", 6)
    m.box((0, 1.34, -.14), (.13, .24, .05), "brown", .015)
    m.chain(("chest", "armR"), .05); m.tube([(-.04, 1.5, -.2), (-.12, 1.6, -.16), (-.2, 1.6, -.08), (-.25, 1.53, -.05)], .011, "copper", 8)
    m.bone("armR"); m.tube([(-.25, 1.5, -.01), (-.29, 1.44, -.005), (-.35, 1.27, -.008)], [.098, .1, .078], "brown", 16)
    for k in range(6):
        t = k / 5; m.tube([(-.268 - .066 * t + (.108 - .02 * t) * cos(a), 1.47 - .17 * t + .022 * cos(a), (.108 - .02 * t) * sin(a) - .005) for a in range(0, 361, 24)], .0085, "copper" if k % 2 else "brass", 7)
    m.bone("foreR"); m.tube([(-.395, 1.14, .0), (-.41, 1.07, .012)], [.078, .068], "glow", 14); m.pauldron("R", "brass", "copper", 1.05, 1); m.bone("armR"); m.tube([(-.3, 1.58, 0), (-.34, 1.68, 0)], [.014, .01], "copper", 8); m.ball((-.348, 1.7, 0), .022, "glow", 12, 8)
    m.collar("navy", .075, .085, 34, .02, 1.1, "white")
    m.head(jaw=1.0, nose=1.05, cheek=1.0, chin=1.1, lip=.85, brows=1.1, neck=.98, beard=None, slant=.08, age=.15)
    m.scalp("hair", lambda s: .066 - .03 * s ** 2, 1.08, -.08, .003)
    r = random.Random(2); C = m.C
    m.bone("head")
    for i in range(52):                                   # hair that stands up by itself
        a, e = r.uniform(0, 360), r.uniform(8, 88); b = np.array([.084 * sin(a) * cos(e), .12 * sin(e), .1 * cos(a) * cos(e) - .008]) + C
        if b[2] > .075 and b[1] < 1.865:
            continue
        d = np.array([.9 * sin(a) * cos(e) + .15, sin(e) + .55, .7 * cos(a) * cos(e) - .1]); d /= np.linalg.norm(d); L = r.uniform(.07, .13) * (.6 + .6 * sin(e))
        m.lock([tuple(b - d * .01), tuple(b + d * L * .5 + (0, .005, 0)), tuple(b + d * L)], r.uniform(.017, .026), "hair", .6)
    for s in S2:
        m.tube([(s * .032, C[1] - .058, m.face(s * .032, -.058) + .001), (s * .012, C[1] - .052, m.face(s * .012, -.052) + .002), (0, C[1] - .05, m.face(0, -.05) + .001)], [.001, .0032, .003], "brow", 6)
    m.tube([(0, C[1] - .092, m.face(0, -.092) + .002), (0, C[1] - .118, m.face(0, -.118) + .003)], [.007, .004], "brow", 7)


def kaya(m):
    person(m, "kaya", lips="#6a3a34", iris="#5a3a22", hair="#241820", brow="#1a1014")
    m.mat("purple", "#5b2f6a", "leather", .5); m.mat("dpurple", "#301a3a", "cloth", .8); m.mat("cream", "#d9d2c4", "cloth", .85); m.mat("ghost", "#b87cff", "plain", .3, 0, GLOW); m.mat("silver", "#c9c6d8", "plain", .25, 1)
    m.body(.94, .278); m.ar = .88
    m.torso("cream", .88, .8, .88, 1.0, lambda x, y, z: "skin" if y > 1.5 and z > 0 else None); m.leg("dpurple", "dleather", .92, .54, "silver", knee="silver"); m.arm("purple", "cream", .88, glove="dleather")
    m.wear("purple", 1.555, 1.12, .018, 30, thick=.012, dip=.04, hem="silver", hemw=.014); m.wear("dpurple", 1.06, .52, .02, 58, .2, fold=.018, folds=7, low=.16, hem="silver", hemw=.014)
    for s in S2:
        m.chain(("pelvis", "spine", "chest"), .08); m.sheet([[m.wrap(y, s * (30 + k * t), .034 - .008 * t) for t in np.linspace(0, 1, 4)] for y, k in ((1.54, 8), (1.47, 26), (1.38, 16), (1.29, 2))], "dpurple", .006)
        m.skirt(1.02, .7)                                 # daggers at both hips
        q = m.wrap(.98, s * 88, .045); m.tube([(q[0], 1.0, q[2]), (q[0] + s * .02, .78, q[2] - .02)], [.024, .012], "dleather", 8, .45); m.tube([(q[0], 1.01, q[2]), (q[0] - s * .006, 1.1, q[2] + .012)], .0115, "silver", 8); m.box((q[0], 1.01, q[2]), (.03, .014, .075), "silver", .004); m.ball((q[0] - s * .007, 1.108, q[2] + .013), .015, "ghost", 8, 6)
    m.belt("dleather", 1.05, .055, .03, "silver"); m.belt("dleather", 1.0, .035, .036, tilt=.18); m.strap("dleather", (1.5, -36), (1.1, 50), .032, .032); team_marks(m); m.pauldron("L", "silver", "dleather", .92, 2)
    m.chain(("foreR", "handR"), .02)                      # the arm that is half ghost
    x = m.x
    for k in range(3):
        m.tube([(-(x + .1 + .03 * t) + (.064 - .02 * t) * math.cos(t * 9 + k * 2.1), 1.2 - .2 * t, .03 * t + (.064 - .02 * t) * math.sin(t * 9 + k * 2.1)) for t in np.linspace(0, 1, 16)], .0042, "ghost", 5)
    m.collar("purple", .06, .088, 48, .025, 1.1, "dpurple")
    m.head(jaw=.94, nose=1.0, cheek=1.15, chin=1.0, lip=1.35, eyes=1.08, neck=.86, slant=.1)
    m.bone("hair", "head", (0, 1.8, -.1)); m.bone("head"); C = m.C; m.scalp("hair", lambda s: .074 - .04 * s ** 2, 1.1, -.085, .014)
    m.chain(("head", "hair"), .06)
    r = random.Random(5)
    for i in range(40):                                   # locks tied back and falling behind
        a = 180 + (i - 19.5) * 6.2; e = r.uniform(0, 50); b = np.array([.088 * sin(a) * cos(e), .125 * sin(e), .108 * cos(a) * cos(e) - .012]) + C; tie = np.array([0, 1.8, -.135]) + (sin(a) * .03, r.uniform(-.02, .03), 0); L = r.uniform(.3, .46); ph = r.random() * 6
        m.tube([tuple(b), tuple((b + tie) / 2 + (sin(a) * .02, .015, -.012))] + [(tie[0] * (1 + 1.6 * t) + .012 * math.sin(ph + 6 * t), tie[1] - L * t ** 1.15, tie[2] - .05 * math.sin(t * 2.2) - .01 * math.cos(ph)) for t in np.linspace(0, 1, 7)], [.0085, .0095, .0095, .01, .0098, .0095, .009, .008, .005], "hair", 6)
    m.tube([(.04 * cos(a), 1.8 + .036 * sin(a), -.135) for a in range(0, 361, 30)], .009, "silver", 7)


ALL = {k: globals()[k] for k in D}
if __name__ == "__main__":
    run(ALL)
