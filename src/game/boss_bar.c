#pragma bank 32
// Overlay (mini)boss HP bar (#314, #569): an 8-bit pip meter on the
// playfield. A boss emblem, then six gem pips that empty a half at a time
// (12 steps), so a long boss segment (#277: 60 HP) still visibly drains.
// It is the only enemy meter (#556), and only (mini)bosses get it (#569):
// regular monsters never show a bar, for every class.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_bar.h"
#include "game/entity.h"
#include "render/boss_bar_art.h"

u8 boss_bar_on;
u8 boss_bar_hp;
u8 boss_bar_oam = 0xFF;
static u8 bar_max;

// The emblem and five pip-pair tiles (boss_bar_art.h, GPT Image 2 art via
// sprite-eval), uploaded each time the bar appears: bank-1 OBJ 245..250.
// The odd shot art (odd_art.c) shares those slots and is reloaded on room
// entry, so room_enter's resume path hides the bar to force a re-upload.
// VBK is set and restored inside one critical section, so a VBlank can
// never land the art in bank 0 (#556).
static void load_tiles(void) {
    CRITICAL {
        VBK_REG = 1;
        set_sprite_data(BOSS_BAR_TILE, BOSS_BAR_ART_TILES, boss_bar_art);
        // The VBlank handler writes bank-0 maps; restore before it can run.
        VBK_REG = 0;
    }
}

static void show(u8 cur, u8 max) {
    u8 fill;
    if (!max) max = boss_bar_on ? bar_max : cur;
    if (max < cur) max = cur;
    // Max is part of the key: Corvin's sight can move to another body that
    // happens to share the old one's HP.
    if (boss_bar_on && cur == boss_bar_hp && max == bar_max) return;
    if (!boss_bar_on) load_tiles();
    boss_bar_hp = cur;
    bar_max = max;
    // Ceil keeps a live body at half a pip or more, so 0 still means hidden.
    fill = (u8)(((u16)cur * BOSS_BAR_STEPS + max - 1u) / max);
    boss_bar_on = fill;
}

void boss_bar_track(u8 idx, u8 max) BANKED {
    if (idx == 0xFF || !entities[idx].hp) {
        boss_bar_on = 0;
        return;
    }
    show(entities[idx].hp, max);
}

u8 boss_bar_draw(u8 oam) BANKED {
    OAM_item_t *it;
    u8 k, fill = boss_bar_on;
    if ((u8)(oam + 4) > entity_oam_cap) {
        boss_bar_oam = 0xFF;
        return oam;
    }
    boss_bar_oam = oam;
    it = &shadow_OAM[oam];
    // Cell 0 is the emblem; cells 1..3 hold two pips (four half steps) each,
    // filled left to right. Pair tile 1 + (4 - s) shows s half steps.
    for (k = 0; k < 4; ++k, ++it) {
        u8 t = BOSS_BAR_TILE;
        if (k) {
            u8 s = fill > 4 ? 4 : fill;
            fill = (u8)(fill - s);
            t = (u8)(BOSS_BAR_TILE + 5 - s);
        }
        it->y = BOSS_BAR_OAM_Y;
        it->x = (u8)(BOSS_BAR_OAM_X + (k << 3));
        it->tile = t;
        it->prop = BOSS_BAR_PROP;
    }
    return (u8)(oam + 4);
}
