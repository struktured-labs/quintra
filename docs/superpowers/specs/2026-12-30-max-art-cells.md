# MAX art cells never outlive the art (#2005)

**Seen:** on an Analogue Pocket, after Wolfkin's MAX Will a white diagonal
blade stayed on the floor below-left of him, with no art live.

## Two faults, one copy

`will_maxfx_draw` copies the art's four cels into shadow OAM 32..35. Where a
cel is unlit it clears the cell only if the cell is the art's own, because the
entity pass uses 32..35 too (#1736).

1. **What counted as its own.** The rule was "the tile is one of the art's
   four (200..203)". Wolfkin's L1 and L2 Sword Dive trails its claw scars in
   32 and 33 with `SPR_FX_SWING` (122), the sword strike tile. When the art
   ended nothing cleared them, and in a room whose entity pass never reached
   cell 32 the scar stayed until the next room. L3 and L4 left it too when the
   room abort ended them during the flight. Now the copy remembers the tile it
   last wrote to each cell (`drew` / `drew_tile`), and a cell is its own when
   it still holds that tile. The old tile rule stays as well.
2. **How it parked.** It cleared y alone. The arts end in the combat tick,
   outside room_draw's guarded build (the #1631 shape). A cell the line cap
   hid in the last build already has y 0 with its y kept in `oam_cap_hid_y`,
   and `oam_cap_restore` puts that y back unless x is 0 as well ("parked
   since"). So the next build brought the cel back for good: Sauran's L2
   spear under a hit, and Vespine's L4 cel in a crowd. Now it parks as
   `move_sprite(i, 0, 0)` does: y and x 0. The Tide Vortex (`vortex_hide_oam`)
   and Corvin's corona already parked that way.

The copy moved from bank 30 (14 bytes past its floor before) to the new
`src/game/will_maxfx_draw.c` in bank 68.

## Test

`scripts/test_max_art_cells.py` runs every hero at art levels L1 to L4, and
ends each art in seven ways: normally, at a wall, under a hit, through the
Pack, by the room-change abort, in a crowd where the cap hides cells, and with
every lit cell of 24..35 hidden as the cap hides them on every frame. It then
clears and settles the room: no OBJ cell past the hero's four may be on
screen. On main's cart: 16 Wolfkin failures (L1/L2 in every case, L3/L4 on the
abort), Sauran L4 caphid, and Vespine L4 crowd and caphid. With the fix, all
140 casts pass.

mGBA: stage-4 sanctuary state, Wolfkin, the L1 dive down-left. On main's cart,
cell 32 still held tile 122 after the art. With the fix, no cell is left.
