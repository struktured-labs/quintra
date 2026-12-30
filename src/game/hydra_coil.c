#pragma bank 71   /* pinned: out of hydra_huge.c, whose bank 43 is full */
// A shot spent on the Blood Hydra's coil or on shut scales (#1352, #1657).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/hydra_huge.h"
#include "game/magic.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "render/tiles.h"

u8 hydra_huge_coil_hit(entity_t *shot, u8 i, u8 j) BANKED {
    u8 aux = shot->ai_data[6];
    if (aux == PROJ_AUX_HOOKSHOT || aux == PROJ_AUX_FUSE_BOMB
        || aux == PROJ_AUX_BOOMERANG) return 0;           // as before
    // The blade, fang and spell lockouts hold: a cut that lingers on the
    // coil sparks once.
    if (PROJ_IS_WOLFKIN_BLADE(shot) || aux == PROJ_AUX_SWORD_BEAM) {
        if (aux != PROJ_AUX_SWORD_BEAM && !wolfkin_sword_live(shot)) return 0;
        if (wolfkin_sword_already_hit(j)) return 0;
        // #2006: a beam (1 hp) dies here, so it never needs the latch to
        // spark once. It outlives its swing (36 ticks against a 12-22 tick
        // cooldown) and the latch is the newest swing's: a beam the coil
        // catches after the next swing fired, from a slot before that
        // stab's, locked the Hydra out of the whole new stab without a hit.
        if (aux != PROJ_AUX_SWORD_BEAM) wolfkin_sword_mark_hit(j);
    } else if (aux == PROJ_AUX_WOLFKIN_FANG || (!aux && MAGIC_IS_SHOT(shot))) {
        if (shot->ai_data[5] == j) return 0;
        shot->ai_data[5] = j;
    }
    // #1657: the armour's answer is a ricochet, never a hit's: a metallic
    // ting, a spark at the stone and a second flung back the way the shot
    // came. No flash, no hit-stop, the bar stays still.
    sfx_play_armour();
    fx_spawn(SPR_FX_IMPACT, 2, (i16)FIX8_TO_INT(shot->x),
             (i16)FIX8_TO_INT(shot->y), 4);
    fx_spawn(SPR_FX_IMPACT, 5, (i16)FIX8_TO_INT(shot->x) - (i16)(shot->vx * 4),
             (i16)FIX8_TO_INT(shot->y) - (i16)(shot->vy * 4), 6);
    if (shot->hp <= 1) {
        entity_kill(i);
        return 1;
    }
    shot->hp--;
    return 0;
}
