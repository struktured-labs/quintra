#pragma bank 15
// Hexa Dragmar's sprites. Since #1300 step 4 the limbs are the sanctum's BG
// art (hexa_bg.c), so OAM 4..23, which the limb quads owned, holds only the
// arena's off-screen threat cues and the target markers (hexa_tell.c), and is
// parked otherwise (step 5's bullet
// patterns can take the rest).

#include <gb/gb.h>

#include "game/boss_arena.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_fall.h"
#include "game/room.h"
#include "render/hexa_tell.h"
#include "render/palette.h"

u8 hexa_draw_stamp;

#define HEXA_OAM_END 24   // OAM 4..23 (entity_draw_core.h)

u8 hexa_boss_draw(u8 oam) BANKED {
    if (!hexa_boss_active) return oam;
    if (hexa_fall_t) {
        // The death beat keeps the sanctum until it ends (and then lets it
        // go itself: the kill's rewards can take the core's slot). Its
        // debris has the slots the cues had.
        oam = hexa_fall_draw(oam, HEXA_OAM_END);
        while (oam < HEXA_OAM_END) move_sprite(oam++, 0, 0);
        return oam;
    }
    if (hexa_core_entity >= MAX_ENTITIES
        || !(entities[hexa_core_entity].flags & EF_ACTIVE)) {
        hexa_boss_active = 0;
        palette_bg_lock = 0;   // the sanctum's palettes go back to everyone
        boss_arena_body_end();
        boss_arena_end();
        return oam;
    }
    if (ARENA_CUE(0)[2] | ARENA_CUE(1)[2])
        oam = boss_arena_cue_draw(oam, HEXA_OAM_END);
    oam = hexa_tell_draw(oam);      // #1765: what to hit
    while (oam < HEXA_OAM_END) move_sprite(oam++, 0, 0);
    hexa_draw_stamp++;
    return oam;
}
