#pragma bank 43   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Huge Hydra (#1306 part B): the stage-7 Colossus as a coil of BG tiles
// under the north wall with three sprite heads on sprite necks. The core
// entity owns HP, the bar, the acts and the volleys; it is pinned at the
// coil's heart and never drawn. One head strikes at a time; a head withers
// at each of the first two act changes and the last one rages.
// Spec: docs/superpowers/specs/2026-12-15-huge-hydra.md
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/entity.h"
#include "game/hydra_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "generated/stages.h"

#define HH_OBJ_TILE  40          // bank-1 OBJ: the retired 48x32 Hydra's cells
#define HH_NECK_TILE (HH_OBJ_TILE + 8)
#define HH_ROOT_Y    ((u8)(HH_PX_Y + HH_PX_H - 8))
#define HH_BITE_MAX  104         // the lowest a head reaches (its top, px)

// Neck roots (the top segment's top-left) and head rests (16x16 top-left).
// The rests sit at three heights so no more than two heads share a line.
// The coil narrows to x 23..72 on the root rows (y 32..39), so the side
// roots sit at 24 and 64, 20 px either side of the middle one: each neck
// grows out of the body (#1330; they were at 8 and 80, beside it).
static const u8 root_x[3] = {
    (u8)(HH_PX_X + 24), (u8)(HH_PX_X + 44), (u8)(HH_PX_X + 64) };
// A striking head's reach, from its root. #1330 moved the side roots in by
// 16 px and kept each window where it was (roots 8 and 80, -44..+36), so
// the heads strike exactly as far as before.
static const i8 reach_lo[3] = { -60, -44, -28 };
static const i8 reach_hi[3] = {  20,  36,  52 };
static const u8 rest_y[3] = {
    (u8)(HH_ROOT_Y + 20), (u8)(HH_ROOT_Y + 36), (u8)(HH_ROOT_Y + 26) };

static void put_tile(u8 x, u8 y, u8 t, u8 a) {
    set_bkg_tiles(x, y, 1, 1, &t);
    VBK_REG = 1;
    set_bkg_tiles(x, y, 1, 1, &a);
    VBK_REG = 0;
}

static void pin_core(entity_t *core) {
    core->x = (ppos_t)HH_CORE_X;
    core->y = (ppos_t)HH_CORE_Y;
}

void hydra_huge_spawn(entity_t *core) BANKED {
    u8 i;
    pin_core(core);
    for (i = 0; i < 3; ++i) {
        u8 *h = hh_head(i);
        h[HH_HX] = (u8)(root_x[i] - 4);
        h[HH_HY] = rest_y[i];
        h[HH_HS] = HH_IDLE;
        h[HH_HT] = (u8)(70 + i * 40);       // left, middle, right in turn
    }
    gh_glow = 0;
    gh_fists_loaded = 0;
}

// The coil's palette (BG 5 and 6): colour 0 is the arena floor's main
// shade, 1..3 the Bloodmoon Colossus ramp its heads wear.
static void load_palette(void) {
    u16 body[4];
    const u16 *pal = boss_stage_pal[HYDRA_SKIN];
    u8 i;
    body[0] = boss_arena_floor_palette[2];
    for (i = 1; i < 4; ++i) body[i] = pal[i];
    palette_bg_load(5, body);
    palette_bg_load(6, body);
}

void hydra_huge_stamp(void) BANKED {
    const u8 *src = hh_body_tiles;
    u8 x, y, i, t = hh_body_count;
    gh_box_x = HH_X0;
    gh_box_y = HH_Y0;
    gh_box_w = HH_W;
    gh_box_h = HH_H;
    // Same id order as the Golem: 40..54, 9..20, 55..63.
    VBK_REG = 1;
    set_bkg_data(40, t < 15 ? t : 15, src);
    if (t > 15) {
        src += 15 * 16;
        t -= 15;
        set_bkg_data(9, t < 12 ? t : 12, src);
        if (t > 12) set_bkg_data(55, (u8)(t - 12), src + 12 * 16);
    }
    VBK_REG = 0;
    load_palette();
    for (y = 0; y < HH_H; ++y)
        for (x = 0; x < HH_W; ++x) {
            i = (u8)(y * HH_W + x);
            if (!hh_body_map[i]) continue;
            put_tile((u8)(HH_X0 + x), (u8)(HH_Y0 + y), hh_body_map[i], hh_body_attr[i]);
        }
}

