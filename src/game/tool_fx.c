#pragma bank 61   /* lane 5's bank (quintra-artifacts/bank-map.txt) */
// See tool_fx.h (#2059).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/tool_fx.h"
#include "game/oam_cap.h"
#include "game/procgen.h"
#include "render/tiles.h"

void status_effect(u8 kind, u8 palette, i16 x, i16 y) BANKED;

#define BANK1 0x08u
#define GOLD  6u      // max-Will and hit sparks

u8 tool_fx_trails, tool_fx_bursts;
static u8 trail_clock;

// PLAYER_MAGIC_CLASS order: Wolfkin fire, Sauran lightning, Corvin shadow,
// Picsean ice, Vespine poison. The spell's own art and palette (magic.c).
static const u8 spark_tile[5] = {
    MAGIC_T_FIRE_B, MAGIC_T_FLASH, MAGIC_T_WISP, MAGIC_T_ICE_D, MAGIC_T_MOTE
};
static const u8 spark_pal[5] = { 4, 5, 1, 1, 7 };
static const i8 spark_rise[5] = { -1, 0, 0, 0, -1 };

static u8 element(void) {
    u8 c = PLAYER_MAGIC_CLASS;
    return c < 5 ? c : 0;
}

static u8 sparks_alive(void) {
    u8 i, n = 0;
    const entity_t *f = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++f)
        if ((f->flags & EF_ACTIVE) && f->type == ENT_FX
            && f->ai_data[5] == TOOL_FX_TAG) ++n;
    return n;
}

void tool_fx_trail(entity_t *e) BANKED {
    u8 c, s;
    // The trail is the first thing to go in a crowd: never in a boss arena
    // or while a Colossus body is drawn, nor after a build where the line
    // cap hid anything, nor with 10 or fewer slots free. A spark costs an
    // OBJ and an entity update, and in a dense fight (the Void Lord and
    // escorts fill all 40 OBJ) those belong to the shots. The proc burst is
    // kept: no rider procs on a boss.
    if ((++trail_clock & 3) || procgen_current_room_is_boss
        || oam_cap_boss_hi || oam_cap_hidden
        || entity_free_slots() <= 10 || sparks_alive() >= TOOL_FX_SPARKS) return;
    c = element();
    s = fx_spawn(spark_tile[c], (u8)(spark_pal[c] | BANK1),
                 FIX8_TO_INT(e->x), FIX8_TO_INT(e->y), 8);
    if (s == 0xFF) return;
    entities[s].ai_data[5] = TOOL_FX_TAG;
    entities[s].ai_data[6] = PROJ_AUX_BEAM_TRAIL;   // drifts by vx/vy
    entities[s].vx = 0;
    entities[s].vy = spark_rise[c];
    ++tool_fx_trails;
}

// The burst must be seen. A max-Will tool sheds plain gold impact stars on
// its own line, and the 10-per-line cap shows plain FX round robin, so the
// burst clears the short gold stars on its rows first. And when a blast
// has filled the entity table, it takes the gold star, trail spark or (out
// of a boss arena, where a telegraph may be an FX) any plain spark with 10
// frames or fewer to live and no owner's mark (the hero's status badge keeps
// its slot), whichever has the least life left.
static void burst_at(u8 pal, i16 x, i16 y) {
    u8 i, best = 0xFF, left = 0xFF;
    i16 dy;
    entity_t *f = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++f) {
        // Only the short gold hit and trail sparks (life <= 8): never a
        // boss telegraph (Briar's are palette 5) or a Riftwild hint (24).
        if (!(f->flags & EF_ACTIVE) || f->type != ENT_FX
            || f->sprite_tile != SPR_FX_IMPACT || f->palette != GOLD
            || f->state_timer > 8) continue;
        dy = FIX8_TO_INT(f->y) - y;
        if (dy > -8 && dy < 8) entity_kill(i);
    }
    if (fx_spawn(SPR_FX_IMPACT, pal, x, y, 10) != 0xFF) return;
    f = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++f)
        if ((f->flags & EF_ACTIVE) && f->type == ENT_FX
            && (f->ai_data[5] == TOOL_FX_TAG
                || (f->sprite_tile == SPR_FX_IMPACT && f->palette == GOLD)
                || (!procgen_current_room_is_boss && f->state_timer <= 10
                    && !f->ai_data[5] && !f->ai_data[6]))   // plain, unowned
            && f->state_timer < left) {
            left = f->state_timer;
            best = i;
        }
    if (best == 0xFF) return;
    f = &entities[best];
    f->x = FIX8(x);
    f->y = FIX8(y);
    f->sprite_tile = SPR_FX_IMPACT;
    f->palette = pal;
    f->state_timer = 10;
    f->ai_data[5] = f->ai_data[6] = 0;
    f->vx = f->vy = 0;
}

void tool_fx_proc(u8 j, u8 kind, u8 queued) BANKED {
    entity_t *t = &entities[j];
    i16 x = FIX8_TO_INT(t->x) + 4, y = FIX8_TO_INT(t->y);
    burst_at(spark_pal[element()], x, y + 2);
    if (queued) {
        status_effect(kind, 0, x, y);
        sfx_play(SFX_WEAK);
    }
    ++tool_fx_bursts;
}
