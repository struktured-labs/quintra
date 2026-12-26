# The HUD beside a boss that wears its palettes

## Problem

BG palettes 5 (Will lane, most notices) and 6 (magic digits) are also the body
palettes of the BG-tile Colossi, and Hexa's sanctum locks 0..6. Seen on the
glass in the boss rooms:

- the magic number and the Will lane stood on floor-coloured boxes, in the
  body's colours;
- each magic change and each notice painted the body in the HUD's colours,
  with black where the floor showed through, until the body's next load
  (8 ticks; Briar Crown's hedge 32);
- the body's see-through colour (colour 0) was the arena floor's normal shade,
  so a dimmed, darkened, amber or washed floor left a box round it. The
  Rimeweaver's was the wrong shade of the floor all the time.

## Rules

1. **A slot is lent for the rest of the room.** `hud_redraw_action_charge`
   compares once a tick (`hud_lent_check`; the Boss Rush band asks too): palette 5's colour 0 is not black, palette 6's
   colour 1 is not the magic's, or the lock covers them. `hud_lent` keeps the
   bits; `hud_lent_reset` (room entry) clears them. The magic number looks too,
   as the room draws its HUD once more after the body is painted.
2. **The HUD never writes a lent slot.** Its cells go to palette 7, always on
   black, with the ink in the tile: steel for magic, gold when the meter is
   full, gold for Will on a black trough with a steel frame. A notice that
   wanted 5 is gold, one that wanted 6 is steel, one on 7 is red as before.
3. **No new VRAM.** The two magic digits use the Compass's tiles 49 and 50,
   which it loads each time it opens; Hexa has art there, and no plain floor, so
   in her sanctum they are 1 and 2. A notice inks its glyphs into the tiles
   of the B box and Will cells it covers, which are redrawn when it goes.
4. **A body's colour 0 is the live floor's colour 2.** Every loader reads the
   palette shadow, and `hud_lent_floor` puts a changed floor under the body
   the same tick: colour 0 alone, so a hit flash keeps its white. Hexa's body
   and floor share her palettes, so she is left out.

## Cost

One byte of work RAM (`hud_lent`). Two compares a tick in every room, one more
where palette 5 is lent. Briar Crown lends 6 only, and once that is known its
room, which has no time to spare, looks for 5 every 16th tick.
