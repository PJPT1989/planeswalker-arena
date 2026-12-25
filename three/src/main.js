// Planeswalker Arena in the browser: loads what a match needs, runs it, takes the player's input and
// shows the screens around it (title with a bot match behind it, play, rooms, planeswalkers, options).
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { buildArena, reflect } from './arena.js';
import { shared } from './light.js';
import { Actor, loadActor, loadDetail } from './actors.js';
import { Body, loadGear } from './pose.js';
import { Post } from './post.js';
import { Match, lineup, STEP } from './match.js';
import { Level } from './level.js';
import { View, loadStock } from './view.js';
import { Audio } from './audio.js';
import { Hud, esc, face } from './hud.js';
import { Net, inviteCode, testArgs, param } from './net.js';
import D, { WALKERS, WALKER_ORDER, WEAPON_ORDER, MODES, MODE_ORDER, SKILLS, MAPS, mapsFor, mapById, teamColor } from './data.js';

const $ = s => document.querySelector(s), wait = ms => new Promise(r => setTimeout(r, ms)), QUALITY = ['low', 'medium', 'high'];
const Q = { low: { lines: 720, msaa: 0, bloom: false, sharp: .2, shadow: 2048, every: 0 }, medium: { lines: 1080, msaa: 4, bloom: true, sharp: .22, shadow: 2048, every: 2 }, high: { lines: 1600, msaa: 4, bloom: true, sharp: .25, shadow: 4096, every: 1 } };
const KEYS = { KeyW: 'f', ArrowUp: 'f', KeyS: 'b', ArrowDown: 'b', KeyA: 'l', ArrowLeft: 'l', KeyD: 'r', ArrowRight: 'r', Space: 'jump', KeyZ: 'zoom' };
const SIGN = { chandra: 'fireball', jace: 'pulse', liliana: 'disintegrate', gideon: 'blade', nissa: 'pulse', ajani: 'blade', teferi: 'lash', sorin: 'thunder', karn: 'thunder', vraska: 'disintegrate', ral: 'lash', kaya: 'repeater' };

const stored = (() => { try { return JSON.parse(localStorage.getItem('planeswalker-arena-3d')) || {}; } catch { return {}; } })();
const set = { quality: null, sens: 1, fov: 100, invert: false, sound: true, music: true, name: 'Planeswalker', walker: 'chandra', ...stored };
if (!WALKERS[set.walker]) set.walker = 'chandra';
const save = () => { try { localStorage.setItem('planeswalker-arena-3d', JSON.stringify(set)); } catch { /* private window */ } };
const play = { mode: 'ffa', map: 'foundry', bots: 5, skill: 1, team: -1, limit: 20, minutes: 10 };

const renderer = new THREE.WebGLRenderer({ canvas: $('#view'), antialias: false, powerPreference: 'high-performance' });
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.shadowMap.autoUpdate = false; renderer.info.autoReset = false;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(60, 1, .05, 1200), post = new Post(renderer, scene, camera);
const audio = new Audio(set), hud = new Hud($('#hud'), audio), view = new View({ renderer, scene, camera, post, audio, hud, set });
post.view = [view.hands, view.lens];
const auto = !set.quality;
if (auto) { const gl = renderer.getContext(), x = gl.getExtension('WEBGL_debug_renderer_info'), n = String(x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : ''); set.quality = /RTX|RX \d{4}|Apple M\d|GTX 1[06]/i.test(n) ? 'high' : 'medium'; }
const forced = param('quality', true); if (Q[forced]) set.quality = forced;

const game = window.game = { match: null, arena: null, level: null, screen: '', paused: false, loading: true, set, view, renderer, post, audio, turn: 0, frames: 0, D, shared };
const net = game.net = new Net({ lobby: () => { if (['lobby', 'multi'].includes(game.screen)) lobby(); testStart(); }, status: s => { const e = $('#status'); if (e) e.textContent = s; }, start: cfg => begin(cfg, true), go: () => { game.ready = true; game.match?.begin(); }, again: () => room(), left: why => { if (game.online) toTitle().then(() => multi(why)); else if (['lobby', 'multi'].includes(game.screen)) multi(why); }, note: s => hud.note(s) });

// --- size and quality ---

function size() {
  const q = Q[set.quality], w = innerWidth, h = innerHeight, r = Math.min(devicePixelRatio || 1, q.lines / h, 2);
  renderer.setPixelRatio(r); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); post.setup(q, w, h, r);
  if (game.arena) post.mood(game.arena.look);
  if (stage.on) { stage.cam.aspect = w / h; stage.cam.updateProjectionMatrix(); post.use(stage.scene, stage.cam); }
}
function quality(k, mine = true) {
  if (mine) { set.quality = k; save(); game.chosen = true; } else set.quality = k;
  size(); const a = game.arena; if (a) { shadows(a); if (game.match) { view.low = k === 'low'; view.items.forEach(i => i.lod(view.low ? 1 : 0)); } }
}
function shadows(a) { const s = a.sun.shadow, n = Q[set.quality].shadow; if (s.mapSize.x !== n) { s.mapSize.set(n, n); s.map?.dispose(); s.map = null; } game.shadowOnce = 3; }
addEventListener('resize', size);

