# Scrolling multi-screen boss arenas (#1301)

Status: step 1 (arena camera) merged in #1317, step 2 (part bodies) in #1322, step 3 (threat cues) in #1324; step 4 (Hexa on the engine) in this branch.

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

## Step 1: the arena camera (`src/game/boss_arena.c`, bank 44; it moved from bank 42 in step 4 when that bank filled)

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

## Step 2: world-space part bodies (`boss_arena.c`)

A part body is a giant Colossus anchor (`ENEMY_STONE_SENTINEL`,
`ai_data[3] & 1`) whose body is a ROM table of parts:

| field | meaning |
|---|---|
| `ox`, `oy` (i16) | the part's top-left, world px from the anchor; past one screen is fine |
| `cols`, `rows` | 8x8 cells; the part's box is `cols*8 x rows*8` |
| `tile` | first cell's OBJ tile (VRAM bank 1); cells run row-major |
| `flags` | `PART_HURT`: player shots strike it; `PART_TOUCH`: it hurts the hero |

API: `boss_arena_body_begin(slot, body_id)`, `boss_arena_body_end()`.
`ARENA_PART_LIVE` (a bit per part) drops a broken part; `ARENA_HIT_PART`
names the part the last hit struck, for the consumer's damage rules.

**Zero cost outside a boss fight; the hot walks keep main's code.** The body
rides the existing large-boss identity (`large_boss_index`). Every branch it
needs already runs only for the large boss: shot overlap, body contact, the
draw, the line cap (cells drawn before `oam_cap_gen_lo` are never hidden), the
boss projectile budget, and the boss exemptions in magic, Will and the vortex.

The dispatches sit in large-boss-only callees, never in the per-shot or
per-entity walks. A first cut that tested `ARENA_BODY` at the call sites
changed SDCC's register allocation for all of `combat_scan_one`, and the
stage-4 Wolfkin arena went from 1.212 to 1.228 frames a pass
(`test_arena_frame_time` caps it at 1.22). Where each dispatch sits now:

- `boss_box_overlap` is a two-line wrapper. It passes a body's shots through,
  and its box test (`boss_box_test`) compiles exactly as main's.
- `combat_apply_player_shot_hit` runs only on a hit. It drops a passed shot
  that strikes no live `PART_HURT` part.
- `large_boss_contact` and `large_boss_draw` each test `ARENA_BODY` first.
- `combat_scan_one`, `combat_resolve_ordinary`, `combat_resolve` and both
  `entity_draw_all` variants compile instruction for instruction as on main.

