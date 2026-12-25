// What an arena is to the rules: solid boxes and columns to bump into and shoot at, pads, portals,
// pickups, spawn points, deadly pools, and the navigation mesh the bots walk on.
import { Vector3 } from 'three';

const V = a => new Vector3(a[0], a[1], a[2]);
const PAD = 1e-4;

export class Level {
  constructor(d) {
    this.id = d.id;
    this.killY = d.kill_y;
    this.pads = d.pads.map(p => ({ pos: V(p.pos), vel: V(p.vel), target: V(p.target) }));
    this.teles = d.teles.map(t => ({ pos: V(t.pos), dest: V(t.dest), yaw: t.yaw }));
    this.items = d.items.map(i => ({ kind: i.kind, pos: V(i.pos) }));
    this.spawns = d.spawns.map(s => ({ pos: V(s.pos), yaw: s.yaw, team: s.team }));
    this.flags = d.flags.map(V);
    this.portals = d.portals || [];
    this.hazards = d.hazards.map(([a, b]) => ({ lo: V(a), hi: V(b) }));
    this.solids = [];
    for (const b of d.boxes) this.addBox(b.c, b.s, b.b);
    for (const c of d.columns) this.addColumn(c.c, c.r, c.h);
    this.nav = new Nav(d.nav, d.links);
  }

  addBox(c, s, b) {
    const h = [s[0] / 2, s[1] / 2, s[2] / 2], e = [0, 1, 2].map(i => Math.abs(b[0][i]) * h[0] + Math.abs(b[1][i]) * h[1] + Math.abs(b[2][i]) * h[2]);
    this.solids.push({ c, h, b, lo: c.map((v, i) => v - e[i]), hi: c.map((v, i) => v + e[i]), round: false });
  }

  addColumn(base, r, h) {
    this.solids.push({ c: [base[0], base[1] + h / 2, base[2]], r, hh: h / 2, lo: [base[0] - r, base[1], base[2] - r], hi: [base[0] + r, base[1] + h, base[2] + r], round: true });
  }

  /** Solids whose bounds touch the box around p. */
  near(p, r, up, out = []) {
    out.length = 0;
    for (const s of this.solids)
      if (p.x + r > s.lo[0] && p.x - r < s.hi[0] && p.z + r > s.lo[2] && p.z - r < s.hi[2] && p.y + up > s.lo[1] && p.y - r < s.hi[1]) out.push(s);
    return out;
  }

  inHazard(x, y, z) {
    return this.hazards.some(h => x > h.lo.x && x < h.hi.x && y > h.lo.y && y < h.hi.y && z > h.lo.z && z < h.hi.z);
  }

  /** Distance along the unit vector d to the first wall within `max`, or -1. Fills `n` with the surface's direction. */
  ray(o, d, max, n) {
    let best = max, hit = null, ax = 0, sg = 0;
    const ix = 1 / d.x, iy = 1 / d.y, iz = 1 / d.z;
    for (const s of this.solids) {
      let a = (s.lo[0] - o.x) * ix, b = (s.hi[0] - o.x) * ix, t0 = Math.min(a, b), t1 = Math.max(a, b);
      a = (s.lo[1] - o.y) * iy; b = (s.hi[1] - o.y) * iy;
      t0 = Math.max(t0, Math.min(a, b)); t1 = Math.min(t1, Math.max(a, b));
      a = (s.lo[2] - o.z) * iz; b = (s.hi[2] - o.z) * iz;
      t0 = Math.max(t0, Math.min(a, b)); t1 = Math.min(t1, Math.max(a, b));
      if (!(t1 >= Math.max(t0, 0)) || t0 >= best) continue;
      const rx = o.x - s.c[0], ry = o.y - s.c[1], rz = o.z - s.c[2];
      if (s.round) {
        const A = d.x * d.x + d.z * d.z, B = rx * d.x + rz * d.z, C = rx * rx + rz * rz - s.r * s.r, q = B * B - A * C;
        if (q < 0) continue;
        const inside = C < 0;
        let t = A > 1e-9 ? (-B - Math.sqrt(q)) / A : (inside ? 0 : Infinity), axis = 3;
        const y = ry + d.y * t;
        if (t < 0 || Math.abs(y) > s.hh) {                      // the flat ends
          t = (-Math.sign(d.y) * s.hh - ry) * iy; axis = 1;
          const x = rx + d.x * t, z = rz + d.z * t;
          if (!(t >= 0) || x * x + z * z > s.r * s.r) continue;
        }
        if (t < best) { best = t; hit = s; ax = axis; sg = -Math.sign(d.y); }
        continue;
      }
      let lo = -Infinity, hi = Infinity, la = 0, ls = 0;
      for (let k = 0; k < 3; k++) {
        const u = s.b[k], p = rx * u[0] + ry * u[1] + rz * u[2], v = d.x * u[0] + d.y * u[1] + d.z * u[2];
        if (Math.abs(v) < 1e-9) { if (Math.abs(p) > s.h[k]) { lo = 1; hi = 0; break; } continue; }
        const e = -Math.sign(v), n0 = (e * s.h[k] - p) / v, f0 = (-e * s.h[k] - p) / v;
        if (n0 > lo) { lo = n0; la = k; ls = e; }
        if (f0 < hi) hi = f0;
      }
      if (lo > hi || hi < 0 || lo < 0 || lo >= best) continue;
      best = lo; hit = s; ax = la; sg = ls;
    }
    if (!hit) return -1;
    if (n) {
      if (hit.round && ax === 3) n.set(o.x + d.x * best - hit.c[0], 0, o.z + d.z * best - hit.c[2]).normalize();
      else if (hit.round) n.set(0, sg, 0);
      else n.set(...hit.b[ax]).multiplyScalar(sg);
    }
    return best;
  }

