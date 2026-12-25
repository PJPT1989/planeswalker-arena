// One planeswalker in the arena, without its looks: a capsule that runs, jumps and is thrown by
// pads, the weapons it carries and its health. Moved here by its inputs (`local`: the player, or a
// bot on the host) with Quake-style acceleration, or a puppet that follows network snapshots.
import { Vector3 } from 'three';
import D, { WEAPONS, WEAPON_ORDER } from './data.js';
import { ballVs } from './level.js';

const STEP = .55, FLOOR = Math.cos(47 * Math.PI / 180), R = D.RADIUS, BALLS = [R, D.HEIGHT / 2, D.HEIGHT - R];
const _n = new Vector3(), _v = new Vector3(), _w = new Vector3();

export class Fighter {
  constructor(match, id, info) {
    this.m = match; this.id = id; this.info = info;
    this.team = info.team ?? -1;
    this.local = false; this.alive = false;
    this.pos = new Vector3(0, -100 - id * 3, 0); this.prev = this.pos.clone(); this.vel = new Vector3();
    this.yaw = 0; this.pitch = 0;
    this.health = 100; this.armor = 0;
    this.powers = {};                  // overload / haste: seconds left
    this.carrying = -1;                // the team whose flag it carries
    this.mx = 0; this.my = 0;          // inputs: right, forward
    this.jumpIn = this.fireIn = this.zoom = this.beamOn = false;
    this.launched = 0; this.airT = 0; this.floor = false; this.wall = false;
    this.spawnT = 0; this.deadT = 0; this.lastHitBy = -1; this.hitAt = -99; this.decay = 0;
    this.stride = 0;                   // metres walked, for steps and legs
    this.snaps = [];
    this.near = [];
    this.resetLoadout();
  }

  get isBot() { return (this.info.bot ?? -1) >= 0; }
  get name() { return this.info.name ?? '?'; }
  get walker() { return this.info.walker ?? 'chandra'; }
  eye(o = new Vector3()) { return o.copy(this.pos).setY(this.pos.y + D.EYE); }
  centre(o = new Vector3()) { return o.copy(this.pos).setY(this.pos.y + 1); }
  aim(o = new Vector3()) { const c = Math.cos(this.pitch); return o.set(-Math.sin(this.yaw) * c, Math.sin(this.pitch), -Math.cos(this.yaw) * c); }
  power(p) { return (this.powers[p] || 0) > 0; }

  // --- loadout ---

  resetLoadout() {
    this.weapons = Object.fromEntries(D.START_WEAPONS.map(w => [w, WEAPONS[w].ammo[0]]));
    this.weapon = 'repeater'; this.lastWeapon = 'blade';
    this.cool = 0; this.raise = .3;
  }

  hasAmmo(w) { return w in this.weapons && this.weapons[w] !== 0; }

  giveWeapon(w) {
    const [first, more, max] = WEAPONS[w].ammo, had = w in this.weapons;
    this.weapons[w] = Math.min(max, had ? this.weapons[w] + more : first);
    if (!had && WEAPON_ORDER.indexOf(w) > WEAPON_ORDER.indexOf(this.weapon) && !this.fireIn) this.switchTo(w);
  }

  switchTo(w) {
    if (w === this.weapon || !this.hasAmmo(w)) return;
    this.lastWeapon = this.weapon; this.weapon = w;
    this.raise = .25; this.beamOn = false;
    if (this.local && !this.isBot) this.m.own('switch');
  }

  cycle(dir) {
    const n = WEAPON_ORDER.length;
    for (let k = 1, i = WEAPON_ORDER.indexOf(this.weapon); k <= n; k++) {
      const w = WEAPON_ORDER[(((i + dir * k) % n) + n) % n];
      if (this.hasAmmo(w)) return this.switchTo(w);
    }
  }

