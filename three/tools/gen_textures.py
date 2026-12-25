#!/usr/bin/env python3
"""Paints the arenas' tileable surfaces: python3 tools/gen_textures.py [name ...]  (needs numpy, scipy, Pillow)

Each surface starts as a height field; normals, hollows and roughness come from it. Per surface:
  <name>_a.webp  colour
  <name>_n.webp  normal x, normal y, roughness
  <name>_m.webp  metalness, glow (only where they vary)
tools/blender/arenas.py says how many metres one picture covers and which arena uses which.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as nd
from scipy.spatial import cKDTree

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../public/assets/textures/")
N = 1024
Y, X = np.mgrid[0:N, 0:N] / N
FY, FX = np.fft.fftfreq(N, 1 / N)[:, None], np.fft.fftfreq(N, 1 / N)[None]


def noise(freq, octaves=4, gain=.5, seed=0, stretch=(1, 1)):
    """Tileable smooth noise, about -1..1."""
    f = np.hypot(FY / stretch[1], FX / stretch[0])
    amp = np.zeros_like(f)
    for o in range(octaves):
        c = freq * 2 ** o
        amp += gain ** o * np.exp(-((f - c) / (c * .45 + .5)) ** 2) / c
    amp[0, 0] = 0
    z = np.fft.ifft2(np.fft.fft2(np.random.RandomState(seed).standard_normal((N, N))) * amp).real
    return z / (np.abs(z).max() * .75)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cells(gx, gy, seed=0, jitter=.9, warp=0):
    """Tileable Voronoi: distance to nearest and second nearest, and the nearest cell's number."""
    r = np.random.RandomState(seed)
    px = (np.arange(gx)[None] + .5 + (r.rand(gy, gx) - .5) * jitter) / gx
    py = (np.arange(gy)[:, None] + .5 + (r.rand(gy, gx) - .5) * jitter) / gy
    P = np.stack([px.ravel(), py.ravel()], 1)
    A = np.concatenate([P + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    x, y = X, Y
    if warp:
        x, y = X + noise(6, 3, seed=seed + 50) * warp, Y + noise(6, 3, seed=seed + 51) * warp
    d, k = cKDTree(A).query(np.stack([x.ravel(), y.ravel()], 1), 2)
    return d[:, 0].reshape(N, N), d[:, 1].reshape(N, N), (k[:, 0] % len(P)).reshape(N, N)


def rnd(ids, lo, hi, seed):
    return (np.random.RandomState(seed).rand(ids.max() + 1) * (hi - lo) + lo)[ids]


def bricks(rows, cols, gap, seed, shift=.5, vary=.0, round_=1.0):
    """Courses of blocks: height 0..1 (bevelled), block number, position inside, pixels to the edge."""
    r = np.random.RandomState(seed)
    row = np.floor(Y * rows).astype(int)
    u = X * cols + (row % 2) * shift + r.rand(rows)[row] * vary
    col = np.floor(u).astype(int) % cols
    fu, fv = u % 1, Y * rows % 1
    ex, ey = np.minimum(fu, 1 - fu) / cols * N, np.minimum(fv, 1 - fv) / rows * N
    e = np.minimum(ex, ey) + noise(24, 4, seed=seed + 5) * gap * .5 * round_
    return smooth(gap * .4, gap * 2, e), row * cols + col, fu, fv, e


def draw(fn, blur=0, S=2):
    """A picture 0..1 drawn with PIL at double size; fn(draw, size)."""
    im = Image.new("L", (N * S, N * S), 0)
    fn(ImageDraw.Draw(im), N * S)
    im = im.resize((N, N), Image.BOX)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(im, np.float32) / 255


def mix(a, b, t):
    t = t[..., None] if np.ndim(t) == 2 else t
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


fine = lambda: noise(90, 3, .7, 1)
mid = lambda: noise(18, 5, .6, 2)
big = lambda: noise(3, 4, .55, 3)


def out(name, h, col, strength, rough, metal=None, glow=None, k=2.0, r=10, q=86):
    """h height (about 0..1), col sRGB 0..1, rough 0..1."""
    hol = np.clip(1 + (h - nd.gaussian_filter(h, r, mode="wrap")) * k, .3, 1.3) * np.clip(1 + (h - nd.gaussian_filter(h, 3, mode="wrap")) * k, .5, 1.2)
    a = np.clip(col * hol[..., None], 0, 1)
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength * N / 256
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength * N / 256
    n = np.stack([-gx, gy, np.ones_like(h)], 2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    rough = np.clip(np.broadcast_to(rough, (N, N)) + (1 - np.clip(hol, 0, 1)) * .25, .04, 1)
    save(name + "_a", a, q)
    save(name + "_n", np.stack([n[..., 0] * .5 + .5, n[..., 1] * .5 + .5, rough], 2), 88)
    if metal is not None or glow is not None:
        z = np.zeros((N, N))
        m = np.stack([np.broadcast_to(z if metal is None else metal, (N, N)), np.broadcast_to(z if glow is None else glow, (N, N)), z], 2)
        save(name + "_m", m[::2, ::2], 80)


def save(name, a, q):
    Image.fromarray((np.clip(a, 0, 1) * 255).round().astype(np.uint8)).save(OUT + name + ".webp", quality=q, method=4)


# --- the surfaces -------------------------------------------------------------------------------

def brassplate():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 2, 3, 11, .5, 0, .1)
    # rivets round each plate and an engraved ring in every second one
    ux, uy = fu * .5, fv * .25
    rim = np.minimum(np.minimum(ux, .5 - ux), np.minimum(uy, .25 - uy))
    inset = smooth(.016, .02, rim) * .28
    gx = np.abs((ux * 16) % 1 - .5) / 16
    gy = np.abs((uy * 16) % 1 - .5) / 16
    rv = np.where(np.minimum(uy, .25 - uy) < np.minimum(ux, .5 - ux), np.hypot(gx, np.minimum(uy, .25 - uy) - .009), np.hypot(gy, np.minimum(ux, .5 - ux) - .009))
    rivet = np.sqrt(np.clip(1 - (rv / .0052) ** 2, 0, 1))
    d = np.hypot(ux - .25, uy - .125)
    ring = (np.abs(d - .085) < .0035) | (np.abs(d - .068) < .002)
    a = np.arctan2(uy - .125, ux - .25)
    petal = np.abs(d - .035 * (1 + .55 * np.cos(a * 6))) < .0022
    scroll = np.abs(np.abs(uy - .125) - .05 * np.abs(np.sin(ux * 12.566 * 2))) < .0022
    eng = np.where(k % 2 == 0, ring | petal, scroll & (rim > .022))
    eng = nd.gaussian_filter(eng.astype(float), 1.1)
    scr = np.clip(noise(40, 3, .8, 12, (6, .15)), 0, 1) * .5 + np.clip(noise(40, 3, .8, 13, (.15, 6)), 0, 1) * .5
    H = h * (.7 + rnd(k, 0, .06, 3)) - inset * .2 + rivet * .35 - eng * .16 + m * .012 - scr * .02
    pat = smooth(.1, .9, b * .5 + m * .5 + (1 - h) * .9 + eng * .5)
    col = mix((.80, .58, .29), (.46, .33, .19), pat) * (rnd(k, .88, 1.08, 4) + f * .03 + m * .05 + scr * .14)[..., None]
    col = mix(col, (.30, .42, .35), smooth(.75, 1.15, pat + m * .3) * .5)
    out("brassplate", H, col, 5, .34 + pat * .24 + f * .03 - rivet * .08 - scr * .05, 1 - .5 * smooth(.8, 1.2, pat))


def inlayfloor():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 4, 2.5, 21, 0, 0, .2)
    cx, cy = fu - .5, fv - .5
    d, a = np.hypot(cx, cy), np.arctan2(cy, cx)
    edge = np.minimum(np.minimum(fu, 1 - fu), np.minimum(fv, 1 - fv))
    star = np.abs(d - .27 - .035 * np.cos(a * 8)) < .012
    ringed = (np.abs(d - .38) < .012) | star | ((np.abs(cx) < .009) & (d > .38)) | ((np.abs(cy) < .009) & (d > .38))
    line = np.abs(edge - .07) < .012
    cog = (k % 4 + k // 4) % 2 == 0
    br = nd.gaussian_filter(np.where(cog, ringed, line).astype(float), .8)
    stone = mix((.52, .42, .33), (.66, .55, .43), smooth(-.6, .8, b * .4 + m * .6)) * (np.where(cog, .92, 1.08) * rnd(k, .92, 1.06, 5) + f * .05)[..., None]
    crack = (1 - smooth(0, .0022, np.abs(noise(5, 4, .6, 25)))) * (noise(3, 2, seed=26) > .25)
    H = h * .7 + br * .06 + m * .04 + f * .02 - crack * .12
    out("inlayfloor", H, mix(stone * (1 - crack * .4)[..., None], (.80, .60, .30), br), 4, .62 * (1 - br) + .32 * br + m * .06, br)


def ashlar(name, seed, cols, tint, spread, stain, rows=6, n=3, rough=.8, moss=None):
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(rows, n, 6, seed, .5, .35)
    chip = np.clip(noise(12, 4, .6, seed + 9) - .5, 0, 1) * smooth(40, 6, e)
    H = h * (.75 + rnd(k, -.1, .1, seed + 1)) + m * .07 + f * .03 - chip * .7
    streak = smooth(.0, 1, noise(7, 4, .6, seed + 3, (3, .22)) * .6 + b * .5)
    col = mix(tint, np.array(tint) * spread, smooth(-.7, .8, m * .6 + b * .4)) * (rnd(k, .82, 1.12, seed + 2) + f * .05 + m * .06)[..., None]
    col = col * np.stack([1 + rnd(k, -.04, .05, 3), np.ones((N, N)), 1 - rnd(k, -.04, .06, 4)], 2) * (1 - streak * stain)[..., None]
    col = mix(np.array(tint) * .45, col, .25 + .75 * h)
    if moss:
        g = smooth(.25, .75, (1 - h) * .5 + b * .6 + m * .45)
        col = mix(col, np.array(moss) * (1 + f * .25)[..., None], g * .85)
        H = H + g * (.08 + f * .05)
    out(name, H, col, 5, rough + m * .06, k=1.8)


def sandblock(): ashlar("sandblock", 31, 3, (.78, .66, .50), .82, .22)
def gothic(): ashlar("gothic", 41, 3, (.56, .55, .56), .74, .42, 5, 3, .82)
def castle(): ashlar("castle", 45, 3, (.70, .66, .57), .82, .3, 7, 4, .85, (.36, .40, .20))


def citybrick():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(18, 7, 4, 51, .5, .1)
    H = h * (.7 + rnd(k, -.14, .14, 52)) + m * .06 + f * .06
    base = np.array([(.50, .33, .29), (.44, .30, .30), (.56, .40, .33), (.36, .28, .30), (.52, .44, .40)])[np.random.RandomState(53).randint(0, 5, k.max() + 1)][k]
    col = base * (rnd(k, .82, 1.15, 54) + f * .07 + m * .06)[..., None]
    soot = smooth(.1, 1, b * .7 + noise(6, 3, seed=55, stretch=(3, .3)) * .5)
    col = mix(np.array([.46, .42, .40]) * (1 + f * .1)[..., None], col, h) * (1 - soot * .4)[..., None]
    out("citybrick", H, col, 5, .84 + m * .05, k=1.8)


def cobble():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(12, 9, 7, 61, .5, .3)
    dome = np.sqrt(np.clip(np.minimum(np.minimum(fu, 1 - fu) * 2.6, np.minimum(fv, 1 - fv) * 2.6), 0, 1))
    H = h * (.35 + .5 * dome + rnd(k, -.1, .1, 62)) + m * .05 + f * .035
    col = mix((.40, .38, .40), (.55, .51, .50), rnd(k, 0, 1, 63)) * (1 + m * .1 + f * .08 + b * .08)[..., None]
    wet = smooth(-.1, .6, b + m * .2 + (1 - h) * .6)
    col = mix(np.array([.20, .18, .17]), col, .15 + .85 * h) * (1 - wet * .32)[..., None]
    out("cobble", H, col, 5.5, .74 - wet * .4 + f * .04, k=1.8)


def marble():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 2, 2.2, 71, .5, 0, .2)
    w = noise(2, 5, .62, 72)
    vein = np.exp(-(np.abs(noise(3, 5, .62, 73) + w * .4 + rnd(k, -.3, .3, 74)) / .035) ** .9)
    soft = np.exp(-(np.abs(noise(2, 4, .6, 75) + rnd(k, -.4, .4, 76)) / .16) ** 1.2)
    H = h * .8 + rnd(k, 0, .03, 77) - vein * .02 + f * .006
    col = np.array([.88, .86, .83]) * (rnd(k, .93, 1.04, 78) + b * .03)[..., None]
    col = mix(col, (.62, .60, .60), np.clip(vein * .55 + soft * .25, 0, 1)) * (.55 + .45 * h)[..., None]
    out("marble", H, col, 3, .28 + vein * .1 + m * .05 + b * .05, k=1.2)


def flagstone():
    f, m, b = fine(), mid(), big()
    d1, d2, k = cells(5, 5, 81, .75, .006)
    h = smooth(.003, .014, d2 - d1 + noise(26, 3, seed=83) * .004)
    crack = (1 - smooth(0, .003, np.abs(noise(6, 4, .6, 84)))) * (rnd(k, 0, 1, 85) > .55)
    H = h * (.7 + rnd(k, -.1, .1, 82)) + m * .07 + b * .06 + f * .03 - crack * .15
    col = mix((.40, .40, .43), (.58, .56, .56), rnd(k, 0, 1, 86)) * (1 + m * .12 + f * .06 + b * .06)[..., None] * (1 - crack * .4)[..., None]
    out("flagstone", H, mix((.20, .19, .19), col, .1 + .9 * h), 5, .62 + m * .1 - b * .08, k=1.8)


def planks():
    f, m, b = fine(), mid(), big()
    cols = 6
    k = np.floor(X * cols).astype(int)
    fu = X * cols % 1
    grain = noise(40, 5, .75, 91, (4, .12)) + .4 * np.sin((X * 70 + noise(4, 3, seed=92, stretch=(1, .25)) * 3) * 6.283)
    e = smooth(0, .035, np.minimum(fu, 1 - fu))
    end = np.random.RandomState(4).rand(cols)[k]
    q = (Y - end) % 1
    joint = smooth(0, .006, np.minimum(q, np.abs(q - .5)))
    k2 = k * 2 + (q > .5)
    nail = np.hypot(np.minimum(np.abs(fu - .2), np.abs(fu - .8)) / cols, np.minimum(np.abs(q - .02), np.abs(q - .52)))
    nl = np.sqrt(np.clip(1 - (nail / .005) ** 2, 0, 1))
    H = e * joint * (.75 + rnd(k2, -.1, .1, 93)) + grain * .06 + nl * .1
    col = mix((.36, .25, .16), (.60, .44, .29), np.clip(.5 + grain * .3 + rnd(k2, -.35, .35, 94) + b * .15, 0, 1)) * (.45 + .55 * e * joint)[..., None]
    out("planks", H, mix(col, (.22, .20, .19), nl), 4, .7 + grain * .06 - nl * .2, nl * .8, k=1.6)


def slate():
    f, m, b = fine(), mid(), big()
    rows, cols = 12, 8
    row = np.floor(Y * rows).astype(int)
    u = X * cols + (row % 2) * .5 + np.random.RandomState(3).rand(rows)[row] * .2
    fu, fv = u % 1, Y * rows % 1
    k = row * cols + np.floor(u).astype(int) % cols
    lip = 1 - .16 * (np.abs(fu - .5) * 2) ** 4 + rnd(k, -.06, .03, 8)
    on, gap = smooth(0, .05, lip - fv), smooth(0, .05, np.minimum(fu, 1 - fu))
    H = on * (.3 + .6 * fv / lip) * (.4 + .6 * gap) + rnd(k, 0, .1, 9) + m * .05 + f * .03
    col = mix((.30, .31, .37), (.46, .44, .50), rnd(k, 0, 1, 7)) * (1 + m * .12)[..., None] * (.4 + .6 * on * gap)[..., None]
    out("slate", H, col, 6, .55 + m * .1, k=1.4)


def strokes(seed, count, length, lo, hi, base, up=.9, width=1.6):
    """Thousands of short strokes, wrapped round the edges: grass, needles."""
    S, r = 2, np.random.RandomState(seed)
    im, hm = Image.new("RGB", (N * S, N * S), tuple(int(c * 255) for c in base)), Image.new("L", (N * S, N * S), 30)
    d, e = ImageDraw.Draw(im), ImageDraw.Draw(hm)
    M = N * S
    for i in range(count):
        x, y = r.rand(2) * M
        a, l = -1.57 + r.normal(0, up), length * S * r.uniform(.6, 1.3)
        t = np.clip(i / count * .7 + r.rand() * .3, 0, 1)
        c = tuple(int(np.clip(255 * v, 0, 255)) for v in (np.array(lo) * (1 - t) + np.array(hi) * t) * r.uniform(.82, 1.15))
        x2, y2 = x + np.cos(a) * l, y + np.sin(a) * l
        for ox in ((0,) if 80 < x < M - 80 else (0, -M, M)):
            for oy in ((0,) if 80 < y < M - 80 else (0, -M, M)):
                d.line([(x + ox, y + oy), (x2 + ox, y2 + oy)], fill=c, width=int(S * width))
                e.line([(x + ox, y + oy), (x2 + ox, y2 + oy)], fill=int(60 + 180 * t), width=int(S * width))
    f = lambda q: np.asarray(q.resize((N, N), Image.BOX), float) / 255
    return f(im), f(hm)


def grass():
    m, b = mid(), big()
    c, h = strokes(1, 42000, 26, (.17, .25, .07), (.46, .56, .20), (.12, .17, .06))
    dry = smooth(.1, .9, b * .7 + m * .4)
    c = c * mix((1, 1, 1), (1.25, 1.0, .8), dry * .6) * (1 + m * .08)[..., None]
    out("grass", h * .8 + m * .08, c, 2.2, .88, k=1.0, q=82)


def cliff():
    f, m, b = fine(), mid(), big()
    a = noise(4, 6, .55, 101, (2.2, .7))
    ridge = 1 - np.abs(a)
    d1, d2, k = cells(7, 11, 102, 1, .03)
    facet = rnd(k, -.5, .5, 103) * (X * 7 % 1) + rnd(k, -.5, .5, 104) * (Y * 11 % 1) + rnd(k, 0, .5, 105)
    H = ridge ** 2 * .45 + facet * .35 + smooth(0, .02, d2 - d1) * .15 + m * .12 + f * .05
    col = mix((.38, .34, .30), (.62, .56, .48), np.clip(H * .9 + b * .15, 0, 1)) * (1 + f * .07 + rnd(k, -.08, .08, 106))[..., None]
    out("cliff", H, col, 5, .9, k=1.5, r=16)


def ruinblock():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 3, 7, 111, .5, .2)
    # straight carved channels, like the faces of the floating stones
    q = np.random.RandomState(112).randint(0, 4, k.max() + 1)[k]
    x, y = fu - .5, (fv - .5) * .75
    tri = np.maximum(np.abs(x) * .87 + y * .5, -y)
    lines = [np.abs(tri - .17), np.abs(np.abs(x) + np.abs(y) - .24), np.minimum(np.abs(np.abs(x) - .3), np.abs(y)), np.abs(np.maximum(np.abs(x), np.abs(y) * 1.3) - .26)]
    g = np.choose(q, lines)
    eng = smooth(.017, .008, g) * smooth(8, 16, e) + smooth(.017, .008, np.abs(g - .07)) * smooth(8, 16, e) * (q % 2)
    wear = np.clip(noise(6, 4, .6, 113) * 1.4 + .3, 0, 1)
    eng = np.clip(eng * wear, 0, 1)
    chip = np.clip(noise(10, 4, .6, 114) - .4, 0, 1) * smooth(50, 6, e)
    H = h * (.75 + rnd(k, -.1, .1, 115)) + m * .08 + f * .03 - eng * .22 - chip * .7
    col = mix((.60, .55, .45), (.76, .71, .60), smooth(-.6, .7, m * .6 + b * .5)) * (rnd(k, .86, 1.1, 116) + f * .05)[..., None] * (1 - eng * .35)[..., None]
    g2 = smooth(.35, .9, (1 - h) * .6 + b * .7 + m * .3)
    out("ruinblock", H, mix(mix((.34, .30, .24), col, .25 + .75 * h), (.36, .42, .20), g2 * .7), 5, .85, k=1.8)


