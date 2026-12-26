#pragma bank 3   /* pinned: enemy_hexa.c's 47 is promised */
// Hexa Dragmar's Six-fold Breath (#1586): its clock. See hexa_doom.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_arena.h"
#include "game/boss_doom.h"
#include "game/hexa_boss.h"
#include "game/hexa_curtain.h"
#include "game/hexa_doom.h"
#include "game/hexa_heads.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"

u8 hexa_lane_hp;
u8 hexa_doom_force;
static u16 wait_t;               // ticks to the next one
static u8 act_seen;              // hexa_phase, 3 with the heart open
static u8 used;

void hexa_doom_reset(void) BANKED {
    boss_doom_reset();
    wait_t = 0;
    act_seen = 0;
    used = 1;                    // never in the first phase
    hexa_lane_hp = 0;
}

u8 hexa_doom_tick(void) BANKED {
    u8 k, act = hexa_heart_open ? 3 : hexa_phase;
    if (HEXA_DOOM_STATE) {
        k = boss_doom_tick();
        hexa_spotlight_timer = 2;        // the turn ends with the strike
        if (k == DOOM_STRUCK || k == DOOM_SPARED) {
            // Spent, the heads hang for the recovery.
            for (k = 0; k < 5; ++k) {
                if (hexa_limb_state[k] == HEXA_LIMB_BROKEN) continue;
                hexa_limb_state[k] = HEXA_LIMB_RECOVERY;
                hexa_limb_timer[k] = (u8)(k << 3);
            }
            hexa_lane_hp = 0;
            hexa_bg_coil_end();
            sfx_play(SFX_ROAR);
        } else if (k == DOOM_OMEN) {
            // Out of view, an arrow points at the loop.
            k = SCRATCH_DOOM[1];
            if (!(k & 15)) (void)boss_arena_cue(HEXA31_HEART_X, HEXA31_HEART_Y, 20, 0);
            if ((k & 7) < HEXA_BG_LIMBS) hexa_doom_lane(k);
        }
        return 1;
    }
    if (act != act_seen) {
        act_seen = act;
        used = 0;
        k = act == 3;
        if (wait_t < (k ? HD_AT_HEART : HD_AT)) wait_t = k ? HD_AT_HEART : HD_AT;
    }
    if (wait_t) --wait_t;
    if (hexa_doom_force == 0xFF) return 0;
    // A curtain ends first, and an area attack burns out: it shares the calm's palette.
    if (((!used && !wait_t) || hexa_doom_force)
        && !hexa_heads_busy && !hexa_curtain_on && hexa_coil_phase == HEXA_COIL_OFF && hexa_bg_coil_state() == HEXA_COIL_OFF) {
        hexa_doom_force = 0;
        used = 1;
        wait_t = HD_GAP;
        hexa_doom_begin();
        return 1;
    }
    return 0;
}