The arena worst is 1.217 (1.218 once rebased on #1314).

**Live off-screen.** `boss_arena_body_begin` sets the anchor's
`EF_ON_SCREEN`, and while the body is live the sector refresh and the
per-body refresh leave it alone. A consumer may still clear the flag for an
untargetable window. So a part out of
view is still struck (player shots live to the world edge, not the view)
and still hurts, and the anchor's AI keeps running. Each part is drawn cell
by cell with the camera subtracted; a cell out of view, or over the HUD
window (OAM y 152 and up), is skipped and takes no OAM.

**Repair.** A room render resets `large_boss_index` to its rescan marker
(254, `large_boss_reset`); the body keeps its own slot (`ARENA_BODY_SLOT`)
and restores it on the next draw.

State: `reach_queue + 668..671` (body, live mask, hit part, slot). Those bytes
sit past the Riftwild fit maps (..667) and before the flood's pointers
(672..), so nothing else in the scratch writes them. Every room build clears
`ARENA_BODY` anyway.

Test: `scripts/test_boss_arena_body.py` drives `ARENA_BODY_TEST` (a core,
an arm a screen east, a touch-only tail) on the stage-1 Colossus while the
step-1 camera scrolls. It covers:

- drawing cell for cell, with the core and the arm each in and out of view;
- the anchor staying live with the camera far east;
- strikes on the arm in view and on the core out of view;
- shots passing the touch-only tail and a broken arm;
- the touch rules;
- the rescan repair.

Eight mutants each turn it red.

## Step 3: off-screen threat cues (`boss_arena.c`)

`boss_arena_cue(wx, wy, frames, flags)` warns of an attack from a world point.
While that point is out of view, a blinking arrow (4 frames on, 4 off) sits on
the view's edge facing it, level with the point. The cue clears once the point
comes into view or `frames` run out. `CUE_RUMBLE` also starts a short
`room_shake`.

The call returns 1 when the point is out of view, so a consumer can hold an
attack that starts off-screen for at least `ARENA_CUE_MIN_WARN` (30) frames.
A point already in view is refused (0), and so is a third cue while two are
live. Cues are drawn by the part body, in its protected OAM cells, so they
cost nothing elsewhere.

**Tiles.** The right arrow is OBJ 255 in VRAM bank 1 (flip X for left). The
down arrow is OBJ 255 in bank 0 (flip Y for up). Both use OBJ palette 4,
heart red, like the boss bar. A whole-tree audit of every OBJ upload found
both tiles unowned in every room: only the death screen, title, intro and
vignettes write 255, and none of them runs in a boss room. The claim is
recorded in `docs/obj-slot-audit-2026-12-11.md`.
`room_load_dynamic_fx_identity` uploads both on every boss-room entry and
resume (Pack, arena-door CONTINUE), beside the boss shot art.

**State.** Two cues, 3 bytes each (u8 x, u8 y, frames), at `reach_queue +
608..613`, shared with the Kite Kennel's room state: the Kennel is a puzzle
pocket and never a boss room, ticks only inside itself and rebuilds those
bytes on entry, and the flood never queues past 607. The bytes after the
camera (646..666) went to the huge Golem and Hydra (#1321). Cleared on every
room build.

**Test.** `scripts/test_boss_arena_cues.py` calls the real function from a
PyBoy hook, the way compiled code calls a BANKED function
(`scripts/quintra_rom_call.py`: arguments and a bank-0 `add sp, #n; ret` stub
on the game's own stack, then `___sdcc_bcall_ehl`). It covers:

- the uploaded tiles;
- a call with no body live;
- the in-view refusal;
- right, left and up arrows at their exact edge cells, with the blink;
- arrival;
- timeout;
- the two-cue capacity;
- the rumble.

Nine mutants each turn it red.

## Step 4: Hexa on the engine

The Hexa Dragmar sanctum runs on the engine, and the fight is unchanged at
its one-screen size.

**What Hexa takes from the engine.**

- **Camera.** `hexa_sanctum_enter` begins `ARENA_HEXA`, whose three phases
  follow `hexa_phase`: the hero followed in phases 0 and 1, and the core
  pulled half into frame in phase 2. The core is the focus.
- **A free body.** `ARENA_BODY_FREE` is a body whose parts its consumer owns.
  It is not bound to `large_boss_index`, so none of the table body's dispatch
  runs. Its consumer keeps the anchor live: `hexa_boss_tick` sets the core's
  `EF_ON_SCREEN` each tick, after the camera's sector visibility pass and
  before combat, so a limb out of view is still struck. Keying the shared
  visibility pass on `ARENA_BODY_SLOT` instead was tried: it spilled a
  pointer in that function's per-entity loop (301 → 311 instructions) on
  every sector change in every arena, so it stayed as it was.
- **World-space draw.** `hexa_boss_draw` (bank 15) places each limb cell
  with the camera subtracted and skips cells out of view. Threat cues
  follow (`boss_arena_cue_draw`), and the rest of OAM 4..23 is parked.
- **Cues.** A limb that starts its telegraph out of view is cued at its world
  point, and the telegraph lasts at least `ARENA_CUE_MIN_WARN`. The sanctum
  uploads the arrow tiles itself, since it is entered without passing
  through the boss-room loader.

**What Hexa keeps.** Its hit, touch and damage hooks (`hexa_shot_overlap`,
`hexa_touches_player`, `hexa_filter_damage`) and its fixed OAM 4..23. They
were already world-space and already on the boss-only branches of the hot
combat and draw functions.

Binding Hexa to `large_boss_index` instead would have changed six behaviours:
- the boss-shot sprite cap, 12 → 10;
- a Will MAX body scan;
- whether the generic pass draws the core;
- two OAM-guard checks;
- a `combat_cut` asm read.

It would also have edited four hot functions. As it is, no hot function
changes.

**Equivalence.** `scripts/hexa_trace.py` ran the same scripted sanctum
fight on main and on this branch, with input set inside
`input_poll` (a hook on the `ld (_input_keys), a` after `call _joypad`), so
lag cannot move a press to another game frame. Each run recorded the hero,
HP, RNG, every Hexa state byte, the camera and shadow OAM on every game
frame. The two traces were identical across all three runs, 13,000 frames
in total:

- 3000 frames in phase 0;
- 6000 frames through phases 1 and 2 to the kill;
- 4000 focused frames with 364 broken-limb frames.

**Cost.** The sanctum runs at about 1.55 ticks a game frame, so it sits on
its frame budget. A first, general per-cell draw cost 51 of the 570 frames
that `test_hexa_dragmar`'s budget window finishes on main (519 against its
floor of 520). So:

- A one-screen sanctum keeps the original quad draw, inline.
- The world-space draw (`draw_world`: in-view quads written whole, edge
  quads per cell, then cues and parking) runs only when the world is larger
  than the view.
- The telegraph's cue call is skipped in a one-screen sanctum.

The result is 567 frames in the budget window against main's 570. The window
starts one game frame later, because entry uploads the cue tiles. From an
aligned start, 3000 game frames take 4657 ticks against main's 4649
(+0.17%). Every hot combat, draw and visibility function is
instruction-identical to main.

**Test.** `scripts/test_hexa_arena.py` checks:

- the registration;
- the one-screen cells;
- a 248-wide sanctum, judging every game frame's cells: camera-relative
  placement, culling and parking;
- the core kept live;
- an out-of-view limb being struck;
- cues with the minimum warning and left arrows at the west edge;
- phase-driven camera phases, with the focus pull;
- unregistering on death.

Twelve mutants each turn it red.

Enlarging the sanctum (the world size, the carapace and the limb layout) is
#1300's: with the engine in place it is data and layout, not plumbing.

## Beyond 248 px (not planned)

A world over 255 px needs:

- a `u16` camera;
- changes to the asm hot paths (`room_tile_at_px`, `entity_draw_run`,
  `oam_grid`);
- BG column/row streaming, since the hardware map is already 31 tiles wide.

That becomes a separate issue if a chosen Colossus needs it.
