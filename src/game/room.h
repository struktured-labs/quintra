#ifndef QUINTRA_GAME_ROOM_H
#define QUINTRA_GAME_ROOM_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"

// Visible BG grid: 20 cols × 17 rows (136 px). The bottom 8 px of the
// screen belong to the HUD WINDOW strip — GB windows extend to the bottom
// of the frame, so the HUD must be the LAST rows. Most rooms remain exactly
// one viewport; authored arenas may expose more of the 32-tile hardware BG
// through room_world_width and room_camera_x.
#define ROOM_W 20
#define ROOM_H 17
#define ROOM_VIEW_W_PX (ROOM_W * 8)
#define ROOM_VIEW_H_PX (ROOM_H * 8)
#define ROOM_WIDE_W_TILES 31
#define ROOM_WIDE_W_PX (ROOM_WIDE_W_TILES * 8)
#define ROOM_WIDE_EXT_TILES (ROOM_WIDE_W_TILES - ROOM_W)
#define ROOM_WIDE_H_TILES 31
#define ROOM_WIDE_H_PX (ROOM_WIDE_H_TILES * 8)
#define ROOM_WIDE_BOTTOM_ROWS (ROOM_WIDE_H_TILES - ROOM_H)
// Every authored Colossus arena is a 28x17 horizontal field. This is large
// enough for a real 64px camera traverse while keeping the whole fight within
// one hardware BG map and preserving the compact 17-row HUD contract.
#define ROOM_COLOSSUS_W_TILES 28
#define ROOM_COLOSSUS_W_PX (ROOM_COLOSSUS_W_TILES * 8)
// Compatibility names retained for emulator tooling and older source notes.
#define ROOM_CRYSTAL_W_TILES ROOM_COLOSSUS_W_TILES
#define ROOM_CRYSTAL_W_PX ROOM_COLOSSUS_W_PX

extern u8 room_tilemap[ROOM_H][ROOM_W];
// The compact 20x17 map remains ABI-stable for existing tooling. Scrolling
// Scrolling generated fields keep their authored columns 20..30 in a separate
// strip so collision, renderer, and controller instrumentation share terrain.
extern u8 room_world_extension[ROOM_H][ROOM_WIDE_EXT_TILES];
// Rows 17..30 span the complete 31-column generated world. Keeping them
// separate preserves the compact room_tilemap ABI used by existing tooling.
extern u8 room_world_bottom[ROOM_WIDE_BOTTOM_ROWS][ROOM_WIDE_W_TILES];
// World-space contract shared by collision, projectiles, OBJ projection, and
// emulator instrumentation. Ordinary rooms are 160x136 px; Riftwild fields
// and dungeon districts are 248x248 px; Colossus arenas are 224x136 px.
extern u8 room_world_width;
extern u8 room_world_height;
// Last stage whose OBJ identity (OBJ 6 + stage sprites) was uploaded.
// 0xFF forces the next room_enter to reload it.
extern u8 room_stage_seen;
extern u8 room_camera_x;
extern u8 room_camera_y;
// Physical 32x32 BG-map origin of logical world tile (0,0). Consecutive
// scrolling fields rotate this origin at their shared seam, allowing a full
// destination to stream behind the moving camera without an LCD-off rebuild.
extern u8 room_bg_origin_x;
extern u8 room_bg_origin_y;
#define ROOM_BG_MAP_X(x) ((u8)((room_bg_origin_x + (u8)(x)) & 31))
#define ROOM_BG_MAP_Y(y) ((u8)((room_bg_origin_y + (u8)(y)) & 31))
extern u8 room_transform_ticks;
// Frames every hostile holds still after a title Continue (#472).
#define ROOM_CONTINUE_HOLD_FRAMES 90
extern u8 room_continue_hold;
// Visible telemetry for the authored HP-loss recoil; safety-only iframes do
// not activate it.
extern u8 room_hurt_pose_ticks;
// Cached OBJ tile family. Hurt/ascended poses lock it; movement otherwise
// alternates the authored two-step walk without branching in OAM rendering.
extern u8 room_player_pose_base;
extern u8 room_player_pose_locked;
extern u8 room_major_reward_pending;
extern u8 room_major_reward_icon;
extern u16 room_secret_loot_timer;
extern u8 death_timer;
// Movement carry-over that must not outlive a champion (#426): dodge-dash
// double-tap and lunge, block-push lean, and the run-clock fraction.
// run_init_enter zeroes them for every new run.
extern u8 room_tap_dir, room_tap_age, room_dash_timer, room_dash_cd;
extern i8 room_dash_dx, room_dash_dy;
extern u8 room_push_dir, room_push_timer, room_run_clock_fraction;
void room_draw_ascended_walk_lower(u8 slot, u8 frame, u8 prop, u8 base, u8 how) BANKED;
// Dungeon district names are short arrival callouts, not persistent terrain.
// The Compass remains the permanent source of current-depth information.
extern u8 room_district_label_ticks;
// Temporary combat boon: decremented in active gameplay only, so menus do
// not consume it and it never needs to inflate the suspend-save payload.
extern u8 room_weapon_surge_ticks;
// Runtime contract exposed for emulator instrumentation: only authored seal
// encounters lock unexplored exits while hostiles remain.
extern u8 room_combat_sealed;
// Progression-fixture transaction marker for emulator contract tests.
// 5 means the current dungeon's Rift Sigil was successfully placed.
extern u8 room_sigil_status;
// Visible run equipment tier: 0 base, 1 richer hues, 2 markings, 3 crest.
// Kept resident so combat can size shields without a cross-bank scan.
extern u8 room_appearance_tier;
// Last 8-way aim (dir8 index: 0 N .. 7 NW). Directional input replaces it.
// Releasing the D-pad does not. Not part of the suspend payload.
extern u8 player_aim_dir;

