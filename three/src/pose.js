// How planeswalkers move: legs that run the way the fighter goes, a back that bends with the aim, arms
// that reach for the weapon wherever it is (two-bone IK), cloaks and hair that trail, and falling.
// `Body` is a fighter seen from outside; `Arms` the player's own arms in front of the camera.
import * as THREE from 'three';
import { Actor, loadActor, actorMaterial } from './actors.js';
import { WEAPON_ORDER } from './data.js';

const { sin, cos, PI, max, min, abs } = Math, RAD = PI / 180;
const Q = () => new THREE.Quaternion(), V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const E = new THREE.Euler(), X = V(1, 0, 0), Y = V(0, 1, 0), Z = V(0, 0, 1);
const turn = (q, x, y = 0, z = 0) => q.setFromEuler(E.set(x * RAD, y * RAD, z * RAD));
const mix = (a, b, t) => a + (b - a) * t;
export const ease = (rate, dt) => 1 - Math.exp(-rate * dt);

const GRIP = V(-.03, -.1, .0), _a = V(), _b = V(), _c = V(), _d = V(), _e = V(), _q = Q(), _r = Q(), _s = Q();
const HAND_R = turn(Q(), -90, 0, 0), HAND_L = Q().setFromAxisAngle(Y, .9).multiply(Q().setFromAxisAngle(Z, -PI / 2)), LEAN = { repeater: 16, thunder: 22, pulse: 14, lash: 18, fireball: 10, disintegrate: 20, blade: 0 };

/** Points a limb of two bones at `T` (wrist, model space) with the elbow towards `pole`; the hand turns to `hq`. */
function reach(b, n, S, parentQ, T, pole, hq) {
  const arm = b['arm' + n], fore = b['fore' + n], hand = b['hand' + n], la = fore.rest.length(), lb = hand.rest.length();
  const d = _a.subVectors(T, S), L = min(d.length(), (la + lb) * .995); d.normalize();
  const x = (la * la - lb * lb + L * L) / (2 * L), h = Math.sqrt(max(la * la - x * x, 0));
  const side = _b.copy(pole).addScaledVector(d, -pole.dot(d)).normalize(), elbow = _c.copy(S).addScaledVector(d, x).addScaledVector(side, h);
  const aq = _q.setFromUnitVectors(_d.copy(fore.rest).normalize(), _e.subVectors(elbow, S).normalize());
  arm.quaternion.copy(_s.copy(parentQ).invert().multiply(aq));
  const fq = _r.setFromUnitVectors(_d.copy(hand.rest).normalize(), _e.copy(S).addScaledVector(d, L).sub(elbow).normalize());
  fore.quaternion.copy(_s.copy(aq).invert().multiply(fq));
  hand.quaternion.copy(_s.copy(fq).invert().multiply(hq));
}

const _gun = Q(), _hq = Q(), _t = V(), _pole = V(), _cq = Q(), _cp = V(), _sh = V();
/** Puts both hands on a weapon whose grip is at `at`, turned by `gun` (model space). */
function hold(b, w, weapon, at, gun, chestP, chestQ, free) {
  _hq.copy(gun).multiply(w === 'blade' ? turn(_s, -8, 0, 0) : _s.copy(HAND_R)).multiply(turn(_r, w === 'blade' ? 0 : LEAN[w], 0, 0));
  _t.set(0, w === 'blade' ? 0 : -.05, w === 'blade' ? -.02 : -.012).applyQuaternion(gun).add(at).sub(_a.copy(GRIP).setX(.03).applyQuaternion(_hq));
  _sh.copy(b.armR.rest).applyQuaternion(chestQ).add(chestP);
  reach(b, 'R', _sh, chestQ, _t, _pole.set(-.75, -.75, -.25), _hq);
  _sh.copy(b.armL.rest).applyQuaternion(chestQ).add(chestP);
  if (w === 'blade') {
    _hq.copy(chestQ).multiply(turn(_s, -70, 20, 10));
    reach(b, 'L', _sh, chestQ, _t.copy(free).applyQuaternion(chestQ).add(chestP), _pole.set(.8, -.7, -.3), _hq);
  } else {
    const o = weapon.model.points.off;
    _hq.copy(gun).multiply(HAND_L);
    _t.set(o[0], o[1], o[2]).applyQuaternion(gun).add(at).sub(_a.copy(GRIP).multiplyScalar(1).applyQuaternion(_hq));
    reach(b, 'L', _sh, chestQ, _t, _pole.set(.6, -.95, -.1), _hq);
  }
}

