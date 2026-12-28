# Floors with holes: pit fields, crumble cells, trapdoor panels (#1379)

Builds on the room-trap framework (#1152, `trap_hazards.c`). Lane3 started
it (the art); lane4 took it over on Dec 16. Code: `src/game/trap_holes.c`
(bank 47), art `src/render/hole_art.c` from `assets/traps/hole_art.json`
(`scripts/gen_hole_art.py`, gpt-image-2.6-sunburst picks through the
sprite-eval pipeline).

## What the player meets

- **Pit fields** — 2-4 of #1152's 2x2 pit cells joined: a 4x2 or 2x4
  band (Ember Depths on), an L (Toxic Mire on), a 4x4 block (Golden Temple
  on). Same fall as a #1152 pit: fatal on Normal unless a second chance
  answers, Easy loses a heart and climbs out, Corvin and the Rift Hook
  cross.
- **Crumble** (Toxic Mire on) — a field cell of loose floor. The hero's feet
  crack it (a crack sound, the cracking art); 30 passes later it falls away
  into a pit; 180 passes after that it re-forms, once the hero is off it.
  Running across is safe (a 16 px cell takes about 12 frames); standing
  still on it is a fall.
- **Trapdoor** (Toxic Mire on) — a field cell on a beat: shut 120 passes,
  warning 40 (hatch_warn art and a tick), open 90. Panels start their beats
  apart.

From Toxic Mire every field has one moving cell (a two-cell band keeps its
other cell a pit, so it still reads as a hole); from Golden Temple a field
of three or four cells may have two.

## How a pit looks and takes you (#1929)

What kills looks like nothing else on the floor. Pits, open trapdoors, fallen
crumble and the Shadow Keep's collapsed plates show pure black, a broken steel
edge and a red lip, on the HUD's palette (slot 7), the same in every stage.
Joined cells are one hole. Things that hurt but do not kill never wear the red
lip. `trap_fall.c` (bank 72) picks each tile by parity and neighbours as the
map is drawn; the room's own tiles stay `BGT_PIT`.

- **Teeter:** pushing over the lip holds the hero for `TRAP_TEETER_TICKS`
  (24), rocking and ticking. Letting go or stepping back is safe. Where the
  floor opened underfoot there is no lip, and the hero can walk off instead.
- **Fall:** 28 ticks, a falling whistle, the hero shrinking away. Then the
  cost is the old one.
- **Plates** about to go show a red-lipped cross; walk toward the middle lane.
- **LETHAL** on the HUD, once a run, the first time the hero comes near one
  (not on Easy, nor for a hero who crosses pits).

## Where

Its own roll, `trap_hash(TRAP_SALT_HOLE_FIELD)` (salt 14): a field in
2/16 of the rooms that pass the trap rules in Ember Depths, then
`stage`/16 up to 6/16 from Golden Temple, where some rooms get two. It runs
beside #1152's pit/spike roll, which keeps its pits (they take from the
same `trap_pit_count`; a field counts as one pit). A 495-room sweep (seeds
CAFE1234, 1379BEEF, 1374BEEF, cells 2-20): Ember 2/57, Toxic Mire 2/57,
Shadow Keep 4/57, Golden Temple 6/57, Bloodmoon 7/57, Void Sanctum 6/57;
the open floor a field needs is the main limit.

Never: boss rooms, the Riftwild, Boss Rush, towns, shops, sanctuaries,
mini-boss and Warden courts, relic caches, puzzle, stage-event and hunt
rooms (all `traps_allowed()`), and **never in the Frost Vault**, the
post-win descent's included (`bosses_beaten % N_STAGES == 3`). Ice slides
the hero, which would make a crumble or a hatch a coin flip.

## Fair by construction

- A field's bounding box needs a ring of plain floor two tiles deep, so a
  lane the hero's width always runs past it, whatever its cells are doing.
- No door within four tiles of the box, the hero's arrival more than six
  tiles away, nothing on the door-to-door cross lanes (columns 9-10, rows
  8-9) or the Law cells, no body within a tile at placement.
- A cell never opens under an enemy, pickup or fixture, nor under a hero
  held by Stop (it waits `HOLE_WAIT_PASSES` and tries again); a crumble
  cell never re-forms under the hero. Slow halves the hero's pace, which
  still clears a cell's 8 px half in well under the 30-pass crack.
- A climb-out's stumble never lands on a moving cell.
- No moving cell counts as the last solid footing, so a climb-out never
  lands on a cell that may open.
- Monsters never stand on a pit. Ground enemies from Facet Ram on move,
  settle and blink by the hero's pose test, which lets a body hang over a
  pit, because the hero may step in. trap_magma.c's floor-hazard helpers
  (#1415, which replaced #1408's `trap_body_over_pit()`) refuse that, and
  live magma, for spawn repair, caster blinks and ground walking (the walk
  probe only in rooms with pits or swells). This was latent with #1152's lone pits;
  `test_enemy_spawn_terrain` caught it once fields covered more floor.
- Knockback and stumbles stop at an open cell's lip (it is a plain
  `BGT_PIT`, so #1152's rules apply unchanged).

## Budgets

- **WRAM:** `trap_holes`, 13 bytes (`cell[4]`, `state[4]`, `timer[4]`,
  `count`). Not the `reach_queue` scratch (642..666 is full).
- **Tiles:** BG ids 41..44 (`BGT_CRUMBLE..BGT_HATCH_WARN`), read from VRAM
  bank 1, uploaded only when a room has moving cells. In bank 0 they are
  HUD offer icons that only the window draws; bank-1 41..54 is the huge
  Golem/Hydra body in their boss arenas, which never have holes. 40..54 is
  walkable for everyone, so a shut cell is floor. Attributes (the floor
  palette and the pit's X/Y flips, `TRAP_HOLE_ATTR`) come from
  `trap_pit_flips`, which already runs for every streamed line in a room
  with pits; the shared attribute LUT is unchanged.
- **Code:** bank 47 (13.4 KB free after it). Bank 44 grows by about 110
  bytes (the call sites), bank 9 unchanged.
- **Boss frames:** zero. The room frame reaches the hole tick only through
  `trap_room_tick`, which a boss room never calls.
- **Frame cost:** a repaint waits for VBlank once (all four quarters), at
  most one cell a pass, and never in a pass where a wall trap repainted:
  one VBlank wait a pass at most. Streamed lines in plain #1152 pit rooms
  pay one extra byte test a tile.

## State and determinism

Authored after terrain from the run seed and dungeon cell (salts 14 and
15), without touching procgen's RNG stream (C/Rust parity holds). A
Continue rebuilds the same fields (the save is made at the same arrival);
as with #1152's pits, a revisit through another door can lay different
fields or none, because placement keeps clear of where the hero arrives. The beats restart on every
entry. `trap_holes.count` is zeroed by every dungeon room build, by the
Vault Hand's foyer warp (`room_apply_foyer_warp`, which rebuilds without
`trap_prepare_room`), and in the Riftwild.

## Tests

`scripts/test_trap_pit_fields.py` (in `pyboy_suite.txt`), on real
generated rooms: field shapes and their ring, doors and arrival; the crumble
crack (30 passes), the run across unhurt, the re-form and the fall when
standing; the hatch beat (40/90/120, its art per phase), the hold under a
body, Corvin standing over an open panel, the Wolfkin falling; no holes in
the Frost Vault, the descent's Frost Vault (rooms whose roll would lay a
field elsewhere) or Verdant Hollow.
