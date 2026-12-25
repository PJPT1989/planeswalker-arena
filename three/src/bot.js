// A computer player, run on the host. It picks a goal (a weapon it lacks, health when hurt, an enemy,
// a flag), walks there along the navigation mesh, looks for enemies it can see, picks the weapon that
// suits the distance, leads moving targets, strafes and jumps. Skill sets how well it does all that.
import { Vector3 } from 'three';
import D, { WEAPONS, WEAPON_ORDER, ITEMS, SKILLS, isWeapon } from './data.js';
import { wrap } from './fighter.js';

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const _a = new Vector3(), _b = new Vector3(), _c = new Vector3(), DOWN = new Vector3(0, -1, 0);
const flat = (a, b) => Math.hypot(a.x - b.x, a.z - b.z);

export class Bot {
  constructor(m, f) {
    this.m = m; this.f = f;
    this.skill = SKILLS[clamp(f.info.bot ?? 1, 0, SKILLS.length - 1)];
    this.goal = new Vector3(); this.kind = ''; this.goalT = 0;
    this.path = []; this.pi = 0; this.pathT = 0;
    this.target = -1; this.seenT = 0; this.lostT = 9; this.thinkT = 0;
    this.strafe = 1; this.strafeT = 0; this.ex = this.ey = 0; this.errT = 0;
    this.stuckT = 0; this.last = new Vector3(); this.un = new Vector3(); this.unT = 0;
    const mates = m.fighters.filter(o => o.team === f.team && o.id < f.id).length;
    this.role = m.mode === 'ctf' ? ['attack', 'defend', 'attack', 'roam', 'attack', 'defend'][mates % 6] : 'attack';
  }

  rnd(a = 0, b = 1) { return a + this.m.rnd() * (b - a); }
  gauss(s) { return s * Math.sqrt(-2 * Math.log(1 - this.m.rnd())) * Math.cos(2 * Math.PI * this.m.rnd()); }

  update(dt) {
    const f = this.f;
    if (!f.alive) { f.mx = f.my = 0; f.fireIn = f.jumpIn = false; this.path = []; this.target = -1; return; }
    this.thinkT -= dt;
    if (this.thinkT <= 0) { this.thinkT = this.rnd(.12, .18); this.look(); this.choose(); }
    this.pathT -= dt;
    if (this.pathT <= 0 || !this.path.length) this.repath();
    this.steer(dt);
    this.fight(dt);
  }

  // --- seeing ---

  look() {
    const { f, m } = this;
    let best = -1, bs = 1e9;
    for (const o of m.fighters) {
      if (o === f || !o.alive || (m.teams && o.team === f.team)) continue;
      const d = f.pos.distanceTo(o.pos);
      if (d > 90) continue;
      f.eye(_a); o.centre(_b);
      // roughly in front of it, or very close, or someone who just hit it
      if (_c.subVectors(_b, _a).normalize().dot(f.aim(new Vector3())) < -.2 && d > 6 && f.lastHitBy !== o.id) continue;
      _b.y += .3;
      if (!m.level.clear(_a, _b)) continue;
      const s = d - (o.carrying >= 0 ? 25 : 0) - (o.id === this.target ? 10 : 0);
      if (s < bs) { bs = s; best = o.id; }
    }
    if (best !== this.target && best >= 0) {
      this.seenT = this.target >= 0 && this.lostT < .5 ? Math.min(this.seenT, this.skill.react * .5) : 0;
      this.target = best;
    }
    if (best >= 0) this.lostT = 0;
    else if ((this.lostT += .15) > 1.5) this.target = -1;
  }

  // --- goals ---

  choose() {
    const { f, m } = this;
    this.goalT -= .15;
    let want = '', at = null;
    if (m.mode === 'ctf') {
      const mine = m.flags[f.team], theirs = m.flags[1 - f.team];
      if (f.carrying >= 0) { want = 'home'; at = m.level.flags[f.team]; }
      else if (mine.state !== 'home' && (this.role !== 'attack' || f.pos.distanceTo(mine.pos) < 30)) { want = 'chase'; at = mine.pos; }
      else if (this.role === 'attack' || (this.role === 'roam' && theirs.state !== 'home')) {
        if (theirs.state === 'carried') { want = 'escort'; at = m.fighters[theirs.carrier].pos; }
        else { want = 'flag'; at = theirs.pos; }
      } else if (this.role === 'defend' && f.health > 50 && this.armed()) {
        want = 'defend';
        at = this.kind === 'defend' && this.goalT > 0 ? this.goal : this.around(m.level.flags[f.team], 9);
      }
    }
    if (!want || (['flag', 'defend', 'escort'].includes(want) && (f.health < 45 || !this.armed()) && this.target < 0)) {
      const i = this.bestItem();
      if (i >= 0) { want = 'item'; at = m.level.items[i].pos; }
      else if (!want) {
        if (this.target >= 0) { want = 'fight'; at = m.fighters[this.target].pos; }
        else if (this.kind === 'roam' && this.goalT > 0 && f.pos.distanceTo(this.goal) > 3) return;
        else { want = 'roam'; at = this.roam(); }
      }
    }
    if (want !== this.kind || at.distanceTo(this.goal) > 4) { this.kind = want; this.goal.copy(at); this.goalT = 8; this.pathT = 0; }
  }

