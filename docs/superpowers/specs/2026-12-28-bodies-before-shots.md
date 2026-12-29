# Bodies before shots in a crowded frame (#1990)

## Problem

The entity OAM pass (`entity_draw_core.h`, and its register scan
`entity_draw_run.c`) hands out cells 4 to `entity_oam_cap` in slot-rotation
order: `slot = (i + (entity_anim_counter >> 1)) & 31`. The rotation is fair
between slots, not between kinds. In the Unnamer's last act his volleys take
every cell the rotation reaches before a small enemy, so a Blue Crawler that
can touch the hero goes undrawn for frames at a time. On main after #1971
the QA replay of that fight (`quintra-stage-09-boss-picsean`, seed 1) lost one
for 8 frames in a row. The 47-frame case in the issue was mostly the Tide
Vortex's arms (#1965), which #1971 fixed.

## Rule

A shot never takes a cell an on-screen enemy still to come in the walk
needs.

- `entity_enemy_cells` counts the cells this pass's on-screen enemies asked
  for: 1 for an 8x8 body, 4 for a 16x16 one, 9 or 16 for a cloaked body. The
  count is taken before the cap test, so a body that did not fit still
  counts.
- At the start of the next pass,
  `entity_shot_cap = entity_oam_cap - entity_enemy_cells`, and the count
  restarts at 0.
- As the walk reaches each enemy, that enemy gives its cells back:
  `entity_shot_cap = min(entity_shot_cap + n, entity_oam_cap)`. The
  scan does this inline, and C does it through `enemy_cells()` in
  `entity_draw_cells.h`. So a shot before an enemy in the walk leaves room
  for it, and a shot after it does not lose anything.
- Every shot writer stops at `entity_shot_cap`: plain 8x8 shots, both in
  the scan and in C; boss shots (`boss_projectile_draw`), including the fuse
  bomb; odd shots; the hookshot chain; and the morningstar.
- So do 8x8 effects and pickups, which share the scan's emit path with the
  shots. Bodies before effects is in the same spirit, and it costs the scan
  no extra test.
- Enemy bodies, 16x16 pickups and residents keep `entity_oam_cap`, as
  before.

The reserve comes from last pass's count. A new enemy is guaranteed its cell
from its second frame on. If it died or left, its cells are given back at
the end of the walk, which is one frame late.

A first try kept the whole count back for the whole pass, with nothing
given back as the walk went. That starved the shots that came after the
enemies: `test_boss_shot_visibility` failed, with 50-70% of the Unnamer's
shot-frames undrawn.

## What does not change

- The 10-per-line rule (`oam_cap_apply`, #1038). It runs after the pass and
  still hides `OAM_CAP_LOW` cells first.
- The slot rotation among the shots: they still take turns over the cells
  they have.
- The Cinder Rex's tail and the pendulum blade's cells: `entity_oam_cap`
  already excludes them.

## Cost

- The scan does about 15 more instructions for each enemy body, and none
  for each shot, effect or pickup: their emit path loads the shot cap where
  it loaded the OAM cap.
- Banks: home 836 bytes free, bank 6 301, bank 30 270 (all above the floor).
- Two WRAM bytes.

## Test

`scripts/test_unnamer_leaves_enemies.py` runs the Unnamer's last act. It adds
a crawler standing in view and ten four-cell boss shots, more cells than the
pass has. Results over 600 frames:

| | crawler drawn | longest unseen run | planted shots drawn |
|---|---|---|---|
| main | 406 frames | 29 frames | 587 frames |
| this rule | 600 frames | 0 frames | 593 frames |
