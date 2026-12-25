// One match without drawing it: the fighters, projectiles, pickups, flags, the score and the rules.
// The host (or a game alone, which is a host with nobody connected) decides damage, frags, pickups,
// flags, spawns and the winner. Each computer moves its own fighters (its player; on the host also the
// bots), works out what its shots hit, and asks the host. The host sends everyone a snapshot twenty
// times a second and an event for everything that happens. `view` (when there is one) shows it all.
import { Vector3 } from 'three';
import D, { WEAPONS, WEAPON_ORDER, ITEMS, MODES, isWeapon } from './data.js';
import { Level, rayCapsule } from './level.js';
import { Fighter } from './fighter.js';
import { Bot } from './bot.js';

export const STEP = 1 / 60, WARMUP = 3;
const _o = new Vector3(), _d = new Vector3(), _e = new Vector3(), _p = new Vector3();
const arr = v => [v.x, v.y, v.z].map(x => Math.round(x * 1000) / 1000), vec = a => new Vector3(...a);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), flat = (a, b) => Math.hypot(a.x - b.x, a.z - b.z);

export class Match {
  constructor(cfg, arena, view = null, net = null) {
    this.cfg = cfg; this.view = view; this.net = net;
    this.mode = cfg.mode; this.teams = MODES[cfg.mode].teams;
    this.limit = cfg.limit ?? MODES[cfg.mode].limit;
    this.timeLeft = (cfg.minutes ?? MODES[cfg.mode].minutes) * 60;
    this.me = cfg.me ?? -1; this.host = !cfg.guest; this.demo = !!cfg.demo;
    this.level = arena instanceof Level ? arena : new Level(arena);
    this.seed = (cfg.seed ?? Math.random() * 2 ** 31) >>> 0;
    this.clock = 0; this.warmup = cfg.warmup ?? WARMUP; this.over = false; this.winner = null; this.overT = 0;
    this.teamScore = [0, 0];
    this.stats = { shots: 0, hits: 0, stuck: 0, self: {}, picked: {} };
    this.items = this.level.items.map(() => ({ avail: true, t: 0 }));
    this.flags = this.mode === 'ctf' ? [0, 1].map(t => ({ state: 'home', carrier: -1, pos: this.flagHome(t), t: 0 })) : [];
    this.shots = new Map(); this.gone = new Set(); this.seq = 0;
    this.wait = new Map(); this.hold = new Set(); this.doomed = new Set(); this.padCool = {}; this.teleCool = {};
    this.netT = 0; this.paused = false;
    this.fighters = []; this.bots = new Map();
    cfg.fighters.forEach((info, i) => {
      const f = new Fighter(this, i, info);
      f.local = (info.peer ?? 1) === this.myPeer && (!f.isBot || this.host);
      f.score = { frags: 0, deaths: 0, caps: 0 };
      this.fighters.push(f);
    });
    for (const f of this.fighters) if ((this.host && f.isBot) || (f.id === this.me && cfg.autopilot)) this.bots.set(f.id, new Bot(this, f));
  }

  /** After the view is ready: everyone appears. */
  begin() { if (this.host) this.fighters.forEach(f => this.spawn(f)); }

  get myPeer() { return this.net ? this.net.myId : 1; }
  get player() { return this.fighters[this.me]; }
  rnd() { let t = (this.seed = (this.seed + 0x6d2b79f5) >>> 0); t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }
  flagHome(t) { return this.level.flags[t].clone().setY(this.level.flags[t].y + .3); }
  own(name, f) { if (!f || f.id === this.me) this.view?.own(name); }

  step(dt = STEP) {
    this.clock += dt;
    if (this.warmup > 0) this.warmup -= dt;
    const frozen = this.warmup > 0 || this.over;
    for (const b of this.bots.values()) {
      if (!frozen) b.update(dt);
      else { b.f.mx = b.f.my = 0; b.f.fireIn = false; }
    }
    for (const f of this.fighters) {
      if (!f.local) continue;
      if (frozen) { f.mx = f.my = 0; f.jumpIn = false; }
      f.step(dt);
      if (!f.alive) { f.deadT += dt; continue; }
      this.touch(f);
      if (f.fireIn && !frozen) this.fire(f); else f.beamOn = false;
    }
    this.stepShots(dt);
    if (this.host) this.rule(dt);
    if (this.net && (this.netT += dt) >= .05) {
      this.netT = 0;
      if (this.host) this.net.broadcast(this.pack()); else this.net.sendState(this.packOwn());
    }
  }

