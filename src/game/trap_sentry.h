// Glare Sentry (#1377): a 2x2 stone dome whose eye sweeps a sight cone round
// in a circle. When the hero is inside the cone and in its line of sight it
// locks on, flashes for SENTRY_LOCK_FRAMES (the telegraph), fires one bolt
// along the frozen aim, then rests before sweeping again. Not killable.
#ifndef QUINTRA_GAME_TRAP_SENTRY_H
#define QUINTRA_GAME_TRAP_SENTRY_H

#include <gb/gb.h>
#include "core/types.h"
#include "render/tiles.h"

#define SENTRY_MAX 2

// Timings in room frames. The lock is the telegraph: the eye and cone flash
// and the aim is frozen, so a sidestep in that window dodges the bolt.
#define SENTRY_LOCK_FRAMES 48
#define SENTRY_REST_FRAMES 96
// Heading units (256 to a turn) added per frame while sweeping: a full
// turn takes 256 / SENTRY_SWEEP_STEP frames.
#define SENTRY_SWEEP_STEP  1
// The cone: a hero within SENTRY_RANGE_PX of the eye and within
// SENTRY_HALF_CONE heading units of its heading is seen, if no wall, pillar,
// tree, crystal or pot is in the way (the same tiles that stop a shot).
#define SENTRY_RANGE_PX    56
#define SENTRY_HALF_CONE   16
#define SENTRY_BOLT_DAMAGE 2    // one heart

#define SENTRY_PHASE_SWEEP 0
#define SENTRY_PHASE_LOCK  1
#define SENTRY_PHASE_REST  2

// The body: one stone quarter in VRAM bank 1 drawn with X/Y flips by cell
// parity, like the pit. Logical 8 (HUD_BLANK) is outside
// room_tile_walkable, so walkers treat it as solid, and its id is under
// BGT_FLOOR3, so shots (the sentry's own bolt included) fly over it. As
// room terrain bank 0's tile 8 is only a shop price tag's blank, and shops
// never have traps. Bank-1 BG tile 8 belongs to the Riftwild atlas, so
// trap_sentry_load_art puts the quarter back on entry to a sentry room.
#define BGT_SENTRY        HUD_BLANK
// Floor palette, so the quarter's corners are the floor's own colour 2
// (the pit's rule: 0 darkest, 1 stone, 2 floor, 3 the light rim).
#define SENTRY_ATTR(x, y) ((u8)(BGPAL_FLOOR | 0x08u \
    | (((x) & 1) ? 0x20u : 0u) | (((y) & 1) ? 0x40u : 0u)))

// OBJ tiles in VRAM bank 1: 26..39 is the Basilisk's blast art, loaded only
// while a Basilisk is in the room, and no sentry room has one.
#define SENTRY_OBJ_EYE    37    // the eye white (centred on the dome)
#define SENTRY_OBJ_PUPIL  38    // drawn over the white, offset toward the heading
#define SENTRY_OBJ_DOT    39    // the sight cone's dots
// Calm: OBJ palette 0 (bone white, slate, pink), loaded on every room entry.
// Locked on: OBJ palette 4 (the heart's red, dark red, gold). Palettes 1 and
// 2 change mid-room (the hero, Will effects), so neither is used.
#define SENTRY_PAL_CALM   0x08  // OBJ palette 0 | VRAM bank 1
#define SENTRY_PAL_HOT    0x0C  // OBJ palette 4 | VRAM bank 1

// WRAM is full, so the state borrows reach_queue bytes 627..637
// (spawn_reach.h lists every borrower). Rebuilt by trap_prepare_room on
// every dungeon room entry except a boss room, which never has traps.
// Playtest contract (read by scripts/test_trap_sentry.py at
// _reach_queue + SENTRY_SCRATCH_OFS): count, then per sentry the top-left
// tile, the heading (0 east, 64 south), the phase and its timer.
typedef struct {
    u8 x[SENTRY_MAX];
    u8 y[SENTRY_MAX];
    u8 head[SENTRY_MAX];
    u8 phase[SENTRY_MAX];
    u8 timer[SENTRY_MAX];
    u8 bolt[SENTRY_MAX];     // entity slot of its bolt in flight, 0xFF none
    u8 bolt_t[SENTRY_MAX];   // frames since that bolt left
} sentry_state_t;
// 14 bytes at reach_queue 627..640 (spawn_reach.h). Read only while
// trap_sentry_count is set, which only a sentry room's placement does.
#define SENTRY_SCRATCH_OFS 627
extern u16 reach_queue[];
#define SENTRY_S ((sentry_state_t *)((u8 *)reach_queue + SENTRY_SCRATCH_OFS))
// The count is its own WRAM byte, not scratch: the Tide (608..630) and
// Tone Path (620..641) pockets own these bytes in their rooms, and every
// room build zeroes the count, so their state can never read as sentries.
extern u8 trap_sentry_count;

// Uploads the body quarter (BG bank 1) and the eye, pupil and dot (OBJ
// bank 1). trap_prepare_room calls it once it has placed a sentry.
void trap_sentry_load_art(void) BANKED;
// One room frame: sweep, look, lock, fire, rest.
void trap_sentry_tick(void) BANKED;
// After the world entity pass: the eye, pupil and cone dots from
// entity_oam_high up, which then covers them (so the next pass parks them).
void trap_sentry_draw(void) BANKED;

#endif