/** The moving bits of a weapon. heat: 0..1 just after firing. */
export function weaponParts(a, w, t, heat, fire) {
  const b = a.b;
  a.spin = (a.spin || 0) + fire * .5 + .004;
  if (b.spin) b.spin.rotation.z = a.spin * (w === 'lash' ? .7 : 1);
  if (b.slide) b.slide.position.z = b.slide.rest.z - max(0, sin(min(1, heat * 1.6) * PI)) * .07;
  for (let i = 0; i < 5; i++) if (b['ring' + i]) { const r = b['ring' + i], k = 1 + heat * .35 * (1 + sin(t * 40 - i * 1.4)); r.scale.set(k, k, 1); r.position.z = r.rest.z - heat * .02 * (i + 1); }
  if (b.core && w !== 'blade') b.core.scale.setScalar(1 + .06 * sin(t * 5) + heat * .3);
  a.mat.u.uHeat.value = heat;
}

const weapons = {};
export async function loadGear() { await Promise.all(WEAPON_ORDER.map(async w => { weapons[w] = await loadActor(w); })); }
export const gear = w => weapons[w];

/** Holds one of each weapon, showing the one in use. */
class Rack {
  constructor(parent, opt) {
    this.all = {}; this.parent = parent; this.opt = opt; this.shown = null;
  }
  get(w) {
    if (!this.all[w]) { const a = this.all[w] = new Actor(weapons[w], this.opt); a.visible = false; this.parent.add(a); if (this.k) a.scale.setScalar(this.k); }
    return this.all[w];
  }
  show(w) {
    if (this.shown !== w) { if (this.shown) this.all[this.shown].visible = false; this.shown = w; }
    const a = this.get(w); a.visible = true;
    return a;
  }
}

export class Body extends THREE.Group {
  constructor(model, opt = {}) {
    super();
    this.actor = new Actor(model, opt); this.add(this.actor);
    this.rack = new Rack(this.actor, opt); this.rack.k = 1.12;
    this.phase = 0; this.run = 0; this.air = 0; this.dir = 0; this.back = 1; this.heat = 0; this.dead = 0; this.lift = 1; this.lag = V(); this.wave = Math.random() * 9; this.hurt = 0; this.land = 0; this.pitch = 0; this.turnT = 0;
    this.fall = V(0, 0, -1);
    this.wide = model.bones.find(b => b[0] === 'armL')[2];
  }

  set team(c) { this.actor.mat.u.uTeam.value.set(c); }