  /** Every drawn frame: puppets follow what came over the network. */
  frame(dt, now) {
    for (const f of this.fighters) if (!f.local) { f.follow(now); f.spawnT += dt; if (!f.alive) f.deadT += dt; }
  }

  // --- touching the arena: pads, portals, lava, the void ---

  touch(f) {
    const p = f.pos, L = this.level;
    for (const pd of L.pads) if (this.clock > (this.padCool[f.id] || 0) && flat(p, pd.pos) < 1.15 && p.y - pd.pos.y > -.3 && p.y - pd.pos.y < .7) {
      this.padCool[f.id] = this.clock + .5;
      f.launch(pd.vel);
      this.view?.pad(f, pd);
    }
    for (const t of L.teles) if (this.clock > (this.teleCool[f.id] || 0) && flat(p, t.pos) < 1 && p.y - t.pos.y > -.4 && p.y - t.pos.y < 2.2) {
      this.teleCool[f.id] = this.clock + .6;
      const from = p.clone();
      f.teleport(_p.copy(t.dest).setY(t.dest.y + .05), t.yaw);
      this.view?.teleport(f, from, t.dest);
    }
    if (this.doomed.has(f.id)) return;
    const c = p.y < L.killY ? 'void' : L.inHazard(p.x, p.y + .2, p.z) ? 'lava' : '';
    if (c) { this.doomed.add(f.id); this.why?.('fall', f); this.request({ t: 'suicide', f: f.id, c }); }
  }

  // --- shooting ---

  /** Fires the held weapon if it is ready: works out hits as this computer sees them and tells the host. */
  fire(f) {
    if (!f.alive || f.cool > 0 || f.raise > 0) return;
    const w = f.weapon, d = WEAPONS[w];
    if (!f.hasAmmo(w)) { f.beamOn = false; if (f.id === this.me && !f.isBot) this.own('empty'); f.autoSwitch(); return; }
    if (f.weapons[w] > 0) f.weapons[w]--;
    f.cool = d.rate * (f.power('haste') ? .75 : 1);
    const o = f.eye(new Vector3()), dir = f.aim(new Vector3()), muzzle = this.muzzle(f), hits = [], ends = [];
    this.stats.shots++;
    if (d.kind === 'projectile') {
      const id = f.id * 1e6 + ++this.seq, start = o.addScaledVector(dir, .6).addScaledVector(_p.subVectors(muzzle, f.eye(_e)), .4), v = dir.multiplyScalar(d.speed);
      this.addShot(id, w, start, v, f.id);
      this.view?.shot(f, w, muzzle, [], []);
      this.request({ t: 'proj', id, w, o: arr(start), v: arr(v), f: f.id });
      return;
    }
    const norms = [];
    if (d.kind === 'rail') {
      const r = this.trace(f, o, dir, d.range, true);
      for (const [id, head] of r.targets) hits.push([id, head ? d.head : d.dmg, head]);
      ends.push(r.end); norms.push(r.n);
    } else for (let k = 0; k < (d.pellets || 1); k++) {
      const r = this.trace(f, o, this.spread(dir, d.spread || 0), d.range);
      if (r.target >= 0) hits.push([r.target, d.dmg, false]);
      ends.push(r.end); norms.push(r.n);
    }
    if (d.kind === 'beam') { f.beamOn = true; f.beamEnd = ends[0]; }
    if (hits.length) this.stats.hits++;
    this.view?.shot(f, w, muzzle, ends, norms);
    this.request({ t: 'fire', f: f.id, w, o: arr(muzzle), e: ends.map(arr), h: hits });
  }

  muzzle(f, out = new Vector3()) {
    f.aim(_d); f.eye(out).addScaledVector(_d, .55);
    out.x += Math.cos(f.yaw) * .16; out.z -= Math.sin(f.yaw) * .16; out.y -= .14;
    return out;
  }