  /** Out of ammo: the best weapon that still has some. */
  autoSwitch() {
    this.switchTo([...WEAPON_ORDER].reverse().find(w => w !== 'blade' && w !== 'disintegrate' && this.hasAmmo(w)) || 'blade');
  }

  // --- moving ---

  step(dt) {
    this.prev.copy(this.pos);
    this.cool = Math.max(0, this.cool - dt);
    this.raise = Math.max(0, this.raise - dt);
    this.spawnT += dt;
    if (!this.alive) return;
    const v = this.vel, top = D.RUN_SPEED * (this.power('haste') ? D.HASTE_MULT : 1);
    const fx = -Math.sin(this.yaw), fz = -Math.cos(this.yaw);
    let wx = fx * this.my - fz * this.mx, wz = fz * this.my + fx * this.mx;
    const l = Math.hypot(wx, wz), want = Math.min(l, 1) * top;
    if (l > 0) { wx /= l; wz /= l; }
    const grounded = this.floor && this.launched <= 0;
    this.launched = Math.max(0, this.launched - dt);
    if (grounded) {
      if (this.airT > .35 && !this.isBot) this.m.own('land');
      this.airT = 0;
      const hs = Math.hypot(v.x, v.z);
      if (hs > 0) { const k = Math.max(hs - Math.max(hs, D.STOP_SPEED) * D.FRICTION * dt, 0) / hs; v.x *= k; v.z *= k; }
      this.push(wx, wz, want, D.GROUND_ACCEL, dt);
      if (this.jumpIn) { v.y = D.JUMP_SPEED; this.launched = .1; if (!this.isBot) this.m.own('jump', this); }
      else v.y = Math.min(v.y, 0);
    } else {
      this.airT += dt;
      this.push(wx, wz, want, D.AIR_ACCEL, dt);
      v.y -= D.GRAVITY * dt;
    }
    this.slide(dt, grounded && this.launched <= 0, wx, wz, want);
    if (this.floor) this.stride += Math.hypot(this.pos.x - this.prev.x, this.pos.z - this.prev.z);
  }

  push(wx, wz, want, accel, dt) {
    if (want <= 0) return;
    const add = want - (this.vel.x * wx + this.vel.z * wz);
    if (add <= 0) return;
    const a = Math.min(accel * dt * want, add);
    this.vel.x += wx * a; this.vel.z += wz * a;
  }

  slide(dt, grounded, wx, wz, want) {
    const v = this.vel, dist = v.length() * dt, n = Math.max(1, Math.ceil(dist / .18));
    this.m.level.near(this.pos, R + dist + .1, D.HEIGHT + dist + STEP, this.near);
    this.floor = this.wall = false;
    const x0 = this.pos.x, z0 = this.pos.z;
    for (let i = 0; i < n; i++) {
      this.pos.addScaledVector(v, dt / n);
      this.resolve(this.pos, v);
    }
    if (!grounded) return;
    if (this.wall && want > 0 && Math.hypot(this.pos.x - x0, this.pos.z - z0) < want * dt * .8) this.stepUp(wx * want * dt, wz * want * dt);
    if (!this.floor) {                                            // keep to the ground down slopes and low steps
      _w.copy(this.pos);
      for (let d = 0; d < .46 && !this.floor; d += .09) { this.pos.y -= .09; this.resolve(this.pos, null); }
      if (this.floor) v.y = 0; else this.pos.copy(_w);
    }
  }

