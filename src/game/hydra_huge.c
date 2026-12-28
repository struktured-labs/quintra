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
#include "game/boss_touch.h"
#include "game/bullet_kit.h"
#include "game/boss_phase.h"
#include "game/entity.h"
#include "game/hydra_bar.h"
#include "game/hydra_heads.h"
#include "game/hydra_huge.h"
#include "game/spawn_reach.h"
#include "game/player.h"
#include "game/room.h"
#include "game/magic.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "game/boss_flash.h"
#include "render/tiles.h"
#include "generated/stages.h"

#define HH_ROOT_Y    ((u8)(HH_PX_Y + HH_PX_H - 8))
// The lowest a head reaches (its top, px): the hero's lowest y (112, the
// floor above the arena's south wall) less aim_y's 2. At 104 the strip
// y 109..112 was out of every strike (#1391).
#define HH_BITE_MAX  110
// #1659: the tell, the aim's last frames with the head held still over its
// mark. It was 10, shorter than any reaction the balance model gives a
// person (15 skilled, 21 average), so a bite was all but unavoidable. It
// now covers an average reaction plus the ~14 frames a hero needs to walk
// out of the strike's 22 px column, with time to spare. #1823: 60 and 48; at
// 44 and Act IV's 32 a mark left 23 and 11 once an average player had reacted.
#ifndef HH_TELL
#define HH_TELL      60
#endif
#define HH_TELL_RAGE 48
// #1659: the punish window. A head that has bitten stays in the ground,
// open and harmless (only the lunge and bite hurt), before it draws back.
#ifndef HH_STUCK
#define HH_STUCK      36
#endif
#define HH_STUCK_RAGE 24
u8 hh_depth[3];                  // the strike's depth, locked as the tell starts (pilot reads it)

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
    hydra_heads_reset();
}

// The coil's palette (BG 5 and 6): colour 0 is the live floor's main
// shade, 1..3 the Bloodmoon Colossus ramp its heads wear.
static void load_palette(void) {
    u16 body[4];
    const u16 *pal = boss_stage_pal[HYDRA_SKIN];
    u8 i;
    body[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    for (i = 1; i < 4; ++i) body[i] = pal[i];
    if (hy_fury) body[1] = 0x14DE;       // furious: his hide glows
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
        if (s != HH_IDLE && s != HH_DEAD && s != HH_GAPE) return 1;
    }
    return 0;
}

// 1 when no living head's reach window comes within touch of the hero: a
// head at hx touches a hero at hx-10..hx+10. #1391: the arena's sides (and,
// once heads wither, most of both flanks) were out of every strike, and the
// volleys spray down and out from the heart, so a hero parked there was
// never hurt while their shots met the coil.
static u8 out_of_reach(void) {
    u8 i;
    i16 x = (i16)player.x;
    for (i = 0; i < 3; ++i) {
        if (hh_head(i)[HH_HS] == HH_DEAD) continue;
        if (x > (i16)root_x[i] + reach_lo[i] - 11
            && x < (i16)root_x[i] + reach_hi[i] + 11) return 0;
    }
    return 1;
}

// The head's x over the hero, kept within reach of its own neck, unless the
// hero is out of every living head's reach: then the striking head stretches
// to them, so no spot is safe from every strike (#1391).
static u8 aim_x(u8 i) {
    i16 x = (i16)player.x, lo = (i16)root_x[i] + reach_lo[i],
        hi = (i16)root_x[i] + reach_hi[i];
    if (!out_of_reach()) {
        if (x < lo) x = lo;
        if (x > hi) x = hi;
    }
    if (x < 8) x = 8;
    return (u8)x;
}

