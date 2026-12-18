# Huge Hydra (#1306 part B)

The Bloodmoon Colossus (stage index 7, skin 7) becomes a coil of BG tiles
under the north wall with three sprite heads on sprite necks, in place of the
weaving 48x32 sprite. Part A, the huge Golem
(`2026-12-15-huge-golem.md`), set the pattern; this spec lists what differs.

## Shape

- **Coil**: `HH_W x HH_H` = 12 x 5 tiles of bank-1 BG, centred under the
  north wall (`HH_X0 = (28 - HH_W) / 2`, `HH_Y0 = 1`). Drawn straight to
  VRAM by `hydra_huge_stamp`, called from `golem_huge_stamp` (itself at the
  end of `room_draw_tilemap`). It is not in `room_tilemap`, so procgen
  parity is untouched. Tile ids are the Golem's (40..54, 9..20, 55..63);
  the two never share an arena. BG palettes 5 and 6 carry the floor's main
  shade as colour 0 and the Bloodmoon ramp as 1..3, re-asserted every 8
  ticks because arena fades restore the stage palettes.
- **Heads**: three 16x16 OBJ (idle and strike poses) on three 8x8 neck
  segments each, hung from roots inside the coil's bottom edge (coil x 24,
  44 and 64, where the body spans 23..72; #1330). A side head strikes as
  far as it did from the old roots at 8 and 80. 7 OBJ a
  head, 21 at most; `test_huge_hydra` measures at most 8 on one line. Four
  segments (24 OBJ) left the fight's shots too few of the 40 OBJ: 8.3% of
  hostile shot-frames went undrawn (the old 48x32 sprite: 4.8%). With three
  it is 1.1% (`test_boss_shot_visibility`). The
  head tiles go to bank-1 OBJ 40..48 on the first tick and every 64 ticks
  after (a stage identity reload can replace them).
- **Core**: the entity that owns HP, the bar, the acts and the volleys is
  pinned at the coil's heart every tick and never drawn. `boss_motion_tick`
  returns early for skin 7.

## Play

- The heads take turns: one at a time aims (drifts over the hero, then
  holds still for 10 frames), lunges to where the hero stood, bites for 10
  frames, and draws back. Only a lunging or biting head hurts on touch.
- No spot is out of every strike (#1367, #1391):
  - **Height.** A strike reaches the hero at any y: up from its rest as
    high as the coil's top, and down to the floor (`HH_BITE_MAX` 110, for
    the hero's lowest y, 112).
    - #1367 let heads strike up only "beside the coil", tested against the
      coil's 64..160 box. A Boss Rush hero at (149, 40), right of the art
      but inside the box, sat 40,000 frames with neither side losing HP.
    - At 104, the floor strip y 109..112 was out of every bite.
  - **Width.** Each head aims within its own reach window. When the hero
    is beyond every living head's window (the arena's sides, and most of
    both flanks once heads wither), the striking head stretches to them,
    and its tell waits until it is over the hero. Inside the windows,
    strikes are unchanged.
  - The volleys spray down and out from the heart and never covered those
    spots.
- The coil is a body (#1352). A hero whose sprite overlaps the coil's art
  (the contact box's x span, the sprite's full height) takes Colossus body
  contact from `hydra_huge_contact`: half a hit, the 45-frame recovery, and
  a knockback away from the core at the coil's heart. When the heads struck
  only down from their rests, a hero parked at the coil's foot was out of
  every strike.
- Shots hurt the core only on a living head. A shot that the coil catches
  instead is armour (#1352). `hydra_huge_shot` tests the heads, then the
  coil cells, and answers `HH_SHOT_COIL`. combat.c's giant branch asks
  `large_boss_shot_hit`, which hands such a shot to `hydra_huge_coil_hit`.
  That spends it as a Colossus guard refusal does: tick, impact spark, pierce,
  no damage. No per-volley cap, guard credit or roll is touched, and the
  blade, fang and spell lockouts hold. A carrier aimed at the hidden core
  (magic.c `hit_body` spells such as Thunder, Will MAX, the Vortex, the
  hookshot strike) never takes that test and still hurts.
- Act II withers the left head and Act III the right one. The middle head
  rages through Act IV (shorter rests and aims).
- The Three Heads volley (`finale_acts.c` `hydra_heads`) now fires one lane
  from each living head's mouth, so it thins as heads wither.
- The coil is a wall to the hero while the Hydra lives and scenery after the
  kill, through the Golem's statue flag. That flag now records the skin and
  the box (`gh_statue_skin`, `gh_box_*`).
- After the kill the scenery is the coil's **wreck** (#1443), as for the
  Golem (see the Golem spec's "After the kill"): slumped flat, the neck stumps
  drooping, X eyes and a tongue out.

## Scratch

Both bosses borrow `spawn_reach.h` bytes 646..666 (`SCRATCH_GOLEM`). The
Hydra uses 0..11 for its heads (x, y, state, timer each). The shared bytes
are 12..18 (the statue flag, its room, the skin and the box), 19 (the clock)
and 20 (OBJ tiles loaded).

## Art

`scripts/gen_hydra_huge_art.py` reads `assets/hydra_huge/` (`body_left.png`
mirrored, `head.png` with two poses, `neck.png`) and emits
`src/render/hydra_huge_gen.{c,h}` (bank 43). `--placeholder` cuts the PNGs
from the old 48x32 Hydra, and `--check` gates drift. Final art comes from the
sprite-eval pipeline with no code change.

## Tests

`scripts/test_huge_hydra.py` (PyBoy) covers:

- coil tiles and attributes;
- the core stays fixed;
- one strike at a time;
- the ten-sprite line cap;
- the coil blocks the hero;
- a bite does damage and an idle or aiming head does not;
- shots planted on the bare coil and on the core do nothing, and shots at
  the middle head hurt (a mutant that takes every shot fails the test);
- heads wither by act.

`scripts/test_hydra_reach.py` pins a hero at every standable spot off the
coil's art, on a grid that includes (149, 40) and the #1367 corners, for
each act's heads. A head's strike must land and cost HP within 500 frames
(the worst measured is 318). `scripts/test_hydra_flanks.py` keeps the #1367
spots.

`scripts/test_pilot_hydra.py` runs the PyBoy pilot from each hero's Normal
stage-8 boss state. It must kill the Hydra (measured at frames 630-1,058)
without losing HP on the coil. For this, `observe()` gives the core
`hydra_heads` and `hydra_target` (the nearest living head), and publishes a
head in its tell or strike as a hazard. `observation_grid` walls the coil
plus the row under it, and `hydra_coil_escape` steps the hero down off the
coil.

## Art (2026-12-15)

The shipped art comes from the sprite-eval pipeline. Renders are by gpt-image-2.6-sunburst, judged by a Claude-only panel, with cute appeal weighted 3x ("cute and chunky over accurate").
- Each piece is quantized to its boss's stage palette: 1 body, 2 outline, 3 highlight.
- Large bodies use a single-frame prompt that asks for the full pixel grid. Redrawing beside the 2x-upscaled placeholder made the model copy its coarse pixel grid.
- Parts that come in pairs (the fists, the Hydra heads) generate their second pose from the first winner, so the pair matches.
- The configs and winners live in the lane artifacts, outside the repo. The repo keeps only the quantized result: the PNG assets, or the Rust grid for the Duskharrow.