  spread(dir, s) {
    if (s <= 0) return dir;
    const side = new Vector3().crossVectors(dir, _e.set(0, 1, 0)).normalize(), up = new Vector3().crossVectors(side, dir);
    const a = this.rnd() * Math.PI * 2, r = Math.sqrt(this.rnd()) * s;
    return dir.clone().addScaledVector(side, Math.cos(a) * r).addScaledVector(up, Math.sin(a) * r).normalize();
  }

  /** What a shot hits first; or, piercing, every fighter on the way to a wall. */
  trace(f, o, dir, range, pierce = false) {
    const n = new Vector3(), wall = this.level.ray(o, dir, range, n), max = wall < 0 ? range : wall, on = [];
    for (const t of this.fighters) {
      if (t === f || !t.alive) continue;
      const d = rayCapsule(o, dir, max, t.pos, D.RADIUS, D.HEIGHT);
      if (d >= 0) on.push([d, t.id, o.y + dir.y * d - t.pos.y > D.HEAD_Y]);
    }
    on.sort((a, b) => a[0] - b[0]);
    const end = d => o.clone().addScaledVector(dir, d);
    if (!pierce && on.length) return { target: on[0][1], end: end(on[0][0]), targets: [], n: null };
    return { target: -1, end: end(max), targets: on.map(x => [x[1], x[2]]), n: wall < 0 ? null : n };
  }

  addShot(id, w, pos, vel, owner) {
    if (this.shots.has(id) || this.gone.has(id)) return;
    const s = { id, w, pos: pos.clone(), vel: vel.clone(), owner, t: 0 };
    this.shots.set(id, s);
    this.view?.addShot(s);
  }

  stepShots(dt) {
    for (const s of [...this.shots.values()]) {
      s.t += dt;
      const sp = s.vel.length(), l = sp * dt;
      _d.copy(s.vel).divideScalar(sp);
      let hit = this.level.ray(s.pos, _d, l), direct = -1;
      for (const f of this.fighters) {
        if (!f.alive || f.id === s.owner) continue;
        const d = rayCapsule(s.pos, _d, hit < 0 ? l : hit, f.pos, D.RADIUS, D.HEIGHT);
        if (d >= 0) { hit = d; direct = f.id; }
      }
      if (hit >= 0) {
        const at = s.pos.clone().addScaledVector(_d, hit - .15);
        if (this.host) this.explode(s, at, direct); else this.boom(s.id, s.w, at, s.owner);
      } else if (s.t > 6) this.dropShot(s.id);
      else s.pos.addScaledVector(s.vel, dt);
    }
  }

  dropShot(id) { const s = this.shots.get(id); if (s) { this.shots.delete(id); this.view?.dropShot(s); } }

  /** Host: a projectile goes off. */
  explode(s, at, direct) {
    const w = WEAPONS[s.w], r = w.radius + .4;
    if (direct >= 0) this.damage(this.fighters[direct], s.owner, w.dmg, s.w);
    for (const f of this.fighters) {
      if (!f.alive || f.id === direct) continue;
      const c = f.centre(new Vector3()), d = c.distanceTo(at);
      if (d < r && this.level.clear(at, c)) { const n = Math.floor(w.splash * (1 - d / r)); if (n > 0) this.damage(f, s.owner, n, s.w); }
    }
    this.boom(s.id, s.w, at, s.owner);
    this.event({ t: 'boom', id: s.id, p: arr(at), w: s.w, o: s.owner }, true);
  }

  /** An explosion seen here: the effect, and a push for the fighters this computer moves. */
  boom(id, w, at, owner) {
    this.dropShot(id);
    if (this.gone.has(id)) return;
    this.gone.add(id);
    const d = WEAPONS[w], r = d.radius + .6;
    for (const f of this.fighters) {
      if (!f.local || !f.alive) continue;
      const c = f.centre(new Vector3()), l = c.distanceTo(at);
      if (l >= r) continue;
      const k = d.knock * (1 - l / r) * (f.id === owner ? 1.15 : 1);
      f.shove((l < .05 ? c.set(0, 1, 0) : c.sub(at).normalize()).multiplyScalar(k).setY(c.y + k * .25));
    }
    this.view?.boom(w, at, d.radius);
  }

  // --- rules (host) ---

