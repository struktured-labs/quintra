# (Mini)boss HP overlay bar (#314, #277, #569)

## Problem

- #314: (mini)boss HP lives only in four WINDOW HUD tiles (cols 12-15),
  shared with shop offers, loot timers and notices.
- #277: Cinder Rex's last segment "takes ten times longer". Measured: every
  segment is 60 HP, which is 20 capped hits, about 10 s. Bars 1-4 are equal.
  The bar simply does not move for 10 s at a time.

## Design

Four OBJ cells at the top right of the playfield: screen x 124..155, rows
2..9, OAM y 18 / x 132..156. Since #569 they are an 8-bit pip meter: a
boss emblem, then six gem pips (two per cell, 1-px gaps) that empty a half
pip at a time, right to left. That is 12 steps, one per 1/12 of max HP
(Cinder: 20 HP, so a 60-HP segment still spans three steps). It is the only
enemy HP meter (#556): the WINDOW lane (cols 12-15) stays the Will meter in
every fight. It used to repeat the boss as four segments over Will, which
read as two enemy meters in a mini-boss fight.

- **Art (#569):** six tiles in **OBJ VRAM bank 1, 245..250**, past the last
  bank-1 item tile (244, Morningstar big): the emblem, then pip pairs
  showing 4, 3, 2, 1 and 0 half pips. Uploaded on each hidden→shown
  transition, with interrupts held off around `VBK_REG=1`. All on OBJ
  palette 4 (light red 1, dark red 2, gold 3; Hexa swaps palette 4 for its
  cool shot colours).
  - The emblem (8x8 cute skull) and one pip (3x6 gem) are GPT Image 2 art
    picked through sprite-eval (`tools/sprite_eval/quintra-bossbar-*.yaml`),
    stored in `assets/boss_bar/`.
  - `scripts/gen_boss_bar_art.py` writes `src/render/boss_bar_art.h`. An
    empty pip is the full pip with its light red turned dark red; a half pip
    has drained its top half.
  - The emblem needs a gold outline: dark red scored 13.6 contrast on the
    dungeon floor and failed every candidate.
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
  HUNT target. Max HP is the boss's latched `ai_data[6]`; a Warden and the
  Bellwarden have no such byte, so the bar latches the HP it first sees after
  a room entry (`entity_init_room` hides the bar). **Regular monsters never
  get a bar (#569).** Corvin's raven sight used to put the first regular
  enemy of every Corvin run on it, which read as "monsters have health bars";
  that reveal is removed. The poll passes
  the index and max to `boss_bar_track` (bank 32), which re-tiles only when
  HP or max changes and hides the bar when nothing is tracked.
- **Bank budget:** bank 1 is at its floor. The raven-sight block was moved
  to bank 32 as `boss_bar_raven`; #569 deleted it. Bank 32 has 414 B free
  with the art array.

## Tests

`scripts/test_boss_bar.py` (in `make verify`) covers Crystal, Cinder, Hydra,
the stage-1 Warden and the Reaper hunt. At HP max, 3/4, 1/2, 1/4 and 1 it
checks:
- four bank-1 cells at the fixed spot;
- the emblem comes first;
- pips = ceil(hp*12/max) half steps, emptying right to left;
- the VRAM art matches `boss_bar_art.h` byte for byte;
- on Cinder, one step's worth of HP moves the bar, and a 60-HP segment
  spans two or more steps (#277);
- a real Picsean MAX vortex during Cinder's Kilnback act draws without
  covering the bar;
- the bar is gone after the boss.

`scripts/test_hud_single_enemy_meter.py` (#556, CI and `make verify`):
Colossus, Warden mini-boss and Bellwarden fights show the overlay while the
WINDOW lane stays a Will digit plus three bars on palette 5. An ordinary
room shows no enemy meter, Corvin's included.

`test_corvin_hp_bar.py` (#569): for all five classes, a regular-room
Skeleton hit to 9 and then 5 HP draws no bar cell. On beta88 it fails for
Corvin.

`QUINTRA_SHOT_DIR` saves stills.
