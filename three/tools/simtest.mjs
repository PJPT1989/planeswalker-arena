// Bot matches on every arena and mode without drawing: node tools/simtest.mjs [--map=id] [--mode=ctf] [--minutes=5] [--bots=8] [--skill=2] [--why]
// Prints frags, captures, how often bots got stuck, pickups nobody took and the slowest step.
import { readFileSync } from 'node:fs';
import { build } from 'esbuild';
const root = new URL('..', import.meta.url).pathname, arg = Object.fromEntries(process.argv.slice(2).map(a => a.slice(2).split('=')).map(([k, v]) => [k, v ?? '1']));
const src = await build({ stdin: { contents: "export * from './match.js'; export * from './data.js';", resolveDir: root + 'src' }, bundle: true, write: false, format: 'esm', platform: 'node', loader: { '.json': 'json' } });
const { Match, lineup, MAPS } = await import('data:text/javascript;base64,' + Buffer.from(src.outputFiles[0].text).toString('base64'));
let stuck = 0;
for (const mp of MAPS) for (const mode of mp.modes) {
  if ((arg.map && arg.map !== mp.id) || (arg.mode && arg.mode !== mode)) continue;
  const minutes = +(arg.minutes ?? 5), t0 = performance.now();
  const m = new Match({ mode, minutes, limit: 999, seed: +(arg.seed ?? 1234), fighters: lineup([], +(arg.bots ?? 8), +(arg.skill ?? 2), mode) }, JSON.parse(readFileSync(root + `arenas/${mp.id}.json`)));
  const p = v => [v.x, v.y, v.z].map(x => x.toFixed(1)).join(',');
  if (arg.why) m.why = (k, x) => console.log(' ', k, x.f ? `${p(x.f.pos)} goal ${x.kind} next ${p(x.path[x.pi] ?? x.goal)}` : `${p(x.pos)} vel ${p(x.vel)} hit ${x.lastHitBy}`);
  m.begin();
  let worst = 0;
  while (!m.over) { const s = performance.now(); m.step(); worst = Math.max(worst, performance.now() - s); }
  const never = m.level.items.filter((_, i) => !m.stats.picked[i]).map(i => i.kind + '@' + p(i.pos));
  console.log(`SIM ${mp.id} ${mode}: ${((performance.now() - t0) / 1000).toFixed(1)} s, worst step ${worst.toFixed(1)} ms, links ${m.level.nav.links}, shots ${m.stats.shots}, hits ${m.stats.hits}, stuck ${m.stats.stuck}, self ${JSON.stringify(m.stats.self)}, teams ${m.teamScore}`);
  console.log('   ' + m.standings().map(f => `${f.name} ${f.score.frags}/${f.score.deaths}${mode === 'ctf' ? '/c' + f.score.caps : ''}`).join(', ') + (never.length ? '\n    never picked: ' + never.join(' ') : ''));
  stuck += m.stats.stuck;
}
console.log('SIM done, stuck', stuck);