  damage(t, by, n, w, head = false) {
    if (!this.host || !t.alive || this.over) return;
    const a = this.fighters[by];
    if (a && a !== t && this.teams && a.team === t.team) return;
    if (a?.power('overload')) n = Math.floor(n * D.OVERLOAD_MULT);
    if (a === t) n = Math.floor(n * D.SELF_DAMAGE);
    if (t.spawnT < .5 && a !== t) n = Math.floor(n / 2);
    const save = Math.min(t.armor, Math.ceil(n * D.ARMOR_ABSORB));
    t.armor -= save; t.health -= n - save;
    if (a && a !== t) { t.lastHitBy = by; t.hitAt = this.clock; }
    this.event({ t: 'dmg', v: t.id, a: by, n, h: t.health, ar: t.armor });
    if (t.health <= 0) this.kill(t, by, w, head);
  }

  kill(t, by, w, head = false) {
    t.score.deaths++;
    if (by >= 0 && by !== t.id) {
      this.fighters[by].score.frags++;
      if (this.mode === 'tdm') this.teamScore[this.fighters[by].team]++;
    } else {
      this.stats.self[w] = (this.stats.self[w] || 0) + 1;
      t.score.frags--;
      if (this.mode === 'tdm') this.teamScore[t.team]--;
    }
    if (t.carrying >= 0) this.dropFlag(t);
    this.wait.set(t.id, t.isBot ? 1.6 + this.rnd() : 6);
    this.event({ t: 'kill', v: t.id, k: by, w, hd: head });
    this.checkWin();
  }

  spawn(f) {
    const ctf = this.mode === 'ctf';
    let best = this.level.spawns.filter(s => !ctf || s.team === f.team).map(s => {
      let near = 1e9;
      for (const o of this.fighters) if (o !== f && o.alive && (!this.teams || o.team !== f.team)) near = Math.min(near, o.pos.distanceTo(s.pos));
      return [Math.min(near, 1e6) + this.rnd() * 6, s];
    });
    if (!best.length) best = this.level.spawns.map(s => [this.rnd(), s]);
    best.sort((a, b) => b[0] - a[0]);
    const s = best[Math.floor(this.rnd() * Math.min(3, best.length))][1];
    this.event({ t: 'spawn', f: f.id, p: [s.pos.x, s.pos.y + .1, s.pos.z], y: s.yaw });
  }

  rule(dt) {
    if (this.over) { this.overT += dt; return; }
    if (this.warmup <= 0 && (this.timeLeft -= dt) <= 0) { this.timeLeft = 0; this.end(); return; }
    for (const [id, t] of this.wait) {
      if (t - dt > 0) { this.wait.set(id, t - dt); continue; }
      this.wait.delete(id);
      if (!this.fighters[id].alive) this.spawn(this.fighters[id]);
    }
    for (const f of this.fighters) {
      if (!f.alive) continue;
      for (const p in f.powers) if ((f.powers[p] -= dt) <= 0) delete f.powers[p];
      if (f.health > 100 && (f.decay += dt) >= 1) { f.decay = 0; f.health--; }
    }
    this.items.forEach((s, i) => {
      if (!s.avail) { if ((s.t -= dt) <= 0) s.avail = true; return; }
      const it = this.level.items[i];
      const f = this.fighters.find(f => f.alive && flat(f.pos, it.pos) < 1.25 && f.pos.y - it.pos.y > -.8 && f.pos.y - it.pos.y < 1.6 && this.wants(f, it.kind));
      if (f) this.take(i, f);
    });
    if (this.mode === 'ctf') this.flagRules(dt);
  }

  /** Whether a fighter would pick this up now (full health ignores salves, and so on). */
  wants(f, kind) {
    if (isWeapon(kind)) { const w = kind.slice(2); return !f.local || !(w in f.weapons) || f.weapons[w] < WEAPONS[w].ammo[2]; }
    const d = ITEMS[kind];
    return d.health ? f.health < d.cap : d.armor ? f.armor < d.cap : true;
  }

  take(i, f) {
    const kind = this.level.items[i].kind, d = ITEMS[kind], s = this.items[i];
    this.stats.picked[i] = (this.stats.picked[i] || 0) + 1;
    s.avail = false; s.t = d ? d.respawn : D.WEAPON_RESPAWN;
    if (d?.health) f.health = Math.min(d.cap, f.health + d.health);
    if (d?.armor) f.armor = Math.min(d.cap, f.armor + d.armor);
    if (d?.power) f.powers[d.power] = d.time;
    this.event({ t: 'pick', i, f: f.id, h: f.health, ar: f.armor });
  }

