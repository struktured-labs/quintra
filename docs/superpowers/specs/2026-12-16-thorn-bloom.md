# Thorn bloom (#1383)

Part of the hazard pass in #1371. A thorn bloom is a solid 2x2 seed pod
that, on a beat, pulses as a warning and then grows one ring of thorns
outward a step at a time, holds it and draws it back in. It stacks on the
spike wheels (#1376, #1397), the magma swells (#1374, #1394) and the #1152
room-trap framework, and it reuses their room rules, seed, scratch bytes
and sweep search.

## Shape and beat

```
. . . . . . . .      radius 3, gap north: the ring is the square band
. t t . . t t .      three tiles out from the pod, less a 2-tile gap.
. t . . . . t .      Radius 1 and 2 are the bands one and two tiles out.
. t . P P . t .      The reach is the 8x8 square round the pod.
. t . P P . t .
. t . . . . t .
. t t t t t t .
. . . . . . . .
```

| step | passes | ring radius | pod |
|---|---|---|---|
| rest | 96 (48 on arrival) | none | shut bud |
| pulse | 56 | none | bud and open bloom trade places every 8 passes, with a tick |
| grow | 20 | 1 | open |
| grow | 20 | 2 | open |
| hold | 44 | 3 | open |
| recede | 16 | 2 | open |
| recede | 16 | 1 | open |

- **Reach:** the full bloom reaches radius 3 (an 8x8 square). Verdant's
  groves and the Mire's pools seldom leave an 8x8 open square (0 or 1 site
  in each of 13 rooms probed, against 7 to 28 for 6x6), so a room without
  one gets a bloom of reach 2 (6x6): its ring goes 1, 2 and back, and the
  steps at radius 3 hold at 2. This is the issue's "cap the radius per room
  size".
- **Telegraph:** the pulse lasts 56 passes, more than the 48 asked for, and
  no thorn shows before it ends. The test measures at least 48 frames.
- **One ring at a time:** each step erases the old ring before drawing the
  next, so there is only ever one band of thorns and the floor behind it
  is clear.
- **Gap:** every ring leaves a 2-tile gap in the middle of one side, enough
  for the hero. The gap turns a quarter with each bloom.
- **Hurt:** a thorn under the hero's feet costs one heart (2 HP), then 50
  i-frames and a stumble. The gap and the pod never hurt.
  - The stumble (`room_stumble_off_hazard`, bank 35) skips spikes, void and
    magma but not thorns, so it can land on the next thorn of the same
    band. The 50 i-frames cover most of a step, and the ring moves on, so a
    hero who keeps standing there is hit again only after the i-frames,
    like any hazard. Bank 35 has 258 B free against its 256 B floor; the
    wheel's ball has the same gap for the same reason.
- **The pod** is solid to everyone and stops shots. Thorns are floor to
  everyone, so enemies walk through a ring unharmed, shots fly over it,
  and a ring never walls anyone in.
- **Repaint budget:** a ring change is split into one-pass jobs: erase the
  old ring's top and bottom rows, then its sides, then draw the new rows,
  then the sides. A job is at most 16 cells, so no pass waits on more than
  a short VBlank burst. The beat's timer pauses while a job is in hand.

## Where

- Dungeon rooms that `traps_allowed()` accepts (the hazard family's rules),
  except the stage pocket and the Kite Kennel. So never boss rooms, the
  Riftwild, shops, towns, puzzles, stage events or the other excluded
  rooms. Boss frames pay nothing: the room loop's existing
  `!boss && magma_count` test guards the tick.
- **Verdant Hollow and Toxic Mire** (themes 1 and 4) are its home: there
  the pod rolls first, in half the rooms (`r % 6 < 3`).
- **Elsewhere** it rolls last, after the swells and the wheel, in two rooms
  in seven (`r % 7 < 2`).
- **Never in the Frost Vault**, judged by theme (`bosses_beaten % 9 == 3`),
  so the post-win descent's Frost Vault is covered too. The same gap is now
  closed for the swells in #1394: they gated on the clamped stage, and the
  descent's Frost Vault read as stage 8.
- **Placement** uses the wheel's sweep search (`tf_find_sweep`, now with a
  reach argument; the wheel keeps 3): the whole square, 8x8 or 6x6, on
  plain floor and off the Law cells, every door at least 4
  tiles away, the hero (at the arrival point) at least 3 tiles clear, and
  no enemy on the pod or the cells around it. On placement the square is
  repainted as plain floor.
