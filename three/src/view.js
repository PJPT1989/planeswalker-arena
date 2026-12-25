// The match on screen: fighters, the player's own hands, pickups, flags, pads and portals, shots and
// blasts, the camera, and what is heard where. Match calls the hooks (shot, boom, killed ...); `frame`
// draws everything between two steps of the rules.
import * as THREE from 'three';
import { Actor, actorMaterial, loadActor } from './actors.js';
import { Body, Arms, ease, gear } from './pose.js';
import { shared } from './light.js';
import D, { WEAPONS, ITEMS, WALKERS, isWeapon, teamColor } from './data.js';
import { Fx, FLAME, MOTE, RING, SMOKE, STAR, DOT, STREAK } from './fx.js';

const { PI, sin, cos, min, max, abs, random } = Math, SIZE = .92;
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), _a = V(), _b = V(), _c = V(), _d = V(), _n = V(), DOWN = V(0, -1, 0), UP = V(0, 1, 0);
const KINDS = ['salve', 'elixir', 'shard', 'plate', 'aegis', 'overload', 'haste'];
const FLOOR_SOUND = { foundry: 'metal', plaza: 'stone', cathedral: 'stone', skyruins: 'stone', furnace: 'metal', nyx: 'stone', keeps: 'stone', temples: 'stone', neon: 'stone', necropolis: 'sand' };
const wrap = a => a - PI * 2 * Math.round(a / (PI * 2));

/** Rings on the floor where pickups lie, and the films inside portals. */
const film = (frag, uniforms, extra = {}) => new THREE.ShaderMaterial({ uniforms: { uT: shared.uTime, ...uniforms }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  vertexShader: 'varying vec2 vP; varying vec4 vI; void main(){ vP = position.xy; vec4 p = vec4(position, 1.);\n#ifdef USE_INSTANCING\n vI = vec4(instanceColor, 1.); p = instanceMatrix * p;\n#else\n vI = vec4(1.);\n#endif\n gl_Position = projectionMatrix * modelViewMatrix * p; }', fragmentShader: `varying vec2 vP; varying vec4 vI; uniform float uT; ${frag}`, ...extra });
const ringMat = film('void main(){ float r = length(vP), a = smoothstep(.06, 0., abs(r - .9)) + smoothstep(.95, .2, r) * .16; float s = smoothstep(.02, 0., abs(r - .72)) * step(.5, fract(atan(vP.y, vP.x) * .955 + uT * .1)); gl_FragColor = vec4(vI.rgb * (a + s * .7) * 1.5, 1.); }');
const swirl = col => film(`uniform vec3 uC; float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); } float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
  void main(){ float r = length(vP); if (r > 1.) discard; float a = atan(vP.y, vP.x) + (1. - r) * 3.6 - uT * .9; vec2 q = vec2(cos(a), sin(a)) * r; float f = n(q * 3. + uT * .3) * .6 + n(q * 7. - uT * .5) * .4; float e = pow(r, 5.); vec3 c = uC * (pow(f, 2.2) * 3.2 + e * 1.8) + vec3(dot(uC, vec3(.4))) * pow(max(f - .62, 0.), 2.) * 14.; float m = smoothstep(1., .96, r); gl_FragColor = vec4(c * m, (.55 + .3 * e) * m); }`, { uC: { value: new THREE.Color(col).multiplyScalar(1.4) } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });

/** Everything a match may need, fetched once; walkers when someone plays them. */
let stock;
export const loadStock = () => stock ||= Promise.all([...KINDS, 'flag', 'base', 'pad', 'portal'].map(async k => [k, await loadActor(k)])).then(Object.fromEntries);

export class View {
  constructor({ renderer, scene, camera, post, audio, hud, set }) {
    Object.assign(this, { renderer, scene, camera, post, audio, hud, set });
    this.hands = new THREE.Scene(); this.lens = new THREE.PerspectiveCamera(56, 1, .01, 20);
    this.key = new THREE.DirectionalLight('#fff', 1); this.flash = new THREE.PointLight('#fff', 0, 4, 1.5); this.hands.add(this.key, this.key.target, this.flash);
    this.group = null; this.shake = 0; this.sunny = 1; this.t = 0;
  }