static u8 toward(u8 v, u8 target, u8 s) {
    if (v < target) return (u8)(target - v <= s ? target : v + s);
    if (v > target) return (u8)(v - target <= s ? target : v - s);
    return v;
}

static u8 busy_head(void) {
    u8 i, s;
    for (i = 0; i < 3; ++i) {
        s = hh_head(i)[HH_HS];
        if (s != HH_IDLE && s != HH_DEAD) return 1;
    }
    return 0;
}

// The head's x over the hero, kept within reach of its own neck.
static u8 aim_x(u8 i) {
    i16 x = (i16)player.x, lo = (i16)root_x[i] + reach_lo[i],
        hi = (i16)root_x[i] + reach_hi[i];
    if (x < lo) x = lo;
    if (x > hi) x = hi;
    if (x < 8) x = 8;
    return (u8)x;
}

static u8 aim_y(u8 i) {
    i16 y = (i16)player.y - 2;
    if (y < (i16)rest_y[i]) y = rest_y[i];
    if (y > HH_BITE_MAX) y = HH_BITE_MAX;
    return (u8)y;
}

static void wither(u8 i) {
    u8 *h = hh_head(i);
    if (h[HH_HS] == HH_DEAD) return;
    h[HH_HS] = HH_DEAD;
    room_shake(2, 16);
    sfx_play(SFX_DEATH);
}

static void head_tick(u8 i, u8 busy) {
    u8 *h = hh_head(i);
    u8 rage = (u8)(boss_act >= 3);
    switch (h[HH_HS]) {
    case HH_IDLE: {
        // A slow sway around the rest while it waits its turn.
        u8 c = (u8)(gh_glow + i * 21);
        u8 tri = (c & 32) ? (u8)(7 - ((c >> 2) & 7)) : (u8)((c >> 2) & 7);
        h[HH_HX] = (u8)(root_x[i] - 7 + tri);
        h[HH_HY] = toward(h[HH_HY], rest_y[i], 1);
        if (h[HH_HT] > 1) { --h[HH_HT]; return; }
        if (busy || busy_head()) return;
        h[HH_HS] = HH_AIM;
        // A side head rests 16 px further in than before #1330: 8 more
        // frames of aim (at the same 2 px a frame) carry it as far out as
        // it reached from the old rest. The tell is still the last 10.
        h[HH_HT] = (u8)((rage ? 22 : 32) + (i == 1 ? 0 : 8));
        sfx_play(SFX_TICK);
        return;
    }
    case HH_AIM:
        // Drift over the hero; the last 10 frames hold still (the tell).
        if (h[HH_HT] > 10) h[HH_HX] = toward(h[HH_HX], aim_x(i), 2);
        if (--h[HH_HT]) return;
        h[HH_HS] = HH_LUNGE;
        h[HH_HT] = aim_y(i);                // the strike's depth
        return;
    case HH_LUNGE:
        h[HH_HY] = toward(h[HH_HY], h[HH_HT], 5);
        if (h[HH_HY] != h[HH_HT]) return;
        h[HH_HS] = HH_BITE;
        h[HH_HT] = 10;
        room_shake(1, 4);
        return;
    case HH_BITE:
        if (--h[HH_HT]) return;
        h[HH_HS] = HH_BACK;
        return;
    case HH_BACK:
        // Home on both axes before idling: idle sets x outright, so a head
        // still out to the side would jump there in one frame (#1330). A side
        // head comes back 3 px a frame, its strike reaching up to 56 px out.
        h[HH_HY] = toward(h[HH_HY], rest_y[i], 2);
        h[HH_HX] = toward(h[HH_HX], (u8)(root_x[i] - 4), (u8)(i == 1 ? 2 : 3));
        if (h[HH_HY] != rest_y[i] || h[HH_HX] != (u8)(root_x[i] - 4)) return;
        h[HH_HS] = HH_IDLE;
        h[HH_HT] = rage ? 24 : 70;
        return;
    }
}

void hydra_huge_tick(entity_t *core, u8 busy) BANKED {
    pin_core(core);
    // A stage identity reload puts other art in these OBJ cells: the head
    // tiles go up on the first tick and every 64 ticks after (as the Golem).
    if (!gh_fists_loaded || !(gh_glow & 63)) {
        VBK_REG = 1;
        set_sprite_data(HH_OBJ_TILE, 9, hh_obj_tiles);
        VBK_REG = 0;
        gh_fists_loaded = 1;
    }
    // The arena's fades restore the stage palettes over BG 5 and 6; the
    // Golem's glow re-asserts its own every 8 ticks, and so does the coil.
    if (!(++gh_glow & 7)) load_palette();
    // Acts II and III each take a head: the left, then the right. The
    // middle one rages through Act IV.
    if (boss_act >= 1) wither(0);
    if (boss_act >= 2) wither(2);
    head_tick(0, busy);
    head_tick(1, busy);
    head_tick(2, busy);
}