  armed() { return ['thunder', 'pulse', 'lash', 'fireball', 'disintegrate'].some(w => this.f.hasAmmo(w)); }

  /** The pickup worth walking to: wanted, there, and not too far for what it gives. */
  bestItem() {
    const { f, m } = this;
    let best = -1, bv = 4;
    m.level.items.forEach((it, i) => {
      if (!m.items[i].avail) return;
      let v = 0;
      if (isWeapon(it.kind)) {
        const w = it.kind.slice(2);
        if (!(w in f.weapons)) v = 60 + WEAPONS[w].bot[2] * 40;
        else if (f.weapons[w] < WEAPONS[w].ammo[1]) v = 20;
      } else {
        const d = ITEMS[it.kind];
        if (d.health && f.health < d.cap) v = d.health * (f.health < 50 ? 2.5 : .8);
        else if (d.armor && f.armor < d.cap) v = d.armor * .9 + 6;
        else if (d.power) v = 90;
      }
      v /= 1 + f.pos.distanceTo(it.pos) / 18;
      if (v > bv) { bv = v; best = i; }
    });
    return best;
  }

  roam() {
    const L = this.m.level, a = this.rnd() < .4 ? L.spawns : L.items;
    return a[Math.floor(this.rnd() * a.length)].pos;
  }

  around(p, r) {
    const a = this.rnd(0, Math.PI * 2), k = r * this.rnd(.3, 1);
    return this.m.level.nav.closest(_a.set(p.x + Math.cos(a) * k, p.y, p.z + Math.sin(a) * k)).p;
  }

  // --- walking ---

  repath() {
    this.pathT = this.rnd(.9, 1.3);
    const to = this.kind === 'fight' && this.target >= 0 ? this.m.fighters[this.target].pos : this.goal;
    this.path = this.m.level.nav.path(this.f.pos, to);
    this.pi = this.path.length > 1 ? 1 : 0;
  }

  steer(dt) {
    const { f, m, skill } = this, p = f.pos, P = this.path;
    let wx = 0, wz = 0, wl = 0;
    if (P.length) {
      while (this.pi < P.length - 1 && flat(P[this.pi], p) < .7 && Math.abs(P[this.pi].y - p.y) < 2.5) this.pi++;
      const q = P[Math.min(this.pi, P.length - 1)];
      wx = q.x - p.x; wz = q.z - p.z; wl = Math.hypot(wx, wz);
      if (wl < .5 && this.pi >= P.length - 1) wl = 0;
      if (wl > .1) { wx /= wl; wz /= wl; } else wx = wz = 0;
    }
    const flying = f.launched > 0 || !f.floor, fighting = this.target >= 0 && this.lostT < .3;
    this.strafeT -= dt;
    if (this.strafeT <= 0) { this.strafeT = this.rnd(.4, 1.3); if (this.rnd() < .75) this.strafe *= -1; }
    let x = wx, z = wz;
    const unit = () => { const l = Math.hypot(x, z); if (l > .05) { x /= l; z /= l; } };
    if (fighting) {
      const t = m.fighters[this.target], tx = t.pos.x - p.x, tz = t.pos.z - p.z, d = Math.hypot(tx, tz) || 1;
      const sx = -tz / d * this.strafe, sz = tx / d * this.strafe, [near, far] = WEAPONS[f.weapon].bot;
      const keep = d < near + 2 ? -1 : d > far * .8 && this.kind === 'fight' ? 1 : 0, g = skill.dodge;
      if (['home', 'flag', 'item', 'chase'].includes(this.kind)) {
        if (x || z) { x += sx * g * .5; z += sz * g * .5; unit(); } else { x = sx; z = sz; }
      } else {
        x = x * (1 - g * .6) + sx * g + tx / d * keep * .6; z = z * (1 - g * .6) + sz * g + tz / d * keep * .6;
        unit();
      }
      f.jumpIn = this.rnd() < .015 * g && f.floor && this.safe(f.vel.x + x * .1, f.vel.z + z * .1);
    } else f.jumpIn = false;
    let moving = Math.hypot(x, z) > .1;
    // never step off a ledge into the void or the fire (unless the path says to)
    const dropping = this.pi < P.length && P[this.pi].y < p.y - 1 && wl > .1;
    if (moving && f.floor && !dropping && !this.safe(x, z)) {
      if (wl > .1 && this.safe(wx, wz)) { x = wx; z = wz; } else { x = z = 0; moving = false; }
      this.strafe *= -1;
    }
    if (moving && f.floor) this.stuckT = p.distanceTo(this.last) < 2.4 * dt ? this.stuckT + dt : Math.max(0, this.stuckT - dt * 2);
    this.last.copy(p);
    if (this.stuckT > .6) f.jumpIn = true;
    if (this.stuckT > 1.6) {                                      // back off sideways for a moment, then try again
      this.stuckT = 0; m.stats.stuck++;
      m.why?.('stuck', this);
      this.pathT = this.goalT = 0; this.kind = '';
      const s = this.rnd() < .5 ? 1 : -1;
      this.un.set(-wz * s - wx * .5, 0, wx * s - wz * .5).normalize();
      this.unT = .5;
    }
    if (this.unT > 0) { this.unT -= dt; x = this.un.x; z = this.un.z; f.jumpIn = false; }
    if (flying) x = z = 0;                                        // steering could miss the landing
    const fx = -Math.sin(f.yaw), fz = -Math.cos(f.yaw);
    f.mx = -x * fz + z * fx; f.my = x * fx + z * fz;
    if (!fighting && wl > .3) {
      f.yaw = turn(f.yaw, Math.atan2(-wx, -wz), skill.turn * .7 * dt);
      f.pitch += -f.pitch * Math.min(1, dt * 3);
    }
  }