  clear(a, b) {
    _d.subVectors(b, a);
    const l = _d.length();
    return l < 1e-6 || this.ray(a, _d.divideScalar(l), l) < 0;
  }
}
const _d = new Vector3();

/** Pushes a ball out of a solid: returns the depth and leaves the direction in out, or 0. */
export function ballVs(s, x, y, z, r, out) {
  const rx = x - s.c[0], ry = y - s.c[1], rz = z - s.c[2];
  if (s.round) {
    const l = Math.hypot(rx, rz), qy = Math.abs(ry) - s.hh, ql = l - s.r;
    if (qy > r || ql > r) return 0;
    const ux = l > 1e-6 ? rx / l : 1, uz = l > 1e-6 ? rz / l : 0, sy = Math.sign(ry) || 1;
    if (ql <= 0 && qy <= 0) {
      if (ql > qy) { out.set(ux, 0, uz); return r - ql; }
      out.set(0, sy, 0); return r - qy;
    }
    const a = Math.max(ql, 0), b = Math.max(qy, 0), m = Math.hypot(a, b);
    if (m >= r - PAD) return 0;
    out.set(ux * a / m, sy * b / m, uz * a / m);
    return r - m;
  }
  const [X, Y, Z] = s.b, h = s.h;
  const a = rx * X[0] + ry * X[1] + rz * X[2], b = rx * Y[0] + ry * Y[1] + rz * Y[2], c = rx * Z[0] + ry * Z[1] + rz * Z[2];
  const qa = Math.abs(a) - h[0], qb = Math.abs(b) - h[1], qc = Math.abs(c) - h[2];
  if (qa > r || qb > r || qc > r) return 0;
  let na = 0, nb = 0, nc = 0, dep;
  if (qa <= 0 && qb <= 0 && qc <= 0) {                          // the middle is inside: shortest way out
    if (qb >= qa && qb >= qc) { nb = Math.sign(b) || 1; dep = r - qb; }
    else if (qa >= qc) { na = Math.sign(a) || 1; dep = r - qa; }
    else { nc = Math.sign(c) || 1; dep = r - qc; }
  } else {
    na = Math.max(qa, 0) * Math.sign(a); nb = Math.max(qb, 0) * Math.sign(b); nc = Math.max(qc, 0) * Math.sign(c);
    const m = Math.hypot(na, nb, nc);
    if (m >= r - PAD) return 0;
    na /= m; nb /= m; nc /= m; dep = r - m;
  }
  out.set(X[0] * na + Y[0] * nb + Z[0] * nc, X[1] * na + Y[1] * nb + Z[1] * nc, X[2] * na + Y[2] * nb + Z[2] * nc);
  return dep;
}

