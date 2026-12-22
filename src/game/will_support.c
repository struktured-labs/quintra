#pragma bank 40   /* off bank 11 for headroom (#1019) */

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/will.h"
#include "game/will_levels.h"
#include "game/magic.h"
#include "render/tiles.h"
#include "audio/sfx.h"
#include "render/hud.h"
#include "game/status.h"
#include "game/stage_perk.h"

u8 will_charge_fraction;

void will_charge_tick(void) BANKED {
    u8 speed;
    if (player.will_level >= WILL_LEVEL_CAP) return;
    // A live ward is protection, not restraint (as Stoneskin's shield).
    // Since #319 the ward also pays Will once at cast; the pause stays so a
    // 2 MP Flame Ward cannot bank a third of the gauge in safety.
    if (magic_ward_ticks) return;
    speed = STATUS_PLAYER_INVERTED()
        ? status_player_effective_stat(QSTATUS_STAT_SPD) : player.spd;
    // SPD 4 (slowest starter) charges at 20/40 per frame; each point above
    // adds one, up to the SPD cap.
    if (speed > PLAYER_SPD_MAX) speed = PLAYER_SPD_MAX;
    speed = (u8)(16 + speed);
    // Still Heart (Frost Vault relic, #256): a quarter faster.
    if (STAGE_PERK_HAS(STAGE_PERK_STILL)) speed = (u8)(speed + (speed >> 2));
    // #1293: Tired charges Will at half rate.
    if (STATUS_PLAYER_TIRED()) speed >>= 1;
    will_charge_fraction += speed;
    // Only Corvin's, Picsean's and Vespine's clocks are levelled
    // (will_levels_clock): the others keep the full-art spend of 40 inline,
    // with no far call.
    if (player.class_id != 2 && player.class_id != 3
        && player.class_id != 4) {
        if (will_charge_fraction < 40) return;
        will_charge_fraction -= 40;
        if (++player.will_charge >= WILL_NEXT_MAX) will_bank_charge();
        return;
    }
    if (will_charge_fraction < 16) return;   // below every level's spend
    // Their first-pip spend follows the max-Will level (16..40, spec
    // §3.8); a low spend can pay out more than once a frame.
    if (will_levels_drain()) will_bank_charge();
}

void will_bank_charge(void) BANKED {
    if (player.will_level >= WILL_LEVEL_CAP) return;
    player.will_level++;
    player.will_charge = player.will_level >= WILL_LEVEL_CAP ? WILL_MAX : 0;
    // Cap is the rising power-up. A tier that still has room above it gets
    // its own short rising zip, never the coin blip (#268). Landscape
    // secrets keep their own figure, and victories keep the victory theme.
    sfx_play(player.will_level >= WILL_LEVEL_CAP ? SFX_WILL : SFX_WILL_TIER);
    // The burst sits fully above the 16 px hero, not on the top rows of
    // the head where it read as a dark hat on Picsean (#509).
    fx_spawn(SPR_FX_IMPACT, 6, (i16)player.x + 4, (i16)player.y - 8, 10);
    // The first stored tier is the moment A becomes the MAX art (#208).
    // Say so in the Will's violet as a hint any real notice replaces;
    // later tiers keep their sound only.
    if (player.will_level == 1) hud_show_hint(NW_MAXA);
}

void will_begin_signature(void) BANKED {
    u8 cd;
    u8 speed_bonus = (player.spd > PLAYER_SPD_WILL_BASE)
        ? (u8)((player.spd - PLAYER_SPD_WILL_BASE) * 3) : 0;
    switch (player.class_id) {
        case 0: cd = SIGNATURE_CD_WOLFKIN; break;
        case 1: cd = SIGNATURE_CD_SAURAN;  break;
        case 2: cd = SIGNATURE_CD_CORVIN;  break;
        case 3: cd = SIGNATURE_CD_PICSEAN; break;
        default: cd = SIGNATURE_CD_VESPINE; break;
    }
    // Speed Ring and Swift Fang now change a real decision, not just held-A
    // cadence. Clamp the gain so a stacked run never turns B into autofire.
    player.active_charge = (cd > (u8)(SIGNATURE_CD_MIN + speed_bonus))
        ? (u8)(cd - speed_bonus) : SIGNATURE_CD_MIN;
}

// Howl is the close-range champion's answer to a screen that has become too
// noisy: erase only nearby hostile shots, leaving enemy bodies and distant
// patterns intact. This both creates a readable opening and relieves entity
// pressure instead of answering bullet hell with still more persistent fire.
void will_howl_clear_nearby_shots(void) BANKED {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 dx, dy;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PROJECTILE
            || (e->flags & EF_PLAYER_PROJ)) continue;
        dx = (i16)FIX8_TO_INT(e->x) - (i16)player.x;
        dy = (i16)FIX8_TO_INT(e->y) - (i16)player.y;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if ((u16)dx + (u16)dy <= 52) {
            fx_spawn(SPR_FX_IMPACT, 6,
                (i16)FIX8_TO_INT(e->x), (i16)FIX8_TO_INT(e->y), 5);
            entity_kill(i);
        }
    }
}

u8 will_b_tier(void) BANKED {
    if (player.will_level >= WILL_LEVEL_CAP) return 3;
    if (player.will_level >= 1) return 2;
    // will_level is 0, so the current bar tops out at WILL_MAX (90).
    if (player.will_charge >= (u8)(WILL_MAX / 3)) return 1;
    return 0;
}