  flagRules(dt) {
    this.flags.forEach((fl, t) => {
      if (fl.state === 'carried') {
        const c = this.fighters[fl.carrier];
        fl.pos.copy(c.pos).setY(c.pos.y + .2);
        if (this.flags[c.team].state === 'home' && c.pos.distanceTo(this.level.flags[c.team]) < 2.2) {
          c.score.caps++; this.teamScore[c.team]++;
          this.event({ t: 'flag', k: 'capture', team: t, f: c.id });
          this.checkWin();
        }
        return;
      }
      if (fl.state === 'dropped' && (fl.t -= dt) <= 0) return this.event({ t: 'flag', k: 'return', team: t, f: -1 });
      for (const f of this.fighters) {
        if (!f.alive || f.pos.distanceTo(fl.pos) > 1.6) continue;
        if (f.team !== t) { this.event({ t: 'flag', k: 'take', team: t, f: f.id }); break; }
        if (fl.state === 'dropped') { this.event({ t: 'flag', k: 'return', team: t, f: f.id }); break; }
      }
    });
  }

  dropFlag(f) {
    const t = f.carrying, p = f.pos;
    if (p.y < this.level.killY + 2 || this.level.inHazard(p.x, p.y + .2, p.z)) { f.carrying = -1; return this.event({ t: 'flag', k: 'return', team: t, f: -1 }); }
    const d = this.level.ray(_o.copy(p).setY(p.y + 1), _d.set(0, -1, 0), 31);
    this.event({ t: 'flag', k: 'drop', team: t, f: f.id, p: [p.x, (d < 0 ? p.y : p.y + 1 - d) + .1, p.z] });
  }

  checkWin() {
    if (!this.over && (this.teams ? this.teamScore.some(s => s >= this.limit) : this.fighters.some(f => f.score.frags >= this.limit))) this.end();
  }

  end() {
    const e = { t: 'over', team: -1, f: -1 };
    if (this.teams) { const [a, b] = this.teamScore; if (a !== b) e.team = a > b ? 0 : 1; }
    else { const s = this.standings(); if (s.length < 2 || s[0].score.frags > s[1].score.frags) e.f = s[0].id; }
    this.event(e);
  }

  // --- events ---

  /** Host: something happened, here and on every guest. */
  event(e, shown = false, except = 0) { if (!shown) this.apply(e); this.net?.event(e, except); }
  /** A fighter's owner asks the host for something (a shot, a respawn). */
  request(e) { if (this.host) this.onRequest(e, 1); else this.net.request(e); }
  netRequest(e, peer) { const f = this.fighters[e.f]; if (this.host && f && (f.info.peer ?? 1) === peer) this.onRequest(e, peer); }

  onRequest(e, peer) {
    const f = this.fighters[e.f];
    if (e.t === 'fire' && f.alive && WEAPONS[e.w]) {
      for (const [t, n, hd] of e.h) if (this.fighters[t]) this.damage(this.fighters[t], f.id, clamp(n | 0, 0, 150), e.w, !!hd);
      const fx = { t: 'fx', f: f.id, w: e.w, o: e.o, e: e.e };
      this.event(fx, peer === 1, peer);
    } else if (e.t === 'proj' && f.alive && WEAPONS[e.w]) {
      this.event({ t: 'proj', id: e.id, w: e.w, o: e.o, v: e.v, f: f.id }, peer === 1, peer);
    } else if (e.t === 'respawn' && !f.alive && !this.over) this.wait.set(f.id, 0);
    else if (e.t === 'suicide' && f.alive) {
      // knocked off by someone in the last few seconds: their frag
      f.health = 0;
      this.kill(f, this.clock - f.hitAt < 4 ? f.lastHitBy : -1, e.c);
    }
  }

