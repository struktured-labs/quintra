#pragma bank 38

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/will.h"
#include "render/tiles.h"
#include "game/tool_fx.h"
#include "game/tool_rider.h"

// Outbound frames at 3 px/tick for will_b_tier 0..3: 84 / 108 / 132 / 168 px.
static const u8 boom_outbound[4] = {28, 36, 44, 56};

static u8 owned(void) {
    return PLAYER_HAS_KEY(ITEM_ID_BOOMERANG) ? 1 : 0;
}

static u8 fetches(u8 kind) {
    return kind == PICKUP_HEART_HALF || kind == PICKUP_COIN_1
        || kind == PICKUP_COIN_5 || kind == PICKUP_ITEM
        || kind == PICKUP_MP || kind == PICKUP_SURGE;
}

u8 projectile_throw_boomerang(u8 dir) BANKED {
    u8 i, tier;
    entity_t *e;
    if (!owned()) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if ((entities[i].flags & EF_ACTIVE)
            && entities[i].type == ENT_PROJECTILE
            && entities[i].ai_data[6] == PROJ_AUX_BOOMERANG) return 1;
    }
    i = entity_spawn(ENT_PROJECTILE);
    if (i == 0xFF) return 0;
    e = &entities[i];
    dir &= 7;
    tier = will_b_tier();
    e->flags |= EF_PLAYER_PROJ;
    e->x = FIX8((i16)player.x + 4);
    e->y = FIX8((i16)player.y + 4);
    e->vx = (i8)(dir8_dx[dir] * 3);
    e->vy = (i8)(dir8_dy[dir] * 3);
    e->sprite_tile = SPR_ITEM_BOOMERANG;
    e->palette = TOOL_HERO_PROP;     // #2052: the hero's colours
    e->hp = 255;
    tool_rider_throw();
    e->state_timer = 180;
    // Wider sweep at higher Will; range still follows boom_outbound.
    {
        static const u8 boom_box[4] = {0x77, 0x88, 0x99, 0xAA};
        e->hitbox = boom_box[tier];
    }
    e->ai_data[0] = boom_outbound[tier];
    e->ai_data[1] = tier;
    e->ai_data[2] = 1;
    e->ai_data[6] = PROJ_AUX_BOOMERANG;
    if (tier >= 3) {
        player.will_charge = 0;
        player.will_level = 0;
    }
    sfx_play_boomerang(0);
    return 1;
}

void projectile_update_boomerang(entity_t *e, u8 idx) BANKED {
    u8 i;
    i16 dx, dy;
    if (!e->state && e->ai_data[0] && --e->ai_data[0] == 0)
        e->state = 1;
    if (e->state) {
        dx = (i16)player.x + 4 - FIX8_TO_INT(e->x);
        dy = (i16)player.y + 4 - FIX8_TO_INT(e->y);
        if (dx >= -6 && dx <= 6 && dy >= -6 && dy <= 6) {
            entity_kill(idx);
            fx_spawn(SPR_FX_IMPACT, 6,
                (i16)player.x + 4, (i16)player.y + 4, 6);
            sfx_play_boomerang(1);
            return;
        }
        e->vx = dx > 4 ? 4 : dx < -4 ? -4 : (i8)dx;
        e->vy = dy > 4 ? 4 : dy < -4 ? -4 : (i8)dy;
    }
    e->ai_data[7]++;
    tool_fx_trail(e);   // #2059: the hero's element
    // Mid and max Will leave a short afterimage trail (existing impact FX).
    if (e->ai_data[1] && (e->ai_data[7] & (u8)(4 - e->ai_data[1])) == 0)
        fx_spawn(SPR_FX_IMPACT, 6,
            FIX8_TO_INT(e->x), FIX8_TO_INT(e->y), (u8)(3 + e->ai_data[1]));
    switch ((e->ai_data[7] >> 1) & 3) {
        case 1: e->ai_data[4] = PROJ_VIS_FLIP_X; break;
        case 2: e->ai_data[4] = PROJ_VIS_FLIP_X | PROJ_VIS_FLIP_Y; break;
        case 3: e->ai_data[4] = PROJ_VIS_FLIP_Y; break;
        default: e->ai_data[4] = 0; break;
    }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *loot = &entities[i];
        if (!(loot->flags & EF_ACTIVE) || loot->type != ENT_PICKUP
            || !fetches(loot->ai_data[0]) || !aabb_overlap_ee(e, loot))
            continue;
        loot->x = FIX8((i16)player.x + 4);
        loot->y = FIX8((i16)player.y + 4);
    }
}