  async attach(match, arena, low) {
    this.detach();
    const m = this.m = match, L = m.level, G = this.group = new THREE.Group(), S = await loadStock();
    this.arena = arena; this.low = low; this.scene.add(G);
    this.fx = new Fx(G, { lights: low ? 0 : 2, count: low ? 500 : 1600 }); this.fx.gain.value = 1 / Math.max(.9, arena.look.exposure);
    this.key.color.set(arena.look.sunCol); this.sunDir = arena.sun.position.clone().normalize(); this.key.position.copy(this.sunDir).multiplyScalar(10);
    this.stuff = actorMaterial();
    this.who = await Promise.all(m.fighters.map(async f => {
      const b = new Body(await loadActor(f.walker)); b.scale.setScalar(SIZE); b.visible = false; b.team = teamColor(f.team); b.f = f; b.steps = 0; b.shown = V(); b.flashT = 0; b.flashCol = new THREE.Color('#ff5030'); b.metal = f.walker === 'karn';
      G.add(b); return b;
    }));
    this.arms = m.me >= 0 && !m.demo ? new Arms(await loadActor(m.player.walker)) : null;
    if (this.arms) { this.arms.team = teamColor(m.player.team); this.hands.add(this.arms); }
    // pickups
    this.items = L.items.map((it, i) => {
      const w = isWeapon(it.kind) && it.kind.slice(2), a = new Actor(w ? gear(w) : S[it.kind], { mat: this.stuff }); a.base = w ? .95 : 0; a.w = w;
      a.scale.setScalar(w ? 1.7 : 1.15); if (w) a.rotation.x = -.28; a.rotation.order = 'YXZ'; a.position.copy(it.pos); a.pop = 1; a.lod(low ? 1 : 0); G.add(a); return a;
    });
    this.rings = new THREE.InstancedMesh(new THREE.PlaneGeometry(2, 2), ringMat, max(1, L.items.length)); this.rings.renderOrder = 4; this.rings.frustumCulled = false;
    L.items.forEach((it, i) => { this.rings.setMatrixAt(i, new THREE.Matrix4().compose(_a.copy(it.pos).setY(it.pos.y + .03), new THREE.Quaternion().setFromAxisAngle(V(1, 0, 0), -PI / 2), V(.85, .85, .85))); this.rings.setColorAt(i, new THREE.Color(this.itemCol(it.kind))); }); G.add(this.rings);
    const put = (k, p, yaw, mat = this.stuff) => { const a = new Actor(S[k], { mat }); a.position.copy(p); a.rotation.y = yaw; G.add(a); return a; };
    for (const p of L.pads) put('pad', p.pos, 0);
    for (const p of m.level.portals || []) { put('portal', _a.set(...p.c), p.face); const d = new THREE.Mesh(new THREE.CircleGeometry(1.12, 40), swirl(p.col)); d.position.set(p.c[0], p.c[1] + 1.35, p.c[2]); d.rotation.y = p.face; d.renderOrder = 6; G.add(d); }
    this.flags = m.flags.map((f, t) => { const mat = actorMaterial(); mat.u.uTeam.value.set(teamColor(t)); put('base', L.flags[t], 0, mat); const a = put('flag', f.pos, 0, mat); a.mat.side = THREE.DoubleSide; return a; });
    this.fires = arena.points.fire || []; this.shots = new Map(); this.watch = Math.floor(random() * m.fighters.length); this.watchT = 0;
    this.zoom = 0; this.dip = 0; this.roll = 0; this.lastY = null; this.stepY = 0; this.lastYaw = 0; this.lastPitch = 0; this.hurtK = 0; this.dead = 0; this.lashT = 0; this.voice = 0;
    this.camera.position.copy(arena.points.view || V(0, 10, 20));
  }

  detach() {
    if (!this.group) return;
    this.fx.dispose(); this.scene.remove(this.group); if (this.arms) this.hands.remove(this.arms);
    this.group.traverse(o => { if (o.isSkinnedMesh) o.skeleton.boneTexture?.dispose(); }); this.arms = null; this.group = null; this.m = null;
  }

  itemCol(k) { return isWeapon(k) ? WEAPONS[k.slice(2)].color : ITEMS[k].color; }
  get me() { return this.arms ? this.m.player : null; }
  mine(f) { return f && f === this.me; }
  hear(name, p, gain) { this.audio.at(name, p, gain); }

  // --- what the match tells ---

  own(name) { if (this.m.demo) return; if (name === 'switch') { this.audio.play('switch', { gain: .5 }); this.lifted = 0; } else if (name === 'land') { this.dip = 1; if (this.arms) this.arms.dip = 1; this.audio.play('land', { gain: .55 }); this.hitFloor(this.m.player); } else if (name === 'jump') this.audio.play(this.sexed('jump', this.m.player), { gain: .4 }); else if (name === 'empty') this.audio.play('empty', { gain: .6 }); }
  sexed(n, f) { const w = f.walker; return `${n}_${w === 'karn' ? 'k' : ['chandra', 'liliana', 'nissa', 'vraska', 'kaya'].includes(w) ? 'f' : 'm'}${1 + Math.floor(random() * 2)}`; }
  hitFloor(f) { this.fx.puff(_a.copy(f.pos).setY(f.pos.y + .08), 3, { size: .22, speed: .8, a: .25, life: .5, up: .1 }); }
  pad(f, pd) { this.hear('pad', pd.pos, this.mine(f) ? 1 : .8); this.fx.add(_a.copy(pd.pos).setY(pd.pos.y + .3), { kind: RING, size: .3, grow: 5, life: .3, col: '#5cecff', k: 2 }); this.fx.sparks(_a, 12, '#8af2ff', { speed: 7, dir: _b.copy(pd.vel).normalize(), g: 2 }); }
  teleport(f, from, to) { for (const p of [from, to]) { _a.copy(p).setY(p.y + 1); this.fx.add(_a, { kind: DOT, size: 1.5, life: .28, col: '#b98cff', k: 3 }); this.fx.add(_a, { kind: RING, size: .3, grow: 5, life: .35, col: '#c9a4ff', k: 2.4 }); this.fx.sparks(_a, 14, '#c9a4ff', { speed: 6, g: 0 }); this.hear('teleport', p, 1); } this.lastY = null; }