  /** s: { vel (world), yaw, pitch, floor, weapon, firing, dead (seconds since death or 0), t } */
  update(s, dt) {
    const b = this.actor.b, t = s.t + this.wave, e = ease(12, dt);
    this.rotation.y = s.yaw + PI;
    const cy = cos(s.yaw), sy = sin(s.yaw), fwd = -s.vel.x * sy - s.vel.z * cy, right = s.vel.x * cy - s.vel.z * sy, speed = Math.hypot(fwd, right);
    this.run += (min(speed / 9, 1.15) - this.run) * e; this.air += ((s.floor ? 0 : 1) - this.air) * ease(s.floor ? 18 : 9, dt);
    const back = fwd < -.35 * speed && speed > .5 ? -1 : 1;
    this.back = back;
    const want = speed > .5 ? Math.atan2(right * back, max(fwd * back, 0)) : 0;     // hips turn towards the way it runs
    this.dir += (max(-1.15, min(1.15, want)) - this.dir) * e;
    this.phase += dt * speed * back * 2.05; this.pitch += (s.pitch - this.pitch) * ease(22, dt);
    this.heat = max(0, this.heat - dt * 5); this.lift = min(1, this.lift + dt * 4.5); this.hurt = max(0, this.hurt - dt * 5); this.land = max(0, this.land - dt * 4);
    const k = this.run * (1 - this.air), p = this.phase, still = 1 - min(1, this.run * 2), breath = sin(t * 1.8), aim = this.pitch / RAD, yaw = -this.dir / RAD;
    if (s.dead > 0) return this.die(s, dt, t);
    this.dead = 0; this.actor.rotation.set(0, 0, 0); this.actor.position.set(0, 0, 0); this.actor.mat.u.uGone.value = 0;
    // hips and legs
    const bob = abs(sin(p)) * .055 * k, squat = .03 + this.land * .13 + .02 * still;
    b.pelvis.position.copy(b.pelvis.rest).y += bob - squat - .05 * k;
    turn(b.pelvis.quaternion, 6 * k * back, yaw + 7 * cos(p) * k + still * -16, 3 * sin(p) * k);
    for (const [n, o, m] of [['R', 0, -1], ['L', PI, 1]]) {
      const q = p + o, swing = sin(q), lifted = max(0, cos(q));
      const th = -44 * swing * k - 12 * k - (this.land * 38), sh = 16 * k + 74 * lifted * k + this.land * 70, ft = -(10 * k) + 24 * max(0, -swing) * k - this.land * 32;
      const ath = n === 'R' ? -52 : -14, ash = n === 'R' ? 78 : 46;
      const st = n === 'R' ? 8 : -16, ss = n === 'R' ? 12 : 16;
      const c = this.air, i = still * (1 - c);
      turn(b['thigh' + n].quaternion, mix(th, ath, c) + st * i, m * 3 + (n === 'R' ? -10 : 4) * i, m * (4 * i + 3));
      turn(b['shin' + n].quaternion, mix(sh, ash, c) + ss * i, 0, 0);
      turn(b['foot' + n].quaternion, mix(ft, 26, c) - (st + ss) * i, 0, -m * 5 * i);
    }
    // the back takes up the turn of the hips and part of the aim
    const twist = -(yaw + still * -16), blade = s.weapon === 'blade';
    const sw = blade ? this.heat : 0, cut = sw > 0 ? sin((1 - sw) * PI) : 0;
    turn(b.spine.quaternion, 5 * k - aim * .22 + breath * .8 * still + this.hurt * -9, twist * .5 - cut * 14, -3 * sin(p) * k);
    turn(b.chest.quaternion, 3 * k - aim * .28 + this.land * 12, twist * .5 - 12 - cut * 22 + 4 * sin(p) * k, 0);
    turn(b.head.quaternion, -aim * .5 - 8 * k - this.hurt * 10, 12 + cut * 30 + sin(t * .5) * 3 * still, 0);
    this.cloth(b, dt, t, fwd, right, s.vel.y, k);
    // where the chest ended up, in model space
    _cq.copy(b.pelvis.quaternion); _cp.copy(b.pelvis.position).add(_a.copy(b.spine.position).applyQuaternion(_cq)); _cq.multiply(b.spine.quaternion); _cp.add(_a.copy(b.chest.position).applyQuaternion(_cq)); _cq.multiply(b.chest.quaternion);
    const w = this.rack.show(s.weapon), big = s.weapon === 'fireball' ? 1 : 0, kick = this.heat * (big ? .1 : s.weapon === 'thunder' || s.weapon === 'disintegrate' ? .11 : .035), low = (1 - this.lift) ** 2;
    turn(_gun, -aim + low * 50 - this.heat * (blade ? 0 : kick * 90), 0, 0);
    const at = _d.set(-.1 - .1 * big, blade ? -.16 : -.17 - .14 * big, blade ? .42 : .37 - .08 * big).applyQuaternion(_gun);
    if (blade) { _gun.multiply(turn(_s, -52 + cut * 60, 28 - cut * 95, 0)); at.x += .02 + cut * .3; at.z += cut * .16; at.y += .12 - cut * .1; }
    at.addScaledVector(_a.set(0, 0, 1).applyQuaternion(_gun), -kick);
    at.x += sin(p) * .012 * k; at.y += abs(cos(p)) * .02 * k - low * .2;
    _e.set(0, 1.44, .02).add(_a.set(0, bob - squat - .05 * k, .03 * k)); at.add(_e);
    this.at = (this.at || V()).copy(at); this.gun = (this.gun || Q()).copy(_gun);
    hold(b, s.weapon, w, this.at, this.gun, _cp, _cq, _pole.clone().set(.36, -.02, .28));
    w.position.copy(this.at); w.quaternion.copy(this.gun);
    weaponParts(w, s.weapon, s.t, this.heat, s.firing ? 1 : 0);
  }

