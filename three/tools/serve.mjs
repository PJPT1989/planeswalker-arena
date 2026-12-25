// A small static server for the tools: serve([folders], port) looks in each folder in turn.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
const TYPES = { html: 'text/html', js: 'text/javascript', json: 'application/json', webp: 'image/webp', mp3: 'audio/mpeg', css: 'text/css', woff2: 'font/woff2', png: 'image/png' };
export const serve = (dirs, port = 0) => new Promise(done => {
  const s = createServer(async (q, r) => {
    const p = decodeURIComponent(new URL(q.url, 'http://x').pathname).replace(/\.\./g, '').replace(/\/$/, '/index.html');
    for (const d of dirs) try { const b = await readFile(d + p); r.writeHead(200, { 'content-type': TYPES[p.split('.').pop()] || 'application/octet-stream' }); return r.end(b); } catch { /* next folder */ }
    r.writeHead(404); r.end();
  }).listen(port, () => done({ url: `http://localhost:${s.address().port}/`, close: () => s.close() }));
});
export const GPU = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'];