  /** Where shots seem to leave from: the hand in view, or the fighter's weapon. */
  muzzle(f, o) {
    if (!this.mine(f)) { const b = this.who[f.id]; return b.visible && b.rack.shown ? b.muzzle(o) : o.copy(f.pos).setY(f.pos.y + 1.4); }
    // the hands have a lens of their own: find the spot in the world that covers the same pixel
    this.arms.muzzle(o); const z = _d.copy(o).applyMatrix4(this.lens.matrixWorldInverse).z; o.project(this.lens); const k = Math.tan(this.camera.fov * PI / 360); return o.set(o.x * k * this.camera.aspect * -z, o.y * k * -z, z).applyMatrix4(this.camera.matrixWorld);
  }

  shot(f, w, muzzle, ends, norms) {
    const b = this.who[f.id], col = WEAPONS[w].color, fx = this.fx, mine = this.mine(f), over = f.power('overload'), at = this.muzzle(f, V());
    b.heat = 1; if (mine) { this.arms.heat = 1; if (w === 'blade') this.arms.swing = 0; this.kick = { thunder: 1, fireball: .8, disintegrate: 1.1, repeater: .13, pulse: .12 }[w] || 0; this.flash.color.set(col); this.flash.intensity = { thunder: 5, fireball: 4, disintegrate: 5, repeater: 2, pulse: 1.6, lash: 1.2 }[w] || 0; }
    if (over && random() < .5) this.hear('overload', at, .5);
    if (w !== 'lash') this.audio.at(w, mine ? this.camera.position : at, mine ? .8 : 1, mine);
    const wall = (e, i) => { const n = norms[i] !== undefined ? norms[i] : this.normal(muzzle, e); return n; };
    if (w === 'blade') { ends.forEach((e, i) => { const n = wall(e, i); if (n) { fx.impact(e, n, col, 2); this.hear('blade_hit', e, .7); } }); return; }
    if (w !== 'lash') { fx.add(at, { kind: STAR, size: { thunder: .42, fireball: .4, disintegrate: .5 }[w] || .17 * (.8 + random() * .5), life: .06, col, k: 3.4 }); fx.add(at, { kind: DOT, size: w === 'repeater' || w === 'pulse' ? .16 : .45, life: .07, col, k: 2.6 }); if (random() < (w === 'repeater' || w === 'pulse' ? .4 : 1)) fx.light(at, col, w === 'thunder' || w === 'fireball' || w === 'disintegrate' ? 60 : 16, 9, .12); }
    if (w === 'repeater') ends.forEach((e, i) => { if (random() < .7) fx.beam(at, e, col, { w: .02, life: .07, k: 3 }); const n = wall(e, i); if (n) { fx.impact(e, n, col); if (random() < .35) this.hear('ricochet', e, .4); } });
    else if (w === 'thunder') { ends.forEach((e, i) => { fx.beam(at, e, '#a8d0ff', { w: .03, life: .1, k: 2, jit: .1, seg: 5 }); const n = wall(e, i); if (n) fx.impact(e, n, col); }); fx.puff(at, 3, { size: .15, speed: .8, a: .25, dir: f.aim(_b).clone() }); }
    else if (w === 'disintegrate') ends.forEach((e, i) => {
      fx.beam(at, e, col, { w: .34, life: .75, k: 2.6, kind: 1 }); fx.beam(at, e, '#ffe4ff', { w: .07, life: .3, k: 6 }); const n = wall(e, i), l = at.distanceTo(e), d = _b.copy(e).sub(at).normalize().clone(); if (n) { fx.impact(e, n, col, 4); fx.light(e, col, 80, 9, .3); }
      for (let k = 0; k < min(l, 60); k += .7) { const a = k * 2.2, s = _c.crossVectors(d, UP).normalize(), u = _n.crossVectors(s, d); fx.add(_a.copy(at).addScaledVector(d, k).addScaledVector(s, cos(a) * .14).addScaledVector(u, sin(a) * .14), { kind: DOT, size: .05, life: .5 + random() * .5, vel: _d.copy(s).multiplyScalar(cos(a) * .5).addScaledVector(u, sin(a) * .5), col, k: 4 }); }
    });
  }
  normal(o, e) { _a.subVectors(e, o); const l = _a.length(); return l > .1 && this.m.level.ray(o, _a.divideScalar(l), l + .4, _n) >= 0 && abs(_d.copy(e).sub(o).length() - l) < .5 ? _n.clone() : null; }
  addShot(s) { this.shots.set(s.id, { s, p: this.muzzle(this.m.fighters[s.owner], V()), t: 0 }); }
  dropShot(s) { this.shots.delete(s.id); }
  boom(w, at, r) {
    // the nearest wall gets the mark
    let n = null, best = .9; for (const d of [DOWN, UP, _b.set(1, 0, 0).clone(), _b.set(-1, 0, 0).clone(), _b.set(0, 0, 1).clone(), _b.set(0, 0, -1).clone()]) { const l = this.m.level.ray(at, d, best, _n); if (l >= 0) { best = l; n = _n.clone(); } }
    const p = n ? at.clone().addScaledVector(n, -best) : at; this.fx.blast(n ? p : at, w, WEAPONS[w].color, r, n || undefined);
    this.hear(w === 'fireball' ? 'boom' : 'pop', at, w === 'fireball' ? 1.3 : .6);
    if (w === 'fireball') this.shake = max(this.shake, .9 * max(0, 1 - at.distanceTo(this.camera.position) / 14));
  }
  hurt(t, a, n) {
    const b = this.who[t.id], p = t.centre(V()); b.hurt = 1; b.flashT = .16; b.flashCol.set('#ff5030');
    if (!this.mine(t)) { this.fx.sparks(p, 3 + min(8, n / 12), b.metal ? '#ffe0a0' : '#ff4a2a', { speed: 4, life: .35, size: .025, k: b.metal ? 6 : 2.2 }); if (n > 25 && t.alive) this.hear(this.sexed('pain', t), p, .7); }
    if (this.me && a === this.me && t !== a) { this.hud.hit(t.health <= 0); this.audio.play('hit', { gain: .45, rate: 1.25 - min(n, 100) * .004, gap: .05 }); }
    if (this.mine(t)) { this.hud.hurt(a, n); this.hurtK = min(1, max(this.hurtK, .3 + n * .012)); if (t.health > 0 && this.t - this.voice > .5) { this.voice = this.t; this.audio.play(this.sexed('pain', t), { gain: .7 }); } }
  }
  killed(t, k, w, head) {
    const b = this.who[t.id], p = t.centre(V()), glow = WALKERS[t.walker].glow; b.fall.copy(k ? _a.subVectors(t.pos, k.pos).setY(0).normalize() : _a.set(sin(t.yaw), 0, cos(t.yaw)));
    this.fx.sparks(p, 26, glow, { speed: 7, life: .9, k: 6, g: 5 }); this.fx.add(p, { kind: DOT, size: 1.3, life: .3, col: glow, k: 2.5 });
    // the spark leaves
    for (let i = 0; i < 26; i++) this.fx.add(_a.copy(t.pos).add(_b.set((random() - .5) * 1.4, .2 + random() * .5, (random() - .5) * 1.4)), { kind: MOTE, wait: .7 + random() * .9, life: 1 + random(), size: .05, vel: _b.set((random() - .5) * .5, 1 + random(), (random() - .5) * .5), col: glow, k: 5 });
    this.hear(w === 'lava' ? 'burn' : w === 'void' ? this.sexed('fall', t) : this.sexed('death', t), p, 1);
    if (this.me && k === this.me && t !== k) this.audio.play('frag', { gain: .7 });
    if (this.mine(t)) { this.dead = 0; this.hurtK = 1; }
    this.hud.killed(t, k, w, head);
  }
  spawned(f) {
    const b = this.who[f.id], p = _a.copy(f.pos).setY(f.pos.y + 1); b.actor.position.set(0, 0, 0); b.lift = 0;
    this.fx.add(p, { kind: DOT, size: 1.5, life: .35, col: '#ffe6a8', k: 2.4 }); this.fx.add(_b.copy(f.pos).setY(f.pos.y + .1), { kind: RING, size: .3, grow: 4, life: .4, col: '#ffd98a', k: 2 }); this.fx.sparks(p, 14, WALKERS[f.walker].glow, { speed: 4, g: -2, life: .7 });
    if (this.mine(f)) { this.lastY = null; this.lifted = 0; this.dead = 0; this.audio.play('respawn', { gain: .6 }); } else this.hear('respawn', f.pos, .5);
  }
  picked(f, kind, i) {
    const p = this.m.level.items[i].pos, col = this.itemCol(kind), d = ITEMS[kind], name = isWeapon(kind) ? 'weapon' : d.power ? 'power' : d.health ? 'health' : 'armor';
    this.items[i].pop = 0; this.fx.sparks(_a.copy(p).setY(p.y + .7), 12, col, { speed: 4, g: 3, life: .5 }); this.fx.add(_a, { kind: DOT, size: .8, life: .2, col, k: 2 });
    if (this.mine(f)) { this.audio.play(name, { gain: .8 }); this.hud.picked(kind); } else this.hear(name, p, d?.power ? 1 : .5);
  }
  flag(kind, team, f) { const own = this.me && this.me.team === team; if (!this.m.demo) this.audio.play(kind === 'capture' ? 'flag_capture' : kind === 'return' ? 'flag_return' : kind === 'take' ? (own ? 'flag_alarm' : 'flag_taken') : 'flag_drop', { gain: .8 }); this.hud.flag(kind, team, f); if (kind === 'capture') { const p = this.m.level.flags[1 - team]; for (let i = 0; i < 60; i++) this.fx.add(_a.copy(p).setY(p.y + 1), { kind: STREAK, vel: _b.set((random() - .5) * 9, 6 + random() * 7, (random() - .5) * 9), g: 9, life: 1.4, size: .04, col: teamColor(1 - team), k: 6, drag: .6 }); } }
  ended(e) { this.hud.ended(e); if (this.m.demo) return; const w = this.m.teams ? e.team === this.me?.team : e.f === this.m.me; this.audio.play(w ? 'win' : 'lose', { gain: .9 }); }

