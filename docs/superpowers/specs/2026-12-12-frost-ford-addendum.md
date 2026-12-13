# Frost Ford addendum (#994): ford water, twin A plate, off-camera blink

Parent: `2026-11-20-m1-rime-chamber-addendum.md` (the Rime chamber hooks).
Origin: the ford verb of the closed M2 Cairn Ford PR (#152), which main had
otherwise superseded with the Ember Crucible (#331). The other M2–M5 verbs
are #995 (Kite chain), #996 (choice keys, conveyor, lure) and #997 (turret
churn).

## Scope

One small **optional** pocket in **Frost Vault** (`bosses_beaten == 3`). It
teaches one verb — two switches that rewrite the same floor — plus two
supporting rules: a plate can be duplicated (the twin A plate), and a
rewrite you cannot see is announced (cue, then blink).

* **Switch A** toggles a 2x2 cairn over each of three regions.
* **Switch B** turns every cairn into a **ford** (walkable ice). B is a dud
  while no cairn stands.
* Region states: bed (A off), cairn (A on, B off), ford (A on, B on). The
  sill's bed is walkable floor; the two chasm beds are `BGT_VOID` (solid —
  `STAGE_EVENT_FADING_FLOOR` never runs in a puzzle room, so VOID is never a
  fall here).

## Layout (local 12x20, world x18–29, y11–30)

```
############
#..SS.##.BB#   reset plate S (3,1)   Switch B (9,1)
#..SS.##.BB#
#.....##...#
#AA...FF...#   foyer A (1,4)     sill region 0 (6,4)
#AA...FF...#
......##.AA#   entrance rows 6-7  twin A (9,6), in the east alcove
......##.AA#
#RR.WW##...#   decorative cairn / ford
#RR.WW##...#
#########CC#   chasm C1 = region 1 (9,10)
#########CC#
#..........#   hall
#..........#
#####CC#####   chasm C2 = region 2 (5,14)
#####CC#####
#..........#
#...GG.....#   goal (4,17), the vault
#..........#
############
```

The intended solve: cross the sill (bed) into the east alcove, step twin A
(rock rises, walling the alcove off from the foyer), step B (all three
become fords), cross C1 and C2, step the goal. Rewrites are paced one region
per frame. The layout search in `scripts/test_ford_room.py` proves every
reachable (cell, A, B) state can return to the entrance and that the goal
needs both fords.

## Rules

* A press is refused (sound, no change) while B is on, and when it would
  raise rock on the hero's region.
* B is refused when it would sink a ford under the hero.
* Plates press on step-on edges and on player shots.
* A region rewritten off camera plays `SFX_DISTRICT` once per press and
  blinks the door palette for 16 frames when it scrolls into view.
* The entrance plate and Pack **RESET ROOM** (the Ford's only extra Pack
  row: it has no Pipes) restore the entry state and warp the hero to the
  foyer. HP, MP and Pack charges are never refunded.
* Solving sets the per-dungeon `RUN_RIME_SOLVED_BIT` (bit 5, reused; no new
  bit), lights the goal and gives one Pack tool (items 22–24), the same as
  the Rime chamber.

## Placement and art

* Cell: the Rime rule (`rime_pick_cell`, deepest free cell) applied to
  stage 3; mirrored by `quintra_topology.ford_cell_candidates()` and
  reserved in `rime_reserved_cells()`. Needs a wide field and no persistent
  pickup in the footprint; otherwise the room stays ordinary.
* Existing art only: ford = `BGT_FLOOR2` in the crystal palette
  (`FORD_ATTR_AT` in `PUZZLE_ATTR_OVERRIDE`, scoped to x ≥ 17 — stray
  cracked floor there is repainted plain), cairn = `BGT_PILLAR`, chasm =
  `BGT_VOID`, sill = `BGT_FLOOR3`, every plate = `BGT_SWITCH` (A and B
  show `BGT_SWITCH_PRESSED` while on). No OBJ: bank-1 188-191 are the bomb
  blast's (#1003).
* Code: `src/game/ford_room.c`, bank 38; hooks in `rime_room.c`
  (`rime_live == 5`), the enemy keep-out in `enemy_ai.c`, no Jagger draw in
  `enemy_new_draw.c`, the Pack row in `dungeon_tools.c`.