// --- loading and running a match ---

function progress(f, text) { $('#load').style.width = `${f * 100}%`; if (text) $('#what').textContent = text; }
function curtain(id) { const l = $('#loading'); l.style.backgroundImage = `url(assets/ui/map_${id}.webp)`; l.classList.remove('done'); progress(.03, `${mapById(id).name}, ${mapById(id).plane}`); }

/** cfg as Match takes it. Builds the arena behind the curtain, draws everything once, then begins. */
async function load(cfg, online = false) {
  const turn = ++game.turn; stop(); stage.close(); game.online = online; game.loading = true; game.ready = !online; curtain(cfg.map); if (!cfg.demo) screen('', '');
  const basics = Promise.all([loadDetail0(), loadGear(), loadStock(), ...cfg.fighters.map(f => loadActor(f.walker))]);
  try {
    if (game.arena?.id !== cfg.map) {
      const rules = fetch(`assets/rules/${cfg.map}.json`).then(r => r.json());
      if (game.arena) { drop(game.arena); game.arena = null; }
      const a = await buildArena(cfg.map, renderer, f => turn === game.turn && progress(.05 + f * .6));
      if (turn !== game.turn) return;
      const lv = new Level(await rules), t = mapById(cfg.map).theme, e = t.sun_elev * Math.PI / 180, z = t.sun_az * Math.PI / 180;
      if (turn !== game.turn) return;
      a.sun.position.set(Math.sin(z) * Math.cos(e), Math.sin(e), Math.cos(z) * Math.cos(e)).multiplyScalar(120);
      game.arena = a; game.level = lv; shadows(a); scene.add(a.root); renderer.shadowMap.needsUpdate = true;
      scene.environment?.dispose(); reflect(renderer, scene, a.look.eye);
    }
    await basics;
    if (turn !== game.turn) return;
    post.mood(game.arena.look); progress(.72);
    const m = new Match(cfg, game.level, view, online ? net : null);
    await view.attach(m, game.arena, set.quality === 'low');
    if (turn !== game.turn) return;
    game.match = m; hud.attach(m); progress(.8);
    await warm(p => progress(.8 + p * .2));
    if (turn !== game.turn) return;
  } catch (e) { console.error(e); $('#what').textContent = `The arena did not load: ${e.message}. Check the connection and reload the page.`; return; }
  audio.calm = !!cfg.demo; audio.scene(cfg.map, cfg.demo ? 'title' : 'battle'); audio.apply();
  if (online) { net.ready(game.match); $('#what').textContent = 'Waiting for the others'; } else game.match.begin();
  while (!game.ready) { await wait(50); if (turn !== game.turn) return; }
  game.acc = 0; game.last = performance.now(); game.loading = false; game.fps = null; $('#loading').classList.add('done');
  if (!cfg.demo) { $('#view').focus(); if (!locked() && !hands()) pause(); }
}
let detail; const loadDetail0 = () => detail ||= loadDetail();
/** Whether something other than the mouse plays (a test, or a bot in the player's place). */
const hands = () => !!game.match?.cfg.autopilot || game.free;
function drop(a) { scene.remove(a.root); a.root.traverse(o => { o.geometry?.dispose(); if (o.material && !o.isSkinnedMesh) o.material.dispose(); }); a.sun.shadow.map?.dispose(); }
function stop() { if (!game.match) return; view.detach(); hud.detach(); game.match = null; game.paused = false; }