  // --- every frame ---

  frame(dt, alpha) {
    const m = this.m, t = this.t += dt, fx = this.fx, cam = this.camera;
    shared.uTime.value = t;
    // the camera first: distances decide how much detail fighters get
    this.look(dt, alpha);
    this.audio.listen(cam);
    let lash = null, near = 1e9;
    for (const b of this.who) {
      const f = b.f, self = this.mine(f);
      if (f.local) b.shown.lerpVectors(f.prev, f.pos, alpha); else b.shown.copy(f.pos);
      const far = b.shown.distanceTo(cam.position), seen = !self && (f.alive || f.deadT < 1.75) && !(self && !f.alive);
      b.visible = seen || (self && !f.alive && f.deadT < 1.75);
      if (b.weaponWas !== f.weapon) { b.lift = b.weaponWas ? 0 : 1; b.weaponWas = f.weapon; }
      b.flashT = max(0, b.flashT - dt);
      if (b.visible) {
        b.position.copy(b.shown); if (!f.alive && !f.falling) { const d = m.level.ray(_a.copy(b.shown).setY(b.shown.y + .8), DOWN, 6); if (d > 0) { b.low = min((b.low || 0) + dt * 7, max(0, d - .8)); b.position.y -= b.low; } } else b.low = 0;
        b.actor.lod(this.low || far > 17 ? 1 : 0);
        if (f.alive && f.floor && b.wasAir > .35) b.land = 1; b.wasAir = f.alive && !f.floor ? (b.wasAir || 0) + dt : 0;
        b.update({ vel: f.vel, yaw: f.yaw, pitch: f.pitch, floor: f.floor, weapon: f.weapon, firing: f.beamOn || b.heat > .6, dead: f.alive ? 0 : max(f.deadT, .001), t }, dt);
        const u = b.actor.mat.u, ov = f.power('overload'), glowing = ov ? .28 + .12 * sin(t * 7) : f.power('haste') ? .14 : 0;
        if (f.alive) u.uGone.value = f.spawnT < .55 ? 1 - f.spawnT / .55 : 0;
        if (b.flashT > 0) u.uFlash.value.set(b.flashCol.r, b.flashCol.g, b.flashCol.b, b.flashT * 3.4); else u.uFlash.value.set(ov ? .7 : 1, ov ? .15 : .25, ov ? 1 : .12, glowing);
        if (f.alive && f.walker === 'chandra' && far < 22 && random() < dt * 34) { b.actor.b.head.getWorldPosition(_a); fx.add(_a.add(_b.set((random() - .5) * .16, .2 + random() * .06, (random() - .5) * .16)), { kind: FLAME, size: .09 + random() * .05, grow: -.08, life: .32, vel: _b.copy(f.vel).multiplyScalar(.72).setY(f.vel.y * .7 + .9), col: '#ff9030', k: 2.2, a: .8 }); }
      }
      if (f.alive && (f.power('overload') || f.power('haste')) && !self && random() < dt * 40) fx.add(_a.copy(b.shown).add(_b.set((random() - .5) * .8, random() * 1.7, (random() - .5) * .8)), { kind: MOTE, size: .05, life: .5, vel: UP, col: f.power('overload') ? '#d94dff' : '#ff4d40', k: 5 });
      // steps
      const s = Math.floor(f.stride / 2.4); if (s !== b.steps) { b.steps = s; if (f.alive && f.floor) { const n = `step_${FLOOR_SOUND[this.arena.id]}${1 + s % 3}`; if (self) this.audio.play(n, { gain: .16, rate: .92 + random() * .16 }); else this.hear(n, b.shown, .42); } }
      // the lash is drawn anew every frame while it burns
      if (f.alive && f.beamOn && f.weapon === 'lash') {
        const p = this.muzzle(f, V()); let e;
        if (f.local && f.beamEnd) e = f.beamEnd; else { f.aim(_d); f.eye(_a); const l = m.level.ray(_a, _d, 25); e = _a.addScaledVector(_d, l < 0 ? 25 : l).clone(); }
        fx.beam(p, e, '#7f9cff', { w: .1, life: .001, k: 1.1, jit: .22, seg: 12 }); fx.beam(p, e, '#b4c4ff', { w: .035, life: .001, k: 2.2, jit: .13, seg: 14 }); if (random() < .4) fx.beam(p, e, '#6f8cff', { w: .03, life: .05, k: 1.6, jit: .2, seg: 12 });
        fx.sprite(e, .3 + random() * .25, '#8fa8ff', 1.4); fx.sprite(p, .12, '#a8c0ff', 1.2); if (random() < .5) fx.sparks(e, 2, '#cfe0ff', { speed: 5, life: .25 }); if (random() < .12) fx.light(e, '#9fb8ff', 40, 7, .12);
        b.heat = max(b.heat, .5); if (self) { this.arms.heat = max(this.arms.heat, .5); this.flash.color.set('#a8c0ff'); this.flash.intensity = 1 + random(); }
        const d = self ? 0 : p.distanceTo(cam.position); if (d < near) { near = d; lash = p.clone(); }
      }
    }
    this.audio.hum('lash', lash, near < .1 ? .55 : .9);
    // shots in flight: what is drawn starts at the weapon and slides onto the true path
    let fly = null, flyD = 1e9;
    for (const q of this.shots.values()) {
      const s = q.s; q.t += dt; const k = min(1, q.t * 9); if (!q.off) q.off = q.p.clone().sub(s.pos); const p = _c.copy(s.pos).addScaledVector(s.vel, dt * alpha * .5).addScaledVector(q.off, 1 - k), d = _d.copy(s.vel).normalize();
      if (s.w === 'fireball') {
        fx.sprite(p, .62, '#ff9a3c', 1.6); fx.sprite(p, .24, '#fff0c0', 6); fx.sprite(_a.copy(p).addScaledVector(d, -.12), .42 + random() * .08, '#ffb050', 2.4, FLAME, .9);
        for (let i = 0; i < 2; i++) fx.add(_a.copy(p).addScaledVector(d, -random() * .4).add(_b.set(random() - .5, random() - .5, random() - .5).multiplyScalar(.2)), { kind: FLAME, size: .24 + random() * .12, grow: -.35, life: .34, vel: _b.copy(d).multiplyScalar(4), col: '#ff9a3c', k: 2.6 });
        if (random() < .5) fx.add(p, { kind: SMOKE, size: .2, grow: .7, life: .8, col: '#554a42', k: .3, a: .3, wait: .15 }); if (random() < .25) fx.light(p, '#ff8a30', 60, 9, .14);
        const l = p.distanceTo(cam.position); if (l < flyD) { flyD = l; fly = p.clone(); }
      } else { const col = WEAPONS[s.w].color; fx.sprite(p, .2, col, 2.6); fx.beam(_a.copy(p).addScaledVector(d, -.75 * k), _b.copy(p).addScaledVector(d, .12), col, { w: .075, life: .001, k: 4 }); }
    }
    this.audio.hum('fireball_fly', fly, .7);
    // pickups, flags, pads, portals
    this.items.forEach((a, i) => {
      const on = m.items[i].avail, it = m.level.items[i]; a.pop = min(1, a.pop + dt * 3); a.visible = on; if (on && !a.was) { a.pop = 0; if (a.was === false) { this.hear('item_back', it.pos, .4); fx.sparks(_a.copy(it.pos).setY(it.pos.y + .7), 8, this.itemCol(it.kind), { speed: 2.5, g: -1 }); } } a.was = on;
      if (a.shine !== on) { a.shine = on; this.rings.setColorAt(i, _col.set(this.itemCol(it.kind)).multiplyScalar(on ? 1 : .18)); this.rings.instanceColor.needsUpdate = true; }
      if (!on) return;
      a.position.y = it.pos.y + a.base + .07 * sin(t * 2 + i); a.rotation.y = t * (a.w ? 1.1 : .8) + i; const k = (a.w ? 1.7 : 1.15) * (1 - (1 - a.pop) ** 3); a.scale.setScalar(max(.01, k));
      if (a.b.ring1) a.b.ring1.rotation.x = t * 1.3; if (a.b.spin && !a.w) a.b.spin.rotation.y = t * 1.6; if (a.b.core && !a.w) a.b.core.scale.setScalar(1 + .1 * sin(t * 4 + i));
      const pw = ITEMS[it.kind]?.power; if ((pw || a.w) && random() < dt * (pw ? 14 : 3)) fx.add(_a.copy(it.pos).add(_b.set((random() - .5) * .9, .2 + random() * .7, (random() - .5) * .9)), { kind: MOTE, size: .035, life: 1.2, vel: _b.set(0, .5, 0), col: this.itemCol(it.kind), k: 4 });
    });
    m.flags.forEach((fl, i) => {
      const a = this.flags[i], c = fl.state === 'carried' && this.who[fl.carrier]; let sp = 1.4;
      if (c) { const f = c.f; a.visible = !this.mine(f); a.position.copy(c.shown).add(_a.set(sin(f.yaw) * .3, .35, cos(f.yaw) * .3)); a.rotation.set(-.25, f.yaw + PI / 2 + PI, 0, 'YXZ'); sp = 5; } else { a.visible = true; a.position.copy(fl.pos).setY(fl.pos.y + (fl.state === 'home' ? .05 : -.05)); a.rotation.set(0, fl.state === 'home' ? .4 : t * .6, fl.state === 'home' ? 0 : .12); }
      for (let k = 1; k <= 4; k++) a.b['c' + k].rotation.y = sin(t * (2.2 + sp) - k * 1.15) * (.1 + .06 * k) * (sp > 2 ? 1.3 : 1);
      if (random() < dt * 12) fx.add(_a.copy(a.position).add(_b.set((random() - .5) * .9, .3 + random() * 2, (random() - .5) * .9)), { kind: MOTE, size: .04, life: 1.1, vel: _b.set(0, .6, 0), col: teamColor(i), k: 5 });
    });
    for (const p of m.level.pads) if (random() < dt * 16 && p.pos.distanceTo(cam.position) < 45) { const a = random() * 6.28, r = .3 + random() * .6; fx.add(_a.copy(p.pos).add(_b.set(cos(a) * r, .12, sin(a) * r)), { kind: MOTE, size: .035, life: .8, vel: _b.copy(p.vel).multiplyScalar(.16), col: '#7af0ff', k: 5 }); }
    for (const p of m.level.portals || []) if (random() < dt * 14) { const a = random() * 6.28; fx.add(_a.set(p.c[0] + cos(a) * 1.15 * cos(p.face), p.c[1] + 1.35 + sin(a) * 1.15, p.c[2] - cos(a) * 1.15 * sin(p.face)), { kind: MOTE, size: .04, life: .9, vel: _b.set(sin(p.face) * .8, .2, cos(p.face) * .8), col: p.col, k: 4 }); }
    for (const p of this.fires) { const d = _a.set(...p).distanceTo(cam.position); if (d < 40 && random() < dt * 26) fx.add(_a.set(p[0] + (random() - .5) * .16, p[1] - .12, p[2] + (random() - .5) * .16), { kind: FLAME, size: .2 + random() * .14, grow: -.14, life: .45 + random() * .3, vel: _b.set((random() - .5) * .3, 1.2 + random() * .7, (random() - .5) * .3), col: this.arena.look.flame || '#ff9a3c', k: 2.2, a: .85 }); if (d < 30 && random() < dt * 2) fx.add(_a, { kind: DOT, size: .02, life: 1.6, vel: _b.set((random() - .5) * .8, 1.6, (random() - .5) * .8), col: '#ffb050', k: 6 }); }
    this.drift(dt);
    fx.update(dt, cam);
    this.handsFrame(dt);
    const u = this.post.uniforms; this.hurtK = max(0, this.hurtK - dt * 1.6); u.uHurt.value = this.hurtK * .8; const me = this.me; u.uDead.value += ((me && !me.alive ? 1 : 0) - u.uDead.value) * ease(4, dt);
    const ov = me?.alive && me.power('overload'), ha = me?.alive && me.power('haste'); u.uTint.value.set(ov ? 1.1 : 1.2, ov ? .25 : .3, ov ? 1.6 : .15, u.uTint.value.w + ((ov ? .55 : ha ? .3 : 0) - u.uTint.value.w) * ease(5, dt)); u.uTime.value = t;
  }

