#!/usr/bin/env python3
"""Paints the game's tileable textures: python3 tools/gen_textures.py

Each layer is a height field plus a brightness/tint picture; normals, hollows and roughness come from
the height. Layers are stacked in one tall picture that becomes a texture array:
  detail_a.webp colour (mid grey = leaves the model's colour alone), detail_n.webp normal x, y, roughness
  ground_a.webp colour, ground_n.webp normal x, y, height (for blending one ground into the next)
plus leaf.webp (a cluster of oak leaves) and grass.webp (blades), both with transparency.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as nd

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../public/assets/textures/")
N = 512
rs = np.random.RandomState(7)
Y, X = np.mgrid[0:N, 0:N] / N


def noise(freq, octaves=4, gain=.5, seed=0, stretch=(1, 1)):
    """Tileable smooth noise, about -1..1."""
    r = np.random.RandomState(seed)
    f = np.hypot(np.fft.fftfreq(N, 1 / N)[:, None] / stretch[1], np.fft.fftfreq(N, 1 / N)[None] / stretch[0])
    amp = np.zeros_like(f)
    for o in range(octaves):
        c = freq * 2 ** o
        amp += gain ** o * np.exp(-((f - c) / (c * .45 + .5)) ** 2) / c
    amp[0, 0] = 0
    z = np.fft.ifft2(np.fft.fft2(r.standard_normal((N, N))) * amp).real
    return z / (np.abs(z).max() * .75)


def cells(n, seed=0, jitter=.9, grid=None):
    """Tileable Voronoi: distance to nearest, to second nearest, and the nearest cell's number."""
    r = np.random.RandomState(seed)
    gx, gy = grid or (n, n)
    px = (np.arange(gx)[None] + .5 + (r.rand(gy, gx) - .5) * jitter) / gx
    py = (np.arange(gy)[:, None] + .5 + (r.rand(gy, gx) - .5) * jitter) / gy
    from scipy.spatial import cKDTree
    P = np.stack([px.ravel(), py.ravel()], 1)
    A = np.concatenate([P + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    d, k = cKDTree(A).query(np.stack([X.ravel(), Y.ravel()], 1), 2)
    return d[:, 0].reshape(N, N), d[:, 1].reshape(N, N), (k[:, 0] % len(P)).reshape(N, N)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def normal(h, strength):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength * N / 256
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength * N / 256
    n = np.stack([-gx, gy, np.ones_like(h)], 2)
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def hollow(h, r=9, k=2.5):
    """Darkens what lies lower than its surroundings."""
    return np.clip(1 + (h - nd.gaussian_filter(h, r, mode="wrap")) * k, .35, 1.25)


def bricks(rows, cols, gap, seed, shift=.5, vary=.0):
    """Courses of blocks: height 0..1, block number, position inside."""
    r = np.random.RandomState(seed)
    row = np.floor(Y * rows).astype(int)
    off = (row % 2) * shift + r.rand(rows)[row] * vary
    u = X * cols + off
    col = np.floor(u).astype(int) % cols
    fu, fv = u % 1, Y * rows % 1
    ex = np.minimum(fu, 1 - fu) / cols * N
    ey = np.minimum(fv, 1 - fv) / rows * N
    e = np.minimum(ex, ey) + noise(24, 3, seed=seed + 5) * gap * .5
    return smooth(gap * .4, gap * 1.6, e), row * cols + col, fu, fv


def layer(h, bright, strength, rough=0.0, tint=None, k=2.0):
    """bright: 1 = the model's own colour."""
    a = np.clip(bright * hollow(h, k=k), 0, 1.9)[..., None] * (np.ones(3) if tint is None else tint)
    n = normal(h, strength)
    return (np.clip((np.clip(a, 0, 2) / 2) ** (1 / 1.0), 0, 1), np.stack([n[..., 0] * .5 + .5, n[..., 1] * .5 + .5, np.clip(.5 + rough, 0, 1) * np.ones((N, N))], 2))


def rnd(ids, lo, hi, seed):
    return (np.random.RandomState(seed).rand(ids.max() + 1) * (hi - lo) + lo)[ids]


def detail_layers():
    fine, mid, big = noise(60, 3, .6, 1), noise(14, 4, .55, 2), noise(3, 4, .55, 3)
    L = {}
    L["plain"] = layer(fine * .02 + mid * .03, 1 + big * .06 + mid * .05, 3, big * .06)
    h, k, _, _ = bricks(8, 4, 5, 11, vary=.3)
    hh = h * (.8 + rnd(k, -.12, .12, 1)) + mid * .06 + fine * .03 - np.clip(noise(20, 3, seed=9) - .55, 0, 1) * h * .5
    warm = np.stack([1 + rnd(k, -.03, .06, 3), np.ones((N, N)), 1 - rnd(k, -.03, .07, 3)], 2)
    L["ashlar"] = layer(hh, (rnd(k, .84, 1.14, 2) + mid * .08) * (.62 + .38 * h) * (1 + big * .08), 5, .06 * mid, warm)
    d1, d2, k = cells(0, 5, .85, (7, 10))
    h = smooth(.004, .03, d2 - d1)
    hh = h * (.6 + rnd(k, 0, .3, 4)) + np.sqrt(np.clip(d2 - d1, 0, .06)) * 1.2 + mid * .08
    L["rubble"] = layer(hh, (rnd(k, .74, 1.2, 5) + mid * .1) * (.5 + .5 * h), 5, .05 * mid, np.stack([1 + rnd(k, -.05, .08, 6), np.ones((N, N)), 1 - rnd(k, -.05, .1, 6)], 2))
    # shingles: each course overlaps the one below, rounded lower edges (v runs up the slope)
    rows, cols = 10, 8
    row = np.floor(Y * rows).astype(int)
    u = X * cols + (row % 2) * .5 + np.random.RandomState(3).rand(rows)[row] * .2
    fu, fv = u % 1, Y * rows % 1                                       # fv = 0 at the top of the picture's course
    k = row * cols + np.floor(u).astype(int) % cols
    lip = 1 - .30 * (np.abs(fu - .5) * 2) ** 3 + rnd(k, -.08, .04, 8)
    on = smooth(0, .05, lip - fv)
    gap = smooth(.0, .06, np.minimum(fu, 1 - fu))
    h = on * (.35 + .65 * fv / lip) * (.35 + .65 * gap) + rnd(k, 0, .1, 9) + mid * .04
    L["shingle"] = layer(h, (rnd(k, .72, 1.22, 7) + mid * .1) * (.5 + .5 * on * gap), 7, .05 * mid, np.stack([1 + rnd(k, -.06, .1, 6), np.ones((N, N)), 1 - rnd(k, -.04, .08, 6)], 2))
    cols = 6
    u = X * cols
    k = np.floor(u).astype(int)
    fu = u % 1
    grain = noise(30, 4, .7, 21, (4, .25)) + .5 * np.sin((X * 60 + noise(4, 2, seed=22, stretch=(1, .3)) * 2) * 6.283)
    e = smooth(0, .05, np.minimum(fu, 1 - fu))
    end = np.random.RandomState(4).rand(cols)[k]
    joint = smooth(.0, .008, np.abs((Y - end + .5) % 1 - .5))
    k2 = k * 2 + ((Y - end) % 1 > .5)
    h = e * joint * (.8 + rnd(k2, -.1, .1, 2)) + grain * .05
    L["planks"] = layer(h, (rnd(k2, .78, 1.2, 12) + grain * .11 + big * .08) * (.5 + .5 * e * joint), 4, .03 * grain)
    h = mid * .12 + fine * .05 + np.clip(big - .35, 0, 1) * -.25
    L["plaster"] = layer(h, 1 + big * .1 + mid * .08, 4, 0, np.stack([np.ones((N, N)), 1 - np.clip(-big, 0, 1) * .04, 1 - np.clip(-big, 0, 1) * .12], 2))
    straw = noise(50, 4, .8, 31, (4, .18))
    fv = Y * 5 % 1
    h = straw * .35 + (fv) * .5 * smooth(0, .06, 1 - fv)
    L["thatch"] = layer(h, 1 + straw * .3 + big * .1 - .25 * smooth(.9, 1, fv), 5)
    d1, d2, k = cells(0, 15, 1, (5, 5))                               # porcelain: fine crackle and faint plates
    c1, c2, ck = cells(0, 16, 1, (14, 14))
    crack = 1 - smooth(.0, .006, d2 - d1 + noise(20, 3, seed=17) * .003)
    hair = (1 - smooth(0, .0035, c2 - c1)) * smooth(-.1, .5, big + mid * .5)
    h = -crack * .5 - hair * .15 + mid * .015
    L["porcelain"] = layer(h, (1 + rnd(k, -.05, .05, 18) + big * .05) * (1 - .5 * crack - .28 * hair), 3, crack * .4 + hair * .2 + big * .04, np.stack([np.ones((N, N)), 1 - hair * .05 - crack * .1, 1 - hair * .12 - crack * .2], 2), k=.8)
    w = np.sin((X * 9 + noise(3, 2, seed=41) * .12) * 6.283)
    seg = np.abs((Y * 4 + .15 * np.sin(X * 9 * 6.283)) % 1 - .5)
    h = np.sqrt(np.clip(w * .5 + .5, 0, 1)) * .7 - (1 - smooth(0, .05, seg)) * .4 + mid * .06
    L["ribbed"] = layer(h, .9 + .28 * w + mid * .12 + big * .1, 5, -.08 * w)
    f = noise(16, 4, .65, 51, (3.2, .3))
    f2 = np.abs(noise(9, 3, .6, 52, (3, .28)))
    h = f * .25 + np.sqrt(f2) * .6
    L["sinew"] = layer(h, .75 + .55 * np.sqrt(f2) + f * .15, 5, -.1 * f, np.stack([1 + f2 * .3, 1 - f2 * .1 + .0 * X, 1 - f2 * .1], 2))
    b = noise(9, 4, .65, 61, (3, .3))
    ridge = np.abs(b)
    h = np.sqrt(ridge) + fine * .06
    L["bark"] = layer(h, .55 + .75 * np.sqrt(ridge) + mid * .1, 6)
    wx, wy = np.sin(X * 64 * 6.283), np.sin(Y * 64 * 6.283)
    h = np.maximum(wx, wy) * .1 + mid * .05 + noise(5, 2, seed=71, stretch=(1.5, .6)) * .25
    L["cloth"] = layer(h, 1 + .05 * wx * wy + noise(5, 2, seed=71, stretch=(1.5, .6)) * .13 + big * .05, 3)
    d1, d2, k = cells(0, 25, 1, (5, 6))
    facet = rnd(k, -.4, .4, 26) * (X * 5 % 1) + rnd(k, -.4, .4, 27) * (Y * 5 % 1)
    h = np.clip(d2 - d1, 0, .05) * 6 + mid * .25 + big * .3 + fine * .08
    L["rock"] = layer(h, 1 + mid * .16 + big * .14 + rnd(k, -.08, .08, 28), 5, .05 * mid)
    d1, d2, k = cells(0, 35, 1, (40, 40))
    h = smooth(0, .012, d2 - d1) * .12 + mid * .08
    L["leather"] = layer(h, 1 + mid * .12 + big * .14, 4, -.1 * big)
    return L


def stack(L, name):
    for i, s in enumerate("an"):
        im = Image.fromarray((np.concatenate([v[i] for v in L.values()]) * 255).round().astype(np.uint8))
        im.save(OUT + f"{name}_{s}.webp", quality=88 if s == "a" else 90, method=4)
    print(name, list(L), [os.path.getsize(OUT + f"{name}_{s}.webp") // 1024 for s in "an"], "KB")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    stack(detail_layers(), "detail")