// A strike's depth: to the hero, down from the rest or up from it, as high
// as the coil's top. A hero above every rest was out of every strike, and
// the coil caught their shots, so neither side could hurt the other: by the
// coil's upper flanks (#1367), and at (151, 40), right of the coil's art but
// inside its 64..160 box, which #1367's "beside the coil" test used (#1391).
// So no spot is above a strike.
static u8 aim_y(void) {
    i16 y = (i16)player.y - 2;
    if (y < HH_PX_Y) y = HH_PX_Y;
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
        // #1909: a volley that waited for the last bite goes first, and no
        // head bites while another (or a stump) warns of its attack.
        if (busy || hy_wants || hy_att || busy_head()) return;
        h[HH_HS] = HH_AIM;
        // A side head rests 16 px further in than before #1330: 8 more
        // frames of aim (at the same 2 px a frame) carry it as far out as
        // it reached from the old rest. The tell is still the last 10.
        h[HH_HT] = (u8)((rage ? 22 - 10 + HH_TELL_RAGE : 32 - 10 + HH_TELL)
                        + (i == 1 ? 0 : 8));
        sfx_play(SFX_TICK);
        return;
    }
    case HH_AIM:
        // Drift over the hero; the last frames hold still (the tell).
        if (h[HH_HT] > (rage ? HH_TELL_RAGE : HH_TELL)) {
            u8 ax = aim_x(i);
            h[HH_HX] = toward(h[HH_HX], ax, 2);
            // A stretch past the windows (#1391) can be longer than the aim:
            // the tell waits until the head is over the hero.
            if (h[HH_HT] == (u8)((rage ? HH_TELL_RAGE : HH_TELL) + 1)
                && h[HH_HX] != ax && out_of_reach()) return;
        }
        // #1659: the tell marks the spot. The strike's depth is read as the
        // head stops (the tell's first frame), not as it lunges, so a step
        // away on either axis dodges.
        if (h[HH_HT] == (u8)((rage ? HH_TELL_RAGE : HH_TELL) + 1))
            hh_depth[i] = aim_y();
        if (--h[HH_HT]) return;
        h[HH_HS] = HH_LUNGE;
        h[HH_HT] = hh_depth[i];            // the strike's depth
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
        h[HH_HT] = HY_SHORT(rage ? HH_STUCK_RAGE : HH_STUCK);
        return;
    case HH_SPIT:                        // hydra_heads.c has it: rear up
        h[HH_HY] = toward(h[HH_HY], HY_REAR_Y, 2);
        return;
    case HH_GAPE:
        if (--h[HH_HT]) return;
        h[HH_HS] = HH_BACK;
        return;
    case HH_BACK:
        if (h[HH_HT]) { --h[HH_HT]; return; }      // stuck: the punish window
        // Home on both axes before idling: idle sets x outright, so a head
        // still out to the side would jump there in one frame (#1330). A side
        // head comes back 3 px a frame, its strike reaching up to 56 px out.
        h[HH_HY] = toward(h[HH_HY], rest_y[i], 2);
        h[HH_HX] = toward(h[HH_HX], (u8)(root_x[i] - 4), (u8)(i == 1 ? 2 : 3));
        if (h[HH_HY] != rest_y[i] || h[HH_HX] != (u8)(root_x[i] - 4)) return;
        h[HH_HS] = HH_IDLE;
        // #1823: was 24 and 70, then 36 and 100; the length knob. #1909: two
        // thirds of his health went while a head bit, now his heads shoot more.
        h[HH_HT] = rage ? 130 : 250;
        return;
    }
}

void hydra_huge_tick(entity_t *core, u8 busy) BANKED {
    pin_core(core);
    hydra_fury_tick(core->hp);
    // A stage identity reload puts other art in these OBJ cells: the head
    // tiles go up on the first tick and every 64 ticks after (as the Golem).
    // #1909: 28 tiles, a quarter a tick.
    if (!gh_fists_loaded || !(gh_glow & 60)) {
        hydra_heads_art(gh_fists_loaded ? (u8)(gh_glow & 3) : 4);
        VBK_REG = 1;
        set_sprite_data(HY_TILE_NECK, 1, hh_obj_tiles + 128);
        VBK_REG = 0;
        gh_fists_loaded = 1;
    }
    // The arena's fades restore the stage palettes over BG 5 and 6; the
    // Golem's glow re-asserts its own every 8 ticks, and so does the coil.
    if (!(++gh_glow & 7) && !boss_flash_t) load_palette();
    // Acts II and III each take a head: the left, then the right. The
    // middle one rages through Act IV.
    if (boss_act >= 1) wither(0);
    if (boss_act >= 2) wither(2);
    // #1584: Bloodtide's omen holds every head (no new strike).
    if (hydra_bar_tick(core)) busy = 1;
    head_tick(0, busy);
    head_tick(1, busy);
    head_tick(2, busy);
    if (!busy) hydra_heads_tick();
}