/** Shaders compile when first drawn: draw one of everything while the curtain is down. */
async function warm(on) {
  const m = game.match, L = game.level, spot = L.spawns[0].pos.clone(), dir = new THREE.Vector3(-Math.sin(L.spawns[0].yaw), 0, -Math.cos(L.spawns[0].yaw));
  camera.position.copy(spot).setY(spot.y + 1.6); camera.lookAt(spot.x + dir.x * 5, spot.y + 1.2, spot.z + dir.z * 5); camera.updateMatrixWorld();
  const at = spot.clone().addScaledVector(dir, 4).setY(spot.y + 1), up = new THREE.Vector3(0, 1, 0);
  view.who.forEach((b, i) => { b.visible = true; b.position.copy(spot).addScaledVector(dir, 5 + i); for (const w of WEAPON_ORDER) b.rack.get(w); });
  if (view.arms) for (const w of WEAPON_ORDER) { const a = view.arms.rack.get(w); a.visible = true; a.position.set(0, 1.5, .8); }
  view.lens.position.copy(camera.position); view.lens.quaternion.copy(camera.quaternion);
  const fx = view.fx; fx.blast(at, 'fireball', '#ff8026', 3, up); fx.blast(at, 'pulse', '#59f2ff', 1, up); fx.beam(at, spot, '#fff'); fx.beam(at, spot, '#d959ff', { kind: 1, jit: .1 }); fx.light(at, '#fff'); fx.update(1 / 60, camera);
  const back = renderer.getRenderTarget(); renderer.setRenderTarget(post.composer.renderTarget1);
  const all = Promise.all([renderer.compileAsync(scene, camera), renderer.compileAsync(view.hands, view.lens, view.hands)]); renderer.setRenderTarget(back);
  let p = 0; const tick = setInterval(() => on(p = Math.min(.8, p + .04)), 120); await all; clearInterval(tick);
  renderer.shadowMap.needsUpdate = true; post.render(); on(.95); await wait(0);
  if (view.arms) for (const w of WEAPON_ORDER) view.arms.rack.all[w].visible = false; view.who.forEach(b => { b.visible = false; b.position.set(0, -60, 0); }); fx.clear();
  renderer.shadowMap.needsUpdate = true; post.render();
}

function tick(now) {
  const dt = Math.min(.1, Math.max(0, (now - game.last) / 1000)); game.last = now; game.frames++;
  if (stage.on) return stage.frame(dt);
  const m = game.match; if (!m || game.loading) return;
  if (!game.paused || game.online) {
    game.acc += dt; let n = 0;
    while (game.acc >= STEP && n++ < 8) { game.acc -= STEP; control(m); m.step(STEP); }
    if (n >= 8) game.acc = 0;
    m.frame(dt, now / 1000);
  }
  const hidden = document.hidden && !game.free; if (!hidden) draw(dt);
  if (m.over && m.host) { if (m.overT > 8) { if (game.online) net.backToRoom(); else if (m.demo) demo(); else toTitle(); } }
  if (m.host && m.over && testArgs.bot) game.done = true;
}
function draw(dt) {
  const still = game.paused && !game.online, q = Q[set.quality];
  view.frame(still ? 0 : dt, Math.min(1, game.acc / STEP)); hud.frame(still ? 0 : dt, camera, !!game.match?.cfg.autopilot);
  const sm = renderer.shadowMap; if (q.every) sm.needsUpdate = game.frames % q.every === 0; else if (game.shadowOnce > 0) { game.shadowOnce--; view.group.visible = false; sm.needsUpdate = true; renderer.render(scene, camera); view.group.visible = true; }      // on low only the arena itself throws shadows, drawn once
  if (!game.noDraw) { renderer.info.reset(); post.render(); }
  watch(dt);
}
/** Steps the quality down once or twice if the game runs slowly in its first seconds. */
function watch(dt) {
  const f = game.fps ||= { t: 0, n: 0, tries: 0 }; f.t += dt; f.n++; if (f.t < 3) return; const fps = f.n / f.t; game.rate = fps; f.t = f.n = 0; if (!$('#fps').hidden) $('#fps').textContent = `${Math.round(fps)} fps, ${renderer.info.render.calls} draws, ${Math.round(renderer.info.render.triangles / 1000)}k triangles, ${set.quality}`;
  if (auto && !game.chosen && !game.free && !document.hidden && f.tries++ < 6 && fps < 42 && set.quality !== 'low') { quality(QUALITY[QUALITY.indexOf(set.quality) - 1], false); f.tries++; }
}
renderer.setAnimationLoop(t => { try { tick(t); } catch (e) { if (!game.broken) { game.broken = e; console.error(e); } } });
// a hidden tab gets no frames, but an online match must go on for the others
const ticker = new Worker(URL.createObjectURL(new Blob(['setInterval(() => postMessage(0), 33)'], { type: 'text/javascript' })));
ticker.onmessage = () => { if (document.hidden && game.online && performance.now() - game.last > 25) tick(performance.now()); };

// --- the player's hands ---