// Called immediately after procgen clears the entity table, before optional
// combat/loot population can consume every slot. Idempotent on later room
// orchestration passes.
void room_spawn_progression_fixture(void) BANKED;
// Reset the world-space camera contract and project an authored boss arena.
// Returns its stage index, or 0xFF for ordinary/world rooms.
u8 room_apply_world_arena(void) BANKED;
// Build deterministic off-viewport terrain for a large dungeon turn court.
void room_generate_dungeon_court(u32 seed) BANKED;
void room_reopen_dungeon_court_seams(u32 seed) BANKED;
// Run after every role-specific overlay so visible 8px slits never advertise
// routes that the champion's 12px feet box cannot actually traverse.
void room_close_dungeon_false_gaps(void) BANKED;
// Continuous wide-field boundary: rotate and stream the destination through
// the hardware BG ring while keeping the champion and music alive.
void room_stream_wide_seam(u8 dir) BANKED;
// #755: lines of the last seam still to stream during play (room_seam.c).
extern u8 room_seam_tail;
void room_seam_tail_tick(void) BANKED;
void room_draw_tilemap(void) BANKED;
// One compact-room cell's tile and attribute as room_draw_tilemap draws them.
void room_render_cell(u8 x, u8 y, u8 *tile, u8 *attr) BANKED;
// Any arena cell's tile and attribute as the room draw leaves them, the wide
// Colossus arena's far chamber included (room_cell.c). Code that paints over
// the floor for a while restores it from here instead of keeping a copy.
void room_floor_cell(u8 x, u8 y, u8 *tile, u8 *attr) BANKED;
void room_unseal_doors(void) BANKED;
void room_show_district_label(u8 kind) BANKED;
void room_show_directive_label(u8 kind) BANKED;
// One arrival sign: Rift Wild and towns stay put. A dungeon shows its
// district briefly, then a directive if this room has one.
void room_present_arrival_labels(void) BANKED;
void room_finish_arrival_label(void) BANKED;
extern u8 room_label_phase;
extern u8 room_pending_directive;

