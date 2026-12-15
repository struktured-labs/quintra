# Riftwild secret rocks (#1278)

Carmelo's playtest ask (2026-12-14): rocks that look like the ordinary field
rocks, or carry "a really tiny crack but really subtle", break open to hidden
mini dungeons, separate from the fairy ring's (#1274).

## Placement

- Each Riftwild region has two secret-rock fields, A and B
  (`riftwild_rock_field(k)`, `riftwild_hidden.c`). Each is chosen from a
  seeded start as the first *ordinary* field: not a fixture, den or
  secret-cave field, not the ring field, and not the other rock's field.
  Every ordinary field also holds a field secret (`riftwild_secret.c`), so the
  rock row is placed apart from it.
- Natural field stones are rare: most ordinary fields have none. So each
  rock field gets its own row of four `BGT_WILD_STONE` at x 13..16, on row 14
  or 15 (seeded), inside a cleared 6x6 patch (x and y 12..17) south-east of the
  trail cross. That patch avoids the edge mouths and the field secret's
  footprint and approach. The set-piece pass reserves the patch plus a
  one-tile ring (`fit_rows`, `den_here & 2`), so no piece or scatter lands on
  it. The rock pass (`riftwild_ring_stamp_field`, after the den pass) clears
  it to the field floor and plants the row. Trail and stair tiles are never
  overwritten.
- The secret is one stone of the row (seeded column). The seed also picks
  which of the two rocks wears the hairline crack.

## Look and hint

- Rock without the crack: the plain stone, identical to its neighbours.
- Rock with the crack: `RWA_ROCK_CRACK` (Riftwild art id 99, VRAM bank 1),
  drawn as a 1x1 set-piece stamp over the stone, in the stone's own palette
  (`BGPAL_WALL`). It differs from the stone by one rim pixel that runs a
  hairline off the inner shading bar.
  - The tile was generated with GPT Image 2 (`gpt-image-2.6-sunburst`)
    through sprite-eval (8x8 config, judges claude and openai, one refine
    pass).
  - It was selected under a subtlety gate: same silhouette, palette indices
    {0,1,3}, 1-4 changed pixels forming a line inside the fill.
  - Artifacts are in `quintra-artifacts/lane6/1278/art`.
- `riftwild_rock_strike` retires the stamp (width 0) when the rock breaks.
- The Echo Chime makes the secret glint and shows SCOUT, like the ring and
  the field secrets.

## Breaking

- These open it:
  - a Fuse Bomb burst tile on the secret stone;
  - the Morningstar head on the secret stone;
  - a Rift Bomb burst within 3 tiles of it.
- These paths already route `BGT_WILD_STONE` hits to `riftwild_secret_strike`
  and `riftwild_secret_burst`. The rock hook is gated on `RIFT_HIDDEN_ARMED`.
- It leaves `BGT_PORTAL` with a shake, a glint and `SFX_PUZZLE`.
- A hit on any other stone (the row's plain stones included) does nothing,
  as do the primary, the Boomerang, the Hookshot, the Glove and walking into
  it.
- The Morningstar's head orbits 24..39 px out, so a swing must be made from a
  few tiles away for the head to cross the rock.

## Dungeons

| dungeon | screens | trial room | reward |
|---|---|---|---|
| fairy ring (#1274) | 51..53 | crystal lamps, 3-5 foes | Iron Heart, 2 coins, full heal |
| rock A | 54..56 | boulder cave, 4-5 foes from other spots | Iron Heart, 2 coins, full heal |
| rock B | 57..59 | crystal hall, plate puzzle | Wild Chart (or a dungeon tool), 3 coins, full heal |

All three dungeons follow the same pattern:
- Entry, trial and reward rooms, with doors west and east.
- The trial's east door is a pillar until the trial is done.
- Stairs back up are in the entry's north-west corner and the reward room's
  south-east corner. They lead to the parent field (`world_return_screen`).
- The rooms are compact and use the den music.

Rock B's puzzle:
- Three plates, each under a row of one, two or three crystals.
- Step on them in crystal order; the order is seeded per region.
- A wrong plate lifts every pressed plate.
- Progress lives in the plate tiles, so the puzzle needs no WRAM.

Rewards follow #1276's heart budget: one more container per region (rock A),
and none from rock B. Every pickup is persistent (#1264).
- Ring and rock A: the coins and heal come once (the GIVEN bit). The Iron
  Heart is laid out until it is taken, which sets the claim. A hero at
  `HP_CAP` is claimed without the heart.
- Rock B: claimed as its reward appears (the vault rule).

## State: zero new save bytes

| bits | meaning |
|---|---|
| `stage_perks` 10..12 | ring: opened, claimed, given |
| `stage_perks` 13..15 | rock A: opened, claimed, given |
| `powerup_shrines` 4..5 | rock B: opened, claimed |

- All of these bits are cleared with the region (`run_state_begin_world`).
- `powerup_shrines` bits 1..3 are the regional shrines (regions 0..2 only)
  and bit 7 is the Reaper run bit, so bits 4..5 were free.
- `SRAM_MAX_WORLD_SCREEN` becomes `RIFT_HIDDEN_SCREEN_END` (60), with a
  compile-time check.

## Test

`scripts/test_riftwild_secret_rocks.py`, in the PyBoy suite and `make`. It
covers:
- placement over four seeds and two regions;
- the crack on exactly one rock;
- reachability, and no overlap with the field secret;
- the chime;
- wrong verbs, including a tier-0 bomb on a plain neighbour stone;
- all three breaking tools;
- a natural stone elsewhere that holds;
- both dungeons walked end to end;
- the plate order;
- the rewards;
- a cold-boot resume;
- leave and return;
- distinct layouts and bits across the three dungeons;
- a dungeon trip, and a new region.
