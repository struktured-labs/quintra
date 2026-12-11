# PACK SLOTS page (#301)

**Status:** design PR, awaiting struktured's look. Not merged.

## Problem

From the 3DS playtest (2026-11-28/29): equipped things could not be told
apart or selected, and nothing showed what was using up Pack slots. #300
added `PACK nn/16` and a LEFT/RIGHT walk with hold-A drop on the TOOL row.
#302 took the four B tools out of the slots. The preferred "Option B" was
still missing: a grid of icons to select, with equipped shown clearly.

## Page

There is a new page on the Pack's SELECT cycle:

PACK → B ITEMS → **PACK SLOTS** → GEAR → STATUS → HELP

```
+--- PACK SLOTS ---+
|USED 05/16 SLOT 01|
| [][][][][][][][] |   8x2 grid = the 16 Pack slots, in slot order
| [][][][][][][][] |   one pickup glyph per filled slot; gold box = cursor
+-- ITEM ----------+
|RIFT BOMB     X2  |   name and how many slots hold it
|TOOL  A USES ONE  |   or RELIC  ALWAYS ON / EMPTY
|HOLD A  DROP IT   |
+-- EQUIPPED ------+
|A  * CLAW SWORD   |   A weapon
|B  * HOOKSHOT     |   B item, icon in gold
|KEYS * *          |   owned key items (#302); the equipped one in gold
|SEL GEAR  B PLAY  |
+------------------+
```

- **D-pad** moves the cursor. LEFT/RIGHT wrap within a row; UP/DOWN switch
  rows.
- **A tap** uses a tool, with the same spend and queued effect as the
  TOOL row; the room resumes. On a relic it ticks, because relics work by
  being carried. On an empty slot it buzzes.
- **A hold** (40 frames, a press made on this page) drops one copy via
  `pickup_pack_drop`, the same as #300. The page redraws with the new count.
- **SELECT** goes on to GEAR. **START/B** resume play.

Key items never appear in the grid and never count toward `n/16` (#302
ruling). They are listed under EQUIPPED.

## Budget

- **Code:** `src/game/inventory_slots.c`, pinned to bank 34.
  `dungeon_tools_use_id` is in bank 8; `inventory_draw_slot_frames` is in
  bank 22.
- **WRAM:** none. The stack reserve has no byte to spare, so the cursor and
  A-hold state borrow `reach_queue` bytes 262..264 (`SCRATCH_PACK_SLOTS`,
  `spawn_reach.h`). The Pack runs over a paused room, as the Compass does,
  so the flood never runs while the page is up. The state is rebuilt on
  entry, so the cursor starts on slot 1 each time.
- **Art:** none new. The icons are the existing pickup glyphs. The cell
  box is four one-pixel outline tiles at BG 0xF2..0xF5, the same slots the
  GEAR page uses for its selection box.
- **OAM:** at most 8 icons share a scanline (a grid row), under the
  10-per-line limit.

## Open questions for review

- A trash well vs hold-A drop. This keeps hold-A for consistency with #300.
- Confirm-before-drop. None, the same as #300.
- Whether the main Pack page's TOOL/GEAR row should stay now that the grid
  exists.

## Tests

`scripts/test_pack_slots.py` is in the PyBoy suite and `make verify`. Tests
that page through the Pack gained one SELECT: `test_b_item_picker`,
`test_inventory_action_tip`, `test_waygear_gates`, `test_text_plus` and
`test_stage_vignettes`.