// 1 when the world box [x0, x1) x [y0, y1) covers a coil cell (#1352):
// the coil is a body, not scenery. At most a 3x3 cell walk for a shot.
static u8 coil_box(i16 x0, i16 y0, i16 x1, i16 y1) {
    i16 cx0, cy0, cx1, cy1, x;
    if (x1 <= HH_PX_X || x0 >= HH_PX_X + HH_PX_W
        || y1 <= HH_PX_Y || y0 >= HH_PX_Y + HH_PX_H) return 0;
    cx0 = x0 <= HH_PX_X ? 0 : (x0 - HH_PX_X) >> 3;
    cy0 = y0 <= HH_PX_Y ? 0 : (y0 - HH_PX_Y) >> 3;
    cx1 = (x1 - 1 - HH_PX_X) >> 3;
    cy1 = (y1 - 1 - HH_PX_Y) >> 3;
    if (cx1 >= HH_W) cx1 = HH_W - 1;
    if (cy1 >= HH_H) cy1 = HH_H - 1;
    for (; cy0 <= cy1; ++cy0)
        for (x = cx0; x <= cx1; ++x)
            if (hh_body_map[(u8)(cy0 * HH_W + x)]) return 1;
    return 0;
}

// #1659: the head window. An idle head's scales are closed: a shot on it is
// refused like a coil catch (spark, no damage). A head opens as it stops over
// its mark and stays open through the strike, the stuck window and the draw
// back; every living head rears open through a Bloodtide, so tearing a
// tenth away still breaks the tide (hydra_bar.c).
#ifndef HY_NO_ARMOUR
static u8 head_open(const u8 *h) {
    // #1909: not while it drifts over the hero, only once it holds still.
    if (h[HH_HS] == HH_AIM && h[HH_HT] > (boss_act >= 3 ? HH_TELL_RAGE : HH_TELL))
        return SCRATCH_DOOM[0];
    return h[HH_HS] != HH_IDLE || SCRATCH_DOOM[0];
}
#else
#define head_open(h) 1
#endif


static u8 head_hit(const entity_t *shot) {
    u8 i, shut = 0;
    const u8 *h;
    i16 sx = shot->x, sy = shot->y;
    u8 sw = (u8)(shot->hitbox >> 4), sh = (u8)(shot->hitbox & 15);
    for (i = 0; i < 3; ++i) {
        h = hh_head(i);
        if (h[HH_HS] == HH_DEAD) continue;
        // A generous 24x24 box round the 16x16 head, which sways.
        if (sx + sw > (i16)h[HH_HX] - 4 && sx < (i16)h[HH_HX] + 20
            && sy + sh > (i16)h[HH_HY] - 4 && sy < (i16)h[HH_HY] + 20) {
            if (!head_open(h)) { shut = 1; continue; }
            return 1;
        }
    }
    return shut ? HH_SHOT_COIL : 0;
}

// #1659: every path that hurts a body without a shot's box (spells, splash,
// Vortex, Will arts, the hookshot strike) asks this first, as it asks
// Harkstone, the Wyrm and Bogheart: shut while every living head idles and
// no Bloodtide runs.
u8 hydra_shut(u8 j) BANKED {
    u8 i;
    entity_t *e = &entities[j];
    if (j != large_boss_index || e->ai_data[2] != HYDRA_SKIN
        || !(e->flags & EF_ACTIVE)) return 0;
    for (i = 0; i < 3; ++i) {
        const u8 *h = hh_head(i);
        if (h[HH_HS] != HH_DEAD && head_open(h)) return 0;
    }
#ifdef HY_NO_ARMOUR
    return 0;
#else
    return SCRATCH_DOOM[0] ? 0 : 1;
#endif
}

// A living head first, then the coil: a shot into the coil is armour that
// combat.c spends through hydra_huge_coil_hit (#1352); it used to fly on
// through the body unseen.
u8 hydra_huge_shot(const entity_t *shot) BANKED {
    u8 r = head_hit(shot);
    // #1909: a batted pearl gets home through scales and coil alike.
    if (r && shot->ai_data[6] == KIT_BATTED) return 1;
    if (r) return r;
    return coil_box(shot->x, shot->y, shot->x + (shot->hitbox >> 4),
                    shot->y + (shot->hitbox & 15))
        ? (shot->ai_data[6] == KIT_BATTED ? 1 : HH_SHOT_COIL) : 0;
}

