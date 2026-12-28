#pragma bank 71   /* pinned: the empty upper half of the cartridge (#1899) */
// The Blood Hydra's heads (#1909). See hydra_heads.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/boss_rush.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/hydra_heads.h"
#include "game/hydra_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"

#include "game/hydra_heads_tiles_gen.h"

// The state is in boss_overlay (HYDRA), set by hydra_heads_spawn.
extern u16 hy_fury_t;            // ticks he stays furious whatever happens
extern u8 hy_streak, hy_hp, hy_hero;     // hits in a row; both healths a tick ago
extern u8 hy_took;               // hits since he last shut
extern u8 hy_orb_i, hy_orb_x, hy_orb_y, hy_orb_a, hy_orb_t; // the orb whose burst is watched (0xFF none)
extern u8 hy_ring_t;             // ticks to its second ring
extern u8 hy_left;               // shots to come
extern u8 hy_more;
extern u8 hy_ang;                // the lances' line
extern u8 hy_again;              // this is the second volley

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
    hy_answer = hy_ring_t = 0;              // a streak and his fury live on
    hy_wave = 0;                            // owed on the old act's row: the new
                                            // act's made it 15 needles in one line
    hy_orb_i = 0xFF;
}

void hydra_heads_spawn(void) BANKED {
    hydra_heads_reset();
    hy_fury = hy_streak = hy_guard = hy_took = 0;
    hy_fury_t = 0;
    hy_hero = hy_wave = hy_next = 0;
    hy_rest[0] = hy_rest[1] = hy_rest[2] = 0;
}

u8 hydra_attack(u8 k, u8 more) BANKED {
    u8 *h = hh_head(k);
    i16 dx, dy;
    // A biting head cannot shoot (in a fury the beats do not wait for it).
    if (h[HH_HS] == HH_AIM || h[HH_HS] == HH_LUNGE || h[HH_HS] == HH_BITE) return 0;
    mouth(k);
    dx = (i16)mouth_x - ((i16)player.x + 8);
    dy = (i16)mouth_y - ((i16)player.y + 12);
    if (dx > -HY_NEAR && dx < HY_NEAR && dy > -HY_NEAR && dy < HY_NEAR) return 0;
    hy_att = (u8)(k + 1);
    hy_more = more;
    hy_again = 0;
    hy_t = RUN_IS_EASY() ? HY_WARN + HY_WARN / 2 : HY_WARN;
    hy_left = k == HY_LANCE ? (more ? 1 : 3) : k == HY_TUSK && more ? 2 : 1;
    hy_ang = kit_aim(mouth_x, mouth_y);
    if (h[HH_HS] == HH_IDLE) hy_rest[k] = h[HH_HT];
    if (h[HH_HS] != HH_DEAD) h[HH_HS] = HH_SPIT;
    sfx_play(SFX_TICK);
    return 1;
}

// Easy, Boss Rush and the descent: no stronger forms, no chain, no fury.
u8 hydra_calm(void) BANKED {
    return RUN_IS_EASY() || rush_active || run_state.bosses_beaten >= BOSSES_TO_WIN;
}

void hydra_fury_tick(u8 hp) BANKED {
    if (hy_guard) --hy_guard;
    if (hy_fury && hp < hy_hp && !hy_guard && !hy_reel && ++hy_took >= HY_TOOK) {
        hy_took = 0;
        hy_guard = HY_GUARD;
        sfx_play_armour();
    }
    if (hy_fury_t) --hy_fury_t;
    else if (hy_fury && !hy_streak) hy_fury = 0;
    if (player.hp < hy_hero) {
        hy_streak = 0;
    } else if (hp < hy_hp && hy_streak < HY_STREAK && !hydra_calm()) {
        if (++hy_streak == HY_STREAK) {
            hy_fury = 1;
            hy_fury_t = HY_FURY;
            room_shake(2, 14);
            sfx_play(SFX_ROAR);
        }
    }
    hy_hp = hp;
    hy_hero = player.hp;
}

// Watch the orb just shot, by its slot, until it bursts; mark the place and
// send a second ring from it, its gap where the first one's bullets were.
static void watch_orb(void) {
    u8 i;
    const entity_t *e = entities;
    hy_orb_i = 0xFF;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_PROJECTILE && e->ai_data[6] == KIT_MARKER && e->state == KIT_ORB)
            hy_orb_i = i;
    hy_orb_a = hy_ang;
}

static void second_ring(void) {
    if (hy_orb_i != 0xFF) {
        const entity_t *e = &entities[hy_orb_i];
        if (e->type == ENT_PROJECTILE && e->ai_data[6] == KIT_MARKER && e->state == KIT_ORB) {
            hy_orb_x = (u8)(e->x + 8);
            hy_orb_y = (u8)(e->y + 8);
            hy_orb_t = e->state_timer;
        } else {
            hy_orb_i = 0xFF;
            if (hy_fury && hy_orb_t < 4) {      // burst, not spent on the hero
                hy_ring_t = HY_RING2;
                fx_spawn(SPR_SHIELD_AURA, 3, (i16)hy_orb_x - 4, (i16)hy_orb_y - 4, HY_RING2);
            }
        }
    }
    if (hy_ring_t && !--hy_ring_t) {
        kit_damage = 1;
        kit_ring(hy_orb_x, hy_orb_y, (u8)(hy_orb_a + 10u) & 31u, 4, 8, KIT_SHARD);
    }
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
    hy_ang = a;
    if (k == HY_TUSK) {
        kit_shot(mouth_x, mouth_y, a, KIT_PEARL);
    } else if (hy_more == 1) {           // one to each side of the hero
        kit_shot(mouth_x, mouth_y, (u8)(a - 4u) & 31u, KIT_ORB);
        kit_shot(mouth_x, mouth_y, (u8)(a + 4u) & 31u, KIT_ORB);
    } else {
        kit_shot(mouth_x, mouth_y, a, hy_more ? KIT_CARRIER : KIT_ORB);
    }
    if (k == HY_BLOOM) watch_orb();
}

void hydra_heads_tick(void) BANKED {
    u8 k;
    if (hy_reel) --hy_reel;
    second_ring();
    if (!hy_att || --hy_t) return;
    k = (u8)(hy_att - 1);
    shoot(k);
    if (--hy_left) {
        hy_t = k == HY_LANCE ? HY_LANCE_GAP : HY_PEARL_GAP;
        return;
    }
    if (k == HY_LANCE && hy_fury && !hy_again) {
        hy_again = 1;                       // the line is fixed now, as before
        hy_left = hy_more ? 1 : 3;
        hy_ang = kit_aim(mouth_x, mouth_y);
        hy_t = HY_AGAIN;
        return;
    }
    hy_att = 0;
    {
        u8 *h = hh_head(k);
        if (h[HH_HS] == HH_SPIT) {
            h[HH_HS] = HH_GAPE;
            h[HH_HT] = HY_SHORT(HY_GAPE);
        }
    }
}

void hydra_heads_reel(void) BANKED {
    u8 i;
    if (hy_reel) return;                 // two at once open him once
    hy_guard = hy_took = 0;
    hy_att = 0;
    for (i = 0; i < 3; ++i) {
        u8 *h = hh_head(i);
        if (h[HH_HS] == HH_DEAD) continue;
        if (h[HH_HS] == HH_IDLE) hy_rest[i] = h[HH_HT];
        h[HH_HS] = HH_GAPE;
        h[HH_HT] = HY_SHORT(HY_REEL);
    }
    hy_reel = HY_SHORT(HY_REEL);
    if (hy_streak >= HY_STREAK / 2) hy_answer = 1;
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
