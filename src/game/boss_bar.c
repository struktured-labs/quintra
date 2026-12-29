#pragma bank 32
// Overlay (mini)boss HP bar (#314, #569): an 8-bit pip meter on the
// playfield. A boss emblem, then six gem pips that empty a half at a time
// (12 steps), so a long boss segment (#277: 60 HP) still visibly drains.
// It is the only enemy meter (#556), and only (mini)bosses get it (#569):
// regular monsters never show a bar, for every class.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_bar.h"
#include "game/boss_flash.h"
#include "game/duel.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "render/boss_bar_art.h"

u8 boss_bar_on;
u8 boss_bar_hp;
u8 boss_bar_oam = 0xFF;
u8 boss_bar_y = BOSS_BAR_OAM_Y;
static u8 bar_max;
u8 boss_bar_prop = BOSS_BAR_PROP;
static u8 jolt;
static u8 seen_i = 0xFF, seen_hp;     // #1738: the body polled last frame

// #1657: a hit that lands jolts the bar down 2 px and back, twice.
void boss_bar_jolt_start(void) BANKED {
    jolt = 8;
}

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
    u8 hp;
    // Solmar's hearts are on the top wall (duel.c).
    if (idx == 0xFF || duel_on || !(hp = entities[idx].hp)) {
        boss_bar_on = 0;
        seen_i = 0xFF;
        if (boss_flash_t) boss_flash_off();
        return;
    }
    // #1738: a Colossus that lost HP since the last frame flashes, whatever
    // took it. A shot its armour turned, or a hit cut to 0, took none.
    if (hp < seen_hp && idx == seen_i && ENEMY_IS_COLOSSUS(&entities[idx]))
        boss_flash_start(idx);
    seen_i = idx;
    seen_hp = hp;
    if (boss_flash_t | boss_flash_rest) boss_flash_tick();
    // #1657: settle a hit's jolt, only while a (mini)boss is tracked: this
    // runs every room frame, and a busy Fold Star room has no cycles to
    // spare (test_fold_bloom_busy lost a loop in 180 even to an idle test).
    if (jolt) {
        --jolt;
        boss_bar_y = (jolt & 2) ? (u8)(BOSS_BAR_OAM_Y + 2) : BOSS_BAR_OAM_Y;
    }
    // Harkstone can override this frame's colour in large_boss_draw.
    boss_bar_prop = BOSS_BAR_PROP;
    show(entities[idx].hp, max);
}

// Cell 0 is the emblem; cells 1..3 hold two pips (four half steps) each,
// filled left to right. Pair tile 1 + (4 - s) shows s half steps.
// #1166: SM83 (oam at SP+6 in the banked frame): the C loop cost ~2.5k
// clocks every arena pass. shadow_OAM is page aligned (oam_cap.c).
typedef char boss_bar_draw_layout[(BOSS_BAR_OAM_X + 24 < 256
    && BOSS_BAR_TILE + 5 < 256) ? 1 : -1];
u8 boss_bar_draw(u8 oam) BANKED __naked {
    (void)oam;
    __asm
    ldhl sp, #6
    ld  c, (hl)                     ; oam
    ld  a, c
    add a, #4
    ld  b, a
    ld  a, (_entity_oam_cap)
    cp  a, b
    jr  nc, 00201$                  ; oam + 4 <= entity_oam_cap
    ld  a, #0xFF
    ld  (_boss_bar_oam), a
    ld  a, c
    ret
00201$:
    ld  a, c
    ld  (_boss_bar_oam), a
    add a, a
    add a, a
    ld  l, a
    ld  h, #>_shadow_OAM
    ld  a, (_boss_bar_on)
    ld  b, a                        ; fill
    ld  a, (_boss_bar_y)            ; #1657: the jolt on a hit
    ld  (hl), a                     ; the emblem
    inc l
    ld  (hl), #BOSS_BAR_OAM_X
    inc l
    ld  (hl), #BOSS_BAR_TILE
    inc l
    ld  a, (_boss_bar_prop)
    ld  (hl), a
    inc l
    ld  d, #(BOSS_BAR_OAM_X + 8)
    ld  e, #3
00202$:                             ; a pip pair
    ld  a, b
    cp  a, #4
    jr  c, 00203$
    ld  a, #4
00203$:
    ld  c, a                        ; s = min(fill, 4)
    ld  a, b
    sub a, c
    ld  b, a                        ; fill -= s
    ld  a, (_boss_bar_y)
    ld  (hl), a
    inc l
    ld  (hl), d
    inc l
    ld  a, #(BOSS_BAR_TILE + 5)
    sub a, c
    ld  (hl), a
    inc l
    ld  a, (_boss_bar_prop)
    ld  (hl), a
    inc l
    ld  a, d
    add a, #8
    ld  d, a
    dec e
    jr  nz, 00202$
    ldhl sp, #6
    ld  a, (hl)
    add a, #4
    ret
    __endasm;
}
