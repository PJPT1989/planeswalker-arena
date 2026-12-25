// Pictures of arenas and actors (--actors=chandra,jace@x,y,z[@gap]): node tools/lab.mjs <out dir> <id> [view ...]; a view is x,y,z:tx,ty,tz (default: the three from the data).
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { serve, GPU } from './serve.mjs';
const { chromium } = createRequire('/opt/node22/lib/node_modules/')('playwright');
const root = new URL('..', import.meta.url).pathname, [out, id, ...rest] = process.argv.slice(2);
const cast = rest.find(a => a.startsWith('--actors='))?.slice(9).split('@'), views = rest.filter(a => !a.startsWith('--'));
if (!rest.includes('--built')) execFileSync('node', [root + 'tools/build.mjs', '--lab']);
writeFileSync('/tmp/pa-lab/index.html', '<!doctype html><style>body{margin:0}canvas{width:100vw;height:100vh;display:block}</style><canvas></canvas><script type="module" src="lab.js"></script>');
mkdirSync(out, { recursive: true });
const s = await serve(['/tmp/pa-lab', root + 'public']), b = await chromium.launch({ args: GPU }), p = await b.newPage({ viewport: { width: 1280, height: 720 } });
p.on('console', m => ['error', 'warning'].includes(m.type()) && !/GPU stall|swiftshader/i.test(m.text()) && console.log(m.text().slice(0, 1500))); p.on('pageerror', e => console.log('PAGE', e.message));
await p.goto(s.url); await p.waitForFunction('window.ready', null, { timeout: 60000 });
await p.evaluate(id => lab.arena(id), id);
if (cast) await p.evaluate(([n, at, gap]) => lab.actors(n, at, gap), [cast[0].split(','), cast[1].split(',').map(Number), +(cast[2] || 1)]);
const arms = rest.find(a => a.startsWith('--arms='))?.slice(7).split(',');      // --arms=walker,weapon[,fire]
const V = views.length ? views.map(v => v.split(':').map(a => a.split(',').map(Number))) : await p.evaluate(id => lab.D.MAPS.find(m => m.id === id).views, id);
for (const [i, v] of V.entries()) {
  if (arms) await p.evaluate(([a, v]) => lab.arms(a[0], a[1], ...v, +(a[2] || 0)), [arms, v]);
  const r = await p.evaluate(v => { const r = lab.shot(...v.slice(0, 2), v[2]?.[0]); return { calls: r.calls, tris: r.triangles, img: document.querySelector('canvas').toDataURL('image/jpeg', .9) }; }, v);
  writeFileSync(`${out}/${arms ? arms.slice(0, 2).join('_') : cast ? cast[0].split(',')[0].replaceAll('/', '_') : id}_${i}.jpg`, Buffer.from(r.img.split(',')[1], 'base64'));
  console.log(id, i, r.calls, 'calls', r.tris, 'triangles');
}
await b.close(); s.close();