u8 hydra_huge_coil_hit(entity_t *shot, u8 i, u8 j) BANKED {
    u8 aux = shot->ai_data[6];
    if (aux == PROJ_AUX_HOOKSHOT || aux == PROJ_AUX_FUSE_BOMB
        || aux == PROJ_AUX_BOOMERANG) return 0;           // as before
    // The blade, fang and spell lockouts hold: a cut that lingers on the
    // coil sparks once.
    if (PROJ_IS_WOLFKIN_BLADE(shot) || aux == PROJ_AUX_SWORD_BEAM) {
        if (aux != PROJ_AUX_SWORD_BEAM && !wolfkin_sword_live(shot)) return 0;
        if (wolfkin_sword_already_hit(j)) return 0;
        wolfkin_sword_mark_hit(j);
    } else if (aux == PROJ_AUX_WOLFKIN_FANG || (!aux && MAGIC_IS_SHOT(shot))) {
        if (shot->ai_data[5] == j) return 0;
        shot->ai_data[5] = j;
    }
    // #1657: the armour's answer is a ricochet, never a hit's: a metallic
    // ting, a spark at the stone and a second flung back the way the shot
    // came. No flash, no hit-stop, the bar stays still.
    sfx_play_armour();
    fx_spawn(SPR_FX_IMPACT, 2, (i16)FIX8_TO_INT(shot->x),
             (i16)FIX8_TO_INT(shot->y), 4);
    fx_spawn(SPR_FX_IMPACT, 5, (i16)FIX8_TO_INT(shot->x) - (i16)(shot->vx * 4),
             (i16)FIX8_TO_INT(shot->y) - (i16)(shot->vy * 4), 6);
    if (shot->hp <= 1) {
        entity_kill(i);
        return 1;
    }
    shot->hp--;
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
            && player.y + 15 > h[HH_HY] + 4 && player.y + 9 < h[HH_HY] + 14)
            return TOUCH_BODY;
    }
    // #1352: the coil is a body. A hero whose sprite overlaps its art (the
    // contact box's x span, the sprite's full height) touches it, as any
    // Colossus body: half a hit, knocked back from the core at its heart.
    // Parked under it, the heads (which strike down) never reached them.
    return coil_box((i16)player.x + 3, (i16)player.y + 1,
                    (i16)player.x + 13, (i16)player.y + 16);
}

static const u8 hy_pal[3] = HY_PALS;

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
    u8 i, k, tile, hp, prop = (u8)(e->palette | 8);
    const u8 *h;
    i16 ox = 8 - (i16)room_camera_x, oy = 16 - (i16)room_camera_y;
    i16 rx, ry, dx, dy, hx, hy;
    large_boss_oam_base = 255;
    // The hit-flash / volley-tell counter counts down in the boss draw (the
    // tell in enemy_ai.c re-arms only at 0); odd counts blink white, as the
    // sprite Colossi do.
    if (e->ai_data[7]) { --e->ai_data[7]; if ((e->ai_data[7] & 1) && !boss_flash_t) prop = 8; }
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
            oam = put_obj(oam, HY_TILE_NECK, prop, sx + ox, sy + oy);
        }
        // Its own look, in its bullets' colours; the jaw is open in a strike,
        // in its attack and while it hangs.
        tile = (u8)(HY_TILE + i * 8u);
        if (h[HH_HS] == HH_LUNGE || h[HH_HS] == HH_BITE || h[HH_HS] >= HH_SPIT) tile += 4;
        hp = prop == 8 ? 8 : hy_pal[i];
        oam = put_obj(oam, tile, hp, hx + ox, hy + oy);
        oam = put_obj(oam, (u8)(tile + 1), hp, hx + 8 + ox, hy + oy);
        oam = put_obj(oam, (u8)(tile + 2), hp, hx + ox, hy + 8 + oy);
        oam = put_obj(oam, (u8)(tile + 3), hp, hx + 8 + ox, hy + 8 + oy);
    }
    return hydra_stumps_draw(oam);
}