def phymetal():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(3, 3, 4, 121, .5, 0, .3)
    ang = np.where(k % 2 == 0, fu, fv)
    rib = np.sqrt(np.clip(np.sin(ang * 6.283 * 7) * .5 + .5, 0, 1)) * smooth(26, 40, e)
    vein = np.exp(-(np.abs(noise(5, 4, .6, 123)) / .035)) * smooth(-.1, .5, noise(2, 3, seed=124))
    H = h * .55 + rib * .22 + m * .05 + vein * .12
    oil = smooth(-.1, .5, b * .7 + m * .4 + (1 - h) * .5)
    col = mix((.30, .29, .30), (.09, .08, .085), np.clip(oil + (1 - rib) * .3 * smooth(26, 40, e), 0, 1)) * (1 + f * .08 + rnd(k, -.1, .1, 125))[..., None]
    col = mix(col, (.42, .06, .05), vein * .85)
    out("phymetal", H, col, 5, .5 - oil * .36 + f * .04, (1 - vein) * (1 - oil * .45), vein * .5, k=1.8)


def porcelain():
    f, m, b = fine(), mid(), big()
    d1, d2, k = cells(3, 3, 131, .8, .02)
    c1, c2, ck = cells(16, 16, 132, 1)
    seam = smooth(.0012, .006, d2 - d1)
    hair = (1 - smooth(0, .0018, c2 - c1)) * smooth(-.1, .5, b + m * .5)
    H = seam * .6 + smooth(0, .12, d2 - d1) * .25 - hair * .05 + m * .01
    col = np.array([.90, .87, .80]) * (1 + rnd(k, -.04, .03, 133) + b * .04)[..., None] * (1 - hair * .3)[..., None]
    grime = smooth(.03, .0, d2 - d1 + noise(9, 4, seed=134) * .015)
    col = mix(mix((.10, .07, .07), col, seam), (.38, .16, .12), grime * seam * .45)
    out("porcelain", H, col, 4, .22 + hair * .2 + grime * .3 + b * .04, k=1.2)


