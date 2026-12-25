// The game's sound: recordings (public/assets/audio, cut by tools/gen_audio.py) placed in the arena
// round the player's head, the announcer, the arena's own noises and the music. Files are fetched
// after the first click, which browsers want before anything may sound.
import SOUNDS from './sounds.json';

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
// how soon the same sound may play again (seconds)
const PAD = .12;                 // seconds before and after a loop in its file, see gen_audio.py
const GAP = { repeater: .05, pulse: .05, pop: .06, blade_hit: .1, ricochet: .08, overload: .3, step_: .05 };
// how far each carries (metres to half as loud)
const REACH = { boom: 17, thunder: 13, disintegrate: 16, fireball: 11, step_: 4.5, item_back: 5, ricochet: 6, respawn: 7, pad: 9 };

export class Audio {
  constructor(set) { this.set = set; this.buffers = {}; this.last = {}; this.loops = {}; this.ear = { x: 0, y: 0, z: 0, rx: 1, rz: 0 }; this.playing = 0; this.want = []; this.words = []; this.calm = false; }

  /** Call from a click or key, as often as you like. */
  start() {
    if (this.ctx) { if (this.ctx.state === 'suspended' && !document.hidden) this.ctx.resume(); return; }
    const c = this.ctx = new (window.AudioContext || window.webkitAudioContext)(), gain = (g, to) => { const n = c.createGain(); n.gain.value = g; n.connect(to); return n; };
    const limit = c.createDynamicsCompressor(); limit.threshold.value = -12; limit.ratio.value = 6; limit.attack.value = .003; limit.release.value = .18; limit.connect(c.destination);
    this.out = gain(0, limit); this.world = gain(.75, this.out); this.ui = gain(.85, this.out); this.air = gain(.5, this.out); this.voice = gain(1, this.out); this.musicBus = gain(0, limit);
    document.addEventListener('visibilitychange', () => { if (document.hidden) c.suspend(); else c.resume(); });
    this.apply();
    (async () => { const all = Object.keys(SOUNDS).filter(n => SOUNDS[n].len && !/^(amb|music)_/.test(n)); for (let i = 0; i < all.length; i += 6) await Promise.all(all.slice(i, i + 6).map(n => this.load(n))); })();
    if (this.scene_) { const s = this.scene_; this.scene_ = null; this.scene(...s); }
  }

  /** calm: under menus the fighting behind them is quieter */
  apply() { if (!this.ctx) return; const t = this.ctx.currentTime; this.out.gain.setTargetAtTime(this.set.sound ? .95 : 0, t, .05); this.musicBus.gain.setTargetAtTime(this.set.sound && this.set.music ? .34 : 0, t, .3); this.world.gain.setTargetAtTime(this.calm ? .22 : .75, t, .3); }

  load(name) {
    return this.buffers[name] ||= fetch(`assets/audio/${name}.mp3`).then(r => { if (!r.ok) throw new Error(`${name}: ${r.status}`); return r.arrayBuffer(); }).then(b => new Promise((ok, no) => this.ctx.decodeAudioData(b, ok, no))).catch(e => { console.warn('sound', e?.message || name); return null; });
  }

  key(name) { return name.startsWith('step_') ? 'step_' : name; }

  play(name, { gain = 1, rate = 1, pan = 0, cut = 0, to = this.ui, late = .35, gap } = {}) {
    if (!this.ctx || this.ctx.state !== 'running' || !SOUNDS[name]) return;
    const c = this.ctx, asked = c.currentTime;
    if (gap && asked - (this.last['ui' + name] ?? -9) < gap) return; this.last['ui' + name] = asked;
    this.load(name).then(b => {
      if (!b || c.currentTime - asked > late) return;
      const s = c.createBufferSource(), g = c.createGain(); let end = g;
      s.buffer = b; s.playbackRate.value = rate; g.gain.value = gain; s.connect(g);
      if (cut) { const f = c.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = cut; end = end.connect(f); }
      if (pan) { const p = c.createStereoPanner(); p.pan.value = clamp(pan, -1, 1); end = end.connect(p); }
      end.connect(to); this.playing++; s.onended = () => { end.disconnect(); this.playing--; }; s.start();
    });
  }