  cloth(b, dt, t, fwd, right, up, k) {
    const e = ease(7, dt); this.lag.x += (fwd - this.lag.x) * e; this.lag.y += (right - this.lag.y) * e; this.lag.z += (up - this.lag.z) * e;
    const f = max(-2, this.lag.x), side = this.lag.y, lift = max(-8, min(8, -this.lag.z)), flap = sin(t * 9) * min(1, abs(f) / 6), w = sin(t * 1.4) * 1.5;
    if (b.cape1) {
      turn(b.cape1.quaternion, min(46, f * 3.2 + lift * 4) + w, 0, side * 2.2);
      turn(b.cape2.quaternion, min(24, f * 1.5 + lift * 2) + flap * 4 + w, 0, side * 1.3 + sin(t * 6) * k * 2);
      turn(b.cape3.quaternion, min(20, f * 1.2) + sin(t * 9 - 1.4) * 8 * min(1, abs(f) / 6), 0, side * 1.1);
    }
    if (b.hair) turn(b.hair.quaternion, max(-4, min(34, f * 2.4 + lift * 4)) + flap * 2 + w, 0, side * 1.6);
    if (b.wheel) b.wheel.rotation.z = t * .5;
  }

  die(s, dt, t) {
    const b = this.actor.b, d = s.dead, f = min(1, d / .55), q = f * f * (3 - 2 * f), hit = d > .5 ? Math.exp(-(d - .5) * 7) * sin((d - .5) * 22) * 4 : 0;
    if (!this.dead) { this.dead = 1; const a = this.rotation.y; this.fall.applyAxisAngle(Y, -a); this.fall.y = 0; if (this.fall.lengthSq() < .01) this.fall.set(0, 0, -1); this.fall.normalize(); for (const k in this.rack.all) this.rack.all[k].visible = false; this.rack.shown = null; }
    const axis = _a.crossVectors(Y, this.fall);
    this.actor.quaternion.setFromAxisAngle(axis, (86 * q + hit) * RAD); this.actor.position.set(0, .13 * q, 0).addScaledVector(this.fall, -.45 * q);
    const front = this.fall.z > 0 ? 1 : -1;
    const go = (n, x, y, z) => b[n].quaternion.slerp(turn(_s, x, y, z), min(1, dt * 9));
    b.pelvis.position.y += (b.pelvis.rest.y - .06 - b.pelvis.position.y) * min(1, dt * 8);
    go('pelvis', 0, 6, 0); go('spine', front * -10, 8, 4); go('chest', front * -8, 6, -5); go('head', front * -22, 26, 8);
    go('armR', -28, 0, -72); go('foreR', -46, 0, 0); go('handR', 0, 0, 0); go('armL', -58, 0, 58); go('foreL', -32, 0, 0); go('handL', 0, 0, 0);
    go('thighR', -34, 0, -10); go('shinR', 52, 0, 0); go('footR', 18, 0, 0); go('thighL', -6, 0, 12); go('shinL', 14, 0, 0); go('footL', 26, 0, 0);
    if (b.cape1) { go('cape1', 0, 0, 0); go('cape2', 0, 0, 0); go('cape3', 0, 0, 0); }
    this.actor.mat.u.uGone.value = max(0, min(1, (d - .9) / .7));
  }

  /** The muzzle of the weapon in the world. */
  muzzle(o) { const w = this.rack.all[this.rack.shown]; return w ? w.point('muzzle', o) : this.getWorldPosition(o).setY(o.y + 1.3); }
}

// --- the player's own arms -------------------------------------------------------------------------------

const armsOnly = new Map();
/** A model with nothing but its arms: triangles that hang on arm bones. */
function armModel(model) {
  if (!armsOnly.has(model.name)) {
    const keep = new Set(model.bones.map((b, i) => /^(arm|fore|hand)/.test(b[0]) ? i : -1)), g = model.lods[0], I = g.index.array, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, ok = new Uint8Array(si.count), out = [];
    for (let i = 0; i < si.count; i++) { let w = 0; for (let k = 0; k < 4; k++) if (keep.has(si.getComponent(i, k))) w += sw.getComponent(i, k); ok[i] = w > .45; }
    for (let i = 0; i < I.length; i += 3) if (ok[I[i]] && ok[I[i + 1]] && ok[I[i + 2]]) out.push(I[i], I[i + 1], I[i + 2]);
    const a = new THREE.BufferGeometry();
    for (const k in g.attributes) a.setAttribute(k, g.attributes[k]);
    a.setIndex(new THREE.BufferAttribute(new I.constructor(out), 1));
    armsOnly.set(model.name, { ...model, lods: [a] });
  }
  return armsOnly.get(model.name);
}