def nightmarble():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(2, 2, 3, 141, 0, 0, .2)
    w = noise(2, 5, .62, 142)
    vein = np.exp(-(np.abs(noise(3, 5, .62, 143) + w * .5 + rnd(k, -.3, .3, 144)) / .018) ** .9)
    neb = smooth(-.2, .9, noise(2, 5, .6, 145))
    r = np.random.RandomState(146)
    stars = np.zeros((N, N))
    stars[r.randint(0, N, 420), r.randint(0, N, 420)] = r.rand(420) ** 3 * 60
    for i in range(16):
        stars[r.randint(0, N), r.randint(0, N)] = 260
    stars = np.clip(nd.gaussian_filter(stars, 1.3, mode="wrap") * .9, 0, 1)
    gold = np.clip(vein * .9 + (1 - h) * .9, 0, 1)
    col = mix((.13, .13, .27), (.30, .24, .48), neb) * (1 + m * .12)[..., None]
    col = mix(mix(col, (.82, .64, .32), gold), (.9, .93, 1), stars)
    out("nightmarble", h * .3 + f * .004, col, 2, .2 + gold * .12 + m * .04, gold, stars, k=.6, q=90)


def junglefloor():
    f, m, b = fine(), mid(), big()
    c, h = strokes(5, 26000, 17, (.13, .20, .06), (.34, .46, .15), (.13, .12, .06), 1.6, 2.2)
    S, r = 2, np.random.RandomState(151)
    leaf, lh = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0)), Image.new("L", (N * S, N * S), 0)
    d, e = ImageDraw.Draw(leaf), ImageDraw.Draw(lh)
    M = N * S
    pal = [(120, 82, 40), (150, 110, 48), (84, 96, 38), (98, 62, 34), (72, 110, 42)]
    for i in range(520):
        x, y, a, L = r.rand() * M, r.rand() * M, r.rand() * 6.283, r.uniform(18, 44)
        for ox in (0, -M, M):
            for oy in (0, -M, M):
                if not (-90 < x + ox < M + 90 and -90 < y + oy < M + 90):
                    continue
                pts = [(x + ox + L * (np.cos(a) * u - np.sin(a) * w), y + oy + L * (np.sin(a) * u + np.cos(a) * w)) for s in (1, -1) for u in np.linspace(-1, 1, 9)[::s] for w in (.42 * s * (1 - u * u) ** .7,)]
                d.polygon(pts, fill=(*[int(v * (.8 + .4 * i / 520)) for v in pal[i % 5]], 255))
                e.polygon(pts, fill=int(120 + 100 * i / 520))
                d.line([(x + ox - L * np.cos(a), y + oy - L * np.sin(a)), (x + ox + L * np.cos(a), y + oy + L * np.sin(a))], fill=(50, 40, 22, 255), width=3)
    A = np.asarray(leaf.resize((N, N), Image.BOX), float) / 255
    lh = np.asarray(lh.resize((N, N), Image.BOX), float) / 255
    dirt = smooth(.0, .7, b * .7 + m * .5)
    c = mix(c, np.array([.33, .24, .15]) * (1 + m * .2 + f * .15)[..., None], dirt * .8)
    out("junglefloor", h * .5 * (1 - dirt * .7) + lh * .4 + m * .1, mix(c, A[..., :3], A[..., 3] * .95), 2.4, .85, k=1.1, q=82)


