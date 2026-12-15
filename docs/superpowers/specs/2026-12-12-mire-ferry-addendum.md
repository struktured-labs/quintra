# Mire Ferry (#996): choice keys, flip conveyor, lure

Re-scoped port of #155 (M4 Lockmire Ferry) onto main's pocket machinery: the
Rime chamber's hooks (`rime_pick_cell`, `rime_prepare`, `rime_tick`,
`rime_reset`, the Pack TOOL row) and the Ember Crucible's one-painter
pattern. #155, #164 and #168 are reference only; none of their files are
brought over.

## Constraints (grokbot design call)
- **No new solved bits.** Nothing touches `run_state.dungeon_puzzles`. All
  state is WRAM, rebuilt each time the room is built.
- **No collision with the Crucible or bit 5.** `RUN_RIME_SOLVED_BIT` is never
  read or written. The pocket is `rime_live == 3`, in Toxic Mire only
  (`bosses_beaten == 4`); the Crucible stays `rime_live == 2` in Ember Depths.
- **Existing art only.** No new tiles or sprites (see "Art").

## Placement
Toxic Mire's deepest free off-role cell, the same scan as the Rime chamber
(mirrored as `ferry_cell_candidates` in `scripts/quintra_topology.py`). The
pocket is 12x18 tiles at world x18-29, y11-28 of a wide court, with a
west-wall entrance on local rows 6-7 and a corridor to the central trail.
It is never on the critical path.

## Layout
```
############   0
#..........#   1  Heart key (2,1), Star key (5,1), lure (8,1): pedestals
#..........#   2
#..........#   3
#..........#   4  reset plate (1..2, 4..5)
#..........#   5
...........#   6  entrance rows 6..7 (always open)
...........#   7
#####ss#####   8  Star door
#........###   9  flip plate (6..7, 9..10)
#........###  10
#WWeeeeeeJJ#  11  weight plate W | east belt | Jagger rest
#WWeeeeeeJJ#  12
#........pp#  13  fixed west-belt preview
#==##gg##==#  14  windows (closet, vault) | gate
#..h....h..#  15  closet | Heart door W | ante | Heart door E | vault
#..h....hGG#  16  vault goal (9..10, 16)
############  17
```

## Rules
1. **Choice keys.** Heart and Star keys sit on pedestals. A door shows its
   key's icon. Bumping a door with the wrong key, or with none, is refused
   (`SFX_REFUSE`) and spends nothing. A matching key is spent when it opens
   the door. You can hold one key of each type. There is one Heart key for
   two Heart doors, and both rooms are visible through barred windows.
2. **Lure.** Step on its pedestal to carry it. Pack `TOOL LURE` drops it
   (START opens the Pack on that row; A drops), anywhere in the pocket:
   where to stand was what confused players. It can't be picked back up.
   Cues, since a player who only tries A and B never finds a Pack tool:
   picking it up shows LURE then START, and carrying it past the Star door
   shows START again. A **ferry guide** (wayfarer topic 16) stands inside
   the entry hall at (9..10, 4..5), under the lure pedestal: its bark is START A DROPS LURE, and A
   opens two pages (take the lure, START then A, drop it anywhere; the
   stone one wakes, flip the belt west, it holds the gate).
3. **Flip conveyor.** The lane starts as an east belt. The Jagger rides a
   belt at 2 px a frame. The hero is pushed 1 px a frame, stopped by walls
   and the Jagger, so crossing the lane drifts about two tiles and never
   lands on the flip plate by accident. The flip plate reverses the lane.
   A fixed west strip shows the other direction before the first flip.
4. **Combine.** The dropped lure wakes the Stone Jagger. It walks west,
   toward the weight plate, wherever the lure lies, but the east belt
   carries it back. After a flip, the west belt ferries
   it onto W and it settles there. W held down (by the Jagger or the hero)
   opens the gate. The bars never close on the hero.
5. **Choice.** West Heart door: the closet pays 5 coins, once per room
   build. East Heart door: the vault goal restores HP and MP, once per room
   build.

## No softlocks / reset
Pack `RESET ROOM`, the entrance reset plate, and walking out of the pocket
each restore the entry state: keys and lure back on their pedestals, doors
relocked, belt east, gate shut, Jagger home. Pack and plate first warp the
hero to the entry hall. HP is kept, and the two once-per-build payouts do not
come back. The Jagger is fenced to the lane rows, eats shots, and only
shoves; it never does damage. Ordinary enemies are kept out, and evicted every
8 frames. Every hero can solve it, because nothing needs a shot.

## Art (existing only)
- Belts: `BGT_FLOOR2` in the door palette, X-flipped for west, through the
  room's puzzle attribute override.
- Doors, gate, windows: `BGT_DOOR_LOCKED` (the Crucible's portcullis).
- W and the goal: `BGT_SWITCH` / `BGT_SWITCH_PRESSED`.
- Jagger, reset plate, key: the M1 Rime OBJ art. The flip plate is the plate
  in the ice palette.
- Icons: Heart = `SPR_HEART`, Star = `SPR_FX_MUZZLE`, lure = `SPR_ITEM_ORB`.

## Deviations from #155
- No Moon key or Moon nook; the closet pays directly.
- No solved bit, so rewards are once per room build (see constraints).
- No off-camera cue or blink, and no art override, so a BG reload needs no
  re-dress: the world arrays plus the attribute override redraw it exactly.
- The Jagger's touch only shoves (as in #155).

## Test
`scripts/test_ferry_room.py`, in `scripts/pyboy_suite.txt`.