  listen(cam) { const e = cam.matrixWorld.elements; this.ear = { x: e[12], y: e[13], z: e[14], rx: e[0], rz: e[2] }; }
  /** How something at p sounds from here. */
  place(p, reach) { const { ear } = this, dx = p.x - ear.x, dz = p.z - ear.z, d = Math.hypot(dx, p.y - ear.y, dz); return { d, vol: 1 / (1 + (d / reach) ** 1.9), pan: d < .5 ? 0 : (dx * ear.rx + dz * ear.rz) / d * .8 * clamp(d / 3), cut: d > reach ? Math.max(900, 14000 / (d / reach) ** 1.3) : 0 }; }

  /** A sound somewhere in the arena. own: the player's own shot, never skipped. */
  at(name, p, gain = 1, own = false) {
    if (!this.ctx) return;
    const k = this.key(name), t = this.ctx.currentTime, q = this.place(p, REACH[k] || 8);
    if (!own && (q.vol * gain < .02 || (this.playing > 28 && q.vol * gain < .3) || t - (this.last[k] ?? -9) < (GAP[k] || .03))) return;
    if (!own) this.last[k] = t;
    this.play(name, { to: this.world, gain: gain * q.vol, pan: own ? 0 : q.pan, cut: q.cut, rate: .95 + Math.random() * .1 });
  }

  /** A loop that follows something (null: silent). */
  hum(name, p, gain = 1) { if (!this.ctx) return; const l = this.loop(name, this.world), t = this.ctx.currentTime; if (!p) { l.gain.setTargetAtTime(0, t, .03); return; } const q = this.place(p, 8); l.gain.setTargetAtTime(gain * q.vol, t, .02); l.pan.setTargetAtTime(clamp(q.pan, -1, 1), t, .03); }

  loop(name, to) {
    const c = this.ctx;
    return this.loops[name] ||= (() => {
      const g = c.createGain(), p = c.createStereoPanner(), out = { gain: g.gain, pan: p.pan }; g.gain.value = 0; g.connect(p).connect(to);
      if (SOUNDS[name]) this.load(name).then(b => { if (!b || out.dead) return; const s = out.src = c.createBufferSource(); s.buffer = b; s.loop = true; s.loopStart = PAD; s.loopEnd = PAD + SOUNDS[name].loop; s.connect(g); s.start(0, PAD + Math.random() * SOUNDS[name].loop * .5); });
      out.stop = () => { out.dead = true; g.gain.setTargetAtTime(0, c.currentTime, .5); setTimeout(() => { try { out.src?.stop(); } catch { /* never began */ } p.disconnect(); }, 2500); delete this.loops[name]; };
      return out;
    })();
  }

  /** The arena's own noises and music, cross-fading from what was there. */
  scene(arena, music) {
    if (!this.ctx) { this.scene_ = [arena, music]; return; }
    const want = [[`amb_${arena}`, this.air], [`music_${music}`, this.musicBus]];
    for (const n in this.loops) if (/^(amb|music)_/.test(n) && !want.some(w => w[0] === n)) { delete this.buffers[n]; this.loops[n].stop(); }
    for (const [n, bus] of want) if (SOUNDS[n]) this.loop(n, bus).gain.setTargetAtTime(1, this.ctx.currentTime, 1.2);
  }

  /** The announcer: one line at a time, the newer waits. */
  announce(name) { if (!this.ctx || !SOUNDS[name]) return; const t = this.ctx.currentTime, at = Math.max(t, this.free || 0); if (at - t > 2.5) return; this.free = at + SOUNDS[name].len + .1; setTimeout(() => this.play(name, { to: this.voice, gain: .95 }), (at - t) * 1000); }
}