const keys = {}, locked = () => document.pointerLockElement === $('#view');
function lock() { const c = $('#view'); try { const p = c.requestPointerLock({ unadjustedMovement: true }); p?.catch?.(e => { if (e.name === 'NotSupportedError') c.requestPointerLock()?.catch?.(() => {}); }); } catch { try { c.requestPointerLock(); } catch { /* no mouse to catch */ } } }
const live = () => game.match && !game.match.demo && !game.loading;
function control(m) {
  const f = m.player; if (!f || m.demo || m.cfg.autopilot) return;
  if (game.paused || !(locked() || game.free)) { f.mx = f.my = 0; f.jumpIn = f.fireIn = f.zoom = false; return; }
  f.mx = (keys.r ? 1 : 0) - (keys.l ? 1 : 0); f.my = (keys.f ? 1 : 0) - (keys.b ? 1 : 0); f.jumpIn = !!keys.jump; f.fireIn = !!keys.fire; f.zoom = !!keys.zoom;
  if (!f.alive && keys.fire && f.deadT > D.RESPAWN_DELAY && !m.hold.has(f.id)) { m.hold.add(f.id); m.request({ t: 'respawn', f: f.id }); }
}
addEventListener('mousemove', e => {
  const f = game.match?.player; if (!live() || !locked() || game.paused || game.match.cfg.autopilot || !f?.alive) return;
  if (Math.abs(e.movementX) > 500 || Math.abs(e.movementY) > 500) return;                       // some browsers jump once in a while
  const s = .0022 * set.sens * (f.zoom && f.weapon === 'disintegrate' ? .3 : 1); f.yaw -= e.movementX * s; f.pitch = Math.max(-1.5, Math.min(1.5, f.pitch - e.movementY * s * (set.invert ? -1 : 1)));
});
addEventListener('mousedown', e => { audio.start(); if (!live() || game.paused) return; if (e.target === $('#view') && !locked() && !game.free) return lock(); if (e.button === 0) keys.fire = true; if (e.button === 2) keys.zoom = true; });
addEventListener('mouseup', e => { if (e.button === 0) keys.fire = false; if (e.button === 2) keys.zoom = false; });
addEventListener('contextmenu', e => e.preventDefault());
let wheel = 0; addEventListener('wheel', e => { if (!live() || game.paused || !locked()) return; if (performance.now() - wheel < 90) return; wheel = performance.now(); game.match.player.cycle(e.deltaY < 0 ? 1 : -1); }, { passive: true });
addEventListener('blur', () => { for (const k in keys) keys[k] = false; });
document.addEventListener('pointerlockchange', () => { if (!locked() && live() && !game.match.over && !hands() && !game.paused) pause(); });
addEventListener('keydown', e => {
  audio.start(); if (e.target.matches?.('input, select')) return;
  const c = e.code; if (c === 'KeyL') { quality(QUALITY[(QUALITY.indexOf(set.quality) + 1) % 3]); hud.note(`Graphics: ${set.quality}`); refresh(); return; } if (c === 'KeyM') { set.sound = !set.sound; audio.apply(); save(); refresh(); return; } if (c === 'KeyF' && e.altKey) { $('#fps').hidden = !$('#fps').hidden; return; }
  if (!live()) { if (c === 'Escape' && game.back) game.back(); return; }
  if (c === 'Tab') { hud.tab = true; e.preventDefault(); return; }
  if (c === 'Escape' && game.paused) { resume(); return; }
  if (game.paused) return;
  if (KEYS[c]) { keys[KEYS[c]] = true; e.preventDefault(); return; }
  const f = game.match.player; if (!f.alive || e.repeat) return;
  if (/^Digit[1-7]$/.test(c)) f.switchTo(WEAPON_ORDER[c.at(-1) - 1]); else if (c === 'KeyE') f.cycle(1); else if (c === 'KeyQ') f.cycle(-1); else if (c === 'KeyR') f.switchTo(f.lastWeapon);
});
addEventListener('keyup', e => { if (KEYS[e.code]) keys[KEYS[e.code]] = false; if (e.code === 'Tab') hud.tab = false; });

// --- choosing a planeswalker: a stage of its own ---