// where each weapon sits in view: right, down, forward (metres), and how it kicks
const VIEW = {
  blade: [.2, -.2, .44, 0], repeater: [.2, -.225, .5, .02], thunder: [.2, -.24, .45, .1], pulse: [.21, -.24, .47, .015], lash: [.21, -.24, .45, .006], fireball: [.26, -.33, .42, .12], disintegrate: [.19, -.24, .41, .13],
};
export class Arms extends THREE.Group {
  constructor(model) {
    super();
    this.actor = new Actor(armModel(model), { view: true }); this.add(this.actor);
    this.actor.scale.setScalar(.92); this.rack = new Rack(this.actor, { view: true });
    this.heat = 0; this.lift = 0; this.sway = V(); this.bob = 0; this.swing = 1; this.dip = 0; this.at = V(); this.gun = Q(); this.w = null; this.zoom = 0;
  }

  set team(c) { this.actor.mat.u.uTeam.value.set(c); }

  /** s: { weapon, lift 0..1, speed 0..1, floor, stride, firing, dyaw, dpitch, zoom, t } */
  update(s, dt, camera) {
    this.position.copy(camera.position); this.quaternion.copy(camera.quaternion);
    const a = this.actor, b = a.b; a.rotation.y = PI; a.position.set(0, -1.66 * .92, .04);
    this.heat = max(0, this.heat - dt * (s.weapon === 'thunder' || s.weapon === 'fireball' || s.weapon === 'disintegrate' ? 3 : 7)); this.swing = min(1, this.swing + dt / .34); this.dip = max(0, this.dip - dt * 4);
    const e = ease(10, dt); this.sway.x += (max(-1, min(1, s.dyaw * .25)) - this.sway.x) * e; this.sway.y += (max(-1, min(1, s.dpitch * .25)) - this.sway.y) * e; this.bob += ((s.floor ? s.speed : 0) - this.bob) * ease(8, dt); this.zoom += ((s.zoom ? 1 : 0) - this.zoom) * ease(16, dt);
    const [x, y, z, kick] = VIEW[s.weapon], p = s.stride * 2.05, low = (1 - s.lift) ** 2, blade = s.weapon === 'blade', c = blade ? this.swing : 1, cut = c < 1 ? sin(c * PI) : 0, wind = c < .3 ? 0 : 1;
    const h = this.heat, w = this.rack.show(s.weapon), quiet = 1 - .8 * this.zoom;
    turn(this.gun, (-this.sway.y * 4 + low * 55 - h * kick * 130 + sin(s.t * 1.3) * .5) * quiet, (this.sway.x * 5 + 2 + sin(p) * .8 * this.bob) * quiet, this.sway.x * 4 * quiet + (blade ? 0 : 2));
    if (blade) this.gun.multiply(turn(_s, -46 + cut * 62, 34 - cut * 100, -20 * cut));
    const zx = mix(x, .0, this.zoom);
    this.at.set(-(zx + sin(p) * .012 * this.bob + this.sway.x * .012) + (blade ? cut * .34 * wind : 0), 1.66 + y - abs(cos(p)) * .014 * this.bob - low * .3 - this.dip * .05 + sin(s.t * 1.6) * .003 + this.sway.y * -.01 + (blade ? cut * .06 : 0) - .03 * this.zoom, z - h * kick + (blade ? cut * .1 : 0));
    _cq.identity(); _cp.copy(b.pelvis.rest).add(b.spine.rest).add(b.chest.rest); _cp.y -= .02; b.chest.position.copy(b.chest.rest).setY(b.chest.rest.y - .02);
    hold(b, s.weapon, w, this.at, this.gun, _cp, _cq, _c.clone().set(.3, -.16, .3));
    w.position.copy(this.at); w.quaternion.copy(this.gun); weaponParts(w, s.weapon, s.t, h, s.firing ? 1 : 0);
    const u = camera.position; a.mat.u.uAt.value.copy(u); w.mat.u.uAt.value.copy(u);
  }

  muzzle(o) { const w = this.rack.all[this.rack.shown]; return w ? w.point('muzzle', o) : o.copy(this.position); }
}
export { actorMaterial };
