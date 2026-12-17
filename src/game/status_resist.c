#pragma bank 24
#include <gb/gb.h>
#include "core/rng.h"
#include "core/types.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/entity.h"
#include "render/hud.h"
#include "render/tiles.h"

BANKREF(status_tick_gate)

const u8 status_class_resist_kind[5] = {
    QSTATUS_BLEED,
    QSTATUS_BRITTLE,
    QSTATUS_BLIND,
    QSTATUS_BURN,
    QSTATUS_BRITTLE   // #1294: was Poison, now Vespine's immunity below
};

/* #1294: one natural immunity per hero, never a boon (Regen, Haste).
 * Wolfkin hunt by ear and scent (Blind), Sauran scales shed fire (Burn),
 * Corvin keep their bearings aloft (Confusion), Picsean are at home in a
 * drag that slows others (Slow), Vespine make venom (Poison). The identity
 * resist above stays, a 50% shrug of a different status; Vespine's moved from
 * Poison to Brittle (a chitin shell) so it is not dead under the immunity. */
const u8 status_class_immune_kind[5] = {
    QSTATUS_BLIND,
    QSTATUS_BURN,
    QSTATUS_CONFUSION,
    QSTATUS_SLOW,
    QSTATUS_POISON
};

/* 0xFF = immune, or shrugged the identity ailment. Otherwise the duration after
 * the 25% cut, Easy half, 24-tick floor, and max re-apply. */
u8 status_resist_adjust(u8 kind, u8 ticks) BANKED {
    u8 identity;

    // Solmar (#1302) is immune to Stun (STOP) and has no identity resist.
    if (PLAYER_IS_SOLMAR ? kind == QSTATUS_STOP
            : (player.class_id < 5
               && kind == status_class_immune_kind[player.class_id])) {
        // A resist puff over the hero's head (the hero would cover one on
        // its body) and the HUD word IMMUNE.
        fx_spawn(SPR_FX_IMPACT, 2, (i16)(player.x + 4), (i16)(player.y - 7), 10);
        hud_show_immune();
        return 0xFF;
    }
    identity = (player.class_id < 5) && !PLAYER_IS_SOLMAR
        && (kind == status_class_resist_kind[player.class_id]);
    if (identity) {
        if (rng_percent() < 50) return 0xFF;
        ticks = (u8)(ticks - (ticks >> 2));
    }
    if (RUN_IS_EASY() && kind != QSTATUS_REGEN && kind != QSTATUS_HASTE)
        ticks = (u8)((ticks + 1) >> 1);
    if (identity) {
        if (ticks < 24) ticks = 24;
        if (player_status_kind == kind && player_status_ticks > ticks)
            ticks = player_status_ticks;
    }
    return ticks;
}

void status_tick_gate(void) BANKED {
    if (status_apply_req) {
        u8 req = status_apply_req;
        status_apply_req = 0;
        status_player_apply(req, 0);
    }
    if (player_status_kind != QSTATUS_NONE || status_enemy_active
        || powerup_id || powerup_world_live || confusion_immune
        || disarm_immune || STATUS_PLAYER_TIRED())
        status_tick();
    else {
        status_clock++;
        // #1293: the rest window after Tired counts down here, without the
        // far call, at status_tick's pace (once per 16 frames).
        if (player_tired && !(status_clock & 15)) player_tired--;
    }
}

u8 status_hostile_proc_chance(u8 kind, u8 guaranteed) BANKED {
    if (kind == QSTATUS_CONFUSION) return RUN_IS_EASY() ? 10 : 25;
    if (kind == QSTATUS_DISARM) return 100;   // a Bubble's touch always lands
    if (guaranteed) return 100;
    /* Only Cinder Maw and Cinder Kite author hostile Burn, and only on
     * the ordinary chance path (not a 100% rare/flagged shot). */
    if (kind == QSTATUS_BURN)
        return RUN_IS_EASY() ? STATUS_BURN_PROC_EASY : STATUS_BURN_PROC_NORMAL;
    /* #661: Stop was the top status before a death; it lands half as often
     * as the other hostile statuses. */
    if (kind == QSTATUS_STOP) return RUN_IS_EASY() ? 8 : 21;
    /* #1293: Seal is as rare as Stop; Tired a little more common, since it
     * is mild and cannot land back to back. */
    if (kind == QSTATUS_SEAL) return RUN_IS_EASY() ? 8 : 21;
    if (kind == STATUS_PROC_TIRED) return RUN_IS_EASY() ? 10 : 25;
    return RUN_IS_EASY() ? 16 : 42;
}