def templeblock():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 2, 7, 161, .5, 0)
    row = np.floor(Y * 4).astype(int)
    # a stepped fret on one course, sun discs on another, plain blocks between
    u, v = (X * 8) % 1, fv
    step = np.floor(np.clip(u * 8, 0, 7.99))
    lev = np.where(step < 4, step, 7 - step) / 4 * .5 + .22
    fret = smooth(.045, .02, np.abs(v - lev)) + smooth(.045, .02, np.abs(v - .86)) + smooth(.045, .02, np.abs(v - .12))
    cx, cy = (X * 4 % 1 - .5) * 1, (fv - .5)
    d, a = np.hypot(cx, cy), np.arctan2(cy, cx)
    sun = smooth(.03, .012, np.abs(d - .17)) + smooth(.03, .012, np.abs(d - .08)) + smooth(.03, .01, np.abs(np.abs((a / 6.283 * 12) % 1 - .5) * d * 1.05)) * (d > .2) * (d < .34)
    eng = np.clip(np.where(row == 1, fret, np.where(row == 3, sun, 0)), 0, 1) * np.clip(noise(5, 4, .6, 163) * 1.2 + .75, 0, 1)
    H = np.where(row % 2 == 1, smooth(3, 10, np.minimum(fv, 1 - fv) / 4 * N), h) * (.72 + rnd(k, -.08, .08, 164)) + m * .08 + f * .03 - eng * .24
    col = mix((.62, .53, .37), (.80, .70, .50), smooth(-.6, .7, m * .5 + b * .5)) * (rnd(k, .88, 1.08, 165) + f * .05)[..., None] * (1 - eng * .35)[..., None]
    g = smooth(.3, .85, (1 - h) * .45 + b * .65 + m * .4 + eng * .15)
    out("templeblock", H + g * .06, mix(col, np.array([.27, .36, .15]) * (1 + f * .25)[..., None], g * .85), 5, .84, k=1.9)