  /** Dust, embers or petals in the air around the camera. */
  drift(dt) {
    const k = { furnace: ['#ff8a40', 7, 1.1, 5], neon: ['#ff7ac0', 3, -.2, 1.4], necropolis: ['#ffe6b0', 7, .1, .5], foundry: ['#ffd090', 5, .15, .7], nyx: ['#b8a4ff', 9, .25, 3], temples: ['#ffe6a8', 5, .1, .8], cathedral: ['#a8b8ff', 5, .1, .5], plaza: ['#ffc890', 3, .2, 1.6] }[this.arena.id]; if (!k || this.low) return;
    if (random() < dt * k[1]) this.fx.add(_a.copy(this.camera.position).add(_b.set((random() - .5) * 26, (random() - .3) * 9, (random() - .5) * 26)), { kind: MOTE, size: .022 + random() * .02, life: 3 + random() * 3, vel: _b.set((random() - .5) * .7, k[2] + (random() - .5) * .3, (random() - .5) * .7), col: k[0], k: k[3], a: .8 });
  }

  look(dt, alpha) {
    const m = this.m, cam = this.camera, me = this.me, base = this.set.fov, wide = f => Math.atan(Math.tan(f * PI / 360) * 9 / 16) * 360 / PI;      // the setting is the width of the view on a 16:9 screen
    this.shake = max(0, this.shake - dt * 2.2); this.kickK = max(0, (this.kickK || 0) - dt * 7); if (this.kick) { this.kickK = max(this.kickK, this.kick); this.kick = 0; }
    const sh = this.shake ** 2 * .05, jolt = () => (random() - .5) * sh; let fov = wide(base);
    if (me && me.alive) {
      const f = me, p = f.local ? _a.lerpVectors(f.prev, f.pos, alpha) : _a.copy(f.pos);
      if (this.lastY !== null && f.floor && f.vel.y <= 0.01) { const j = p.y - this.lastY; if (abs(j) > .06 && abs(j) < .7) this.stepY -= j; } this.lastY = p.y; this.stepY *= 1 - ease(14, dt);           // stairs without jolts
      this.dip = max(0, this.dip - dt * 4.5); const run = f.floor ? min(1, Math.hypot(f.vel.x, f.vel.z) / 9) : 0; this.bobK = (this.bobK || 0) + (run - (this.bobK || 0)) * ease(8, dt); const side = f.vel.x * cos(f.yaw) - f.vel.z * sin(f.yaw); this.roll += (-side * .0016 - this.roll) * ease(9, dt);
      const s = f.stride * 1.31, bob = this.set.bob === false ? 0 : this.bobK; cam.position.set(p.x + cos(f.yaw) * sin(s) * .018 * bob, p.y + D.EYE + this.stepY - sin(this.dip * PI) * .09 + abs(cos(s)) * .03 * bob - .015 * bob, p.z - sin(f.yaw) * sin(s) * .018 * bob);
      cam.rotation.set(max(-1.55, min(1.55, f.pitch + this.kickK * .014 + jolt())), f.yaw + jolt(), this.roll + jolt(), 'YXZ');
      const zoomed = f.zoom && f.weapon === 'disintegrate'; this.zoom += ((zoomed ? 1 : 0) - this.zoom) * ease(18, dt); fov = fov + (26 - fov) * this.zoom; if (f.power('haste')) fov += 4 * (1 - this.zoom); cam.fov = fov;
    } else if (me) {
      const at = _b.copy(this.who[me.id].shown).setY(this.who[me.id].shown.y + .9), back = _c.set(sin(me.yaw), 0, cos(me.yaw)).multiplyScalar(3.4).setY(1.8 + min(me.deadT, 2) * .8), l = back.length(), r = m.level.ray(at, _d.copy(back).divideScalar(l), l); if (r >= 0) back.multiplyScalar(max(.15, r / l - .12));
      cam.position.lerp(back.add(at), me.deadT < .05 ? .3 : ease(4, dt)); cam.up.set(0, 1, 0); cam.lookAt(at); cam.fov = fov; this.zoom = 0; this.lastY = null;
    } else {
      this.watchT += dt; let f = m.fighters[this.watch]; if (this.watchT > 13 || (!f.alive && f.deadT > 2.2)) { this.watchT = 0; for (let k = 1; k <= m.fighters.length; k++) { const i = (this.watch + k) % m.fighters.length; if (m.fighters[i].alive) { this.watch = i; break; } } f = m.fighters[this.watch]; this.jump = true; }
      const p = _a.lerpVectors(f.prev, f.pos, f.local ? alpha : 1).clone(), head = p.clone().setY(p.y + 1.7), yaw = this.vYaw = (this.vYaw ?? f.yaw) + wrap(f.yaw - (this.vYaw ?? f.yaw)) * ease(2.6, dt), fl = _b.set(-sin(yaw), 0, -cos(yaw)).clone(), want = head.clone().addScaledVector(fl, -4.2).add(_c.set(cos(yaw) * -.9, 1.1, sin(yaw) * .9)), dir = want.clone().sub(head), l = dir.length(), r = m.level.ray(head, dir.divideScalar(l), l + .2); if (r >= 0) want.copy(head).addScaledVector(dir, max(.5, r - .3));
      if (this.jump) { cam.position.copy(want); this.jump = false; this.vYaw = f.yaw; } else cam.position.lerp(want, ease(5, dt)); cam.up.set(0, 1, 0); cam.lookAt(head.addScaledVector(fl, 4).setY(head.y - .5)); cam.fov = fov * .9;
    }
    cam.updateProjectionMatrix(); cam.updateMatrixWorld();
  }