  apply(e) {
    const f = this.fighters[e.f], v = this.view;
    switch (e.t) {
      case 'fx': if (!f.local) v?.shot(f, e.w, vec(e.o), e.e.map(vec), []); break;
      case 'proj': if (!f.local) { this.addShot(e.id, e.w, vec(e.o), vec(e.v), f.id); v?.shot(f, e.w, vec(e.o), [], []); } break;
      case 'boom': this.boom(e.id, e.w, vec(e.p), e.o); break;
      case 'dmg': { const t = this.fighters[e.v]; t.health = e.h; t.armor = e.ar; v?.hurt(t, this.fighters[e.a], e.n); break; }
      case 'kill': {
        const t = this.fighters[e.v];
        t.alive = false; t.health = Math.min(t.health, 0); t.deadT = 0; t.beamOn = false; t.carrying = -1; t.zoom = false;
        v?.killed(t, e.k === e.v ? null : this.fighters[e.k], e.w, e.hd);
        break;
      }
      case 'spawn':
        f.alive = true; f.health = D.START_HEALTH; f.armor = 0; f.powers = {}; f.carrying = -1; f.deadT = f.spawnT = 0; f.lastHitBy = -1; f.hitAt = -99;
        this.doomed.delete(f.id); this.hold.delete(f.id);
        f.pos.set(...e.p); f.prev.copy(f.pos); f.yaw = e.y; f.snaps.length = 0; f.vel.set(0, 0, 0);
        if (f.local) { f.pitch = 0; f.resetLoadout(); }
        v?.spawned(f);
        break;
      case 'pick': {
        const kind = this.level.items[e.i].kind;
        this.items[e.i].avail = false;
        f.health = e.h; f.armor = e.ar;
        if (isWeapon(kind)) { if (f.local) f.giveWeapon(kind.slice(2)); }
        else if (ITEMS[kind].power) f.powers[ITEMS[kind].power] = ITEMS[kind].time;
        v?.picked(f, kind, e.i);
        break;
      }
      case 'flag': {
        const fl = this.flags[e.team];
        if (f) f.carrying = e.k === 'take' ? e.team : -1;
        fl.carrier = e.k === 'take' ? e.f : -1;
        fl.state = { take: 'carried', drop: 'dropped' }[e.k] || 'home';
        if (e.k === 'drop') { fl.pos.set(...e.p); fl.t = D.FLAG_RETURN; }
        if (fl.state === 'home') fl.pos.copy(this.flagHome(e.team));
        v?.flag(e.k, e.team, f);
        break;
      }
      case 'over': this.over = true; this.winner = e; this.overT = 0; v?.ended(e); break;
    }
  }

  // --- snapshots ---

  /** Host: the match in a few hundred bytes. */
  pack() {
    const b = new Writer(64 + this.fighters.length * 48 + this.items.length);
    b.u8(1); b.f32(this.timeLeft); b.i16(this.teamScore[0]); b.i16(this.teamScore[1]); b.f32(this.warmup); b.u8(this.fighters.length);
    for (const f of this.fighters) {
      b.u8((f.alive ? 1 : 0) | (f.beamOn ? 2 : 0));
      b.v3(f.pos); b.v3(f.vel); b.f32(f.yaw); b.f32(f.pitch); b.u8(WEAPON_ORDER.indexOf(f.weapon));
      b.i16(f.health); b.i16(f.armor); b.u8(Math.ceil(f.powers.overload || 0)); b.u8(Math.ceil(f.powers.haste || 0)); b.i8(f.carrying);
      b.i16(f.score.frags); b.i16(f.score.deaths); b.i16(f.score.caps);
    }
    for (const s of this.items) b.u8(s.avail ? 1 : 0);
    for (const fl of this.flags) { b.u8(['home', 'carried', 'dropped'].indexOf(fl.state)); b.i8(fl.carrier); b.v3(fl.pos); }
    return b.done();
  }

  unpack(buf, now) {
    const b = new Reader(buf); b.u8();
    this.timeLeft = b.f32(); this.teamScore = [b.i16(), b.i16()]; this.warmup = b.f32();
    const n = b.u8();
    for (let i = 0; i < n; i++) {
      const f = this.fighters[i], fl = b.u8(), p = b.v3(), v = b.v3(), yaw = b.f32(), pitch = b.f32(), w = b.u8();
      f.health = b.i16(); f.armor = b.i16();
      const ov = b.u8(), ha = b.u8();
      f.powers = { ...(ov && { overload: ov }), ...(ha && { haste: ha }) };
      f.carrying = b.i8();
      f.score = { frags: b.i16(), deaths: b.i16(), caps: b.i16() };
      if (f.local) continue;
      f.beamOn = !!(fl & 2); f.weapon = WEAPON_ORDER[w] || f.weapon;
      if (f.alive) f.addSnap(now, p, yaw, pitch, v);
    }
    for (const s of this.items) s.avail = !!b.u8();
    for (const fl of this.flags) { fl.state = ['home', 'carried', 'dropped'][b.u8()]; fl.carrier = b.i8(); fl.pos.copy(b.v3()); }
  }