def asphalt():
    f, m, b = fine(), mid(), big()
    d1, d2, k = cells(150, 150, 171, 1)
    grit = rnd(k, 0, 1, 172) * smooth(0, .003, d2 - d1)
    crack = (1 - smooth(0, .0035, np.abs(noise(4, 5, .62, 173)))) * smooth(-.1, .3, noise(2, 3, seed=174))
    puddle = smooth(.12, .32, b + m * .12)
    H = grit * .25 * (1 - puddle) + m * .06 * (1 - puddle) - crack * .25 * (1 - puddle)
    col = mix((.145, .145, .165), (.27, .27, .30), grit * .8) * (1 + m * .15)[..., None] * (1 - crack * .5)[..., None]
    out("asphalt", H, mix(col, col * .55, puddle), 3, .78 * (1 - puddle) + .05 * puddle, k=1)


def concrete():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(2, 3, 2.5, 181, 0, 0, .1)
    hole = np.minimum(np.hypot((np.minimum(fu, 1 - fu) - .16) / 3, (np.minimum(fv, 1 - fv) - .16) / 2), 1)
    ho = smooth(.008, .0055, hole)
    pores = np.clip(noise(60, 2, seed=182) - .62, 0, 1)
    streak = smooth(0, 1, noise(8, 4, .6, 183, (3, .15)) * .7 + b * .4)
    H = h * .6 - ho * .3 + m * .03 - pores * .4
    col = mix((.50, .50, .53), (.62, .61, .62), smooth(-.6, .6, m * .5 + b * .5)) * (rnd(k, .92, 1.06, 184) + f * .04)[..., None] * (1 - streak * .3)[..., None] * (1 - ho * .6)[..., None] * (.55 + .45 * h)[..., None]
    out("concrete", H, col, 4, .74 + m * .06 - streak * .15, k=1.6)


