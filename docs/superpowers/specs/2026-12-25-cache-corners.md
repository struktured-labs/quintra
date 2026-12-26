# The Farfold Cache's corners and framings (#1820)

Carmelo, Dec 25: the guarded item "always spawns in the bottom-right corner"
and the room feels too predictable.

## What a run gets

- The relic lies in one of the four corners of the 31 x 31 room, in one of six
  framings: an open altar between four crystals, a vault with one gate, cover
  at three sides, a keep with two gates, a low wall with a band of the stage's
  accent (spikes in stages 3, 5 and 8, rubble elsewhere), two blocks in front.
- Up to three guards stand in the framing's own pockets. The rest keep the
  court's anchors. Nobody stands within 32 px of the arriving hero.

- The large walls are the court's own or one of four other sets: an island (one
  great block), a weave (long walls to walk round), a cloister (two galleries
  with offset gates), a diamond (a ring of stones). The whole inside, the
  stage's silhouette included, is then turned: left to right, top to bottom,
  both, or not at all. That makes twenty shapes, and a run never repeats one.

## Rules

- Walls and turn step through the twenty shapes with a stride that shares no
  factor with 20, so both change from one stage to the next.
- The doors and their lanes (x 9..10, y 8..9, and row 7) stay where they are:
  they are opened again after the turn.

- Corner and framing come from `mix32(run_seed, "FARF" ^ bosses_beaten)`. No
  RNG draw, so no other room changes and a return visit finds the same room.
- A framing is 8 x 7 tiles, drawn for the north-west corner and mirrored, with
  two tiles of open floor on its inner sides. That apron always meets the
  central cross (north-west, north-east, south-west) or the southern cloister
  (south-east).
- The hero's body cannot stand right under a pillar, so a gate in a side wall
  is three rows high: that holds when the framing is turned upside down.
- The altar is rubble. On a lit tile the pickup safety pass moves the relic.
- A room whose seed asks for a disguised secret (3 in 32, `puzzle.c`) needs the
  north-west for its cairn or false wall and the way to it: the relic takes
  the north-east, and the walls stay as every large room has them, unturned.
  Every corner stands clear of all four doors, so nothing else moves it.
- The Dungeon Law's two walls (`dungeon_law.c`) are left out.
- A small body fits an 8 px gap the hero cannot enter. He could still hit it
  from beside the gap, but it looks wrong: it moves to the open lane.
- About one new run in five starts in this room, the hero at (72, 60), where
  the two lanes cross. They are always open.

## Where

- `src/game/cache_court.c` (bank 62): the framings, the choice, the guards.
- `quintra-procgen` `cache_court.rs`: the reference. Its tests walk the relic
  and every pocket in all 24 combinations. `cache-dump` prints one room.
- `scripts/test_cache_court.py`: shares, C against Rust, and live rooms.
  `--seeds 25` judges 225 rooms; `--sheet out.png` draws them.
- `scripts/test_procgen_parity.py`: 27 cache rooms, ROM against Rust.