  /** Moves the capsule out of whatever it is in; velocity loses the part that goes into it. */
  resolve(p, v) {
    for (let it = 0; it < 4; it++) {
      let deep = 0, up = 0;
      const nx = _v.set(0, 0, 0);
      for (const s of this.near) for (const h of BALLS) {
        const d = ballVs(s, p.x, p.y + h, p.z, R, _n);
        if (d <= 0) continue;
        if (_n.y > FLOOR) { this.floor = true; up = Math.max(up, d / _n.y); if (v && v.y < 0 && this.launched <= 0) v.y = 0; }
        else if (d > deep) { deep = d; nx.copy(_n); }
      }
      if (deep <= 0 && up <= 0) return;
      p.y += up;
      if (deep > up * .3) {
        if (nx.y > -.6 && nx.y < FLOOR) {                         // a wall: sideways only
          const l = Math.hypot(nx.x, nx.z) || 1;
          if (nx.y < .02 && nx.y > -.02 || !this.floor) { p.addScaledVector(nx, deep); } else { p.x += nx.x / l * deep / l; p.z += nx.z / l * deep / l; }
          this.wall = true;
          if (v) { const k = (v.x * nx.x + v.z * nx.z) / l; if (k < 0) { v.x -= nx.x / l * k; v.z -= nx.z / l * k; } }
        } else {
          p.addScaledVector(nx, deep);
          if (v && v.y > 0) v.y = 0;
        }
      }
    }
  }

  blocked(p) {
    for (const s of this.near) for (const h of BALLS) if (ballVs(s, p.x, p.y + h, p.z, R - .02, _n) > 0) return true;
    return false;
  }

  /** Walks up a low ledge the way Quake does: lift, move, drop back. */
  stepUp(dx, dz) {
    const at = this.pos, p = _w.copy(at), l = Math.hypot(dx, dz) || 1, reach = Math.max(l, .12);
    p.y += STEP;
    if (this.blocked(p)) return;
    p.x += dx / l * reach; p.z += dz / l * reach;
    if (this.blocked(p)) return;
    for (let d = 0; d < STEP; d += .05) {
      p.y -= .05;
      if (!this.blocked(p)) continue;
      p.y += .05;
      break;
    }
    if (p.y < at.y + .03) return;
    at.copy(p);
    this.floor = true;
    this.vel.set(dx / l * Math.max(4, l * 60), 0, dz / l * Math.max(4, l * 60));
  }

  launch(v) { this.vel.copy(v); this.launched = .35; this.airT = 0; this.floor = false; }

  teleport(p, yaw) {
    this.pos.copy(p); this.prev.copy(p); this.yaw = yaw;
    this.vel.set(-Math.sin(yaw) * 7, 0, -Math.cos(yaw) * 7);
    this.snaps.length = 0;
  }

  shove(v) { this.vel.add(v); if (v.y > 1) { this.launched = Math.max(this.launched, .15); this.floor = false; } }

  // --- puppets: shown where they were 100 ms ago, between two snapshots ---

  addSnap(t, p, yaw, pitch, v) { this.snaps.push({ t, p, yaw, pitch, v }); if (this.snaps.length > 8) this.snaps.shift(); }

  follow(now) {
    const S = this.snaps;
    if (!S.length) return;
    const t = now - .1, last = S[S.length - 1];
    this.prev.copy(this.pos);
    if (t >= last.t) {
      this.pos.copy(last.p).addScaledVector(last.v, Math.min(t - last.t, .25));
      this.yaw = last.yaw; this.pitch = last.pitch;
    } else if (t <= S[0].t) {
      this.pos.copy(S[0].p); this.yaw = S[0].yaw; this.pitch = S[0].pitch;
    } else {
      const i = S.findIndex(s => s.t >= t), a = S[i - 1], b = S[i], k = (t - a.t) / Math.max(b.t - a.t, .001);
      this.pos.lerpVectors(a.p, b.p, k);
      this.yaw = a.yaw + wrap(b.yaw - a.yaw) * k; this.pitch = a.pitch + (b.pitch - a.pitch) * k;
    }
    this.vel.copy(last.v);
    this.floor = Math.abs(last.v.y) < 1.5;
    if (this.floor) this.stride += Math.min(1, Math.hypot(this.pos.x - this.prev.x, this.pos.z - this.prev.z));
  }
}

export const wrap = a => a - Math.PI * 2 * Math.round(a / (Math.PI * 2));