// Tile id at world pixel position (BGT_WALL for out-of-bounds).
u8 room_tile_at_px(i16 px, i16 py) NONBANKED;
// Player top-left may occupy the legal door threshold but never pass it.
u8 room_player_position_in_bounds(i16 x, i16 y) BANKED;
u8 room_player_step_allowed(i16 x, i16 y) BANKED;   // #1166: room_step.c
// Full collision contract shared by knockback/recovery paths: six feet
// samples plus the visible body faces of pillars and pushable blocks.
u8 room_player_position_clear(i16 x, i16 y) BANKED;
// The same contract for involuntary pushes (hit knockback, hazard stumble),
// except a push may not end where room.c would take an exit, so a hit never
// carries the hero out of a room or Riftwild field (#899).
u8 room_player_push_clear(i16 x, i16 y) BANKED;
// Is the boundary tile (tx, ty) on side dir an exit room.c takes: a door, a
// Riftwild path on a graph edge, or an opened walk-through secret. It repeats
// room.c's inline door test, which stays inline: calling this from room.c's
// door detection failed test_shop_surge and test_finale_acts (cause not
// isolated). test_pilot_riftwild_route.py pins the two together.
u8 room_exit_tile_at(u8 dir, u8 tx, u8 ty) BANKED;
void room_player_corner_slide(i8 dx, i8 dy) BANKED;
// Move a spike-hit champion to an immediately adjacent safe body position.
void room_stumble_off_hazard(void) BANKED;
// If the current body pose is embedded, snap to the nearest clear 16x16
// footprint (then the trail cross). Used after a room spawn.
void room_player_nudge_to_clear(void) BANKED;
// 1 if the tile id is walkable / passable for entities+bullets.
u8 room_tile_walkable(u8 t) NONBANKED;
// A player shot hit a cracked wall: convert it to a secret door.
// 0xFF means this room has no opened vault mouth. The pair is the 16px gap.
extern u8 secret_door_x, secret_door_y, secret_door_x2, secret_door_y2;
void room_open_secret(u8 tx, u8 ty) BANKED;
// A player shot shattered a crystal: floor it, maybe drop a +1 MP wisp.
void room_break_crystal(u8 tx, u8 ty) BANKED;
// A player shot smashed a pot: floor it and roll a loot drop.
void room_break_pot(u8 tx, u8 ty) BANKED;
// Returns nonzero when an elemental attack transformed terrain or a switch.
u8 room_elemental_tile(u8 tx, u8 ty, u8 element) BANKED;
// Impact shake: wiggle the BG scroll (HUD unaffected) for a few frames.
// mag = pixels (1-2 sensible); longer of current/new duration wins.
void room_shake(u8 mag, u8 frames) BANKED;
// Blind dims only the playfield palettes; HUD and silhouettes stay readable.
void room_status_blind_visual(u8 blind) BANKED;
// The stage's crystal colours back in BG palette 2 (and a wreck's), after a
// Doom Strike's calm safe cells borrowed it (#1577).
void room_reload_crystal_palette(void) BANKED;
void room_start_weapon_surge(void) BANKED;
// Pause into the one-page major-objective claim tableau after collision has
// committed the item. `kind` is the pickup identity; `topic` is its stage or
// Waygear index.
void room_start_major_reward(u8 kind, u8 topic) BANKED;
void room_begin_secret_loot_timer(void) BANKED;
void room_update_secret_loot_timer(void) BANKED;
void room_start_death(void) BANKED;
// Reconcile champion palette + equipped attack/shield art after a relic,
// boss clear, weapon trade, room load, or suspended-run resume.
void room_refresh_player_appearance(u8 celebrate) BANKED;
// Reload OBJ 1/2 for this hero at `tier` (0 = starting colour) without the
// tile reloads; the Hue Mimic borrows tier 0 while its shell is open.
void room_hero_palette_tier(u8 tier) BANKED;
// Frames left of the hero's white blink on a gear-tier rise (#254).
extern u8 room_gear_flash_ticks;
void room_gear_flash_tick(void) BANKED;
void room_spawn_shield_aura(void) BANKED;
// Passive HP/MP clocks continue through ordinary rooms but must never carry
// from a dead/completed run into a newly initialized champion.
void room_reset_passive_timers(void) BANKED;

// Request that the next room_enter resume the CURRENT room (skip procgen)
// instead of generating a new one — used when returning from the pack screen.
void room_request_resume(void) BANKED;

void        room_enter(void);
void        room_exit(void);
screen_id_t room_tick(u8 keys, u8 pressed);
void        room_draw(void);

#endif
