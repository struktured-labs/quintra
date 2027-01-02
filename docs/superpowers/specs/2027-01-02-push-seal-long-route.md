# Push Seal: a long route that goes the wrong way first (#2065)

Replaces the route part of the #1770 Push Seal (an L of 8 to 10 shoves from a
far corner, with a pebbled turn mark). Everything else from #1770 stays:
free pushing, the tune that waits while the crate is off its route, the buzz
and reset when the crate reaches the gold with the wrong tune, the budget
reset, and the crate kept clear of the walls.

## The route

- A route is a shape from one table in `src/game/push_seal.c`: eight shapes
  of 14 shoves for stage 1, eight of 18 for stage 2. The room seed's low byte
  picks the shape (bits 0-2) and mirrors it left-right (bit 3) and
  top-bottom (bit 4), giving 32 routes a stage.
- Every shape starts near the room's middle, heads away from the gold
  first, crosses its own path, and ends 4 to 7 tiles from the start, off the
  start's row and column. The obvious way to the gold is wrong: pushing
  straight there buzzes and resets.
- The gold socket is the route's last tile. The pebbled turn mark is gone.
- The budget is twice the route's shoves (28, then 36). The last four warn,
  as before.

## The tune

- Each way is a note: down C, left E, right G, up B (`sfx_play_rune`
  degrees 0, 2, 3, 4). The route's tune spells its path.
- The room plays the whole tune when the hero walks in, after every reset,
  and whenever the hero steps onto the gold: 48 frames' rest (16 on the
  gold), then a note every 16 frames, with the crate flashing gold on each note.
  A shove stops the playing.
- A shove onto the route's next tile plays that tile's note; the last note
  is `sfx_play_rune_final` and opens the room.

## State

`rune_order[5]` (puzzle.c, no longer static so the gameplay smoke can read
it): start x, start y, shape byte (bits 0-3 row, bit 6 mirror x, bit 7
mirror y), the playing's clock (0xFF idle), notes played.
`room_rune_pitch[0]` counts shoves, `room_rune_pitch[1]` remembers whether
the hero stood on the gold at the last hint tick.

## Proof and copies

`quintra-procgen` `push_seal.rs` keeps a copy of the table; its test checks
the copy against `push_seal.c`, then proves every route solvable from any
hero position, along with the length, the wrong-way first shove, the
crossing and the gold's distance. Python tests read the table through
`scripts/quintra_push_seal.py`; the gameplay smoke parses it in Lua.

## Known gap

The frozen balance bot (`scripts/quintra_balance_bot.lua`) still solves a
Push Seal as an L route to the gold, so it cannot follow these routes.
Whether to thaw it for this is the coordinator's call.
