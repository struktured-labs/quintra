#pragma bank 46   /* pinned: with the sanctum's painter (hexa_bg.c) */
// Hexa Dragmar's tells (#1765). See hexa_tell.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_arena.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_doom.h"
#include "game/room.h"
#include "render/hexa_bg.h"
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
    lit_t = 0;
    hud_show_word(hexa_heart_open ? NW_HEART : NW_BROOD);
    if (!hexa_heart_open) return;
    beat_t = 0;
    fx_spawn(SPR_FX_IMPACT, 3, HEXA31_HEART_X - 12, HEXA31_HEART_Y - 12, 20);
    fx_spawn(SPR_FX_IMPACT, 3, HEXA31_HEART_X + 4, HEXA31_HEART_Y - 12, 20);
    fx_spawn(SPR_FX_IMPACT, 3, HEXA31_HEART_X - 12, HEXA31_HEART_Y + 4, 20);
    fx_spawn(SPR_FX_IMPACT, 3, HEXA31_HEART_X + 4, HEXA31_HEART_Y + 4, 20);
}

void hexa_tell_tick(void) BANKED {
    if (word_t && !--word_t) hud_show_word(NW_BROOD);
    if (rest_t) --rest_t;
    if (lit_t && !--lit_t) hexa_bg_set_phase(hexa_phase, 0);
    if (!hexa_heart_open) return;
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
    if (!(beat_t & 15)) (void)boss_arena_cue(HEXA31_HEART_X, HEXA31_HEART_Y, 40, 0);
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
            if (meets(shot, head_x[k], head_y[k], 14)) break;
        if (k == 5) return;
    }
    rest_t = HEXA_CLINK_REST;
    sfx_play(SFX_BLOCK);
    fx_spawn(SPR_FX_IMPACT, 2, shot->x, shot->y, 6);
    if (hexa_clinks < 255) hexa_clinks++;
}

// The arena's down arrow (OBJ bank 0), bobbing two pixels, in OBJ 7's solid
// golds (enemy_hexa.c tele_obj); the edge arrows, dark with a white rim, are
// for what is off screen.
static u8 marker(u8 oam, i16 wx, i16 wy) {
    i16 x = wx - room_camera_x + 8, y = wy - room_camera_y + 16;
    if (entity_anim_counter & 8) y -= 2;
    if (x < 1 || x > 167 || y < 9 || y > ROOM_VIEW_H_PX + 8) return oam;
    set_sprite_tile(oam, ARENA_CUE_TILE);
    set_sprite_prop(oam, 7);
    move_sprite(oam, (u8)x, (u8)y);
    return (u8)(oam + 1);
}

u8 hexa_tell_draw(u8 oam) BANKED {
    u8 k;
    if (hexa_lane_hp)                     // #1586: the head to fell
        oam = marker(oam, (i16)head_x[hexa_spotlight_limb] - 4,
                     (i16)head_y[hexa_spotlight_limb] - 28);
    if (hexa_heart_open)
        return marker(oam, HEXA31_HEART_X - 4, HEXA31_HEART_Y - 24);
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        const entity_t *b;
        if (hexa_brood_slot[k] == 0xFF) continue;
        b = &entities[hexa_brood_slot[k]];
        if (!(b->flags & EF_ON_SCREEN)) continue;
        if ((u8)((u8)b->y - room_camera_y) < 12) {
            // At the top of the view there is no room above: from below.
            u8 at = oam;
            oam = marker(oam, (i16)b->x + 4, (i16)b->y + 13);
            if (oam != at) set_sprite_prop(at, 7 | S_FLIPY);
        } else oam = marker(oam, (i16)b->x + 4, (i16)b->y - 11);
    }
    return oam;
}
