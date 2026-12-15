# Scrolling multi-screen boss arenas (#1301)

Status: step 1 (arena camera) implemented in this branch. Steps 2-4 are planned.

Carmelo (Dec 14) wants bosses bigger than one room: the arena scrolls with the
hero, and the body spans more than one screen. Hexa Dragmar (#1300) comes
first, then Colossi he picks later. This spec covers the reusable engine; the
Hexa fight and art redesign stay with #1300.

## What exists (surveyed Dec 15)

- World, camera and screen coordinates are `u8`. The largest world is 248x248
  (31x31 tiles), which fits the 32x32 hardware BG map, so scrolling inside a
  room never streams BG.
- The plain camera centres on the hero, moves at most 2 px a frame, and runs
  only for 64 ticks after the hero moves (`room_draw`, `entity_draw_all_world`).
  It has no bounds, axis locks or framing targets.
- Colossus arenas are 224x136 and scroll horizontally only. The Hexa sanctum is
  fixed at 160x128. Its BG carapace, limb OBJ anchors and hitboxes
  (`hexa_shot_overlap`) are screen-fixed.
- A giant (`ai_data[3] & 1`) keeps ticking off-screen, but `EF_ON_SCREEN` still
  blocks player-shot hits on it.
- There are no off-screen threat cues, only the global `room_shake`.
- The boss HP bar is four screen-space OBJ cells (OAM y 18, x 132..156). It is
  drawn before the generic pass and protected from the line cap, so it already
  survives scrolling.
- WRAM sits at the 384-byte stack floor, so new state has to use scratch.

## Step 1: the arena camera (`src/game/boss_arena.c`, bank 42)

A boss arena replaces the plain follow with a per-phase ROM table while
`ARENA_ON` is set in a boss room:

| field | meaning |
|---|---|
| `cam_x0..x1`, `cam_y0..y1` | camera bounds; clamped again to the world |
| `lock` | `ARENA_LOCK_X` / `_Y`: that axis holds its minimum bound |
| `focus_shift` | 0 follows the hero only; n gives centre = hero + (focus - hero) >> n |
| `step` | the most px the camera moves in a game frame |

API: `boss_arena_begin(id)`, `_set_phase(p)`, `_set_focus(slot)`, `_end()`,
and `boss_arena_camera_tick()`. The tick is called from `room_draw`'s wide
path, then entities are projected with the moved camera through the ordinary
`entity_draw_all`.

State: 4 bytes of the spawn-reach scratch, `reach_queue + 642..645`: on, id,
phase and focus slot. They overlap only the Riftwild set-piece fit maps, and a
Riftwild room is never a boss room. Every frame gate tests
`procgen_current_room_is_boss` first, and each place that sets that flag in a
boss-room path (`procgen.c`, `hexa_sanctum_enter`) clears `ARENA_ON`, so a
stale byte cannot switch an arena on.

Cost outside a boss arena: one byte test in the wide-room path of
`room_draw`. A 600-frame stage-5 shuttle trace matches main on hero, HP and
RNG every frame. Only two mid-update entity samples differ, and the route is
unchanged.

Test: `scripts/test_boss_arena_camera.py` drives the generic arena in a real
Colossus fight. It covers follow and its clamps, a Y lock in a 248-tall world,
focus framing both ways round, a dead focus, the hand-back to the plain follow,
the per-tick step limit and speed, and the boss bar's fixed position.

## Step 2: world-space body parts (planned)

A ROM part table per boss:

- BG stamp regions, painted once into the 31x31 map. Body tiles stay walkable.
- OBJ parts, each with a world offset, size and hitbox.

OBJ parts are drawn with the camera subtracted, into a reserved OAM range the
line cap keeps. Part hit-tests run in world space and ignore `EF_ON_SCREEN`,
so a part that is off-screen at spawn can still be hit and still acts.

## Step 3: off-screen threat cues (planned)

- An edge arrow (one OBJ, at most two live) is pinned to the screen edge
  facing an attack that starts out of view, and clears when the attack enters
  view.
- An optional short rumble uses `room_shake`.
- Attacks that start out of view get a minimum warning time.

## Step 4: Hexa on the engine (planned)

Hexa's limb anchors, carapace and hitboxes move to world space on steps 1-3,
in a sanctum larger than one screen. Its behaviour is unchanged; the redesign
is #1300's.

## Beyond 248 px (not planned)

A world over 255 px needs:

- a `u16` camera;
- changes to the asm hot paths (`room_tile_at_px`, `entity_draw_run`,
  `oam_grid`);
- BG column/row streaming, since the hardware map is already 31 tiles wide.

That becomes a separate issue if a chosen Colossus needs it.
