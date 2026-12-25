// Hexa Dragmar — hidden colossus after Void Lord.
// New gameplay lives in an autobank. Callers must see BANKED prototypes.
#ifndef QUINTRA_GAME_HEXA_BOSS_H
#define QUINTRA_GAME_HEXA_BOSS_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define HEXA_STAGE 9
/* OAM 4..: threat cues and target markers, six at most. The bar, the
   hatchlings and the bullets have the rest (#1765: until then 4..23 was kept
   for the limb quads, which became background art in #1300 step 4). The death
   beat still draws its debris in 4..23, with nothing else on screen. */
#define HEXA_OAM_END 10
#define HEXA_FALL_OAM_END 24
/* Before #1300 step 4 the limbs were OBJ quads at bank-1 OBJ 88..127. They
   are the sanctum's BG art now (render/hexa_bg.c); the core entity keeps this
   id as its sprite tile but is never drawn. */
#define HEXA_LIMB_TILE 88

/* Coil hazards (#1300 step 4): a lit wave flashes for at least half a
   second, then burns; only a burning coil hurts. */
#define HEXA_COIL_WARN_FRAMES 36
#define HEXA_COIL_HOT_FRAMES 70

/* Area attacks (#1300 step 5): one at a time, sharing the coil's palette.
   A slam marks a square centred on the hero's feet; the tail's sweep marks a
   band of rows across the sanctum with a safe lane; a shockwave is a slam
   that also throws a ring of waves when it lands. */
#define HEXA_AREA_COIL 0
#define HEXA_AREA_SLAM 1
#define HEXA_AREA_TAIL 2
#define HEXA_AREA_SHOCK 3
#define HEXA_SLAM_HALF 2          // a slam marks (2*HALF+1)^2 cells
#define HEXA_SLAM_WARN_FRAMES 48
#define HEXA_SLAM_HOT_FRAMES 24
#define HEXA_TAIL_HALF 1          // the band is 2*HALF+1 rows
#define HEXA_TAIL_LANE 3          // the safe lane's width in cells
#define HEXA_TAIL_WARN_FRAMES 54
#define HEXA_TAIL_HOT_FRAMES 30
#define HEXA_BREATH_SHOTS 13      // the breath sweeps +-6 of 32 angles

/* The fight rules (#1300 step 4). The core's HP is the boss bar's
   remaining foreground: the heart's HP plus HEXA_BROOD_UNIT for every brood
   still owed, so it must fit a u8 with Boss Rush's unscaled heart. */
#define HEXA_BROOD_CAP 3       // live broods at once (spec section 8)
#define HEXA_QUOTA_0 12         // broods each phase owes
#define HEXA_QUOTA_1 16
#define HEXA_QUOTA_2 20
#define HEXA_BROOD_UNIT 3      // bar HP per brood owed
#define HEXA_HEART_HP 80
// Pressure (#1300 step 7): rests between area attacks per phase, and frames
// added to every head's reload after its recovery.
#define HEXA_AREA_REST_0 202
#define HEXA_AREA_REST_1 154
#define HEXA_AREA_REST_2 115
#define HEXA_RELOAD_PAD 10
typedef char hexa_bar_fits_u8[((HEXA_QUOTA_0 + HEXA_QUOTA_1 + HEXA_QUOTA_2)
    * HEXA_BROOD_UNIT + HEXA_HEART_HP <= 255) ? 1 : -1];

#define HEXA_LIMB_IDLE 0
#define HEXA_LIMB_TELEGRAPH 1
#define HEXA_LIMB_ACTIVE 2
#define HEXA_LIMB_RECOVERY 3
#define HEXA_LIMB_BROKEN 4     // retired by #1300 step 4: limbs never break

extern u8 hexa_boss_active;
extern u8 hexa_core_entity;
extern u8 hexa_spotlight_limb;
extern u8 hexa_spotlight_timer;
extern u8 hexa_phase;
extern u8 hexa_limb_state[5];
extern u8 hexa_limb_timer[5];
extern u8 hexa_mark_x;
extern const u8 hexa_brood_eid[5];
extern const u8 hexa_brood_x[5];
extern const u8 hexa_brood_y[5];
extern u8 hexa_brood_slot[HEXA_BROOD_CAP];   // entity slots, 0xFF free
extern u8 hexa_brood_owed;       // this phase: unspawned + alive
extern u8 hexa_brood_unspawned;
extern u8 hexa_heart_open;
extern u8 hexa_area_kind;       // HEXA_AREA_*, the area attack shown
extern u8 hexa_area_box[6];     // its mark: x0, y0, x1, y1, gap0, gap1 (cells)
extern u8 hexa_fight_max;
extern u8 hexa_mark_y;
// Test-visible cue counters. CH2/CH3 stay with the music: nothing in
// enemy_hexa.c writes their registers (test_hexa_dragmar checks the source),
// so they own no WRAM.
extern u8 hexa_audio_ch1_claims;
extern u8 hexa_audio_ch4_claims;
// Off-screen telegraph chirps (#1300 step 4): count and last limb (0..5).
extern u8 hexa_chirp_count;
extern u8 hexa_chirp_limb;
extern u8 hexa_chirp_mask;
// The coil scheduler's state: HEXA_COIL_OFF / _WARN / _HOT (render/hexa_bg.h).
extern u8 hexa_coil_phase;

void hexa_sanctum_enter(void) BANKED;
void hexa_boss_clear(void) BANKED;
void hexa_refresh_attrs(void) BANKED;
void hexa_boss_tick(entity_t *e) BANKED;
void hexa_shunt(void) BANKED;      // hexa_shunt.c
u8 hexa_boss_draw(u8 oam) BANKED;
u8 hexa_shot_overlap(const entity_t *shot) BANKED;
u8 hexa_filter_damage(u8 dmg) BANKED;
u8 hexa_touches_player(void) BANKED;

#endif