u8 hydra_huge_shot(const entity_t *shot) BANKED {
    u8 i;
    const u8 *h;
    i16 sx = shot->x, sy = shot->y;
    u8 sw = (u8)(shot->hitbox >> 4), sh = (u8)(shot->hitbox & 15);
    for (i = 0; i < 3; ++i) {
        h = hh_head(i);
        if (h[HH_HS] == HH_DEAD) continue;
        // A generous 24x24 box round the 16x16 head, which sways.
        if (sx + sw > (i16)h[HH_HX] - 4 && sx < (i16)h[HH_HX] + 20
            && sy + sh > (i16)h[HH_HY] - 4 && sy < (i16)h[HH_HY] + 20) return 1;
    }
    return 0;
}

u8 hydra_huge_contact(void) BANKED {
    u8 i, s;
    const u8 *h;
    for (i = 0; i < 3; ++i) {
        h = hh_head(i);
        s = h[HH_HS];
        if (s != HH_LUNGE && s != HH_BITE) continue;
        if (player.x + 13 > h[HH_HX] + 2 && player.x + 3 < h[HH_HX] + 14
            && player.y + 15 > h[HH_HY] + 4 && player.y + 9 < h[HH_HY] + 14) return 1;
    }
    return 0;
}

static u8 put_obj(u8 oam, u8 tile, u8 prop, i16 x, i16 y) {
    if (x <= -8 || x >= 168 || y <= 0 || y >= 160) {
        hide_sprite(oam);
    } else {
        set_sprite_tile(oam, tile);
        set_sprite_prop(oam, prop);
        move_sprite(oam, (u8)x, (u8)y);
    }
    return (u8)(oam + 1);
}

// Per living head: 3 neck segments from its root to the head, then the
// 16x16 head. 7 OBJ a head, 21 at most: with 4 segments (24 OBJ) 8.3% of
// hostile shot-frames went undrawn under the OBJ cap (#1306).
u8 hydra_huge_draw(u8 oam) BANKED {
    entity_t *e = &entities[large_boss_index];
    u8 i, k, tile, prop = (u8)(e->palette | 8);
    const u8 *h;
    i16 ox = 8 - (i16)room_camera_x, oy = 16 - (i16)room_camera_y;
    i16 rx, ry, dx, dy, hx, hy;
    large_boss_oam_base = 255;
    // The hit-flash / volley-tell counter counts down in the boss draw (the
    // tell in enemy_ai.c re-arms only at 0); odd counts blink white, as the
    // sprite Colossi do.
    if (e->ai_data[7]) { --e->ai_data[7]; if (e->ai_data[7] & 1) prop = 8; }
    for (i = 0; i < 3; ++i) {
        h = hh_head(i);
        if (h[HH_HS] == HH_DEAD) continue;
        hx = h[HH_HX];
        hy = h[HH_HY];
        rx = root_x[i];
        ry = HH_ROOT_Y;
        dx = hx + 4 - rx;
        dy = hy - 4 - ry;
        // At 0, 3/8 and 3/4 of the way to the head.
        for (k = 0; k < 3; ++k) {
            i16 sx = rx, sy = ry;
            if (k == 1) { sx += (dx >> 2) + (dx >> 3); sy += (dy >> 2) + (dy >> 3); }
            else if (k == 2) { sx += dx - (dx >> 2); sy += dy - (dy >> 2); }
            oam = put_obj(oam, HH_NECK_TILE, prop, sx + ox, sy + oy);
        }
        tile = (h[HH_HS] == HH_LUNGE || h[HH_HS] == HH_BITE)
            ? HH_OBJ_TILE + 4 : HH_OBJ_TILE;
        oam = put_obj(oam, tile, prop, hx + ox, hy + oy);
        oam = put_obj(oam, (u8)(tile + 1), prop, hx + 8 + ox, hy + oy);
        oam = put_obj(oam, (u8)(tile + 2), prop, hx + ox, hy + 8 + oy);
        oam = put_obj(oam, (u8)(tile + 3), prop, hx + 8 + ox, hy + 8 + oy);
    }
    return oam;
}
