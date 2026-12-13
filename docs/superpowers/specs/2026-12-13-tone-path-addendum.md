# Tone Path addendum (#1013): a crate shoved along a six-note phrase

Parent: `2026-11-20-m1-rime-chamber-addendum.md` (the Rime chamber hooks).
Origin: the hidden-path tone-block puzzle of the closed PR #177, ported onto
the pocket hooks instead of its own room kind. The other pockets are the
Rime chamber (Verdant, 1), Crucible (Ember, 2), Mire Ferry (Toxic Mire, 3),
Turret Churn (Shadow Keep, 4), Frost Ford (Frost Vault, 5, #994) and Kite
Kennel (Frost Vault, 6, #995).

## Scope

One small **optional** pocket in **Golden Temple** (`bosses_beaten == 6`,
`rime_live == 7`), the last dungeon without one. It teaches one verb: a
**shove is a note**. Golden Temple is the music dungeon; the scale is the
rune scale the floor runes already use.

| shove | pitch | rune step |
|-------|-------|-----------|
| W     | C5    | 0 (tonic) |
| S     | D5    | 1         |
| N     | E5    | 2         |
| E     | G5    | 3         |

* A 2x2 crate (`BGT_BLOCK` quad) sits in a walled court with a gold 2x2
  socket (floor in the gold door palette, like Push Seal's).
* The legal route is a **six-note phrase** from an eight-phrase ROM bank,
  picked by `(seed_lo ^ seed_hi ^ cell) & 7`. The crate starts at the socket
  minus the route, so the route is always exactly one phrase long.
* Hold toward the crate for 10 frames of contact (room.c's Push Seal
  rule, its leading-edge probes, and its decaying hold): a correct shove
  slides it one tile and plays the note. A wrong shove is a **miss**: a sour
  F5-E5 pair, and the crate snaps back to its start. Misses cost no HP.
* Seating the crate (the cadence on C) opens the vault gate; the vault
  plate restores HP and MP, **once per room build**.

## Phrase rules (the bank, checked by the test)

Six notes; ends **West** onto the socket (a tonic cadence); at least one
jog (a direction and its reverse); no crate origin revisited; every origin
inside the court with room for the hero's body on the far side of every
push; no crate cell on the court's gap row. The bank:

```
WNENWW  C E G E C C      WSESWW  C D G D C C
NEENWW  E G G E C C      SEESWW  D G G D C C
ENWWSW  G E C C D C      SWNWSW  D C E C D C
WWNENW  C C E G E C      ESWWNW  G D C C E C
```

## Hints (#177's teaching ladder)

* **Approach teaser**: when the hero's feet first come within two tiles
  (Chebyshev) of the socket, it plays the phrase as echo notes, one per
  24 frames; then a 150-frame cooldown.
* **Echo Chime** in this room plays the phrase on demand (after its own
  fanfare) instead of the usual secret reveal.
* After **3 misses** the next cell of the route flashes for 20 frames, and
  each correct shove lights the one after it.
* On the **6th miss** the whole remaining route shimmers once, 12 frames a
  cell.
* Flashes are VRAM only (the crystal floor tile and palette): the
  collision map never changes.

## Layout (local 14x18, world x16–29, y12–29)

```
##############
#............#   the court (rows 1-11)
#............#
#............#
#............#
#............#
#............#   socket (4..5, 6..7)
#............#
#............#
#............#
#............#
#............#
##..##########   court gap (2..3, 12)
........g....#   entrance rows 13-14 | vault gate g (8, 13..14)
........g.GG.#   vault plate G (10..11, 14..15)
#RR.....#.GG.#   reset plate R (1..2, 15..16)
#RR.....#....#
##############
```

An apron and a corridor on the entrance rows run back to the field's
central trail, as in the Turret Churn.

## Reset and persistence

Walking out, the reset plate, and Pack RESET ROOM restore the entry state
(crate at its start, gate shut, misses and hints cleared). The vault's
payout stays spent until the room is built again. No solved bit, no SRAM,
no new item. The Pack shows no PIPES row here (as in the Ford): its extra
row is RESET ROOM.

## Memory and banks

* **WRAM: zero bytes.** `tone_state_t` (22 bytes) lives in the spawn
  flood's never-queued tail, `reach_queue` bytes 620..641 (registered in
  `spawn_reach.h`; the Kite Kennel holds 608..619). The flood queues at most
  19x16 cells, bytes 0..607, and the Riftwild fit maps that reach into
  364..667 never build a dungeon room. `tone_prepare` rebuilds all of it on
  every entry.
* Code: `tone_room.c` in bank 40, its own. The shared hooks gain one line
  each (prepare, reset, tick); the socket attribute rides the Ferry's
  existing far call (`ferry_attr_at`), so the inlined
  `PUZZLE_ATTR_OVERRIDE` routes odd pockets 3, 5 and 7 there.
* room.c's Push Seal shove ignores any crate outside the 20-wide core
  (`fx >= ROOM_W`); before, a crate in the wide field would have been read
  out of `room_tilemap`'s bounds.
* Sound: `sfx_play_tone_miss` (F5, then E5 10 frames later through the
  pending-note queue), plus the existing `sfx_play_rune`,
  `sfx_play_rune_echo` and `sfx_play_rune_final`.

## Cell

The Crucible's scan (first free side cell from 3 up, cell 1 last), shared
with the Turret Churn: `crux_cell_candidates` in `quintra_topology.py`
covers stage 6.

## Tests

`scripts/test_tone_room.py` (in `pyboy_suite.txt`): bank legality, softlock
search, pocket present on five seeds with the mirrored cell and phrase,
doors reachable, shove timing, miss snap-back without HP cost, teaser and
cooldown, Echo Chime, 3-miss and 6-miss hints, a full solve, the one-time
vault, walking out, the reset plate and Pack RESET ROOM.
`test_bank1_obj_owners.py` covers the room's bank-1 item FX.
