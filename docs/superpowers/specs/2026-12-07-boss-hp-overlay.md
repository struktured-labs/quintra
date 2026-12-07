# (Mini)boss HP overlay bar (#314, #277)

## Problem

- #314: (mini)boss HP lives only in four WINDOW HUD tiles (cols 12-15),
  shared with shop offers, loot timers and notices.
- #277: Cinder Rex's last segment "takes ten times longer". Measured: every
  segment is 60 HP, which is 20 capped hits, about 10 s. Bars 1-4 are equal.
  The bar simply does not move for 10 s at a time.

## Design

Four OBJ cells at the top right of the playfield: screen x 124..155, rows
2..9, OAM y 18 / x 132..156. They hold 32 px of fill, so the bar steps every
1/32 of max HP (Cinder: 7.5 HP, about 2.5 hits). It is the only enemy HP
meter (#556): the WINDOW lane (cols 12-15) stays the Will meter in every
fight. It used to repeat the boss as four segments over Will, which read as
two enemy meters in a mini-boss fight.

- **Art:** nine fill tiles (0..8 px) in **OBJ VRAM bank 1, 245..253**. That
  is past the last bank-1 item tile (244, Morningstar big). Uploaded on each
  hidden→shown transition with interrupts held off around `VBK_REG=1`.
  Border is colour 3, fill colour 1, drained colour 2, all on OBJ palette 4
  (heart red; Hexa swaps palette 4 for its cool shot colours).
- **OAM:** the entity pass writes the bar into the first generic cells, after
  the large-boss and Hexa limb owners. The rotation then drops bullets, never
  the bar. In the Cinder Rex phase the generic range is 4..15, so the bar
  leaves 8 cells for shots. `boss_bar_draw` skips the bar if fewer than four
  cells fit under `entity_oam_cap`.
- **Tide Vortex:** Picsean's vortex draws after the entity pass into 24..35
  (32..35 next to big bodies). In the Hexa and Cinder pack fights the bar
  sits at 24..27, so `picsean_vortex_draw` starts after the bar
  (`boss_bar_oam`). It keeps 8 of its 12 segments while a bar shows.
- **Source:** the existing room poll. The bar shows for a Stone Sentinel
  (every stage Colossus, the compact dungeon miniboss and the table-driven
  late mini-bosses), the Bellwarden (stage 6+ Dread Bell mini-boss) and the
  HUNT target. Max HP is the boss's latched `ai_data[6]`; the Bellwarden has
  no such byte, so the bar latches the HP it first sees after a room entry
  (`entity_init_room` hides the bar). Corvin's raven sight (perk 3) reads a
  regular enemy on the same bar when no boss is up (#556). The poll passes
  the index and max to `boss_bar_track` (bank 32), which re-tiles only when
  HP or max changes and hides the bar when nothing is tracked.
- **Bank budget:** bank 1 is at its floor. The raven-sight block and its
  table helper moved verbatim to `boss_bar_raven` (bank 32): bank 1 went
  from 277 B free to 364. Home gains one banked call (17 B left).

## Tests

`scripts/test_boss_bar.py` (in `make verify`) covers Crystal, Cinder, Hydra
and the Reaper hunt. At HP max, 3/4, 1/2, 1/4 and 1 it checks:
- four bank-1 cells at the fixed spot;
- fill = ceil(hp*32/max), filled left to right;
- on Cinder, 120 → 112 HP moves the bar (#277);
- a real Picsean MAX vortex during Cinder's Kilnback act draws without
  covering the bar;
- the bar is gone after the boss.

`scripts/test_hud_single_enemy_meter.py` (#556, CI and `make verify`):
Colossus, Warden mini-boss and Bellwarden fights show the overlay while the
WINDOW lane stays a Will digit plus three bars on palette 5; an ordinary
room shows no enemy meter; Corvin's reveal is on the overlay.
`test_corvin_hp_bar.py` checks the reveal's scaled max on the overlay.

`QUINTRA_SHOT_DIR` saves stills.
