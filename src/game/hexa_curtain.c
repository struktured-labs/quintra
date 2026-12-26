#pragma bank 59   /* pinned: banks 1-31 are full; enemy_hexa.c's 47 is promised */
// Hexa Dragmar's curtains (#1765): when they come. See hexa_curtain.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/bullet_kit.h"
#include "game/hexa_boss.h"
#include "game/hexa_curtain.h"
#include "game/run_state.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"

u8 hexa_curtain_on;
u8 hexa_curtain_n;
u8 hexa_curtain_force;
static u8 act_seen, turn, t, rest_t;

// The rest between two, in fours of a tick; Easy half as long again.
static const u8 rest_of[4] = { 70, 58, 46, 40 };

void hexa_curtain_reset(void) BANKED {
    hexa_curtain_on = 0;
    act_seen = turn = 0;
    rest_t = HC_FIRST;
    kit_stream.left = 0;
}

static void stop(void) {
    if (hexa_curtain_on == 2) hexa_curtain_mouths(HEXA_POSE_IDLE);
    hexa_curtain_on = 0;
    kit_stream.left = 0;
}

void hexa_curtain_end(void) BANKED {
    stop();
    rest_t = HC_FIRST;
}

u8 hexa_curtain_tick(void) BANKED {
    u8 k, act = hexa_heart_open ? 3 : hexa_phase;
    if (act != act_seen) {
        stop();
        act_seen = act;
        rest_t = HC_FIRST;
    }
    if (!hexa_curtain_on) {
        k = hexa_curtain_force;
        if (k == 0xFF) return 0;
        if (k) {
            hexa_curtain_force = 0;
            --k;
        } else {
            if (!(entity_anim_counter & 3)) --rest_t;
            if (rest_t) return 0;
            k = (u8)((act << 1) + turn);
            turn ^= 1;
        }
        hexa_curtain_n = k;
        hexa_curtain_on = 1;
        t = 0;
    }
    ++t;
    if (hexa_curtain_on == 1) {
        // What is under way ends first: a breath and its recovery take 150.
        if (t < 200) {
            if (hexa_coil_phase) return 1;
            // A head that is out rests for good (#1818).
            for (k = 0; k < 5; ++k)
                if (hexa_limb_state[k] && hexa_limb_state[k] != HEXA_LIMB_BROKEN) return 1;
        }
        if (!kit_ready()) { stop(); rest_t = HC_FIRST; return 0; }
        kit_damage = 1;
        hexa_curtain_on = 2;
        t = 0;
        hexa_curtain_pick();
    }
    if (t < HC_WARN) {
        if (!(t & 7)) hexa_curtain_warn();
        return 1;
    }
    kit_stream_tick(HEXA31_HEART_X, HEXA31_HEART_Y);
    if (hexa_curtain_beat(t)) return 1;
    stop();
    rest_t = rest_of[act];
    if (RUN_IS_EASY()) rest_t += rest_t >> 1;
    return 0;
}
