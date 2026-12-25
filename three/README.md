# Planeswalker Arena in three.js

The whole game in three.js, with arenas, planeswalkers and weapons made in Blender and sound cut
from recordings: ten arenas, three modes, twelve planeswalkers, seven weapons, bots and online
rooms. The rules, arenas' layouts and numbers are the Godot game's; the controls are in the main
[README](../README.md).

## Build and look
- `npm install && node tools/build.mjs` writes `dist/` (about 50 MB, of which a player downloads one
  arena at a time). Any web server can host it.
- `node tools/simtest.mjs [--map=id] [--mode=ctf] [--minutes=5] [--why]` plays bot matches in Node
  without drawing. `stuck` should stay near 0.
- `node tools/playtest.mjs <out> match:<arena>:<mode>[:seconds[:shots[:walker[:weapon]]]] ... ui`
  plays the built game in headless Chromium and takes pictures. The job `assets` makes the
  portraits, weapon icons and arena pictures in `public/assets/ui` (`assets:<arena>` only one).
- `node tools/nettest.mjs [mode] [arena] [minutes]` plays an online match between two browser tabs;
  it must print `IDENTICAL`.
- `node tools/lab.mjs <out> <arena> [x,y,z:tx,ty,tz[:fov] ...]` takes pictures of an arena, and with
  `--actors=` or `--arms=walker,weapon` of the models.
- In the game: Alt+F shows the frame rate; `?quality=low|medium|high` and `?arena=id` (title) help testing.

## How it is made
| Path | What |
| --- | --- |
| `src/data.json`, `arenas/*.json` | Numbers, arenas' colliders, items and navigation mesh, dumped from the Godot game by `tools/dump_arenas.gd` |
| `src/match.js`, `fighter.js`, `level.js`, `bot.js`, `net.js` | The game itself: rules, movement, collisions, bots, online rooms. Runs without a screen |
| `src/view.js`, `arena.js`, `light.js`, `actors.js`, `pose.js`, `fx.js`, `post.js`, `look.js` | What is seen. `look.js` holds each arena's light, fog and exposure |
| `src/main.js`, `hud.js`, `audio.js` | Loading, input, screens, the display in a match, sound |
| `tools/blender/` | Builds everything as Blender scenes with Python (`bpy`): `arenas.py` bakes the light into a light map, prop vertices and a grid of light probes; `walkers.py` and `gear.py` make the models; `skies.py` paints the skies |
| `tools/gen_textures.py`, `gen_detail.py` | Surface textures |
| `tools/gen_audio.py <recordings folder>` | Cuts and mixes every sound into `public/assets/audio` and writes `src/sounds.json`. The recordings are on Petr's computer and are not in the repository |

- The sun is live (one shadow map); all other light in an arena is baked. Fighters are lit by the probes.
- Everything that can appear in a match is drawn once behind the loading picture (`warm` in `main.js`),
  so that shaders do not compile mid-fight. New effects and materials must be covered there.
- The host's browser runs the match. In a hidden tab a worker keeps it going.
