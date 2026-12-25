// Plays the built game in headless Chromium and takes pictures.
//   node tools/playtest.mjs <out dir> <what...>
//   match:<arena>:<mode>[:seconds[:shots[:walker[:weapon]]]]   a bot plays for you; pictures on the way
//   ui            every screen
//   assets        makes public/assets/ui: portraits, arena pictures, weapon icons
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
import { serve, GPU } from './serve.mjs';
const { chromium } = createRequire('/opt/node22/lib/node_modules/')('playwright'), root = new URL('..', import.meta.url).pathname, [out, ...jobs] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const s = await serve([root + 'dist']), b = await chromium.launch({ args: GPU }), p = await b.newPage({ viewport: { width: 1280, height: 720 } });
let bad = 0;
p.on('console', m => { if (['error', 'warning'].includes(m.type()) && !/GPU stall|swiftshader|AudioContext/i.test(m.text())) { bad++; console.log(m.text().slice(0, 900)); } }); p.on('pageerror', e => { bad++; console.log('PAGE', e.stack); });
await p.goto(s.url + '?test=1&quality=' + (process.env.QUALITY || 'medium')); await p.waitForFunction('window.game?.booted', null, { timeout: 60000 });
// the page's own loop is stopped: time moves only when a test says so
await p.evaluate(() => { game.renderer.setAnimationLoop(null); game.size?.(); window.now = performance.now(); window.go = (sec, dt = 1 / 30) => { game.noDraw = true; for (let t = 0; t < sec; t += dt) { now += dt * 1000; game.last = now - dt * 1000; game.tick(now); } game.noDraw = false; now += 16; game.last = now - 16; if (!window.lazy) game.tick(now); }; });
const shot = async name => { const u = await p.evaluate(() => { game.renderer.getContext().finish(); return 1; }); writeFileSync(`${out}/${name}.jpg`, await p.screenshot({ type: 'jpeg', quality: 88 })); return u; };
const begin = cfg => p.evaluate(async c => { const { lineup } = game; await game.begin(c); }, cfg);
const people = (walker, n, mode, D) => { const o = [{ name: 'Planeswalker', walker, peer: 1, bot: 3, team: -1 }]; for (const w of D.WALKER_ORDER) if (w !== walker && o.length < n) o.push({ name: D.WALKERS[w].name, walker: w, peer: 1, bot: 2 }); o[0].bot = -1; o.forEach((f, i) => { f.team = D.MODES[mode].teams ? i % 2 : -1; }); return o; };
const D = await p.evaluate(() => game.D);
for (const job of jobs) {
  const [what, map, mode = 'ffa', secs = '12', shots = '3', walker = 'chandra', weapon] = job.split(':');
  if (what === 'match') {
    const t0 = Date.now(); await begin({ map, mode, limit: 50, minutes: 10, seed: 5, warmup: 0, me: 0, autopilot: true, fighters: people(walker, 10, mode, D) }); const load = Date.now() - t0;
    if (weapon) await p.evaluate(w => { const f = game.match.player; f.giveWeapon(w); f.weapons[w] = 200; f.switchTo(w); f.autoSwitch = () => {}; f.cycle = () => {}; }, weapon);
    for (let i = 0; i < +shots; i++) { await p.evaluate(t => { const f = game.match.player; for (let k = 0; k < t; k += .2) { if (f.alive) f.health = Math.max(f.health, 90); window.lazy = k + .2 < t; go(.2); } }, secs / shots); await p.waitForTimeout(30); await shot(`${map}_${mode}_${weapon || walker}_${i}`); }
    console.log(job, `loaded in ${load} ms`, JSON.stringify(await p.evaluate(() => ({ calls: game.renderer.info.render.calls, tris: game.renderer.info.render.triangles, progs: game.renderer.info.programs.length, frags: game.match.fighters.map(f => f.score.frags).join(), broken: String(game.broken || '') }))));
  } else if (what === 'ui') {
    await begin({ map: 'foundry', mode: 'ffa', demo: true, me: -1, warmup: 0, limit: 999, minutes: 30, fighters: people('jace', 8, 'ffa', D).map(f => ({ ...f, bot: 2 })) }); await p.evaluate(() => { game.acts.title(); go(6); }); await shot('ui_title');
    for (const [n, f] of [['play', 'game.acts.play()'], ['options', 'game.acts.options()'], ['help', 'game.acts.help()'], ['multi', 'game.acts.multi()'], ['lobby', 'game.acts.host()']]) { await p.evaluate(f); await p.waitForTimeout(150); await shot('ui_' + n); }
    await p.evaluate('game.acts.leave("title")');
    for (const w of ['chandra', 'karn']) { await p.evaluate(w => game.acts.walker(w, 'title'), w); await p.waitForTimeout(700); await p.evaluate(() => { for (let i = 0; i < 30; i++) { now += 33; game.last = now - 33; game.noDraw = false; if (i === 29) game.tick(now); else { game.stage.t += .033; game.stage.body.update({ vel: game.zero, yaw: game.stage.turn + Math.PI * .86, pitch: 0, floor: true, weapon: game.stage.weapon, firing: false, dead: 0, t: game.stage.t }, .033); } } }); await shot('ui_pick_' + w); }
    await p.evaluate(() => game.acts.done('title'));
  } else if (what === 'assets') {
    mkdirSync(root + 'public/assets/ui', { recursive: true });
    const put = (n, u) => writeFileSync(`${root}public/assets/ui/${n}.webp`, Buffer.from(u.split(',')[1], 'base64'));
    for (const w of map ? [] : D.WALKER_ORDER) { await p.evaluate(w => { game.screen = 'pick'; game.set.walker = w; return game.stage.open(w); }, w); put(w, await p.evaluate(() => { const g = game, st = g.stage, c = g.renderer.domElement; st.body.update({ vel: { x: 0, y: 0, z: 0 }, yaw: Math.PI - .35, pitch: 0, floor: true, weapon: 'blade', firing: false, dead: 0, t: 1 }, .5); for (let i = 0; i < 20; i++) st.body.update({ vel: { x: 0, y: 0, z: 0 }, yaw: Math.PI - .35, pitch: 0, floor: true, weapon: 'blade', firing: false, dead: 0, t: 1 }, .1); st.scene.updateMatrixWorld(true); const h = st.body.actor.b.head.getWorldPosition(new st.cam.position.constructor()); st.cam.fov = 30; st.cam.position.set(h.x, h.y + .06, h.z + 1.02); st.cam.rotation.set(0, 0, 0); st.cam.updateProjectionMatrix(); g.post.render(); const o = document.createElement('canvas'); o.width = o.height = 256; o.getContext('2d').drawImage(c, (c.width - c.height) / 2, 0, c.height, c.height, 0, 0, 256, 256); return o.toDataURL('image/webp', .86); })); }
    if (!map) for (const w of D.WEAPON_ORDER) put('w_' + w, await p.evaluate(async w => {
      const g = game, st = g.stage, T = g.view, a = await g.icon(w); st.scene.add(a); st.body.visible = st.plinth.visible = st.wall.visible = false; a.rotation.set(-.12, -Math.PI / 2 + .25, 0); a.position.set(w === 'blade' ? .3 : .22, 50, 0); st.key.position.y += 0; st.cam.fov = 14; st.cam.position.set(w === 'disintegrate' ? -.06 : 0, 50, w === 'disintegrate' ? 4.6 : 3.6); st.cam.rotation.set(0, 0, 0); st.cam.updateProjectionMatrix(); const c = g.renderer.domElement; g.renderer.setClearColor(0, 0); const pic = bg => { st.scene.background = bg; g.post.render(); const o = document.createElement('canvas'); o.width = 240; o.height = 120; o.getContext('2d').drawImage(c, 0, (c.height - c.width / 2) / 2, c.width, c.width / 2, 0, 0, 240, 120); return o.getContext('2d').getImageData(0, 0, 240, 120); };
      const C = a.mat.color.constructor, A = pic(new C('#000')), W = pic(new C('#fff')), o = document.createElement('canvas'); o.width = 240; o.height = 120; for (let i = 0; i < A.data.length; i += 4) { const al = Math.max(0, Math.min(255, 255 - (W.data[i + 1] - A.data[i + 1]) * 1.06)); const k = al > 0 ? 255 / al : 0; for (let j = 0; j < 3; j++) A.data[i + j] = Math.min(255, A.data[i + j] * k * 1.35); A.data[i + 3] = al < 10 ? 0 : al; } o.getContext('2d').putImageData(A, 0, 0); st.scene.background = null; st.scene.remove(a); st.body.visible = st.plinth.visible = st.wall.visible = true; return o.toDataURL('image/webp', .9);
    }, w));
    await p.evaluate(() => { game.stage.close(); game.screen = ''; });
    for (const m of map ? D.MAPS.filter(m => m.id === map) : D.MAPS) { await begin({ map: m.id, mode: m.modes[0], me: 0, warmup: 0, limit: 50, minutes: 9, seed: 3, autopilot: true, fighters: people('chandra', 10, m.modes[0], D) }); put('map_' + m.id, await p.evaluate(m => { document.querySelector('#hud').hidden = true; go(3); const [a, t] = m.views[m.id === 'foundry' ? 0 : 1], c = game.camera; c.position.set(...a); c.lookAt(...t); c.fov = 60; c.updateProjectionMatrix(); game.view.hands.visible = false; const U = game.post.uniforms; U.uDead.value = U.uHurt.value = 0; U.uTint.value.w = 0; game.post.render(); game.view.hands.visible = true; const g = game.renderer.domElement, o = document.createElement('canvas'); o.width = 1280; o.height = 720; o.getContext('2d').drawImage(g, 0, 0, 1280, 720); return o.toDataURL('image/webp', .8); }, m)); }
  }
}
await b.close(); s.close(); console.log(bad ? `${bad} complaints` : 'no complaints');