def steelplate():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 2, 3, 191, .5, 0, .1)
    s = 40
    p, q = (X + Y) * s, (X - Y) * s
    cell = (np.floor(p) + np.floor(q)) % 2
    du, dv = p % 1 - .5, q % 1 - .5
    a, c = np.where(cell == 0, du, dv), np.where(cell == 0, dv, du)
    tread = np.clip(1 - (np.abs(a) / .42) ** 3 - (np.abs(c) / .13) ** 2, 0, 1) ** .5
    flat = (k % 4 == 1) | (k % 4 == 2)
    tread = np.where(flat, 0, tread) * smooth(14, 22, e)
    vent = np.where(flat, smooth(.3, .42, np.abs((fv * 9) % 1 - .5)) * smooth(50, 58, e), 0) * (rnd(k, 0, 1, 192) > .5)
    rv = np.hypot(np.minimum(fu, 1 - fu) * .5 - .014, np.minimum(fv, 1 - fv) * .25 - .014)
    bolt = np.sqrt(np.clip(1 - (rv / .006) ** 2, 0, 1))
    scr = np.clip(noise(40, 3, .8, 193, (6, .15)) + noise(40, 3, .8, 194, (.2, 5)), 0, 1)
    H = h * .6 + tread * .13 - vent * .25 + bolt * .25 + m * .01
    rust = smooth(.55, 1.1, b * .5 + m * .5 + (1 - h) * .5)
    col = mix(np.array([.42, .44, .50]) * (rnd(k, .82, 1.1, 195) + tread * .25 + scr * .2 + m * .06)[..., None], (.30, .20, .15), rust * .6) * (1 - vent * .6)[..., None]
    out("steelplate", H, col, 4, .42 + rust * .3 + f * .03 - scr * .06, 1 - rust * .7, k=1.6)


