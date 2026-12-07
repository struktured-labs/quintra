#pragma bank 32
// Overlay (mini)boss HP bar (#314). The WINDOW HUD keeps its four-segment
// boss lane; this bar adds a 32-step reading on the playfield itself, so a
// long boss segment (#277: 60 HP, about twenty hits) still moves as it falls.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_bar.h"
#include "game/entity.h"
#include "game/enemy_def.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "content.h"

u8 boss_bar_on;
u8 boss_bar_hp;
u8 boss_bar_tiles[4];
u8 boss_bar_oam = 0xFF;

// Nine fill tiles, uploaded each time the bar appears (bank-1 OBJ 245..253
// has no other owner). Row 0/7 clear, 1/6 border (colour 3), 2..5 fill:
// colour 1 on the left f pixels, colour 2 for the drained remainder.
static void load_tiles(void) {
    u8 tile[16];
    u8 f, r;
    for (f = 0; f <= 8; ++f) {
        u8 fill = (u8)(0xFF << (8 - f));
        for (r = 0; r < 8; ++r) {
            u8 lo = 0, hi = 0;
            if (r == 1 || r == 6) lo = hi = 0xFF;
            else if (r >= 2 && r <= 5) { lo = fill; hi = (u8)~fill; }
            tile[r << 1] = lo;
            tile[(r << 1) + 1] = hi;
        }
        // The VBlank handler writes bank-0 maps; keep it out while VBK=1.
        CRITICAL {
            VBK_REG = 1;
            set_sprite_data((u8)(BOSS_BAR_TILE + f), 1, tile);
            VBK_REG = 0;
        }
    }
}

void boss_bar_track(u8 idx) BANKED {
    entity_t *e;
    u8 cur, max, fill, k;
    if (idx == 0xFF || !entities[idx].hp) {
        boss_bar_on = 0;
        return;
    }
    e = &entities[idx];
    cur = e->hp;
    if (boss_bar_on && cur == boss_bar_hp) return;
    // ai_data[6] is the max HP the boss latches on its first tick.
    max = e->ai_data[6];
    if (max < cur) max = cur;
    if (!boss_bar_on) load_tiles();
    boss_bar_hp = cur;
    fill = (u8)(((u16)cur * 32u + max - 1u) / max);
    for (k = 0; k < 4; ++k) {
        u8 f = fill > 8 ? 8 : fill;
        boss_bar_tiles[k] = (u8)(BOSS_BAR_TILE + f);
        fill = (u8)(fill - f);
    }
    boss_bar_on = 1;
}

u8 boss_bar_draw(u8 oam) BANKED {
    OAM_item_t *it;
    u8 k;
    if ((u8)(oam + 4) > entity_oam_cap) {
        boss_bar_oam = 0xFF;
        return oam;
    }
    boss_bar_oam = oam;
    it = &shadow_OAM[oam];
    for (k = 0; k < 4; ++k, ++it) {
        it->y = BOSS_BAR_OAM_Y;
        it->x = (u8)(BOSS_BAR_OAM_X + (k << 3));
        it->tile = boss_bar_tiles[k];
        it->prop = BOSS_BAR_PROP;
    }
    return (u8)(oam + 4);
}

// Corvin's raven sight (perk 3), moved out of the full room bank: with no
// boss around, the HUD boss lane reads a regular enemy's real spawn HP. The
// old content-table value ignored procgen's regular-room stage bonus, making
// a fully healthy late enemy look already chipped and delaying each bar
// segment's visible loss by several true hits. Returns 1 when it drew.
u8 boss_bar_raven(u8 idx) BANKED {
    enemy_def_t edef;
    u8 eid = entities[idx].ai_data[0];
    u8 max;
    if (eid >= N_ENEMIES) return 0;
    enemy_load_def(eid, &edef);
    max = edef.stats.hp;
    if (!max) return 0;
    if (!run_state.world_mode && run_state_dungeon_local() < 3) {
        u8 st = run_state.bosses_beaten;
        if (st > 24) st = 24;
        max = (u8)(max + 1 + (u8)(st >> 1));
    }
    // Elites carry doubled HP: double the reference too.
    if (entities[idx].flags & (EF_ELITE | EF_ALPHA))
        max = (u8)(max << 1);
    hud_redraw_boss(entities[idx].hp, max);
    return 1;
}