  /** A guest: where its own fighter is. */
  packOwn() {
    const f = this.player, b = new Writer(48);
    b.u8(2); b.u8(f.id); b.u8((f.beamOn ? 1 : 0) | (f.alive ? 2 : 0)); b.v3(f.pos); b.v3(f.vel); b.f32(f.yaw); b.f32(f.pitch); b.u8(WEAPON_ORDER.indexOf(f.weapon));
    return b.done();
  }

  netState(peer, buf, now) {
    const b = new Reader(buf); b.u8();
    const f = this.fighters[b.u8()], fl = b.u8(), p = b.v3(), v = b.v3(), yaw = b.f32(), pitch = b.f32(), w = b.u8();
    if (!f || f.local || (f.info.peer ?? 1) !== peer || ![p.x, p.y, p.z, v.x, v.y, v.z, yaw, pitch].every(Number.isFinite)) return;
    f.beamOn = !!(fl & 1); f.weapon = WEAPON_ORDER[w] || f.weapon;
    if (f.alive) f.addSnap(now, p, yaw, pitch, v);
  }

  /** Host: someone left; their fighter becomes a bot so the teams stay even. */
  peerLeft(peer) {
    for (const f of this.fighters) if ((f.info.peer ?? 1) === peer && !f.isBot) {
      f.info = { ...f.info, peer: 1, bot: 1, name: f.info.name + ' (bot)' };
      f.local = true; f.snaps.length = 0; f.vel.set(0, 0, 0); f.beamOn = false;
      this.bots.set(f.id, new Bot(this, f));
    }
  }

  /** Fighters, best first. */
  standings() {
    const v = f => f.score.frags * 10 + f.score.caps * 50;
    return [...this.fighters].sort((a, b) => v(b) - v(a) || a.score.deaths - b.score.deaths);
  }
}

class Writer {
  constructor(n) { this.d = new DataView(new ArrayBuffer(n)); this.i = 0; }
  u8(v) { this.d.setUint8(this.i, v); this.i += 1; }
  i8(v) { this.d.setInt8(this.i, v); this.i += 1; }
  i16(v) { this.d.setInt16(this.i, v); this.i += 2; }
  f32(v) { this.d.setFloat32(this.i, v); this.i += 4; }
  v3(v) { this.f32(v.x); this.f32(v.y); this.f32(v.z); }
  done() { return this.d.buffer.slice(0, this.i); }
}

class Reader {
  constructor(b) { this.d = new DataView(b); this.i = 0; }
  u8() { return this.d.getUint8(this.i++); }
  i8() { return this.d.getInt8(this.i++); }
  i16() { this.i += 2; return this.d.getInt16(this.i - 2); }
  f32() { this.i += 4; return this.d.getFloat32(this.i - 4); }
  v3() { return new Vector3(this.f32(), this.f32(), this.f32()); }
}

/** The line-up: people first, bots fill up to `total`; teams alternate. */
export function lineup(people, total, skill, mode, order = D.WALKER_ORDER) {
  const out = people.map(p => ({ ...p })), free = order.filter(w => !out.some(p => p.walker === w));
  while (out.length < Math.min(Math.max(total, out.length), D.MAX_FIGHTERS)) {
    const w = free.shift() || order[out.length % order.length];
    out.push({ name: D.WALKERS[w].name, walker: w, peer: 1, bot: skill });
  }
  const n = [0, 0];
  for (const f of out) if (f.team === 0 || f.team === 1) n[f.team]++;
  for (const f of out) if (!MODES[mode].teams) f.team = -1; else if (f.team !== 0 && f.team !== 1) { f.team = n[0] <= n[1] ? 0 : 1; n[f.team]++; }
  return out;
}
