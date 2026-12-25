// Everything short-lived: sparks, flames, smoke, muzzle flashes, bolts, beams, lightning, marks on the
// walls and the few lights that blasts borrow. Sprites and ribbons are two instanced draws; each kind
// of sprite is painted by the shader, so there are no textures.
import * as THREE from 'three';

const { random, sin, cos, PI, min, max } = Math;
const rnd = (a, b) => a + random() * (b - a), _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Color();
// sprite kinds; ADD ones only add light, the others also cover what is behind
export const DOT = 0, STREAK = 1, FLAME = 2, SMOKE = 3, RING = 4, STAR = 5, MOTE = 6;
const COVER = [0, 0, .35, 1, 0, 0, 0];

const HEAD = /* glsl */`
  float h1(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
  float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h1(i), h1(i + vec2(1, 0)), f.x), mix(h1(i + vec2(0, 1)), h1(i + vec2(1, 1)), f.x), f.y); }
  float fbm(vec2 p){ return vn(p) * .55 + vn(p * 2.1 + 3.) * .3 + vn(p * 4.3 + 7.) * .15; }`;

function instanced(max, attrs, material, order) {
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3)); g.setIndex([0, 1, 2, 0, 2, 3]);
  const n = attrs.reduce((s, a) => s + a[1], 0), buf = new THREE.InstancedInterleavedBuffer(new Float32Array(max * n), n, 1);
  buf.setUsage(THREE.DynamicDrawUsage);
  let o = 0;
  for (const [name, k] of attrs) { g.setAttribute(name, new THREE.InterleavedBufferAttribute(buf, k, o)); o += k; }
  g.instanceCount = 0;
  const m = new THREE.Mesh(g, material);
  m.frustumCulled = false; m.renderOrder = order;
  return { mesh: m, a: buf.array, n, max, buf, put(count) { g.instanceCount = count; buf.clearUpdateRanges(); buf.addUpdateRange(0, count * n); buf.needsUpdate = true; } };
}
const premul = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor };

export class Fx {
  constructor(scene, { lights = 2, count = 1600 } = {}) {
    this.root = new THREE.Group(); scene.add(this.root);
    this.P = []; this.now = []; this.beams = []; this.count = count; this.gain = { value: 1 };
    const time = this.time = { value: 0 };
    this.sprites = instanced(4096, [['iPos', 3], ['iSize', 1], ['iCol', 4], ['iDir', 3], ['iKind', 1], ['iAge', 1], ['iSeed', 1]], new THREE.ShaderMaterial({
      ...premul, uniforms: { uT: time, uG: this.gain },
      vertexShader: `attribute vec3 iPos, iDir; attribute float iSize, iKind, iAge, iSeed; attribute vec4 iCol; varying vec2 vP; varying vec4 vC; varying float vK, vA, vS, vN;
        void main(){ vec4 v = viewMatrix * vec4(iPos, 1.); vP = position.xy; vC = iCol; vK = iKind; vA = iAge; vS = iSeed;
          vec3 d = mat3(viewMatrix) * iDir; float l = length(d.xy);
          if (iKind > .5 && iKind < 1.5 && l > 1e-4) { vec2 u = d.xy / l, w = vec2(-u.y, u.x); v.xyz += vec3(w * position.x * iSize, 0.) + d * (position.y * .5 - .5); v.xy += u * position.y * iSize; }
          else { float a = iSeed * 6.283 + (iKind > 1.5 && iKind < 3.5 ? iAge * (iSeed - .5) * 2.5 : 0.); if (iKind > 1.5 && iKind < 2.5) a = (iSeed - .5) * .8; mat2 r = mat2(cos(a), sin(a), -sin(a), cos(a)); v.xy += r * position.xy * iSize; }
          vN = iKind > 2.5 && iKind < 3.5 ? 1. : smoothstep(.25, .5 + iSize * 1.3, -v.z); gl_Position = projectionMatrix * v;
          // a glow or a puff stands in front of the wall it touches instead of being cut by it
          if (iKind < .5 || iKind > 1.5) { vec4 q = projectionMatrix * vec4(v.xyz * (1. - clamp(iSize * .9 / max(-v.z, .01), 0., .6)), 1.); gl_Position.z = q.z / q.w * gl_Position.w; } }`,
      fragmentShader: `varying vec2 vP; varying vec4 vC; varying float vK, vA, vS, vN; uniform float uT, uG;${HEAD}
        void main(){ float r = length(vP), a = 0., cover = 0.; vec3 c = vC.rgb; if (r > 1. && vK != 1.) discard;
          if (vK < .5) { a = pow(max(1. - r, 0.), 2.2); c += vec3(dot(c, vec3(.33))) * pow(max(1. - r * 2.2, 0.), 1.5); }
          else if (vK < 1.5) { a = pow(max(1. - abs(vP.x), 0.), 1.6) * smoothstep(-1., .7, vP.y) * smoothstep(1., .75, vP.y); c += vec3(dot(c, vec3(.33))) * pow(max(1. - abs(vP.x) * 2., 0.), 2.); }
          else if (vK < 2.5) { float n = fbm(vP * 1.7 + vec2(vS * 40., -uT * 1.6 - vA * 2.)); float b = (1. - r) * 1.5 + (n - .5) * 1.5 - vA * 1.1; a = smoothstep(0., .5, b); c = mix(c * vec3(1., .32, .1), c, smoothstep(.1, .9, b)) * (1. + smoothstep(.7, 1.3, b)); cover = .35; }
          else if (vK < 3.5) { float n = fbm(vP * 1.4 + vS * 50. + vA * .4); a = smoothstep(0., .75, (1. - r) * 1.35 + (n - .5) * 1.3 - .15) * .8; c *= .65 + .6 * n; cover = 1.; }
          else if (vK < 4.5) { a = smoothstep(.72, .9, r) * smoothstep(1., .93, r) + .12 * smoothstep(.3, .9, r) * (1. - r) * 8. * .5; }
          else if (vK < 5.5) { vec2 q = abs(vP); float s = max(1. - q.x * 9. - q.y, 0.) + max(1. - q.y * 9. - q.x, 0.); a = clamp(s + pow(max(1. - r * 1.6, 0.), 2.), 0., 1.); c += vec3(dot(c, vec3(.33))) * a; }
          else a = pow(max(1. - r, 0.), 1.5) * .9;
          a *= vC.a * vN; if (vK < 2.5 || vK > 3.5) c *= uG; if (vK > 1.5 && vK < 2.5) cover = .6; if (a < .003) discard; gl_FragColor = vec4(c * a, a * cover); }`,
    }), 20);
    this.ribbons = instanced(700, [['iA', 3], ['iW', 1], ['iB', 3], ['iK', 1], ['iCol', 4]], new THREE.ShaderMaterial({
      ...premul, uniforms: { uT: time, uG: this.gain },
      vertexShader: `attribute vec3 iA, iB; attribute float iW, iK; attribute vec4 iCol; varying vec2 vP; varying vec4 vC; varying float vK, vL;
        void main(){ vec3 d = iB - iA; float l = length(d), t = position.y * .5 + .5; vec3 p = mix(iA, iB, t), u = d / max(l, 1e-4), s = normalize(cross(u, cameraPosition - p)); p += s * position.x * iW + u * (t - .5) * iW * .5; vP = vec2(position.x, t); vC = iCol; vK = iK; vL = l;
          gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.); }`,
      fragmentShader: `varying vec2 vP; varying vec4 vC; varying float vK, vL; uniform float uT, uG;${HEAD}
        void main(){ float x = abs(vP.x), a = pow(max(1. - x, 0.), 2.4), core = pow(max(1. - x * 3.2, 0.), 1.2); vec3 c = vC.rgb;
          if (vK > .5) { float n = vn(vec2(vP.y * vL * 2.2 - uT * 9., x * 2. + uT * 3.)); a *= .55 + .9 * n; core *= .7 + .5 * n; }       // the beam that unmakes: it boils
          c = c * a + (c * .4 + vec3(dot(c, vec3(.33)))) * core * 1.6; a = clamp(a + core, 0., 1.) * vC.a; gl_FragColor = vec4(c * uG * vC.a, 0.); }`,
    }), 21);
    // marks on walls and floors: a scorch that glows at first and cools
    this.marks = instanced(160, [['iPos', 3], ['iSize', 1], ['iN', 3], ['iSeed', 1], ['iCol', 4]], new THREE.ShaderMaterial({
      ...premul, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4, uniforms: { uT: time },
      vertexShader: `attribute vec3 iPos, iN; attribute float iSize, iSeed; attribute vec4 iCol; varying vec2 vP; varying vec4 vC; varying float vS;
        void main(){ vec3 u = normalize(abs(iN.y) > .9 ? cross(iN, vec3(1., 0., 0.)) : cross(iN, vec3(0., 1., 0.))), w = cross(iN, u); float a = iSeed * 6.283; vec2 p = mat2(cos(a), sin(a), -sin(a), cos(a)) * position.xy; vP = position.xy; vC = iCol; vS = iSeed;
          gl_Position = projectionMatrix * viewMatrix * vec4(iPos + iN * .012 + (u * p.x + w * p.y) * iSize, 1.); }`,
      fragmentShader: `varying vec2 vP; varying vec4 vC; varying float vS;${HEAD}
        void main(){ float r = length(vP) + (fbm(vP * 3. + vS * 30.) - .5) * .7, a = smoothstep(1., .2, r); if (a < .01) discard; gl_FragColor = vec4(vC.rgb * pow(max(1. - r * 1.7, 0.), 1.5), a * vC.a * .8); }`,
    }), 5);
    this.marks.at = 0; this.marks.list = [];
    this.root.add(this.marks.mesh, this.sprites.mesh, this.ribbons.mesh);
    this.lights = Array.from({ length: lights }, () => { const l = new THREE.PointLight('#fff', 0, 10, 1.6); l.t = 0; l.life = 1; l.position.set(0, -50, 0); this.root.add(l); return l; });
    this.li = 0;
  }