  handsFrame(dt) {
    const f = this.me, a = this.arms; if (!a) return;
    a.visible = f.alive && !(f.zoom && f.weapon === 'disintegrate' && this.zoom > .6); this.lifted = min(1, (this.lifted ?? 1) + dt * 4.2); if (!a.visible) return;
    const L = this.lens, cam = this.camera; L.aspect = cam.aspect; L.position.copy(cam.position); L.quaternion.copy(cam.quaternion); L.updateProjectionMatrix(); L.updateMatrixWorld();
    const dy = wrap(f.yaw - this.lastYaw) / max(dt, .004), dp = (f.pitch - this.lastPitch) / max(dt, .004); this.lastYaw = f.yaw; this.lastPitch = f.pitch;
    a.update({ weapon: f.weapon, lift: this.lifted, speed: min(1, Math.hypot(f.vel.x, f.vel.z) / 9), floor: f.floor, stride: f.stride * .64, firing: f.beamOn || a.heat > .5, dyaw: dy, dpitch: dp, zoom: f.zoom && f.weapon === 'disintegrate', t: this.t }, dt, cam);
    // sun on the hands only where the player stands in it
    if ((this.sunT = (this.sunT || 0) - dt) <= 0) { this.sunT = .08; this.sunWant = this.m.level.ray(cam.position, this.sunDir, 90) < 0 ? 1 : 0; } this.sunny += (this.sunWant - this.sunny) * ease(9, dt); this.key.intensity = this.arena.look.sun * this.sunny; this.key.position.copy(cam.position).addScaledVector(this.sunDir, 10); this.key.target.position.copy(cam.position);
    this.flash.intensity = max(0, this.flash.intensity - dt * 40); this.flash.position.set(.15, -.05, -.75).applyMatrix4(cam.matrixWorld); this.hands.environment = this.scene.environment; this.hands.environmentIntensity = this.scene.environmentIntensity;
    const u = a.actor.mat.u, ov = f.power('overload'); u.uFlash.value.set(.7, .15, 1, ov ? .25 + .1 * sin(this.t * 7) : 0); a.rack.all[f.weapon]?.mat.u.uFlash.value.copy(u.uFlash.value);
  }
}
const _col = new THREE.Color();
