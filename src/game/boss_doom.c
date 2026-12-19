#pragma bank 50   /* pinned: banks 1-31 are full, and autobank squeezes 7 and 9 */
// The Doom Strike (#1577). See boss_doom.h and
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/combat.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"

// SCRATCH_DOOM (reach_queue 614..638). A u16 queue: index bytes by hand.
#define D            SCRATCH_DOOM
#define D_STATE      (D[0])
#define D_T          (D[1])       // ticks left in the omen or the recovery
#define D_LEN        (D[2])       // this omen's length
#define D_N          (D[3])       // safe rectangles
#define D_RECT(i)    (D + 4 + ((i) << 2))   // tx, ty, w, h; 4..15
#define D_STEP       (D[16])      // 0..3: how amber the floor is now
#define D_FLASH      (D[17])      // strike flash ticks left
#define D_PAL        ((u16 *)(D + 18))      // 18..25: the floor's 4 colours
#define D_SAVED      (D[26])      // 1: D_PAL holds the room's own floor
#define D_BYTES      27           // 614..640: byte 641 is the drift lanes'

#define EASY RUN_IS_EASY()
#define AMBER_R 31u
#define AMBER_G 18u
#define AMBER_B 3u
// The safe cells borrow the crystal slot: a cool colour no Colossus arena
// floor uses, and loaded in every boss room.
#define SAFE_PAL BGPAL_CRYSTAL

static u8 hero_tx(void) { return (u8)((u8)(player.x + 8) >> 3); }
static u8 hero_ty(void) { return (u8)((u8)(player.y + 12) >> 3); }

static u8 in_rect(u8 i, u8 x, u8 y) {
    const u8 *r = D_RECT(i);
    return (u8)(x - r[0]) < r[2] && (u8)(y - r[1]) < r[3];
}

u8 boss_doom_hero_safe(void) BANKED {
    u8 i, x = hero_tx(), y = hero_ty();
    for (i = 0; i < D_N; ++i)
        if (in_rect(i, x, y)) return 1;
    return 0;
}

u8 boss_doom_live(void) BANKED { return D_STATE == DOOM_OMEN; }
u8 boss_doom_left(void) BANKED { return D_STATE == DOOM_OMEN ? D_T : 0; }

void boss_doom_reset(void) BANKED {
    u8 i;
    for (i = 0; i < D_BYTES; ++i) D[i] = 0;
}

void boss_doom_safe(u8 tx, u8 ty, u8 w, u8 h) BANKED {
    u8 *r;
    if (D_N >= DOOM_SAFE_MAX) return;
    r = D_RECT(D_N);
    r[0] = tx; r[1] = ty; r[2] = w; r[3] = h;
    D_N++;
}

// ------------------------------------------------------------ palettes

// Mix a colour toward amber by step/4.
static u16 amber(u16 c, u8 step) {
    u16 r = c & 31, g = (c >> 5) & 31, b = (c >> 10) & 31;
    u8 k = (u8)(4 - step);
    r = (u16)((r * k + AMBER_R * step) >> 2);
    g = (u16)((g * k + AMBER_G * step) >> 2);
    b = (u16)((b * k + AMBER_B * step) >> 2);
    return (u16)(r | (g << 5) | (b << 10));
}

static void floor_load(u8 step, u8 white) {
    u16 c[4];
    u8 k;
    for (k = 0; k < 4; ++k)
        c[k] = white ? 0x7FFF : step ? amber(D_PAL[k], step) : D_PAL[k];
    palette_bg_defer = 1;
    palette_bg_load(BGPAL_FLOOR, c);
    palette_bg_defer = 0;
}

static void floor_save(void) {
    u8 k;
    for (k = 0; k < 4; ++k) D_PAL[k] = palette_bg_shadow[BGPAL_FLOOR][k];
    D_SAVED = 1;
}

// The room draw (or a Will wash) relit the floor: take its colours again.
static void floor_check(void) {
    if (palette_bg_shadow[BGPAL_FLOOR][3] == amber(D_PAL[3], D_STEP)) return;
    if (D_FLASH && palette_bg_shadow[BGPAL_FLOOR][3] == 0x7FFF) return;
    floor_save();
    floor_load(D_STEP, D_FLASH != 0);
}

// ------------------------------------------------------------ safe cells