/** Where a ray meets a standing capsule (feet at p), or -1. */
export function rayCapsule(o, d, max, p, r, h) {
  const rx = o.x - p.x, rz = o.z - p.z, A = d.x * d.x + d.z * d.z, B = rx * d.x + rz * d.z, C = rx * rx + rz * rz - r * r;
  let best = Infinity;
  const q = B * B - A * C;
  if (q < 0) return -1;
  if (A > 1e-9) {
    const t = (-B - Math.sqrt(q)) / A, y = o.y + d.y * t - p.y;
    if (t >= 0 && y >= r && y <= h - r) best = t;
  }
  for (const cy of [r, h - r]) {
    const ry = o.y - p.y - cy, b = rx * d.x + ry * d.y + rz * d.z, c = rx * rx + ry * ry + rz * rz - r * r, k = b * b - c;
    if (k >= 0) { const t = -b - Math.sqrt(k); if (t >= 0 && t < best) best = t; }
  }
  return best <= max ? best : -1;
}

// --- the navigation mesh -------------------------------------------------------------------

class Nav {
  constructor(n, links) {
    this.v = n.v.map(V);
    this.p = n.p.map(ix => ({ ix, adj: [], links: [], mid: ix.reduce((a, i) => a.add(this.v[i]), new Vector3()).divideScalar(ix.length) }));
    const edges = new Map();
    this.p.forEach((p, k) => p.ix.forEach((a, i) => {
      const b = p.ix[(i + 1) % p.ix.length], key = a < b ? a * 65536 + b : b * 65536 + a, o = edges.get(key);
      if (o === undefined) edges.set(key, k);
      else { p.adj.push({ to: o, a, b }); this.p[o].adj.push({ to: k, a: b, b: a }); }
    }));
    this.links = 0;
    for (const [a, b] of links) {
      const A = this.closest(V(a)), B = this.closest(V(b));
      if (A.d > 1.5 || B.d > 1.5) continue;
      this.p[A.poly].links.push({ to: B.poly, from: A.p, at: B.p });
      this.links++;
    }
  }

  closest(q) {
    let bd = Infinity, bp = 0;
    const best = new Vector3(), c = new Vector3();
    this.p.forEach((p, k) => {
      this.onPoly(p, q, c);
      const d = c.distanceToSquared(q);
      if (d < bd) { bd = d; bp = k; best.copy(c); }
    });
    return { p: best, poly: bp, d: Math.sqrt(bd) };
  }

  onPoly(p, q, out) {
    const v = this.v, n = p.ix.length;
    let bd = Infinity, inside = true;
    for (let i = 0; i < n; i++) {
      const a = v[p.ix[i]], b = v[p.ix[(i + 1) % n]], ex = b.x - a.x, ez = b.z - a.z, wx = q.x - a.x, wz = q.z - a.z;
      const side = ex * wz - ez * wx;
      if (p.sign === undefined && Math.abs((p.mid.x - a.x) * ez - (p.mid.z - a.z) * ex) > 1e-6) p.sign = Math.sign(ex * (p.mid.z - a.z) - ez * (p.mid.x - a.x));
      if (side * p.sign < 0) inside = false;
      const ey = b.y - a.y, wy = q.y - a.y, t = Math.min(1, Math.max(0, (wx * ex + wy * ey + wz * ez) / (ex * ex + ey * ey + ez * ez || 1)));
      const x = a.x + ex * t, y = a.y + ey * t, z = a.z + ez * t, d = (x - q.x) ** 2 + (y - q.y) ** 2 + (z - q.z) ** 2;
      if (d < bd) { bd = d; out.set(x, y, z); }
    }
    if (inside) {
      if (!p.n) {                                                // the polygon's own plane
        p.n = new Vector3();
        for (let i = 0; i < n; i++) {
          const a = v[p.ix[i]], b = v[p.ix[(i + 1) % n]];
          p.n.x += (a.y - b.y) * (a.z + b.z); p.n.y += (a.z - b.z) * (a.x + b.x); p.n.z += (a.x - b.x) * (a.y + b.y);
        }
        p.n.normalize();
      }
      const y = p.mid.y - (p.n.x * (q.x - p.mid.x) + p.n.z * (q.z - p.mid.z)) / (p.n.y || 1);
      if ((y - q.y) ** 2 < bd) out.set(q.x, y, q.z);
    }
    return out;
  }