def sand():
    f, m, b = fine(), mid(), big()
    w = np.sin((Y * 16 + noise(3, 3, .5, 201) * .9 + X * 2) * 6.283)
    rip = smooth(-.3, .8, noise(2, 3, seed=202)) * .8 + .2
    H = (w * .5 + .5) ** 1.4 * rip * .5 + m * .12 + b * .2 + f * .05
    peb = smooth(.004, 0, cells(40, 40, 203, 1)[0] - .004) * (rnd(cells(40, 40, 203, 1)[2], 0, 1, 204) > .85)
    col = mix((.70, .55, .35), (.90, .75, .52), np.clip(.45 + w * .16 * rip + m * .25 + b * .15, 0, 1)) * (1 + f * .07)[..., None]
    out("sand", H + peb * .25, mix(col, (.55, .45, .34), peb), 2.2, .93, k=.9)


def hieroglyph():
    f, m, b = fine(), mid(), big()
    h, k, fu, fv, e = bricks(4, 3, 5, 211, .5, .0)
    r = np.random.RandomState(212)

    def signs(d, S):                                     # rows of made-up signs: birds, eyes, reeds, suns, jars, waves
        for row in (1, 3):
            y0, n = (row + .5) * S / 4, 14
            d.line([(0, y0 - S * .098), (S, y0 - S * .098)], fill=255, width=S // 260)
            d.line([(0, y0 + S * .098), (S, y0 + S * .098)], fill=255, width=S // 260)
            for i in range(n):
                x, u, w = (i + .5) * S / n, S * .030, S // 230
                L = lambda *p: d.line([(x + a * u, y0 + c * u) for a, c in p], fill=255, width=w, joint="curve")
                E = lambda a, c, p, q: d.ellipse([x + (a - p) * u, y0 + (c - q) * u, x + (a + p) * u, y0 + (c + q) * u], outline=255, width=w)
                t = r.randint(0, 9)
                if t == 0: E(0, -.8, .5, .5); L((0, -.3), (0, 2)); L((-.8, .5), (.8, .5))
                elif t == 1: E(0, 0, .95, .45); E(0, 0, .25, .25); L((-.9, .2), (-.5, 1.4)); L((.2, .5), (.8, 1.5), (1, 1.1))
                elif t == 2: L((-.6, 2), (-.6, -2)); L((0, 2), (0, -2)); L((.6, 2), (.6, -2)); L((-.9, -1.4), (.9, -1.4))
                elif t == 3: E(0, -1, .75, .75); E(0, -1, .2, .2); [L((-.9 + .6 * j, 0), (-1.1 + .73 * j, 1.8)) for j in range(4)]
                elif t == 4: L((-.9, 1.4), (-.2, -.2), (.1, -1.4), (.6, -1.6), (.9, -1.1), (.5, -.9), (.6, .5), (-.9, 1.4)); L((.1, .6), (.1, 1.9), (.6, 1.9))
                elif t == 5: [L(*[(-1 + j * .33, c + (.3 if j % 2 else -.3)) for j in range(7)]) for c in (-1, 0, 1)]
                elif t == 6: L((-.4, -1.6), (.4, -1.6)); L((-.3, -1.6), (-.3, -.9), (-.8, 0), (-.5, 1.6), (.5, 1.6), (.8, 0), (.3, -.9), (.3, -1.6))
                elif t == 7: L((-1, 1.4), (0, -1.5), (1, 1.4), (-1, 1.4)); L((-.5, .2), (.5, .2))
                else: E(0, -1.1, .55, .7); L((0, -.4), (0, 1.8)); L((-.7, 1.8), (.7, 1.8)); L((-.6, .4), (0, 0), (.6, .4))
    g = draw(signs, 1.0)
    row = np.floor(Y * 4).astype(int)
    eng = g * np.clip(noise(5, 4, .6, 213) * 1.2 + .8, 0, 1)
    paint = (row % 2 == 1) * smooth(.0, .5, noise(4, 4, .6, 214) + .35)
    H = h * (.74 + rnd(k, -.05, .05, 215)) + m * .06 + f * .03 - eng * .25
    col = mix((.74, .62, .44), (.88, .78, .60), smooth(-.6, .7, m * .5 + b * .5)) * (rnd(k, .9, 1.07, 216) + f * .05)[..., None]
    hue = np.array([(.16, .30, .52), (.66, .30, .16), (.16, .30, .52), (.70, .52, .18)])[(np.floor(X * 14).astype(int) % 4)]
    col = mix(col, hue, np.clip(eng * paint, 0, 1) * .8) * (1 - eng * .25)[..., None]
    out("hieroglyph", H, mix(np.array([.45, .36, .24]), col, .25 + .75 * h), 5, .84, k=1.7)


def lava():
    m, b = mid(), big()
    d1, d2, k = cells(6, 6, 221, 1, .05)
    e = d2 - d1 + noise(14, 4, .6, 222) * .02
    crust = smooth(.012, .06, e)
    hot = np.clip(1 - crust * 1.05 + np.clip(m, 0, 1) * .12, 0, 1)
    col = mix((.10, .05, .04), (1, .42, .08), hot)
    col = mix(col, (1, .86, .40), smooth(.75, 1, hot))
    out("lava", crust * (.5 + m * .25), col, 4, .8, None, hot, k=.6)


def cloth():
    m = noise(6, 4, .6, 231, (1.6, .5))
    w = np.maximum(np.sin(X * 120 * 6.283), np.sin(Y * 120 * 6.283))
    out("cloth", w * .08 + m * .2, np.ones((N, N, 3)) * (.82 + .03 * w + m * .08)[..., None], 2, .85, k=.8, q=70)


def plain():
    f, m, b = fine(), mid(), big()
    out("plain", m * .05 + f * .02, np.ones((N, N, 3)) * (.80 + m * .05 + b * .05 + f * .02)[..., None], 2, .6 + m * .08, k=.8, q=70)


def leaves():
    """A clump of oak leaves on a transparent square."""
    S, r = 1024, np.random.RandomState(5)
    im = Image.new("RGBA", (S, S), (70, 98, 36, 0))
    d = ImageDraw.Draw(im)
    for i in range(330):
        a, q = r.rand() * 6.283, np.sqrt(r.rand()) * .40
        x, y = S * (.5 + q * np.cos(a)), S * (.5 + q * np.sin(a))
        t = i / 330
        ang, L = r.rand() * 6.283, S * r.uniform(.045, .075)
        c = np.array([58, 84, 26]) * (1 - t) + np.array([142, 168, 66]) * t
        c = tuple(int(v) for v in np.clip(c * r.uniform(.85, 1.15), 0, 255))
        pts = []
        for s in (1, -1):
            for u in np.linspace(0, 1, 13)[:: s]:
                w = .30 * np.sin(np.pi * u ** .8) * (1 + .32 * np.cos(u * 6.283 * 3.5))
                pts.append((x + L * (np.cos(ang) * (u * 2 - 1) - np.sin(ang) * w * s * 1.5), y + L * (np.sin(ang) * (u * 2 - 1) + np.cos(ang) * w * s * 1.5)))
        d.polygon(pts, fill=(*c, 255))
        d.line([(x - L * np.cos(ang), y - L * np.sin(ang)), (x + L * .9 * np.cos(ang), y + L * .9 * np.sin(ang))], fill=(*[int(v * .8) for v in c], 255), width=3)
    im.resize((512, 512), Image.LANCZOS).save(OUT + "leaf.webp", quality=88)


def tufts():
    """Tufts of grass blades, four side by side, the last one with flowers."""
    S, r = 1024, np.random.RandomState(9)
    im = Image.new("RGBA", (S * 2, S // 2), (96, 122, 44, 0))
    d = ImageDraw.Draw(im)
    for t in range(4):
        cx = S * (t + .5) / 2
        for i in range(34):
            x = cx + r.normal(0, .075) * S
            hgt, lean = S * r.uniform(.2, .46), r.normal(0, .09) * S
            x = np.clip(x, cx - S * .2, cx + S * .2)
            lean = np.clip(x + lean, cx - S * .235, cx + S * .235) - x
            c = np.array([66, 98, 28]) * (1 - i / 34) + np.array([158, 176, 78]) * i / 34
            if t == 2:
                c = c * .6 + np.array([190, 165, 90]) * .4
            q = [(x + lean * u ** 2, S / 2 - hgt * u) for u in np.linspace(0, 1, 9)]
            w = [S * .0085 * (1 - u ** 1.5) for u in np.linspace(0, 1, 9)]
            d.polygon([(a + b, y) for (a, y), b in zip(q, w)] + [(a - b, y) for (a, y), b in reversed(list(zip(q, w)))], fill=(*[int(v) for v in c], 255))
            if t == 3 and i % 4 == 0:
                x, y = q[-1]
                y = max(y, S * .03)
                col = [(236, 232, 214), (232, 196, 74), (196, 92, 96)][i // 4 % 3]
                for a in range(5):
                    p = S * .011
                    ax, ay = x + p * 1.1 * np.cos(a * 1.257), y + p * 1.1 * np.sin(a * 1.257)
                    d.ellipse([ax - p, ay - p, ax + p, ay + p], fill=(*col, 255))
                d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(214, 160, 40, 255))
    im.resize((1024, 256), Image.LANCZOS).save(OUT + "tufts.webp", quality=88)


ALL = {k: v for k, v in list(globals().items()) if callable(v) and getattr(v, "__module__", "") == "__main__" and v.__code__.co_argcount == 0 and k not in ("fine", "mid", "big")}


def run(n):
    ALL[n]()
    return n, [os.path.getsize(OUT + n + s + ".webp") // 1024 for s in ("_a", "_n", "_m") if os.path.exists(OUT + n + s + ".webp")]


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    with Pool(4) as p:
        for n, kb in p.imap_unordered(run, sys.argv[1:] or ALL):
            print(n, kb, "KB", flush=True)
