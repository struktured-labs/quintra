// The stone guardians (#1377, two kinds since #1923), 2x2 cells, not killable.
// One kind a room.
//   laser    Glarestone: a round dome whose eye sweeps a sight cone round. It
//            must see the hero: then it locks, its line flashes for SENTRY_LOCK_FRAMES, and a
//            beam burns along the frozen line up to the first wall. Cover helps.
//   lobber   Cragmortar: a square mortar with a round mouth and no eye. It needs
//            no sight: a ring marks where the hero stands, then one slow shot flies over
//            the walls onto it, harmless until it lands. Cover does not help.
#ifndef QUINTRA_GAME_TRAP_SENTRY_H
#define QUINTRA_GAME_TRAP_SENTRY_H

#include <gb/gb.h>
#include "core/types.h"
#include "render/tiles.h"

#define SENTRY_MAX 2

// Timings in room frames. The lock is the telegraph: the eye and cone flash
// and the aim is frozen, so a sidestep in that window dodges the bolt.
#define SENTRY_LOCK_FRAMES 40
#define SENTRY_LOCK_EASY   56
#define SENTRY_REST_FRAMES 60
#define SENTRY_BEAM_FRAMES 16
#define SENTRY_BEAM_HALF   8     // px either side of the line, to the hero's middle
#define LOBBER_REST_FRAMES 120
#define LOBBER_FLY_FRAMES  32    // harmless
#define LOBBER_RANGE_PX    72    // each way, walls or not
#define LOBBER_RADIUS      12    // px each way of the mark
// Heading units (256 to a turn) added per frame while sweeping: a full
// turn takes 256 / SENTRY_SWEEP_STEP frames.
#define SENTRY_SWEEP_STEP  1
// The cone: a hero within SENTRY_RANGE_PX of the eye and within
// SENTRY_HALF_CONE heading units of its heading is seen, if no wall, pillar,
// tree, crystal or pot is in the way (the same tiles that stop a shot).
#define SENTRY_RANGE_PX    56
#define SENTRY_HALF_CONE   16
// What a watcher's hit costs, in half-hearts, after the hero's DEF (#1923): this
// statue's bolt, and the Sentry enemy's shots and touch (enemy_ai.c). They were
// written as 2 and 1, but DEF cut both to one half-heart until stage 6. On Easy
// every hit costs one (combat.c). Neither appears before stage 3.
// Cragmortar's slow shot costs one more.
#define SENTRY_COST        2
#define SENTRY_COST_LATE   3    // from stage 6 (five bosses beaten)
#define LOBBER_COST_EXTRA  1
// Cragmortar joins from stage 5: Glarestone alone teaches cover in stage 3.
#define LOBBER_FROM_BOSSES 4

#define SENTRY_PHASE_SWEEP 0
#define SENTRY_PHASE_LOCK  1
#define SENTRY_PHASE_REST  2
#define SENTRY_PHASE_FIRE  3    // the beam burns, or the shot flies
// Which kind this room has: Cragmortar if its first statue's column says so.
#define SENTRY_IS_LOBBER() (run_state.bosses_beaten >= LOBBER_FROM_BOSSES \
    && (SENTRY_S->x[0] & 2))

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

// OBJ tiles in VRAM bank 1. 104..107 are Hexa Dragmar's, whose sanctum has no
// traps; nothing else writes 103..111 (watched for 1200 frames in 84 rooms of
// stages 3 to 9). They were 37..39 (#1377), which the bullet kit's art (30..39)
// has since taken in any room with a patterned volley: the eye turned into a
// crescent there. 40..63 look free, but stages 4, 5 and 8 keep their Colossus there.
#define SENTRY_OBJ        104
#define SENTRY_OBJ_BEAM   104    // laser: a link of the beam
#define SENTRY_OBJ_EYE    105    // laser: the eye white (centred on the dome)
#define SENTRY_OBJ_PUPIL  106    // laser: over the white, toward the heading
#define SENTRY_OBJ_DOT    107    // laser: the cone, the line
// The ring and the shadow are yellow and dark red: one of the two stands out on
// every floor. (Light red vanished on Toxic Mire's, slate on the Void's.)
#define LOBBER_OBJ_SHADOW 104
#define LOBBER_OBJ_BALL   105
#define LOBBER_OBJ_RING   106    // a corner of the strike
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
    u8 aim[SENTRY_MAX];      // laser: the line's length (px); lobber: the
                             // mark's y, world px (its x is in head)
    u8 spent[SENTRY_MAX];    // this attack has hit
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
// The damage to give a hit so that it costs SENTRY_COST: DEF comes off it later
// (status_hostile_damage_taken).
u8 sentry_damage(void) BANKED;
// One room frame: sweep, look, lock, fire, rest.
void trap_sentry_tick(void) BANKED;
// After the world entity pass: the eye, pupil and cone dots from
// entity_oam_high up, which then covers them (so the next pass parks them).
void trap_sentry_draw(void) BANKED;

#endif