  /** A walkable path from a to b: points with y; ones reached through a pad, portal or drop have `link`. */
  path(from, to) {
    const A = this.closest(from), B = this.closest(to), P = this.p, n = P.length;
    if (A.poly === B.poly) return [A.p, B.p];
    const g = new Float32Array(n).fill(Infinity), prev = new Array(n), at = new Array(n), done = new Uint8Array(n), heap = [];
    const push = (k, f) => { let i = heap.push([f, k]) - 1; while (i) { const j = (i - 1) >> 1; if (heap[j][0] <= f) break; [heap[i], heap[j]] = [heap[j], heap[i]]; i = j; } };
    const pop = () => {
      const r = heap[0], e = heap.pop();
      if (heap.length) {
        heap[0] = e;
        for (let i = 0; ;) {
          let c = 2 * i + 1;
          if (c >= heap.length) break;
          if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++;
          if (heap[c][0] >= heap[i][0]) break;
          [heap[i], heap[c]] = [heap[c], heap[i]]; i = c;
        }
      }
      return r[1];
    };
    g[A.poly] = 0; at[A.poly] = A.p;
    push(A.poly, 0);
    let end = -1, near = A.poly, nd = A.p.distanceTo(B.p);
    const c = new Vector3();
    while (heap.length) {
      const k = pop();
      if (done[k]) continue;
      done[k] = 1;
      if (k === B.poly) { end = k; break; }
      const h = at[k].distanceTo(B.p);
      if (h < nd) { nd = h; near = k; }
      for (const e of P[k].adj) {
        if (done[e.to]) continue;
        segPoint(at[k], this.v[e.a], this.v[e.b], c);
        const d = g[k] + c.distanceTo(at[k]);
        if (d < g[e.to] - 1e-4) { g[e.to] = d; at[e.to] = c.clone(); prev[e.to] = { k, e }; push(e.to, d + c.distanceTo(B.p)); }
      }
      for (const l of P[k].links) {
        if (done[l.to]) continue;
        const d = g[k] + at[k].distanceTo(l.from) + 2 + l.from.distanceTo(l.at) * .4;
        if (d < g[l.to] - 1e-4) { g[l.to] = d; at[l.to] = l.at; prev[l.to] = { k, l }; push(l.to, d + l.at.distanceTo(B.p)); }
      }
    }
    let goal = B.p;
    if (end < 0) { end = near; goal = at[near]; }
    const steps = [];
    for (let k = end; prev[k]; k = prev[k].k) steps.unshift(prev[k]);
    // straighten each stretch between links
    const out = [A.p];
    let start = A.p, portals = [];
    for (const s of steps) {
      if (s.e) { portals.push([P[s.k].mid, this.v[s.e.a], this.v[s.e.b]]); continue; }
      this.funnel(start, s.l.from, portals, out);
      const q = s.l.at.clone(); q.link = true;
      out.push(q); start = s.l.at; portals = [];
    }
    this.funnel(start, goal, portals, out);
    return out;
  }

  funnel(start, goal, portals, out) {
    const area = (a, b, c) => (b.x - a.x) * (c.z - a.z) - (b.z - a.z) * (c.x - a.x);
    const L = [], R = [];
    for (const [m, a, b] of portals) {                           // seen from inside its polygon, b lies left or right of a
      const left = area(m, a, b) > 0;
      L.push(left ? b : a); R.push(left ? a : b);
    }
    L.push(goal); R.push(goal);
    let apex = start, l = start, r = start, li = 0, ri = 0;
    for (let i = 0, guard = 0; i < L.length && guard < 4000; i++, guard++) {
      if (area(apex, r, R[i]) >= 0) {
        if (r === apex || area(apex, l, R[i]) < 0) { r = R[i]; ri = i; }
        else { out.push(l); apex = r = l; i = ri = li; continue; }
      }
      if (area(apex, l, L[i]) <= 0) {
        if (l === apex || area(apex, r, L[i]) > 0) { l = L[i]; li = i; }
        else { out.push(r); apex = l = r; i = li = ri; continue; }
      }
    }
    if (out[out.length - 1] !== goal) out.push(goal);
  }
}

function segPoint(p, a, b, out) {
  const ex = b.x - a.x, ey = b.y - a.y, ez = b.z - a.z;
  const t = Math.min(1, Math.max(0, ((p.x - a.x) * ex + (p.y - a.y) * ey + (p.z - a.z) * ez) / (ex * ex + ey * ey + ez * ez || 1)));
  return out.set(a.x + ex * t, a.y + ey * t, a.z + ez * t);
}