- Rolls use salts 26 (roll) and 27 (placement) from the shared list in
  `trap_hazards.h`.
- `trap_hash`'s low bits ignore the stage, so the rolls take a modulo by a
  number that is not a power of two. `r % 8` would be `r & 7`, which picks
  the same rooms in every dungeon.

## Tiles and art

- The pod is logical 99 (`BGT_WILD_STUMP`) and the thorns 107
  (`BGT_WILD_SNOW`). Both are Riftwild ids that no dungeon room draws.
  - The stump is solid for everyone, and no Waygear passes it. The
    Riftwild hole, 108, was ruled out because Corvin and the Rift Hook
    pass it.
  - The snow is walkable for everyone already, so neither the cart's
    walkability rule nor the test models change.
- The art lives at bank-1 tiles 99 and 107 in the amber crack palette. The
  indoor attribute table sends both ids there; the Riftwild draws them on
  its outdoor path, which is unchanged.
- The pod is one tile repeated 2x2, without flips. Large rooms stream rows
  and columns as they scroll, and only pit tiles get their flips back on a
  streamed line, so a flipped quarter design would break up.
- The art is uploaded on entry and at each step, which heals any
  overwrite. No OBJs are used.

The art came from the sprite-eval pipeline (gpt-image-2.6-sunburst, Claude
judging). It is 8x8 in the crack palette, with nothing hand-drawn.

- Bud: K, the r2 winner (3.78).
- Bloom: B, the r2 winner (3.78).
- Thorn: F from r1 (3.0). The tournament winner K (3.1) is a round wreath,
  which reads as a chain of rings when repeated round a band; F tiles edge
  to edge as a hedge.
- `scripts/gen_thorn_art.py` turns `assets/thorn_bloom/*.png` into
  `src/game/trap_thorn_art.h`. `--check` runs in CI.

## State and code

- When `reach_queue` byte 667 (the swell count) is `THORN_MARK` (0x81),
  bytes 608..616 hold `thorn_state_t`: pod x/y, step, timer, drawn radius,
  gap side, repaint job, the radius the job is drawing and the reach.
- `trap_magma_tick` hands a thorn room to `trap_thorn_tick`, and
  `trap_magma_prepare` calls `trap_thorn_prepare`. The Rift Sink skips any
  room with `magma_count` set, so a pod and a sink never share a room.
- `trap_thorn.c` sits in bank 44 beside the swells and the wheel, and
  shares their helpers through `trap_floor.h`. The wheel's site search
  became `tf_find_sweep` and `tf_clear_sweep` for both.

## Test

`scripts/test_trap_thorn.py` (in CI) uses real generated fixtures:

- Verdant Hollow, two whole blooms (with the GIF), and Toxic Mire, one: the
  pod's tiles, plain floor in the reach, no door within 4 tiles and the
  arrival point clear. The pulse lasts at least 48 frames with no thorn on
  screen. The ring goes 1, 2, 3, 2, 1 and away (1, 2, 1 at reach 2), and whenever no repaint is
  in hand the screen holds exactly that one band less its 2-tile gap. The
  gap turns a quarter per bloom.
- A later dungeon (Golden Temple): a pod places by the same rules.
- A thorn costs exactly one heart. The gap is safe. The pod stops the hero.
  A thorn at one heart left is death.
- None in the Frost Vault, nor in the post-win descent's Frost Vault. The
  two rooms are checked by mutation: with the `theme == 3` test removed,
  each gets a pod, and with it they stay empty (byte 667 is 0).

`--gif PATH` writes the capture GIF.
