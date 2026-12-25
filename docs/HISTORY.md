# History

## Round 1: the first version
**Request (Petr):** "Build another game. This time it will be first person shooter game. It will
be inspired by ut99/quake 3 arena. But will again have motives of MTG. For example the person
models and names can be planeswalkers. Game will have different game modes like capture the flag,
free-for all and teams etc.... Each game mode at least 5 different maps (there can be overlap,
especially for free-for all and team game). multiplayer and/or bots needs to be available."

**Decided (defaults, offered to Petr):** the name Planeswalker Arena; a new repository like the
other games; three modes (free-for-all, team deathmatch, capture the flag); five arenas shared by
free-for-all and team deathmatch plus five symmetric arenas for capture the flag; bots and
host-run online rooms like Planar Wars, published on the shop.

**Built:**
- Quake-style movement (air control, jump pads, portals, stepping up ledges), seven weapons
  (Spellblade, Spark Repeater, Thunderclap, Aether Pulse, Lightning Lash, Fireball, Disintegrate
  with zoom and headshots), health, armour, Overload and Haste.
- Twelve planeswalkers with their own low-poly models, colours and original titles: Chandra, Jace,
  Liliana, Gideon, Nissa, Ajani, Teferi, Sorin, Karn, Vraska, Ral and Kaya.
- Ten arenas on ten planes: Ghirapur Foundry, Tenth District Plaza, Thraben Cathedral, Skyclash
  Ruins and Furnace Core (free-for-all and team deathmatch); Nyx Spires, Benalish Keeps, Orazca
  Temples, Neon Spires and Necropolis Trench (capture the flag, mirrored for fairness).
- Bots at four skills (Common to Mythic) that collect weapons and armour, use pads and portals,
  and play CTF roles.
- HUD (health, armour, weapon bar, ammo, clock, scores, flags, kill feed, hit marker, damage
  arrows), scoreboard, results; menus with a live bot match behind the title, a planeswalker
  picker with a turning model, options (mouse, field of view, graphics, sound), pause.
- Online rooms for up to eight people plus bots (WebRTC in the browser, ENet on a computer).
- Tests: bot-only simulation of every arena and mode, a visual smoke test, a two-copy online test.

## Round 2: three.js, Blender and recorded sound
**Request (Petr):** "lets also update the visuals/audio for planeswalker arena game in eshop. Again,
use three.js/blender for visuals and pick appropriate sound bites from audio folder on my pc"

**Decided:** the whole game at once, like Aether Drift; rules, layouts and numbers stay; first on a
hidden shop page, and the live game is replaced only when Petr says so.

**Built (`three/`):**
- The engine rewritten in JavaScript from the Godot rules (movement, seven weapons, bots, three
  modes, online rooms), checked with the same bot-only matches.
- All ten arenas remodelled in Blender on the same layouts, with baked light, a live sun, painted
  skies and scenery around them; pads, portals, lava, water, banners and braziers move.
- Twelve new planeswalkers and seven weapons, animated in code; first-person arms and weapons;
  sparks, blasts, lightning, beams and scorch marks.
- About 90 sounds, an ambience per arena and two pieces of music, cut and mixed from Petr's folder
  of recordings.
- New title, menus, planeswalker picker and match display.

**Live:** Petr tried it on the hidden page and said "put it live" (2026-12-25); it replaced the Godot
version on the shop.