/* Direct map writes with the usual non-busy STAT wait (cinder_big.c's):
   a whole safe rectangle lands in one frame, with no wait_vbl_done each. */
static void vram_poke(u8 bank, u8 x, u8 y, u8 v) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        *p = v;
        VBK_REG = 0;
    }
}

static void cells(u8 safe) {
    u8 i, x, y, t, a;
    for (i = 0; i < D_N; ++i) {
        const u8 *r = D_RECT(i);
        for (y = 0; y < r[3]; ++y)
            for (x = 0; x < r[2]; ++x) {
                u8 cx = (u8)(r[0] + x), cy = (u8)(r[1] + y);
                room_floor_cell(cx, cy, &t, &a);
                if (safe) a = (u8)((a & 0xF8) | SAFE_PAL);
                vram_poke(0, cx, cy, t);
                vram_poke(1, cx, cy, a);
            }
    }
}

// ------------------------------------------------------------ the strike

static void strike(void) {
    // A dodge-dash in flight carries the hero through the strike.
    u8 hp = player.hp;
    if (room_dash_timer) { sfx_play(SFX_WEAK); return; }
    if (player.shield_timer) {
        // A ward takes the edge off: an ordinary 2, and the ward breaks.
        player.shield_timer = 0;
        hp = hp > 2 ? (u8)(hp - 2) : 0;
    } else {
        hp = hp > 2 ? 2 : 0;           // one heart; on one heart, the fall
    }
    // Easy never kills: a hero on one heart or less keeps what they had.
    if (EASY && !hp) hp = player.hp > 2 ? 2 : player.hp;
    player.hp = hp;                    // 0: room.c gives Phoenix its chance
    player.iframes = 60;
    g_hitstop = 6;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

static void finish(void) {
    if (D_N) cells(0);
    if (D_SAVED) floor_load(0, 0);
    D_STATE = DOOM_IDLE;
    D_N = 0;
    D_STEP = 0;
    D_FLASH = 0;
    D_SAVED = 0;
}

void boss_doom_begin(void) BANKED {
    u8 i;
    if (!procgen_current_room_is_boss) return;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_PROJECTILE && !(entities[i].flags & EF_PLAYER_PROJ))
            entity_kill(i);
    D_LEN = EASY ? (u8)(DOOM_OMEN_TICKS + (DOOM_OMEN_TICKS * 2 / 5)) : DOOM_OMEN_TICKS;
    D_T = D_LEN;
    D_STEP = 1;
    D_FLASH = 0;
    D_STATE = DOOM_OMEN;
    floor_save();
    floor_load(1, 0);
    cells(1);
    hud_show_word(NW_DOOM);
    sfx_play(SFX_TICK);
}

void boss_doom_cancel(void) BANKED {
    if (D_STATE == DOOM_IDLE && !D_SAVED) { D_N = 0; return; }
    finish();
}

void boss_doom_repaint(void) BANKED {
    if (D_STATE != DOOM_OMEN) return;
    D_SAVED = 0;
    floor_save();
    floor_load(D_STEP, 0);
    cells(1);
}

u8 boss_doom_tick(void) BANKED {
    u8 third;
    if (D_STATE == DOOM_IDLE) return DOOM_IDLE;
    if (D_STATE == DOOM_RECOVER) {
        if (D_FLASH && !--D_FLASH) floor_load(0, 0);
        if (!--D_T) finish();
        return D_STATE;
    }
    floor_check();
    third = (u8)(D_LEN / 3);
    // Three steps toward amber, a tick on each: the skull count-down.
    if (D_T == (u8)(third * 2) || D_T == third) {
        D_STEP++;
        floor_load(D_STEP, 0);
        sfx_play(SFX_TICK);
    } else if (D_T < third && !(D_T & 7)) {
        sfx_play(SFX_TICK);             // the last third ticks faster
    }
    if (--D_T) return DOOM_OMEN;
    // The strike.
    {
        u8 safe = boss_doom_hero_safe();
        if (D_N) cells(0);
        D_N = 0;
        D_FLASH = DOOM_FLASH_TICKS;
        floor_load(0, 1);
        room_shake(3, 20);
        D_STATE = DOOM_RECOVER;
        D_T = DOOM_RECOVER_TICKS;
        if (safe) return DOOM_SPARED;
        strike();
        return DOOM_STRUCK;
    }
}