const stage = {
  on: false, scene: new THREE.Scene(), cam: new THREE.PerspectiveCamera(30, 1, .05, 60), turn: .5,
  async open(id) {
    await Promise.all([loadDetail0(), loadGear(), loadStock(), loadActor(id)]); if (game.screen !== 'pick') return;
    if (!this.on) {
      const S = this.scene;
      if (!this.key) {
        const gen = new THREE.PMREMGenerator(renderer); S.environment = gen.fromScene(new RoomEnvironment(), .04).texture; S.environmentIntensity = .45; gen.dispose();
        this.key = new THREE.DirectionalLight('#fff0dc', 2.6); this.key.position.set(2.5, 4, 4); this.rim = new THREE.DirectionalLight('#fff', 3.4); this.rim.position.set(-3, 2.5, -3.5); this.fill = new THREE.DirectionalLight('#9ab4ff', .5); this.fill.position.set(-4, 1, 3); S.add(this.key, this.rim, this.fill);
        this.wall = new THREE.Mesh(new THREE.SphereGeometry(30, 32, 20), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { uC: { value: new THREE.Color() } }, vertexShader: 'varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }', fragmentShader: 'varying vec3 vD; uniform vec3 uC; void main(){ vec3 d = normalize(vD); float g = exp(-3.2 * length(d.xy * vec2(.8, 1.) - vec2(.12, -.02))) * step(d.z, 0.); gl_FragColor = vec4(uC * g * .5 + vec3(.012, .011, .016) * (1. + d.y), 1.); }' })); S.add(this.wall);
        const pl = new Actor((await loadStock()).base, { view: true }); pl.position.y = -.26; pl.scale.setScalar(.9); S.add(this.plinth = pl);
      }
      this.keep = Object.fromEntries(Object.entries(shared).map(([k, u]) => [k, u.value])); const one = v => { const t = new THREE.Data3DTexture(new Uint8Array(4).fill(v), 1, 1, 1); t.needsUpdate = true; return t; }; this.pa ||= one(70); this.pb ||= one(128);
      Object.assign(shared.uPA, { value: this.pa }); Object.assign(shared.uPB, { value: this.pb }); shared.uFogK.value = 0; shared.uSpec.value = 1; shared.uLit.value = 1; shared.uLift.value = new THREE.Color(0, 0, 0); this.on = true;
      post.use(S, this.cam); post.mood({ exposure: 1, sat: 1.08, bloom: .14 }); post.uniforms.uHurt.value = post.uniforms.uDead.value = 0; post.uniforms.uTint.value.w = 0; $('#hud').hidden = true;
    }
    if (this.body) this.scene.remove(this.body);
    const b = this.body = new Body(await loadActor(id), { view: true }), w = WALKERS[id]; b.position.y = -.05; b.team = teamColor(-1); this.scene.add(b); this.rim.color.set(w.glow); this.wall.material.uniforms.uC.value.set(w.glow); this.plinth.mat.u.uTeam.value.set(w.glow); this.weapon = SIGN[id]; this.t = 0;
  },
  frame(dt) {
    this.t += dt; if (!this.drag) this.turn += dt * .45; shared.uTime.value += dt; this.cam.position.set(-.62 * Math.min(1, this.cam.aspect / 1.6), 1.25, 5.1); this.cam.rotation.set(-.045, 0, 0); this.cam.aspect = innerWidth / innerHeight; this.cam.updateProjectionMatrix();
    this.body?.update({ vel: ZERO, yaw: this.turn + Math.PI * .86, pitch: 0, floor: true, weapon: this.weapon, firing: false, dead: 0, t: this.t }, dt); renderer.info.reset(); post.render();
  },
  close() { if (!this.on) return; this.on = false; for (const k in this.keep) if (k !== 'uTime') shared[k].value = this.keep[k]; post.use(); if (game.arena) post.mood(game.arena.look); },
};
const ZERO = new THREE.Vector3();
addEventListener('pointermove', e => { if (stage.on && e.buttons && e.target.closest?.('#pick') && !e.target.closest('button')) { stage.drag = true; stage.turn -= e.movementX * .008; } }); addEventListener('pointerup', () => { stage.drag = false; });
game.stage = stage;

// --- screens ---

