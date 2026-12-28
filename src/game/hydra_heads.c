#pragma bank 71   /* pinned: the empty upper half of the cartridge (#1899) */
// The Blood Hydra's heads (#1909). See hydra_heads.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/bullet_kit.h"
#include "game/hydra_heads.h"
#include "game/hydra_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"

#include "game/hydra_heads_tiles_gen.h"

u8 hy_att;
u8 hy_t;
u8 hy_wants;
u8 hy_reel;
static u8 hy_left;               // shots to come
static u8 hy_more;
static u8 hy_ang;                // the lances' line

static const u8 hy_pal[3] = HY_PALS;
// A stump: the neck's root (hydra_huge.c root_x).
static const u8 stump_x[3] = {
    (u8)(HH_PX_X + 24), (u8)(HH_PX_X + 44), (u8)(HH_PX_X + 64) };
#define STUMP_Y ((u8)(HH_PX_Y + HH_PX_H - 8))

static u8 mouth_x, mouth_y;

static void mouth(u8 k) {
    const u8 *h = hh_head(k);
    if (h[HH_HS] == HH_DEAD) {
        mouth_x = (u8)(stump_x[k] + 4u);
        mouth_y = (u8)(STUMP_Y + 12u);
    } else {
        mouth_x = (u8)(h[HH_HX] + 8u);
        mouth_y = (u8)(HY_REAR_Y + 14u);     // where it shoots from
    }
}

void hydra_heads_reset(void) BANKED {
    hy_att = hy_t = hy_wants = hy_reel = 0;
}

u8 hydra_attack(u8 k, u8 more) BANKED {
    u8 *h = hh_head(k);
    i16 dx, dy;
    mouth(k);
    dx = (i16)mouth_x - ((i16)player.x + 8);
    dy = (i16)mouth_y - ((i16)player.y + 12);
    if (dx > -HY_NEAR && dx < HY_NEAR && dy > -HY_NEAR && dy < HY_NEAR) return 0;
    hy_att = (u8)(k + 1);
    hy_more = more;
    hy_t = RUN_IS_EASY() ? HY_WARN + HY_WARN / 2 : HY_WARN;
    hy_left = k == HY_LANCE ? (more ? 1 : 3) : k == HY_TUSK && more ? 2 : 1;
    hy_ang = kit_aim(mouth_x, mouth_y);
    if (h[HH_HS] != HH_DEAD) h[HH_HS] = HH_SPIT;
    sfx_play(SFX_TICK);
    return 1;
}

static void shoot(u8 k) {
    u8 a;
    kit_damage = 1;
    mouth(k);
    if (k == HY_LANCE) {
        if (hy_more) kit_ring(mouth_x, mouth_y, hy_ang, 2, 5, KIT_NEEDLE);
        else kit_shot(mouth_x, mouth_y, hy_ang, KIT_NEEDLE);
        return;
    }
    a = kit_aim(mouth_x, mouth_y);
    if (k == HY_TUSK) {
        kit_shot(mouth_x, mouth_y, a, KIT_PEARL);
    } else if (hy_more == 1) {           // one to each side of the hero
        kit_shot(mouth_x, mouth_y, (u8)(a - 4u) & 31u, KIT_ORB);
        kit_shot(mouth_x, mouth_y, (u8)(a + 4u) & 31u, KIT_ORB);
    } else {
        kit_shot(mouth_x, mouth_y, a, hy_more ? KIT_CARRIER : KIT_ORB);
    }
}

void hydra_heads_tick(void) BANKED {
    u8 k;
    if (hy_reel) --hy_reel;
    if (!hy_att || --hy_t) return;
    k = (u8)(hy_att - 1);
    shoot(k);
    if (--hy_left) {
        hy_t = k == HY_LANCE ? HY_LANCE_GAP : HY_PEARL_GAP;
        return;
    }
    hy_att = 0;
    {
        u8 *h = hh_head(k);
        if (h[HH_HS] == HH_SPIT) {
            h[HH_HS] = HH_GAPE;
            h[HH_HT] = HY_GAPE;
        }
    }
}

void hydra_heads_reel(void) BANKED {
    u8 i;
    if (hy_reel) return;                 // two at once open him once
    hy_reel = HY_REEL;
    hy_att = 0;
    for (i = 0; i < 3; ++i) {
        u8 *h = hh_head(i);
        if (h[HH_HS] == HH_DEAD) continue;
        h[HH_HS] = HH_GAPE;
        h[HH_HT] = HY_REEL;
    }
    room_shake(2, 12);
}

// ------------------------------------------------------------ drawing

void hydra_heads_art(u8 part) BANKED {
    VBK_REG = 1;
    if (part >= 4) {
        set_sprite_data(HY_TILE, 24, hy_head_art);
        part = 3;
    }
    if (part < 3) set_sprite_data((u8)(HY_TILE + part * 8u), 8, hy_head_art + (u16)part * 128u);
    else set_sprite_data(HY_TILE_CAP, 3, hy_stump_art);
    VBK_REG = 0;
}

static u8 obj(u8 oam, u8 tile, u8 prop, i16 x, u8 y) {
    if (x <= -8 || x >= 160) return oam;
    set_sprite_tile(oam, tile);
    set_sprite_prop(oam, prop);
    move_sprite(oam, (u8)(x + 8), (u8)(y + 16));
    return (u8)(oam + 1);
}

// A stump: the neck's root, capped in its head's colour. While it warns, a
// 16x16 glow swells over it: wide from the ninth tick, no blinking.
u8 hydra_stumps_draw(u8 oam) BANKED {
    u8 k, y = (u8)(STUMP_Y - (u8)room_camera_y);
    for (k = 0; k < 3; ++k) {
        i16 x;
        u8 p = hy_pal[k];
        if (hh_head(k)[HH_HS] != HH_DEAD) continue;
        x = (i16)stump_x[k] - (i16)room_camera_x;
        if (hy_att == (u8)(k + 1) && hy_t < HY_WARN - 8u) {
            u8 t = (u8)(HY_TILE_GLOW + (k == HY_TUSK));
            oam = obj(oam, t, p, x - 4, (u8)(y + 4));
            oam = obj(oam, t, p | S_FLIPX, x + 4, (u8)(y + 4));
            oam = obj(oam, t, p | S_FLIPY, x - 4, (u8)(y + 12));
            oam = obj(oam, t, p | S_FLIPX | S_FLIPY, x + 4, (u8)(y + 12));
        } else {
            oam = obj(oam, HY_TILE_CAP, p, x, (u8)(y + 8));
        }
        oam = obj(oam, HY_TILE_NECK, 0x0E, x, y);
    }
    return oam;
}
