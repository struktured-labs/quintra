# The Unnamer's floor of night sky (#1910)

Code: `src/game/unnamer_sky.c` (bank 73), run from `room_draw_overlays`.
Test: `scripts/test_unnamer_sky.py`.

| Act | The floor |
|---|---|
| I | the room as it is |
| II | darkens evenly to dusk; the first few stars |
| III | night, the full sky, drifting; the walls dim |
| IV | the near stars run faster; the dark breathes violet, 128 frames a breath |
| the kill | the floor comes back piece by piece, then the victory card |

- **Safe ground.** Only the picture changes, never the room's map. A black
  patch in a floor means a pit (#1929), so there are no patches: a sky cell and
  a plain cell share colour 2 and the palette darkens both at once. The field
  is a very dark blue, never black, and no two lit pixels touch, so nothing
  looks like a pit's lip.
- **Stars** are single pixels in two dull greys. The near ones never move
  faster than a pixel in 4 frames.
- **The Doom** needs the solid floor: its bars march in that tile's art. The
  sky gives way for the omen, and the safe corner is laid over it as ever.
- **Everything else** that puts floor back (a closing rift, the Pack) knows
  nothing of the sky. A slow scan turns plain floor into sky again.
- **Time.** The stars move only in a frame with time to spare.
- **The card waits** at most `SKY_HOLD` ticks for the floor. The hero cannot be
  hurt or leave by a door, his creatures go with him, and the win's clock
  stopped at the kill.
- **One fight each.** Every room build turns the sky off (`sky_room`) and his
  own tick starts it: the last arena always has the same room number, so a
  second fight there looks like the first. He counts as dead only once the run
  has counted the kill, never by what sits in his entity slot.