const ui = $('#ui'); game.back = null;
function screen(name, html, back = null) { if (name !== 'pick') stage.close(); game.screen = name; game.back = back; ui.innerHTML = html; }
/** Buttons carry data-do="name arg". */
const acts = {};
ui.addEventListener('click', e => { const b = e.target.closest('[data-do]'); if (!b || b.disabled) return; audio.start(); audio.play(b.classList.contains('go') ? 'go' : 'click', { gain: .7, late: 2 }); const [a, ...r] = b.dataset.do.split(' '); acts[a](...r); });
ui.addEventListener('pointerover', e => { const b = e.target.closest('button'); if (b && !b.contains(e.relatedTarget)) audio.play('hover', { gain: .6 }); });
const opts = (list, cur, label = x => x) => list.map((v, i) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(label(v, i))}</option>`).join('');
const pickers = (map, mode, act) => `<div class="maps">${mapsFor(mode).map(m => `<button class="${m.id === map ? 'on' : ''}" data-do="${act} ${m.id}"><img src="assets/ui/map_${m.id}.webp" alt=""><span>${esc(m.name)}</span></button>`).join('')}</div>`;
const modes = (cur, act) => MODE_ORDER.map(m => `<button class="${m === cur ? 'on' : ''}" data-do="${act} ${m}">${MODES[m].name}</button>`).join('');
const range = n => Array.from({ length: n }, (_, i) => i);

function title() {
  const w = WALKERS[set.walker];
  screen('title', `<div id="title"><h1>Planeswalker<em>Arena</em></h1><p class="tag">Every spark burns. Only one shines.</p><nav><button class="go" data-do="play">Play</button><button data-do="multi">Multiplayer</button><button data-do="pick title">Planeswalkers</button><button data-do="options">Options</button><button data-do="help">How to play</button></nav><div class="me"><img src="${face(set.walker)}" alt=""><span>You play <b>${esc(w.full)}</b></span></div></div>`);
}
function playScreen() {
  const p = play, md = MODES[p.mode], mp = mapById(p.map), y = ui.querySelector('.panel')?.scrollTop || 0;
  screen('play', `<div class="mid"><div class="panel"><h2>Play against bots</h2><div class="row">${modes(p.mode, 'mode')}</div><p>${esc(md.desc)}</p>${pickers(p.map, p.mode, 'map')}<p><b>${esc(mp.name)}, ${esc(mp.plane)}.</b> ${esc(mp.desc)}</p>
    <div class="row"><label for="bots" class="s" style="margin:0">Bots</label><select id="bots">${opts(range(11).map(i => i + 1), p.bots)}</select><label class="s" for="skill">Skill</label><select id="skill">${opts(range(4), p.skill, i => SKILLS[i].name)}</select>${md.teams ? `<label class="s" for="team">Team</label><select id="team">${opts([-1, 0, 1], p.team, i => ['Either', 'Red', 'Blue'][i + 1])}</select>` : ''}<label class="s" for="limit">${p.mode === 'ctf' ? 'Captures' : 'Frags'}</label><select id="limit">${opts(md.limits, p.limit)}</select><label class="s" for="minutes">Minutes</label><select id="minutes">${opts(D.MINUTES, p.minutes)}</select></div>
    <div class="foot"><button data-do="title">Back</button><button data-do="pick play">${esc(WALKERS[set.walker].name)}: change planeswalker</button><button class="go" data-do="start">Start</button></div></div></div>`, title);
  ui.querySelector('.panel').scrollTop = y; ui.querySelectorAll('select').forEach(s => { s.onchange = () => { p[s.id] = Number(s.value); }; });
}
function pick(back = 'title') {
  const w = WALKERS[set.walker];
  screen('pick', `<div id="pick"><div class="left"><h2>Planeswalkers</h2><div class="faces">${WALKER_ORDER.map(k => `<button class="${k === set.walker ? 'on' : ''}" data-do="walker ${k} ${back}"><img src="${face(k)}" alt=""><span>${esc(WALKERS[k].name)}</span></button>`).join('')}</div><div class="foot"><button data-do="done ${back}">Done</button></div></div><div class="who" style="--c:${w.glow}"><h3>${esc(w.full)}</h3><small>${esc(w.plane)}</small><p>${esc(w.blurb)}</p></div></div>`, () => acts.done(back));
  stage.open(set.walker);
}
const optionRows = () => `<div class="row"><label for="sens">Mouse</label><input type="range" id="sens" min=".2" max="3" step=".05" value="${set.sens}"><span id="sensV">${set.sens.toFixed(2)}</span></div><div class="row"><label for="fov">Field of view</label><input type="range" id="fov" min="70" max="120" value="${set.fov}"><span id="fovV">${set.fov}</span></div>
  <div class="row"><label>Graphics</label>${QUALITY.map(q => `<button class="${q === set.quality ? 'on' : ''}" data-do="quality ${q}">${q[0].toUpperCase() + q.slice(1)}</button>`).join('')}</div><div class="row"><button data-do="flip invert" class="${set.invert ? 'on' : ''}">Invert mouse: ${set.invert ? 'on' : 'off'}</button><button data-do="flip sound" class="${set.sound ? 'on' : ''}">Sound: ${set.sound ? 'on' : 'off'}</button><button data-do="flip music" class="${set.music ? 'on' : ''}">Music: ${set.music ? 'on' : 'off'}</button></div>`;
function wire() { for (const k of ['sens', 'fov']) { const e = $('#' + k); if (e) e.oninput = () => { set[k] = Number(e.value); $(`#${k}V`).textContent = k === 'fov' ? set.fov : set.sens.toFixed(2); save(); }; } const n = $('#nick'); if (n) n.oninput = () => { set.name = n.value.trim().slice(0, 16) || 'Planeswalker'; save(); if (net.role) net.pick(set.name, set.walker, net.me?.team ?? -1); }; }
const nick = () => `<div class="row"><label for="nick">Your name</label><input id="nick" maxlength="16" value="${esc(set.name)}"></div>`;
function options() { screen('options', `<div class="mid"><div class="panel slim"><h2>Options</h2>${nick()}${optionRows()}<p>L changes the graphics and M the sound at any time.</p><div class="foot"><button data-do="title">Back</button></div></div></div>`, title); wire(); }
function help() {
  screen('help', `<div class="mid"><div class="panel"><h2>How to play</h2>
  <p><b>Moving.</b> WASD or the arrows run, Space jumps, the mouse looks. You keep your speed in the air, so jump off stairs and ledges. Pads throw you across the arena and portals carry you to the other end. Lava and the void kill.</p>
  <p><b>Shooting.</b> Left click fires. The wheel, 1 to 7, or E and Q change weapon, R takes the last one again. Right click or Z zooms the Disintegrate. The Spellblade and the Spark Repeater come with every life; the rest lie in the arena: Thunderclap (close, many pellets), Aether Pulse (fast bolts), Lightning Lash (a beam), Fireball (a blast that throws people, you too) and Disintegrate (one beam through everyone, deadly to the head).</p>
  <p><b>Pickups.</b> Salves heal 25 up to 100, the Elixir of Life 100 up to 200. Shards, Ward Plate and the Aegis give armour, which takes two thirds of every hit. For 30 seconds Overload triples your damage and Haste makes you a third faster. Life above 100 slowly fades.</p>
  <p><b>Modes.</b> Free-for-all: first to the frag limit. Team Deathmatch: every frag counts for your team. Capture the Flag: touch the enemy banner to take it, and bring it to your own while yours is at home. Touching your dropped banner sends it home.</p>
  <p><b>Keys.</b> Tab shows the scores, Esc the menu, L changes the graphics, M the sound. Click to come back after dying.</p><div class="foot"><button data-do="title">Back</button></div></div></div>`, title);
}
function multi(note) {
  if (net.role && net.people.length) return lobby();
  screen('multi', `<div class="mid"><div class="panel slim"><h2>Multiplayer</h2><p>One of you opens a room and shares its code, the others join with it. Up to eight people; bots fill the arena up to twelve.</p>${nick()}<div class="row"><button class="go" data-do="host">Open a room</button></div><div class="row"><label for="code">Room code</label><input id="code" maxlength="8" value="${esc(inviteCode())}" style="width:9rem;text-transform:uppercase"><button data-do="join">Join</button></div><p id="status"><b>${esc(note || net.status)}</b></p><div class="foot"><button data-do="leave title">Back</button></div></div></div>`, () => acts.leave('title')); wire();
}
function lobby() {
  if (!net.role) return multi(); if (!net.people.length) return;
  const s = net.setup, md = MODES[s.mode], host = net.isHost, mp = mapById(s.map), y = ui.querySelector('.panel')?.scrollTop || 0, sel = (id, list, label) => `<select id="${id}" ${host ? '' : 'disabled'}>${opts(list, s[id], label)}</select>`;
  screen('lobby', `<div class="mid"><div class="panel"><div class="row"><h2 style="margin-right:auto">Room <span class="code">${esc(net.code)}</span></h2><button data-do="copy">Copy code</button></div><p id="status">${esc(net.status)}</p>
    ${host ? `<div class="row">${modes(s.mode, 'nmode')}</div>${pickers(s.map, s.mode, 'nmap')}` : `<p><b>${esc(md.name)} on ${esc(mp.name)}.</b> ${esc(mp.desc)}</p>`}
    <div class="row"><label class="s" style="margin:0" for="bots">Bots</label>${sel('bots', range(12))}<label class="s" for="skill">Skill</label>${sel('skill', range(4), i => SKILLS[i].name)}<label class="s" for="limit">${s.mode === 'ctf' ? 'Captures' : 'Frags'}</label>${sel('limit', md.limits)}<label class="s" for="minutes">Minutes</label>${sel('minutes', D.MINUTES)}</div>
    <div class="people">${net.people.map(p => `<div class="row"><img src="${face(p.walker)}" alt=""><b style="color:${md.teams && p.team >= 0 ? teamColor(p.team) : 'inherit'}">${esc(p.name)}${p.peer === net.myId ? ' (you)' : ''}</b><span>${esc(WALKERS[p.walker].full)}${p.peer === 1 ? ', host' : ''}</span>${md.teams ? (p.peer === net.myId ? `<select id="side">${opts([-1, 0, 1], p.team, i => ['Either team', 'Red', 'Blue'][i + 1])}</select>` : `<span>${['either team', 'Red', 'Blue'][p.team + 1]}</span>`) : ''}</div>`).join('')}</div>
    <div class="foot"><button data-do="leave multi">Leave</button><button data-do="pick lobby">${esc(WALKERS[set.walker].name)}: change planeswalker</button>${host ? '<button class="go" data-do="nstart">Start</button>' : '<p>The host picks the arena and starts the match.</p>'}</div></div></div>`, null);
  ui.querySelector('.panel').scrollTop = y; for (const k of ['bots', 'skill', 'limit', 'minutes']) { const e = $('#' + k); e.onchange = () => net.set(k, Number(e.value)); } const sd = $('#side'); if (sd) sd.onchange = () => net.pick(set.name, set.walker, Number(sd.value));
}
function pause() {
  if (!live() || game.match.over) return; game.paused = true; for (const k in keys) keys[k] = false; if (locked()) document.exitPointerLock(); const m = game.match;
  screen('pause', `<div class="mid"><div class="panel slim"><h2>${game.online ? 'Menu' : 'Paused'}</h2><p>${esc(MODES[m.mode].name)} on ${esc(mapById(m.level.id).name)}${game.online ? '. The match goes on while this menu is open.' : ''}</p><div class="row"><button class="go" data-do="resume">Resume</button></div>${optionRows()}<div class="foot"><button data-do="quit">Leave match</button></div></div></div>`); wire(); if (!game.online) { audio.calm = true; audio.apply(); }
}
function resume() { screen('', ''); game.paused = false; audio.calm = false; audio.apply(); $('#view').focus(); if (!game.free) lock(); setTimeout(() => { if (live() && !locked() && !hands() && !game.paused && !game.match.over) hud.say('Click to look around', '#f4c66a'); }, 600); }
function refresh() { if (game.screen === 'options') options(); else if (game.screen === 'pause') pause(); }

