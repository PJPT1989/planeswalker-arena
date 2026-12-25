// Bundles the game into dist/: node tools/build.mjs [--lab]. Any web server can host the folder.
import { build } from 'esbuild';
import { cpSync, rmSync } from 'node:fs';
const root = new URL('..', import.meta.url).pathname, lab = process.argv.includes('--lab');
const opt = { bundle: true, minify: !lab, format: 'esm', target: 'es2022', loader: { '.json': 'json' }, legalComments: 'linked' };
if (lab) await build({ ...opt, entryPoints: [root + 'src/lab.js'], outfile: '/tmp/pa-lab/lab.js' });
else {
  rmSync(root + 'dist', { recursive: true, force: true });
  cpSync(root + 'public', root + 'dist', { recursive: true });
  cpSync(root + 'arenas', root + 'dist/assets/rules', { recursive: true });
  await build({ ...opt, entryPoints: [root + 'src/main.js'], outfile: root + 'dist/game.js' });
}
