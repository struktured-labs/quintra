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
  contact from `hydra_huge_contact` (cost, recovery and throw:
  `2026-12-25-boss-touch.md`). When the heads struck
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

## Bar v2 tuning (#1659, 2026-12-20)

#1614 shipped the bar v2 pieces (Bloodtide, Blood Rain, wall vents,
Hydralings) on the old 67-HP fight: the stage-8 `balance_arena` average tier
won 36/40 in a median 0.3 min. The bar asks for 0-10% average-tier wins and
a 3.5-6 min median win, with no unavoidable damage.

**HP** (`hydra_bar.h`). Campaign Normal `HY_HP` 255; each act refills
`HY_PHASE_HP` (128), up to the latched maximum. Easy keeps `HY_EASY_HP_PCT`
(30%) and no refill. Boss Rush and the post-win descent keep the spawn's HP.
HP alone killed every hero (0/80): the pressure was sized for an 18 s fight.

**Readable strikes** (`hydra_huge.c`).
- The tell is `HH_TELL` 44 frames (Act IV 32), up from 10, which was below
  any reaction the balance model gives a person (15 skilled, 21 average).
- The strike's depth (`hh_depth`) locks on the tell's first frame, so a step
  off the marked spot on either axis dodges it.
- A head that bit stays in the ground, open and harmless, for `HH_STUCK` 48
  frames (Act IV 32): the punish window. A Bloodtide sends heads home with no
  stuck window.

**Head armour.** An idle head is shut: a shot on it sparks as a coil catch.
A head is open from its aim through its draw back, and every head is open
while a Bloodtide runs (breaking the tide still works). Spells, splash, the
Vortex, Will arts and the hookshot ask `hydra_shut`.

**Pressure.**
- The Act I stack is three streams every 160 frames (was five every 30).
- Three Heads every `HB_SPIT_GAP` 150 frames in Act II, 140 in III, 120 in IV
  (was 40/36/34), and no head spits within 40 px of the hero (`hb_close`).
- The shared area strike is gone for the Hydra: its pools and vents are its
  floor, and its burst spawned on the hero.

**Pilot.** It reads the tell and the locked depth, punishes a stuck head
first and shut heads last, and never dashes back into a marked strike. It
also reads every `boss_floor` patch as hazard floor and walks off one it
stands on (`floor_patch_escape`). The cart leaves the collision tile plain
floor, so it had stood in Blood Rain: 46% of the arena's damage.

| step (stage 8, 8 seeds a hero) | average | median | skilled |
|---|---|---|---|
| main (#1614) | 36/40 | 0.3 min | 38/40 |
| + HP 255, refill | 0/40 | - | 0/40 |
| + readable strikes, lighter volley, no area strike | 0/40 | - | 0/40 |
| + pilot reads the tell | 0/40 | - | 0/40 |
| + spit cadence, no point-blank spit | 0/40 | - | 0/40 |
| + pilot walks off floor patches | 9/40 | 2.3 min | 15/40 |
| + head armour | 3/40 | 2.6 min | 9/40 |
| **+ `HY_PHASE_HP` 128 (shipped)** | **3/40** | **2.3 min** | **15/40** (bot 16/40) |

The coordinator's gate is that the skilled or bot tier wins within about three
tries (~33%). With a full refill (255) that was skilled 7/40 and bot 10/40, so
the refill came down to 128: skilled 15/40 (every hero wins), bot 16/40, while
the average tier holds Duskharrow's bar.

Follow-ups: the median win is 2.3 min against the 3.5 bar, with HP at the
u8 cap; the next lever is the window (a shorter
stuck window, or a longer idle between strikes). Corvin wins only on the
skilled and bot tiers (3/8, 1/8).

## Time to walk away (#1823, 2026-12-27)

Measured again with a pilot that reacts to marks like a person (21 ticks for
an average player) and walks out of a bite one way. `test_hydra_warning.py`
holds these; they replace the numbers above.

| | was | now |
|---|---|---|
| Bite's mark (`HH_TELL`), Act IV | 44, 32 | 60, 48 |
| Blood Rain and wall vents, warning | 48 | 64 |
| Blood Rain alight | 120 | 72 |
| Wall vent out | 90 | 72 |
| A head's rest between strikes, Act IV | 70, 24 | 100, 36 |
| Act refill (`HY_PHASE_HP`) | 128 | 192: a full bar at every act |

The warnings make the fight fairer, the rest and the refill make it longer, and
the two about cancel out in difficulty. The average tier's median win goes from
2.4 to 3.7 minutes. Easy gets the same warnings and rest, and no refill.

Length is used up on the health side: the bar is a u8 and starts each act
full. The next lever is still a head's rest.

**Per hero, Normal only** (`fight_relief.c`, `HYDRA_NORMAL`): Wolfkin takes 115%
of a hit, Picsean 80%, Corvin 70% and Vespine 75% of their usual three
quarters. Bullets, pools and signatures; bites keep their full price. At the
plain share an average Corvin lived 60% as long as a kill takes, now 80%. The
skilled tier's wins of 16 are 12 / 10 / 11 / 12 / 13. Easy and Boss Rush keep
the old shares.
