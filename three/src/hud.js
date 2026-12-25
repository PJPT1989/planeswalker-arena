// What the player reads during a match: crosshair and hit marks, life, armour, weapons and ammunition,
// powers, the clock and the score, who fragged whom, where hits come from, and the scoreboard.
import * as THREE from 'three';
import D, { WEAPONS, WEAPON_ORDER, ITEMS, MODES, WALKERS, isWeapon, teamColor, mapById } from './data.js';

export const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export const face = w => `assets/ui/${w}.webp`;
const icon = w => `assets/ui/w_${w}.webp`, GAP = { blade: 12, repeater: 7, thunder: 17, pulse: 8, lash: 5, fireball: 11, disintegrate: 4 };
const ord = n => n + (n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th'), clock = t => `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
const _v = new THREE.Vector3();

export class Hud {
  constructor(root, audio) {
    this.root = root; this.audio = audio; this.m = null;
    root.innerHTML = `<div id="scope" hidden><b></b></div><div id="tags"></div><div id="arrows"></div><div id="cross"><i></i><i></i><i></i><i></i><i></i></div>
      <svg id="mark" viewBox="0 0 40 40"><path d="M6 6L14 14M34 6L26 14M6 34L14 26M34 34L26 26"/></svg>
      <div id="top"></div><div id="feed"></div><div id="center"></div><div id="name"></div><div id="got"></div><div id="hint"></div>
      <div id="vitals"><div class="vital" id="hp"><b></b><span>life</span><div class="bar"><i></i></div></div><div class="vital" id="ar"><b></b><span>armour</span><div class="bar"><i></i></div></div></div>
      <div id="powers"></div><div id="bar">${WEAPON_ORDER.map((w, i) => `<div style="--c:${WEAPONS[w].color}"><small>${i + 1}</small><img src="${icon(w)}" alt=""><em></em></div>`).join('')}</div><div id="ammo"><span></span><b></b></div><div class="board" hidden></div>`;
    this.$ = Object.fromEntries([...root.querySelectorAll('[id]')].map(e => [e.id, e])); this.board = root.querySelector('.board'); this.slots = [...this.$.bar.children]; this.seen = {};
  }

  attach(m) { this.m = m; this.on = m.me >= 0 && !m.demo; this.root.hidden = !this.on; this.$.feed.innerHTML = this.$.arrows.innerHTML = this.$.tags.innerHTML = ''; this.hits = []; this.t = { mark: 0, center: 0, got: 0 }; this.say('', ''); this.board.hidden = true; this.tab = false; this.streak = 0; this.lastFrag = -99; this.count = 4; this.told = false; this.seen = {}; this.$.center.style.opacity = this.$.got.style.opacity = 0; }
  detach() { this.m = null; this.root.hidden = true; }

  set(k, v, f) { if (this.seen[k] !== v) { this.seen[k] = v; f(v); } }
  text(k, v) { this.set(k, v, v => { this.$[k].textContent = v; }); }
  say(s, col, small = '') { if (!s) return; this.$.center.innerHTML = esc(s) + (small ? `<small>${esc(small)}</small>` : ''); this.$.center.style.color = col; this.t.center = 2.4; }

  // --- from the match ---

  hit(kill) { if (!this.on) return; this.t.mark = kill ? .4 : Math.max(this.t.mark, .16); this.$.mark.setAttribute('class', kill ? 'kill' : this.t.mark > .3 ? 'kill' : ''); }
  hurt(a, n) { if (!this.on || !a || a === this.m.player) return; const d = _v.subVectors(a.pos, this.m.player.pos), e = document.createElement('i'); this.$.arrows.append(e); this.hits.push({ yaw: Math.atan2(-d.x, -d.z), t: 1.3, e }); if (this.hits.length > 6) this.hits.shift().e.remove(); }
  line(html, mine) { const d = document.createElement('div'); d.innerHTML = html; if (mine) d.className = 'me'; this.$.feed.append(d); while (this.$.feed.children.length > 6) this.$.feed.firstChild.remove(); setTimeout(() => { d.style.opacity = 0; }, 6000); setTimeout(() => d.remove(), 6700); }
  note(s) { this.line(esc(s)); }
  tint(f) { return this.m.teams ? teamColor(f.team) : f === this.m.player ? '#f4c66a' : '#f3ecdf'; }
  killed(t, k, w, head) {
    if (!this.on) return;
    const me = this.m.player, nm = f => `<b style="color:${this.tint(f)}">${esc(f.name)}</b>`;
    const fell = { lava: 'the fire', void: 'the void' }[w];
    this.line(k && fell ? `${nm(k)}<span>knocked</span>${nm(t)}<span>into ${fell}</span>` : k ? `${nm(k)}<img src="${icon(w)}" alt="${esc(WEAPONS[w]?.name || w)}">${head ? 'headshot' : ''}${nm(t)}` : `${nm(t)} ${fell ? 'fell into ' + fell : 'blew up'}`, k === me || t === me);
    if (k === me && t !== me) {
      const now = this.m.clock; this.streak = now - this.lastFrag < 4 ? this.streak + 1 : 1; this.lastFrag = now;
      const st = this.m.standings(), place = st.indexOf(me) + 1, sub = this.streak > 1 ? ['', '', 'Double', 'Triple', 'Quadruple'][this.streak] ? `${['', '', 'Double', 'Triple', 'Quadruple'][this.streak]} frag` : `${this.streak} in a row` : this.m.teams ? '' : `${ord(place)} place with ${me.score.frags}`;
      this.say(`You fragged ${t.name}`, '#f4c66a', head ? 'Headshot' : sub); if (this.streak === 3) this.audio.announce('ann_monster'); else if (head) this.audio.announce('ann_headshot');
    }
    if (t === me) this.say(k ? `Fragged by ${k.name}` : 'You died', '#ff7a62', k ? WEAPONS[w]?.name : '');
    if (!this.told && this.m.mode !== 'ctf' && this.m.limit > 10) { const best = this.m.teams ? Math.max(...this.m.teamScore) : Math.max(...this.m.fighters.map(f => f.score.frags)); if (best === this.m.limit - 10) { this.told = true; this.audio.announce('ann_ten'); } }
  }
  picked(kind) { const it = isWeapon(kind) ? WEAPONS[kind.slice(2)] : ITEMS[kind]; this.$.got.textContent = it.name; this.$.got.style.color = it.color; this.t.got = 1.6; }
  flag(k, team, f) {
    if (!this.on) return;
    const T = D.TEAM_NAMES[team], s = { take: `${f?.name} took the ${T} banner`, drop: `${f?.name} dropped the ${T} banner`, return: `The ${T} banner is home`, capture: `${f?.name} captured the ${T} banner` }[k];
    this.line(`<span style="color:${teamColor(team)}">${esc(s)}</span>`, f === this.m.player); this.say(s, teamColor(team)); if (k === 'capture' && f?.team === this.m.player.team) this.audio.announce('ann_objective');
  }
  ended() { if (this.on) this.scores(true); }

  winner() { const m = this.m, w = m.winner; if (m.teams) return w.team < 0 ? 'A draw' : `${D.TEAM_NAMES[w.team]} team wins`; return w.f < 0 ? 'A draw' : w.f === m.me ? 'You win' : `${m.fighters[w.f].name} wins`; }
  scores(final) {
    const m = this.m, ctf = m.mode === 'ctf';
    this.board.hidden = false;
    this.board.innerHTML = `<h2>${esc(final ? this.winner() : mapById(m.level.id).name)}</h2><p>${esc(MODES[m.mode].name)}${final ? ' on ' + esc(mapById(m.level.id).name) : ''}${m.teams ? `, <b style="color:${teamColor(0)}">Red ${m.teamScore[0]}</b> to <b style="color:${teamColor(1)}">Blue ${m.teamScore[1]}</b>` : ''}</p><table><tr><th>Planeswalker</th><th>Frags</th><th>Deaths</th>${ctf ? '<th>Captures</th>' : ''}</tr>${m.standings().map(f => `<tr class="${f === m.player ? 'me' : ''}"><td style="color:${this.tint(f)}"><img src="${face(f.walker)}" alt="">${esc(f.name)}</td><td>${f.score.frags}</td><td>${f.score.deaths}</td>${ctf ? `<td>${f.score.caps}</td>` : ''}</tr>`).join('')}</table>`;
  }

  // --- every frame ---

  frame(dt, camera, auto) {
    const m = this.m; if (!m || !this.on) return;
    const f = m.player, $ = this.$, w = f.weapon, d = WEAPONS[w], T = this.t, live = f.alive && !m.over;
    for (const k in T) T[k] = Math.max(0, T[k] - dt);
    this.set('markO', T.mark > 0 ? 1 : 0, v => { $.mark.style.opacity = v; }); this.set('centerO', T.center > 0 && !m.over && m.warmup <= 0 ? 1 : 0, v => { $.center.style.opacity = v; }); this.set('gotO', T.got > 0 ? 1 : 0, v => { $.got.style.opacity = v; });
    const zoom = live && f.zoom && w === 'disintegrate';
    this.set('zoom', zoom, v => { $.scope.hidden = !v; }); this.set('cross', live && !zoom ? 1 : 0, v => { $.cross.hidden = !v; }); this.set('gap', GAP[w], v => $.cross.style.setProperty('--g', v / 16 + 'rem'));
    this.hits = this.hits.filter(h => { h.t -= dt; if (h.t <= 0) { h.e.remove(); return false; } h.e.style.transform = `rotate(${f.yaw - h.yaw}rad)`; h.e.style.opacity = Math.min(1, h.t); return true; });
    this.set('alive', live, v => { for (const k of ['vitals', 'bar', 'ammo', 'powers']) $[k].hidden = !v; });
    if (live) {
      const hp = Math.max(0, f.health);
      this.set('hp', hp, v => { $.hp.children[0].textContent = v; $.hp.className = 'vital' + (v <= 25 ? ' low' : v > 100 ? ' over' : ''); $.hp.querySelector('i').style.transform = `scaleX(${Math.min(1, v / 100)})`; });
      this.set('ar', f.armor, v => { $.ar.children[0].textContent = v; $.ar.className = 'vital' + (v ? '' : ' none'); $.ar.querySelector('i').style.transform = `scaleX(${Math.min(1, v / 100)})`; });
      WEAPON_ORDER.forEach((k, i) => { const a = f.weapons[k]; this.set('w' + i, `${a}|${k === w}`, () => { const e = this.slots[i]; e.className = (a === undefined ? 'no' : a === 0 ? 'dry' : '') + (k === w ? ' cur' : ''); e.lastChild.textContent = a > 0 || a === 0 ? a : ''; }); });
      this.set('am', `${w}|${f.weapons[w]}`, () => { $.ammo.style.setProperty('--c', d.color); $.ammo.children[0].textContent = d.name; $.ammo.children[1].textContent = f.weapons[w] >= 0 ? f.weapons[w] : ''; });
      this.set('pw', Object.entries(f.powers).map(([k, v]) => `${k}:${Math.ceil(v)}`).join(), () => { $.powers.innerHTML = Object.entries(f.powers).map(([k, v]) => `<div style="--c:${ITEMS[k].color}">${ITEMS[k].name} ${Math.ceil(v)}</div>`).join(''); });
    }
    // the clock and the score
    const left = Math.max(0, Math.ceil(m.timeLeft)), st = m.teams ? null : m.standings(), place = st && st.indexOf(f) + 1, best = st && (st[0] === f ? st[1] : st[0]);
    this.set('top', m.teams ? `${left}|${m.teamScore}|${m.flags.map(x => x.state)}` : `${left}|${f.score.frags}|${place}|${best?.score.frags}`, () => {
      const ck = `<div id="clock" class="${left <= 30 ? 'low' : ''}">${clock(left)}<small>${m.mode === 'ctf' ? 'captures' : 'frags'} to ${m.limit}</small></div>`, side = t => `<div class="team ${f.team === t ? 'mine' : ''}" style="--t:${teamColor(t)}"><b>${m.teamScore[t]}</b><span class="${m.flags[t]?.state === 'home' ? '' : 'away'}">${m.flags[t] ? { home: 'banner home', carried: 'banner taken', dropped: 'banner dropped' }[m.flags[t].state] : D.TEAM_NAMES[t]}</span></div>`;
      $.top.innerHTML = m.teams ? side(0) + ck + side(1) : `<div id="place" style="text-align:right" class="${place === 1 ? 'first' : ''}">${ord(place)} of ${st.length}<small>your place</small></div>${ck}<div id="place" style="text-align:left">${f.score.frags} ${f.score.frags === 1 ? 'frag' : 'frags'}<small>${best ? (f.score.frags >= best.score.frags ? '+' : '') + (f.score.frags - best.score.frags) + ' to ' + esc(best.name) : ''}</small></div>`;
    });
    if (m.warmup > 0) { const n = Math.ceil(m.warmup); if (n !== this.count) { this.count = n; $.center.innerHTML = `${n}<small>Get ready</small>`; $.center.style.color = '#f4c66a'; this.audio.play('tick', { gain: .7 }); } $.center.style.opacity = 1; this.seen.centerO = 1; } else if (this.count) { this.count = 0; this.say('Fight', '#ff9340'); this.audio.play('start', { gain: .7 }); }
    this.text('hint', m.over ? '' : !f.alive && !auto ? (f.deadT > D.RESPAWN_DELAY ? 'Click to return to the arena' : 'Your spark gutters') : f.carrying >= 0 ? `You have the ${D.TEAM_NAMES[f.carrying]} banner. Bring it home.` : '');
    if (this.tab && !m.over) { if ((this.tabT = (this.tabT || 0) - dt) <= 0) { this.tabT = .3; this.scores(false); } } else if (!m.over && !this.board.hidden) this.board.hidden = true;
    this.look(m, f, camera);
  }

  /** The name of whoever is under the crosshair, and small names over team mates. */
  look(m, f, cam) {
    let who = null, best = .03; const names = [];
    if (f.alive && !m.over) for (const o of m.fighters) {
      if (o === f || !o.alive) continue;
      _v.set(o.pos.x, o.pos.y + 1.1, o.pos.z); const dist = _v.distanceTo(cam.position); _v.project(cam); if (_v.z > 1) continue;
      const off = Math.hypot(_v.x * cam.aspect, _v.y), size = Math.max(.02, .7 / dist); if (off < size && dist < 60 && off < best + size) { who = o; best = off; }
      if (m.teams && o.team === f.team && dist < 45) { _v.set(o.pos.x, o.pos.y + 2.1, o.pos.z).project(cam); if (Math.abs(_v.x) < 1 && Math.abs(_v.y) < 1) names.push([o, _v.x, _v.y]); }
    }
    if (who && !m.level.clear(cam.position, _v.set(who.pos.x, who.pos.y + 1.1, who.pos.z))) who = null;
    this.set('name', who?.id ?? -1, () => { this.$.name.textContent = who ? who.name : ''; if (who) this.$.name.style.color = this.tint(who); });
    const T = this.$.tags; while (T.children.length < names.length) T.append(document.createElement('b')); while (T.children.length > names.length) T.lastChild.remove();
    names.forEach(([o, x, y], i) => { const e = T.children[i]; if (e.textContent !== o.name) e.textContent = o.name; e.style.cssText = `left:${(x + 1) * 50}%;top:${(1 - y) * 50}%;color:${teamColor(o.team)}`; });
  }
}