  dispose() { this.root.removeFromParent(); for (const k of [this.sprites, this.ribbons, this.marks]) { k.mesh.geometry.dispose(); k.mesh.material.dispose(); } }

  // --- the makers ---

  /** o: kind, life, size, grow, vel, g (falls), drag, col, k (brightness), a (opacity), wait */
  add(p, o) {
    if (this.P.length >= this.count) return;
    const c = o.col?.isColor ? o.col : _c.set(o.col || '#fff'), k = o.k ?? 1;
    this.P.push({ x: p.x, y: p.y, z: p.z, vx: o.vel?.x || 0, vy: o.vel?.y || 0, vz: o.vel?.z || 0, t: -(o.wait || 0), life: o.life ?? .4, size: o.size ?? .1, grow: o.grow ?? 0, g: o.g ?? 0, drag: o.drag ?? 0, r: c.r * k, gr: c.g * k, b: c.b * k, a: o.a ?? 1, kind: o.kind ?? DOT, seed: random(), up: o.up });
  }
  /** A sprite for this frame only. */
  sprite(p, size, col, k = 1, kind = DOT, a = 1) { const c = _c.set(col); this.now.push([p.x, p.y, p.z, size, c.r * k, c.g * k, c.b * k, a, kind]); }

  /** Sparks flying out of a point, more along `n` when there is one. */
  sparks(p, n, col, { speed = 6, life = .4, size = .022, g = 12, dir = null, k = 5, spread = 1 } = {}) {
    for (let i = 0; i < n; i++) {
      _a.set(rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)).normalize().multiplyScalar(spread);
      if (dir) _a.addScaledVector(dir, .9);
      _a.multiplyScalar(speed * rnd(.3, 1));
      this.add(p, { kind: STREAK, vel: _a, life: life * rnd(.5, 1.2), size: size * rnd(.7, 1.3), g, drag: 1.5, col, k });
    }
  }
  puff(p, n, { col = '#8a8078', size = .5, life = .9, speed = 1, a = .4, dir = null, grow = 1.4, up = .6 } = {}) {
    for (let i = 0; i < n; i++) { _a.set(rnd(-1, 1), rnd(-.3, 1), rnd(-1, 1)).multiplyScalar(speed); if (dir) _a.addScaledVector(dir, speed * 1.2); _a.y += up; this.add(p, { kind: SMOKE, vel: _a, life: life * rnd(.7, 1.3), size: size * rnd(.6, 1.2), grow, drag: 2.2, col, k: .35, a }); }
  }
  light(p, col, power = 30, range = 10, life = .25) { if (!this.lights.length) return; const l = this.lights[this.li = (this.li + 1) % this.lights.length]; l.position.copy(p); l.color.set(col); l.distance = range; l.power0 = power * .32 * this.gain.value; l.t = l.life = life; }
  mark(p, n, size, col, k = 1, a = .8) {
    const m = this.marks, c = _c.set(col); m.list[m.at] = { p: p.clone(), n: n.clone(), size, r: c.r * k, g: c.g * k, b: c.b * k, a, t: 0, seed: random() }; m.at = (m.at + 1) % m.max;
  }
  beam(a, b, col, { w = .05, life = .12, k = 4, jit = 0, kind = 0, seg = 9 } = {}) { this.beams.push({ a: a.clone(), b: b.clone(), c: new THREE.Color(col).multiplyScalar(k), w, life, t: 0, jit, kind, seg }); }

  /** A bullet, bolt or beam meets a wall. */
  impact(p, n, col, big = 1) {
    this.sparks(p, 5 * big, col, { dir: n, speed: 5 + big, life: .3, k: 6 }); this.add(p, { kind: DOT, size: .16 * big, life: .1, col, k: 5 });
    this.puff(p, 1, { size: .16 * big, dir: n, speed: .7, life: .6, a: .35 }); this.mark(p, n, .07 * big, col, 3);
  }

  /** The two kinds of explosion: a fireball, and an aether bolt bursting. */
  blast(p, w, col, r, n) {
    const up = n || _b.set(0, 1, 0).clone();
    if (w === 'fireball') {
      this.add(p, { kind: DOT, size: r * 1.2, life: .13, col: '#ffb060', k: 2.6 }); this.add(p, { kind: RING, size: r * .3, grow: r * 5.5, life: .3, col: '#ffb060', k: 2.4 });
      for (let i = 0; i < 16; i++) { _a.set(rnd(-1, 1), rnd(-.4, 1), rnd(-1, 1)).normalize().multiplyScalar(rnd(2, 8)); this.add(p, { kind: FLAME, vel: _a, size: rnd(.5, 1.15), grow: 1.4, life: rnd(.3, .62), drag: 4.5, g: -2.5, col: '#ff9a3a', k: 2.3 }); }
      this.puff(p, 9, { size: .8, speed: 2.6, life: 1.5, a: .5, col: '#4a423c', grow: 1.7, up: 1.2 }); this.sparks(p, 34, '#ffa040', { speed: 15, life: .75, size: .03, dir: up, g: 14, k: 9 });
      this.light(p, '#ff9040', 260, r * 5, .42); this.mark(p, up, 1.15, '#ff5a18', 2.4, .95);
    } else {
      this.add(p, { kind: DOT, size: .95, life: .14, col, k: 5 }); this.add(p, { kind: RING, size: .1, grow: 7, life: .18, col, k: 2.5 }); this.sparks(p, 9, col, { speed: 7, life: .3, dir: up, k: 7 });
      if (random() < .5) this.light(p, col, 40, 6, .16); this.mark(p, up, .22, col, 2.6);
    }
  }

  // --- every frame ---

  update(dt, cam) {
    this.time.value += dt;
    const S = this.sprites, a = S.a; let n = 0, k = 0;
    const put = (x, y, z, s, r, g, b, al, dx, dy, dz, kind, age, seed) => { if (n >= S.max) return; const i = n++ * S.n; a[i] = x; a[i + 1] = y; a[i + 2] = z; a[i + 3] = s; a[i + 4] = r; a[i + 5] = g; a[i + 6] = b; a[i + 7] = al; a[i + 8] = dx; a[i + 9] = dy; a[i + 10] = dz; a[i + 11] = kind; a[i + 12] = age; a[i + 13] = seed; };
    // smoke goes first so that light shows over it
    for (let pass = 0; pass < 2; pass++) for (const p of this.P) {
      if ((p.kind === SMOKE) !== (pass === 0)) continue;
      p.t += dt; if (p.t < 0) continue; if (p.t >= p.life) continue;
      const d = max(0, 1 - p.drag * dt); p.vx *= d; p.vy = p.vy * d - p.g * dt; p.vz *= d; p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; p.size += p.grow * dt;
      const u = p.t / p.life, fade = p.kind === SMOKE ? min(1, u * 6) * (1 - u) ** 1.2 : p.kind === FLAME ? 1 - u ** 3 : p.kind === MOTE ? sin(u * PI) : (1 - u) ** 1.5, tail = p.kind === STREAK ? .035 : 0;
      put(p.x, p.y, p.z, p.size * (p.kind === STREAK ? 1 - u * .6 : 1), p.r, p.gr, p.b, p.a * fade, p.vx * tail, p.vy * tail, p.vz * tail, p.kind, u, p.seed);
    }
    for (const p of this.P) if (p.t < p.life) this.P[k++] = p; this.P.length = k;
    for (const s of this.now) put(s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], 0, 0, 0, s[8], 0, (s[0] * 7.3 + this.time.value) % 1); this.now.length = 0;
    S.put(n);
    const R = this.ribbons, r = R.a; n = 0; k = 0;
    const line = (p, q, w, c, al, kind) => { if (n >= R.max) return; const i = n++ * R.n; r[i] = p.x; r[i + 1] = p.y; r[i + 2] = p.z; r[i + 3] = w; r[i + 4] = q.x; r[i + 5] = q.y; r[i + 6] = q.z; r[i + 7] = kind; r[i + 8] = c.r; r[i + 9] = c.g; r[i + 10] = c.b; r[i + 11] = al; };
    for (const b of this.beams) {
      const u = b.t / b.life; b.t += dt; const f = (1 - u) ** 1.4;
      if (!b.jit) line(b.a, b.b, b.w * (b.kind ? .5 + .9 * f : .6 + .4 * f), b.c, f, b.kind);
      else { const P = [b.a]; for (let i = 1; i <= b.seg; i++) { const t = i / b.seg, j = b.jit * sin(t * PI) ** .5; P.push(i === b.seg ? b.b : new THREE.Vector3().lerpVectors(b.a, b.b, t).add(_a.set(rnd(-j, j), rnd(-j, j), rnd(-j, j)))); line(P[i - 1], P[i], b.w * (1 - .4 * t), b.c, f, 0); } }
      if (b.t < b.life) this.beams[k++] = b;
    }
    this.beams.length = k; R.put(n);
    const M = this.marks, m = M.a; n = 0;
    for (const q of M.list) { if (!q || q.t > 14) continue; q.t += dt; const cool = Math.exp(-q.t * 1.6), i = n++ * M.n; m[i] = q.p.x; m[i + 1] = q.p.y; m[i + 2] = q.p.z; m[i + 3] = q.size; m[i + 4] = q.n.x; m[i + 5] = q.n.y; m[i + 6] = q.n.z; m[i + 7] = q.seed; m[i + 8] = q.r * cool; m[i + 9] = q.g * cool; m[i + 10] = q.b * cool; m[i + 11] = q.a * min(1, (14 - q.t) / 4); }
    M.put(n);
    for (const l of this.lights) { l.t = max(0, l.t - dt); l.intensity = l.t > 0 ? l.power0 * (l.t / l.life) ** 1.5 : 0; }
  }
  clear() { this.P.length = this.beams.length = this.marks.list.length = 0; for (const l of this.lights) { l.t = 0; l.intensity = 0; } }
}