function demo() {
  const mp = MAPS[Math.floor(Math.random() * MAPS.length)], id = game.arena && !game.match?.over ? game.arena.id : param('arena', true) || mp.id, md = mapById(id).modes, mode = md[Math.floor(Math.random() * md.length)];
  return begin({ mode, map: id, fighters: lineup([], 8, 2, mode, shuffle(WALKER_ORDER)), me: -1, demo: true, minutes: 30, limit: 999, warmup: 0 });
}
function shuffle(a) { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
async function toTitle() { game.paused = false; if (locked()) document.exitPointerLock(); if (game.online) { game.online = false; } net.leave(); title(); await demo(); }
function room() { game.paused = false; if (locked()) document.exitPointerLock(); game.online = false; screen('lobby', ''); lobby(); demo(); }

Object.assign(acts, {
  title, play: playScreen, multi: () => multi(), pick, options, help,
  mode(m) { play.mode = m; if (!mapsFor(m).some(x => x.id === play.map)) play.map = mapsFor(m)[0].id; play.limit = MODES[m].limit; play.minutes = MODES[m].minutes; playScreen(); }, map(id) { play.map = id; playScreen(); },
  start(extra = {}) { if (!game.free) lock(); begin({ mode: play.mode, map: play.map, limit: play.limit, minutes: play.minutes, fighters: lineup([{ name: set.name, walker: set.walker, team: play.team, peer: 1, bot: -1 }], play.bots + 1, play.skill, play.mode, shuffle(WALKER_ORDER)), me: 0, ...(typeof extra === 'object' ? extra : {}) }); },
  walker(k, back) { set.walker = k; save(); if (net.role) net.pick(set.name, k, net.me?.team ?? -1); pick(back); }, done(back) { stage.close(); ({ title, play: playScreen, lobby })[back](); },
  quality(q) { quality(q); refresh(); }, flip(k) { set[k] = !set[k]; save(); audio.apply(); refresh(); },
  host() { net.host(set.name, set.walker); lobby(); }, join() { net.join($('#code').value, set.name, set.walker); }, leave(to) { net.leave(); net.status = ''; acts[to](); }, copy() { net.copyCode(); }, nmode: m => net.set('mode', m), nmap: m => net.set('map', m), nstart,
  resume, quit() { if (game.online && !net.isHost) net.leave(); if (game.online && net.isHost) net.backToRoom(); else toTitle(); },
});
function nstart() { if (!game.free && !testArgs.bot) lock(); const s = net.setup; net.start({ mode: s.mode, map: s.map, limit: s.limit, minutes: s.minutes, fighters: lineup(net.people.map(p => ({ ...p, bot: -1 })), Math.min(12, net.people.length + s.bots), s.skill, s.mode, shuffle(WALKER_ORDER)) }); }
/** Online the host's setup arrives as it is for everyone: find who plays here. */
function begin(cfg, online = false) { return load(online ? { ...cfg, me: cfg.fighters.findIndex(f => f.peer === net.myId && !(f.bot >= 0)), guest: !net.isHost, autopilot: !!testArgs.bot } : cfg, online); }
function testStart() { if (testArgs.start && net.isHost && !net.inMatch && !game.tested && net.people.length >= Number(testArgs.start)) { game.tested = true; if (testArgs.mode) net.set('mode', testArgs.mode); if (testArgs.map) net.set('map', testArgs.map); if (testArgs.minutes) net.setup.minutes = Number(testArgs.minutes); if (testArgs.limit) net.setup.limit = Number(testArgs.limit); setTimeout(nstart, 600); } }

// --- begin ---

Object.assign(game, { size, zero: ZERO, icon: async w => new Actor(await loadActor(w), { view: true }), begin, acts, play, tick, draw, keys, camera, scene });
size();
if (testArgs.host || testArgs.join) { net.role = ''; game.free = false; if (testArgs.host) { net.host('Host', 'chandra'); screen('lobby', ''); lobby(); } else { screen('multi', ''); net.join(testArgs.join, 'Guest', 'jace'); } $('#loading').classList.add('done'); } else if (param('test', true)) { game.free = true; game.loading = false; $('#loading').classList.add('done'); title(); } else { title(); demo().then(() => { if (inviteCode()) multi(); }); }
game.booted = true;