  /** True if a step that way has floor under it (not the void, not lava). */
  safe(x, z) {
    const { f, m } = this, l = Math.hypot(x, z) || 1, r = 1.4 + Math.hypot(f.vel.x, f.vel.z) * .12;
    _a.set(f.pos.x + x / l * r, f.pos.y + 2, f.pos.z + z / l * r);
    const d = m.level.ray(_a, DOWN, 30);
    return d >= 0 && !m.level.inHazard(_a.x, _a.y - d + .3, _a.z);
  }

  // --- fighting ---

  fight(dt) {
    const { f, m, skill } = this;
    f.fireIn = false;
    if (this.target < 0 || this.lostT > .3) { f.beamOn = false; return; }
    const t = m.fighters[this.target];
    if (!t.alive) { this.target = -1; return; }
    this.seenT += dt;
    const eye = f.eye(_a), at = t.centre(_b), dist = eye.distanceTo(at);
    this.pick(dist);
    const w = WEAPONS[f.weapon];
    at.y += .25;
    if (w.kind === 'projectile') {
      at.addScaledVector(t.vel, dist / w.speed * skill.lead);
      if (f.weapon === 'fireball' && t.pos.y <= f.pos.y + .5) at.y = t.pos.y + .15;
    } else if (f.weapon === 'disintegrate' && skill.aim < .05) at.copy(t.pos).setY(t.pos.y + 1.55);
    this.errT -= dt;
    if (this.errT <= 0) {
      this.errT = this.rnd(.2, .5);
      const e = skill.aim * (1 + clamp(t.vel.length() / 9, 0, 1));
      this.ex = this.gauss(e); this.ey = this.gauss(e * .6);
    }
    const dx = at.x - eye.x, dy = at.y - eye.y, dz = at.z - eye.z, k = skill.turn * dt;
    const yaw = Math.atan2(-dx, -dz), pitch = Math.atan2(dy, Math.hypot(dx, dz));
    f.yaw = turn(f.yaw, yaw + this.ex, k);
    f.pitch = clamp(f.pitch + clamp(pitch + this.ey - f.pitch, -k, k), -1.4, 1.4);
    if (this.seenT < skill.react || dist > (w.range ?? 200) + 1 || (f.weapon === 'fireball' && dist < 3)) return;
    const off = Math.abs(wrap(yaw - f.yaw)) + Math.abs(pitch - f.pitch) * .7;
    const tol = w.kind === 'pellets' ? .16 : w.radius > 2 ? .13 : .09;
    if (off < tol + .6 / Math.max(dist, 1)) f.fireIn = true;
  }

  pick(dist) {
    const f = this.f;
    if (f.raise > 0 || f.cool > .2) return;
    let best = f.weapon, bv = -1;
    for (const w of WEAPON_ORDER) {
      if (!f.hasAmmo(w)) continue;
      const [a, b, like] = WEAPONS[w].bot, v = like * (dist < a || dist > b ? .25 : 1) + (w === f.weapon ? .08 : 0);
      if (v > bv) { bv = v; best = w; }
    }
    f.switchTo(best);
  }
}

const turn = (from, to, max) => from + clamp(wrap(to - from), -max, max);
