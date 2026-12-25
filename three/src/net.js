// Online matches with friends. One player hosts a room and runs the match (rules and bots); the others
// join with its code. Browsers talk peer to peer over WebRTC, everyone to the host. To find each other
// they swap a few messages through a channel named after the room: the shop page's window.AetherSignal,
// or a BroadcastChannel between tabs of one browser.
import D, { WALKERS, MODES, mapsFor, mapById } from './data.js';

const ICE = { iceServers: [{ urls: ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478'] }] };
const CODE = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const PREFIX = 'pa3-';                 // rooms of this version, apart from the Godot game's "pa-"
export const MAX = 8;

export function outer() { try { if (window.parent !== window && window.parent.location.href) return window.parent; } catch { /* another site's frame */ } return null; }
export function param(name, own) {
  for (const w of own ? [window] : [window, outer()]) { try { const v = w && new URLSearchParams(w.location.search).get(name); if (v) return v; } catch { /* not ours */ } }
  return '';
}
export const testArgs = Object.fromEntries(param('panet', true).split(',').filter(Boolean).map(a => a.split('=')).map(([k, v]) => [k, v ?? '1']));
const clean = c => String(c || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 8);
export const inviteCode = () => clean(param('room'));

/** The channel two browsers use to find each other; outgoing messages leave in batches five times a second. */
class Signal {
  constructor(room, heard) {
    const deliver = m => { try { for (const one of JSON.parse(m)) heard(JSON.parse(one)); } catch { /* not a message of ours */ } }, shop = outer()?.AetherSignal;
    if (shop && (!Object.keys(testArgs).length || testArgs.sig)) this.ch = shop.open(PREFIX + room, deliver);
    else { const bc = new BroadcastChannel('arena-room:' + PREFIX + room); bc.onmessage = e => deliver(e.data); this.ch = { send: m => bc.postMessage(m), close: () => bc.close(), ready: () => true }; }
    this.out = [];
    this.timer = setInterval(() => { if (this.out.length && this.ch.ready()) { this.ch.send(JSON.stringify(this.out)); this.out = []; } }, 200);
  }
  get ready() { return this.ch.ready(); }
  send(m) { this.out.push(JSON.stringify(m)); }
  close() { clearInterval(this.timer); this.ch.close(); }
}

export class Net {
  /** `on` hears: lobby, status, start(cfg), go, again, left(reason), note(text). */
  constructor(on) { this.on = on; this.role = ''; this.status = ''; this.setup = { mode: 'ffa', map: 'foundry', bots: 3, skill: 1, limit: 20, minutes: 10 }; this.reset(); }

  reset() { this.people = []; this.conns = new Map(); this.inMatch = false; this.match = null; this.loaded = new Set(); this.goWait = -1; this.joinWait = 0; this.code = ''; this.id = 1; this.early = []; }
  get isHost() { return this.role === 'host'; }
  get myId() { return this.id; }
  get me() { return this.people.find(p => p.peer === this.id); }
  say(s) { this.status = s; this.on.status(s); }

  // --- rooms ---

  host(name, walker) {
    this.leave();
    this.role = 'host'; this.id = 1;
    this.code = testArgs.host && testArgs.host !== '1' ? clean(testArgs.host) : Array.from({ length: 5 }, () => CODE[Math.floor(Math.random() * CODE.length)]).join('');
    this.people = [{ peer: 1, name, walker, team: -1 }];
    this.sig = new Signal(this.code, m => this.signal(m));
    this.beat();
    this.say('Room open. Share the code with your friends.');
    this.on.lobby();
  }

  join(code, name, walker) {
    this.leave();
    code = clean(code);
    if (!code) return this.say('Type the room code first.');
    this.role = 'guest'; this.id = 2 + Math.floor(Math.random() * 2147483000); this.code = code; this.who = { name, walker };
    this.sig = new Signal(code, m => this.signal(m));
    this.joinWait = 20; this.helloT = 0;
    this.beat();
    this.say(`Looking for room ${code}...`);
  }

  leave() {
    this.sig?.close(); this.sig = null;
    clearInterval(this.timer);
    for (const c of this.conns.values()) { c.gone = true; c.pc.close(); }
    this.reset();
    this.role = '';
  }

  fail(reason) { if (!this.role) return; this.leave(); this.status = reason; this.on.left(reason); }

  beat() {      // waits that run whatever the page is showing
    this.timer = setInterval(() => {
      if (this.role === 'guest' && this.joinWait > 0) {
        this.joinWait -= .25; this.helloT -= .25;
        if (this.helloT <= 0 && this.sig.ready && !this.conns.has(1)) { this.helloT = 1; this.sig.send({ t: 'hello', f: this.id, o: 1 }); }
        if (this.joinWait <= 0) this.fail(this.conns.has(1) ? 'Found the room, but could not connect to the host. One of your networks blocks direct connections.' : `No room ${this.code} found. Check the code, and that the host is still in the room.`);
      }
      if (this.goWait > 0 && (this.goWait -= .25) <= 0) this.go();
      // a browser that vanished without a word closes its channels only after a long while
      for (const [id, c] of this.conns) if (c.open && performance.now() - c.heard > 15000) this.lost(id, c); else if (c.open) this.to(id, { t: 'ping' });
    }, 250);
  }

  // --- finding each other ---

  async signal(m) {
    if (!this.role || m.f === this.id || m.o !== this.id) return;
    try {
      if (m.t === 'hello' && this.isHost) {
        const full = this.people.length >= MAX;
        if (this.inMatch || full) return this.sig.send({ t: 'busy', f: 1, o: m.f, full });
        const old = this.conns.get(m.f);
        if (old && old.pc.connectionState !== 'failed') return;
        const c = this.connect(m.f);
        c.rel = c.pc.createDataChannel('r'); c.fast = c.pc.createDataChannel('u', { ordered: false, maxRetransmits: 0 });
        this.wire(m.f, c, c.rel); this.wire(m.f, c, c.fast);
        await c.pc.setLocalDescription(await c.pc.createOffer());
        this.sig?.send({ t: 'sdp', f: 1, o: m.f, d: c.pc.localDescription });
      } else if (m.t === 'sdp') {
        let c = this.conns.get(m.f);
        if (!c) {
          if (this.isHost || m.f !== 1) return;
          c = this.connect(1);
          c.pc.ondatachannel = e => { c[e.channel.label === 'r' ? 'rel' : 'fast'] = e.channel; this.wire(1, c, e.channel); };
        }
        await c.pc.setRemoteDescription(m.d);
        for (const i of c.ice.splice(0)) await c.pc.addIceCandidate(i);
        if (m.d.type === 'offer') { await c.pc.setLocalDescription(await c.pc.createAnswer()); this.sig?.send({ t: 'sdp', f: this.id, o: m.f, d: c.pc.localDescription }); }
      } else if (m.t === 'ice') {
        const c = this.conns.get(m.f);
        if (!c) return;
        if (c.pc.remoteDescription) await c.pc.addIceCandidate(m.c); else c.ice.push(m.c);
      } else if (m.t === 'busy' && !this.isHost) this.fail(m.full ? 'That room is full.' : 'A match is already running in that room. Try again after it.');
    } catch (e) { console.warn('signalling', e.message); }
  }

  connect(id) {
    const c = { pc: new RTCPeerConnection(ICE), ice: [], open: false, heard: performance.now(), seq: 0 };
    c.pc.onicecandidate = e => { if (e.candidate && this.sig) this.sig.send({ t: 'ice', f: this.id, o: id, c: e.candidate }); };
    c.pc.onconnectionstatechange = () => { if (['failed', 'closed'].includes(c.pc.connectionState)) this.lost(id, c); };
    this.conns.set(id, c);
    return c;
  }

  wire(id, c, ch) {
    ch.binaryType = 'arraybuffer';
    const opened = () => {
      if (ch.label !== 'r' || c.open) return;
      c.open = true; c.heard = performance.now();
      if (!this.isHost) { this.joinWait = 8; this.say('Connected, joining the room...'); this.to(1, { t: 'join', ...this.who }); }
    };
    if (ch.readyState === 'open') opened(); else ch.onopen = opened;
    ch.onclose = () => this.lost(id, c);
    ch.onmessage = e => { c.heard = performance.now(); if (typeof e.data === 'string') { let m; try { m = JSON.parse(e.data); } catch { return; } this.message(id, m); } else this.state(id, c, e.data); };
  }

  lost(id, c) {
    if (c.gone || this.conns.get(id) !== c) return;
    c.gone = true; c.pc.close();
    this.conns.delete(id);
    if (!this.isHost) return this.fail('The host left the room.');
    const p = this.people.find(p => p.peer === id);
    if (!p) return;
    this.people = this.people.filter(q => q !== p);
    this.loaded.delete(id);
    this.match?.peerLeft(id);
    if (this.match) { this.all({ t: 'gone', peer: id }); this.on.note(`${p.name} left the match`); }
    if (this.goWait > 0) this.mark(1);
    this.push();
  }

  to(id, m) { const c = this.conns.get(id); if (c?.rel?.readyState === 'open') c.rel.send(JSON.stringify(m)); }
  all(m, except = 0) { for (const p of this.people) if (p.peer !== 1 && p.peer !== except) this.to(p.peer, m); }

  // --- the room ---

  push() { if (this.isHost) { this.all({ t: 'lobby', people: this.people, setup: this.setup }); this.on.lobby(); } }
  set(k, v) {
    if (!this.isHost) return;
    const s = this.setup; s[k] = v;
    if (k === 'mode') { if (!mapsFor(v).some(m => m.id === s.map)) s.map = mapsFor(v)[0].id; s.limit = MODES[v].limit; s.minutes = MODES[v].minutes; }
    this.push();
  }
  pick(name, walker, team) { this.who = { name, walker }; if (this.isHost) this.give(1, name, walker, team); else this.to(1, { t: 'pick', name, walker, team }); }
  give(id, name, walker, team) {
    const p = this.people.find(p => p.peer === id); if (!p) return;
    p.name = String(name || 'Planeswalker').slice(0, 16); if (WALKERS[walker]) p.walker = walker; p.team = [0, 1].includes(team) ? team : -1;
    this.push();
  }

  message(id, m) {
    if (this.isHost) {
      if (m.t === 'join') {
        if (this.inMatch) return this.to(id, { t: 'kick', why: 'A match is already running in that room. Try again after it.' });
        if (!this.people.some(p => p.peer === id)) { if (this.people.length >= MAX) return this.to(id, { t: 'kick', why: 'That room is full.' }); this.people.push({ peer: id, name: '', walker: 'jace', team: -1 }); }
        this.give(id, m.name, m.walker, -1);
      } else if (m.t === 'pick') this.give(id, m.name, m.walker, m.team);
      else if (m.t === 'loaded') this.mark(id);
      else if (m.t === 'req' && m.e && this.match) { try { this.match.netRequest(m.e, id); } catch (e) { console.warn('request', e.message); } }
      return;
    }
    if (m.t === 'lobby') { this.joinWait = 0; this.people = m.people; this.setup = { ...this.setup, ...m.setup, map: mapById(m.setup.map).id }; this.status = `In room ${this.code}.`; this.on.lobby(); }
    else if (m.t === 'kick') this.fail(m.why);
    else if (m.t === 'start') { this.inMatch = true; this.early = []; this.on.start(m.cfg); }
    else if (m.t === 'go') this.on.go();
    else if (m.t === 'ev') { if (this.match) this.match.apply(m.e); else this.early.push(m.e); }
    else if (m.t === 'gone') { const f = this.match?.fighters.find(f => f.info.peer === m.peer); if (f) { f.info = { ...f.info, peer: 1, bot: 1, name: f.info.name + ' (bot)' }; this.on.note(`${f.name.replace(' (bot)', '')} left the match`); } }
    else if (m.t === 'again') { this.inMatch = false; this.match = null; this.on.again(); }
  }

  // --- a match ---

  start(cfg) { if (!this.isHost || this.inMatch) return; this.inMatch = true; this.loaded = new Set(); this.goWait = 60; this.all({ t: 'start', cfg }); this.on.start(cfg); }
  /** This computer has built the match. */
  ready(match) { this.match = match; for (const c of this.conns.values()) c.seq = 0; if (this.isHost) this.mark(1); else { this.early.splice(0).forEach(e => match.apply(e)); this.to(1, { t: 'loaded' }); } }
  mark(id) { this.loaded.add(id); if (this.goWait > 0 && this.people.every(p => this.loaded.has(p.peer))) this.go(); }
  go() { this.goWait = -1; this.all({ t: 'go' }); this.on.go(); }
  backToRoom() { if (!this.isHost) return; this.inMatch = false; this.match = null; this.all({ t: 'again' }); this.on.again(); this.push(); }

  // what Match calls
  event(e, except) { if (this.isHost) this.all({ t: 'ev', e }, except); }
  request(e) { this.to(1, { t: 'req', e }); }
  send(c, buf) { if (c.fast?.readyState !== 'open' || c.fast.bufferedAmount > 60000) return; const a = new Uint8Array(buf.byteLength + 4); new DataView(a.buffer).setUint32(0, this.n = (this.n || 0) + 1); a.set(new Uint8Array(buf), 4); c.fast.send(a); }
  broadcast(buf) { for (const c of this.conns.values()) this.send(c, buf); }
  sendState(buf) { const c = this.conns.get(1); if (c) this.send(c, buf); }
  state(id, c, data) {
    const m = this.match; if (!m || data.byteLength < 6) return;
    const n = new DataView(data).getUint32(0); if (n <= c.seq) return; c.seq = n;                  // late
    try { if (this.isHost) m.netState(id, data.slice(4), performance.now() / 1000); else m.unpack(data.slice(4), performance.now() / 1000); } catch (e) { console.warn('state', e.message); }
  }

  copyCode() {
    const w = outer() || window, by = () => this.say(`Send your friends this code: ${this.code}`);
    if (w.navigator.clipboard) w.navigator.clipboard.writeText(this.code).then(() => this.say('Code copied. Send it to your friends.'), by); else by();
  }
}
