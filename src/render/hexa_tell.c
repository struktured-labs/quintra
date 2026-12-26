#pragma bank 46   /* pinned: with the sanctum's painter (hexa_bg.c) */
// Hexa Dragmar's tells (#1765). See hexa_tell.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_arena.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_heads.h"
#include "game/room.h"
#include "render/hexa_bg.h"
#include "render/hexa_open.h"
#include "render/hexa_sanctum_art.h"
#include "render/hexa_tell.h"
#include "render/hud.h"
#include "render/tiles.h"

u8 hexa_clinks, hexa_beats;
static u8 lit_t;                 // ticks of the flicker left
static u8 beat_t;                // the open heart's clock
static u8 rest_t;                // to the next clink
static u8 word_t;                // the opening word waits for the HUD

static const u8 head_x[6] = HEXA31_LIMB_X;
static const u8 head_y[6] = HEXA31_LIMB_Y;

// What can be hurt now: the open head (#1818), hanging a cell low, or the heart.
u8 hexa_aim_x, hexa_aim_y;
#define tx hexa_aim_x
#define ty hexa_aim_y
static u8 aim(void) {
    if (hexa_head_open != HEXA_NO_HEAD) {
        tx = head_x[hexa_head_open];
        ty = (u8)(head_y[hexa_head_open] + 6);
        return 1;
    }
    tx = HEXA31_HEART_X;
    ty = HEXA31_HEART_Y;
    return hexa_heart_open;
}

void hexa_tell_reset(void) BANKED {
    lit_t = beat_t = rest_t = hexa_clinks = hexa_beats = 0;
    word_t = 50;
}

// A low drum on the noise channel: the heart, not the music.
static void thump(u8 loud) {
    sfx_claim_channels(0, 9);
    NR41_REG = 0x20;
    NR42_REG = loud ? 0xD1 : 0x91;
    NR43_REG = 0x66;
    NR44_REG = 0x80;
}

void hexa_tell_fell(void) BANKED {
    if (hexa_heart_open) return;
    lit_t = 12;
    hexa_bg_heart_lit(1);
    sfx_play(SFX_WEAK);
}

void hexa_tell_phase(void) BANKED {
    u8 open = aim(), k;
    lit_t = 0;
    hud_show_word(!open ? NW_BROOD : hexa_heart_open ? NW_HEART : NW_HEAD);
    if (!open) return;
    beat_t = 0;
    for (k = 0; k < 4; ++k)
        fx_spawn(SPR_FX_IMPACT, 3, (i16)tx + ((k & 1) ? 4 : -12),
                 (i16)ty + ((k & 2) ? 4 : -12), 20);
}

void hexa_tell_tick(void) BANKED {
    u8 k;
    if (word_t && !--word_t) hud_show_word(NW_BROOD);
    if (rest_t) --rest_t;
    k = aim();                     // once a tick, for hexa_tell_draw too
    if (lit_t && !--lit_t && !k) hexa_bg_set_phase(hexa_phase, 0);
    if (!k || (!hexa_heart_open && !hexa_open_ready)) return;
    // Lub-dub: two white-hot beats, the second softer, then a rest.
    if (beat_t == 0 || beat_t == 12) {
        hexa_bg_heart_lit(2);
        thump(beat_t == 0);
        if (hexa_beats < 255) hexa_beats++;
    } else if (beat_t == 6 || beat_t == 18) {
        hexa_bg_heart_lit(1);
    }
    if (++beat_t >= HEXA_BEAT_TICKS) beat_t = 0;
    // Out of view, an arrow at the screen's edge points at it.
    if (!(beat_t & 15)) (void)boss_arena_cue(tx, ty, 40, 0);
}

static u8 meets(const entity_t *shot, u8 cx, u8 cy, u8 half) {
    i16 dx = (i16)(shot->x + 4) - cx, dy = (i16)(shot->y + 4) - cy;
    return dx > -(i16)half && dx < (i16)half && dy > -(i16)half && dy < (i16)half;
}

void hexa_tell_clink(const entity_t *shot) BANKED {
    u8 k;
    if (rest_t) return;
    if (!meets(shot, HEXA31_HEART_X, HEXA31_HEART_Y, 12)) {
        for (k = 0; k < 5; ++k)
            if (hexa_limb_state[k] != HEXA_LIMB_BROKEN && k != hexa_head_open
                && meets(shot, head_x[k], head_y[k], 14)) break;
        if (k == 5) return;
    }
    rest_t = HEXA_CLINK_REST;
    sfx_play(SFX_BLOCK);
    fx_spawn(SPR_FX_IMPACT, 2, shot->x, shot->y, 6);
    if (hexa_clinks < 255) hexa_clinks++;
}
