#pragma bank 255
// Boss Rush escalation (late fights only, rush only). See rush_escalate.h
// and the "Late Boss Rush plan" page for the design.
//
// Rallies. At 2/3 and 1/3 HP the boss roars (frozen, about 40 frames),
// enemy shots clear, and minions of its stage rise at warned corner sites.
// A ward goes up: player shots clink on the boss and its HP cannot fall
// below the rally threshold. The ward drops when the minions are dead, or
// after 480 frames, so no hero is ever locked out.
//
// Arena closers. A BG overlay paints the floor one row per frame (the
// warning creeps in), burns only after at least 60 frames of warning (90 on
// Easy), never covers more than 3/4 of the arena, and hurts only where its
// row is already painted hot. room_tilemap is untouched; restore reads it
// back. Mire roots (mire_roots.c) set the precedent.
//
// WRAM is at the stack floor (#572), so state is a dozen bytes of borrowed
// scratch and the painter writes VRAM a cell at a time instead of through a
// row buffer.

#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "content.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/rush_escalate.h"
#include "game/spawn_reach.h"
#include "game/golem_huge.h"
#include "game/hydra_huge.h"
#include "render/hud.h"
#include "render/tiles.h"

// The whole state is RUSH_ESC_BYTES of borrowed scratch (SCRATCH_RUSH_ESC,
// spawn_reach.h), not WRAM: main sits at the stack floor. A Rush fight is
// always a boss arena, where no other borrower writes these bytes, and the
// fight's first tick (esc_tick) clears all of them. Outside the Rush they
// are other rooms' state: rush_ward_slot1 is only read behind rush_active.
// [0] rush_ward_slot1, [7] rush_esc_atk_t, [10] rush_zone_stage: rush_escalate.h
#define esc_rallies     (SCRATCH_RUSH_ESC[1])  // bit0: 2/3 rally done, bit1: 1/3 rally done
#define esc_ward_hp     (SCRATCH_RUSH_ESC[2])  // HP floor while the ward is up
#define esc_ward_timer  (SCRATCH_RUSH_ESC[3])  // ward life in 2-frame steps
#define esc_roar        (SCRATCH_RUSH_ESC[4])  // roar frames left (boss frozen)
#define esc_sites       (SCRATCH_RUSH_ESC[5])  // corner bit mask of the minion sites
#define esc_clock       (SCRATCH_RUSH_ESC[6])  // cadence between closers / strikes
#define zone_shape      (SCRATCH_RUSH_ESC[8])  // ZONE_GRID or ZONE_UNMAKE
#define zone_param      (SCRATCH_RUSH_ESC[9])  // grid parity (+2 pending flip) / safe quadrant / lane x
#define zone_cursor     (SCRATCH_RUSH_ESC[11]) // next row to repaint; 17 = painted (Serpent: lane y)

#define ZONE_GRID   1u
#define ZONE_UNMAKE 2u
#define ZONE_ROWS   17u
#define ARENA_TW    28u

#define STAGE_SERPENT 1u
#define STAGE_GOLEM   6u
#define STAGE_VOID    8u

// The stage's own minions. 0 = no rallies (Harkstone, Cinder Rex).
static const u8 minion_of[9] = {
    0, ENEMY_ROPE, 0, ENEMY_FROST_LANCER, ENEMY_BOG_TOAD,
    ENEMY_SHADE, ENEMY_SUNWHEEL, ENEMY_FLUTTERBAT, ENEMY_VOID_HALO,
};
// Corner sites inside the current view (the arena is wider than the
// screen), so the warning glow and the minions are seen where they rise.
static i16 site_x(u8 i) { return (i16)room_camera_x + ((i & 1) ? 128 : 16); }
static i16 site_y(u8 i) { return (i16)room_camera_y + ((i & 2) ? 96 : 24); }

static void hurt(u8 damage) {
    if (player.iframes || player.shield_timer) return;
    if (RUN_IS_EASY()) damage = 1;
    damage = fight_colossus_soak(damage);
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = 45;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

static u8 warn_frames(void) { return RUN_IS_EASY() ? 90 : 60; }

// 0 = untouched, 1 = warned, 2 = burning.
static u8 zone_level(u8 tx, u8 ty) {
    u8 q, safe;
    if (!rush_zone_stage) return 0;
    if (zone_shape == ZONE_GRID)
        return (((tx >> 2) + (ty >> 2) + zone_param) & 1) ? rush_zone_stage : 0;
    // Unmaking: every quadrant but the World Collapse pocket. Stage 2 burns
    // the one diagonal from the pocket (the hero is never there: the pocket
    // is on the hero's side), stage 3 burns all three.
    safe = zone_param & 3;
    q = (u8)((tx >= (ARENA_TW >> 1) ? 1 : 0) | (ty >= (ZONE_ROWS >> 1) ? 2 : 0));
    if (q == safe) return 0;
    if (rush_zone_stage >= 3 || (rush_zone_stage == 2 && q == (safe ^ 3))) return 2;
    return 1;
}

// set_bkg_tiles is already in home; set_vram_byte would add a home module.
static void paint_row(u8 ty) {
    u8 tx, t, lvl, attr, my;
    if (!ty || ty >= ZONE_ROWS - 1) return;
    my = ROOM_BG_MAP_Y(ty);
    for (tx = 1; tx < ARENA_TW - 1; ++tx) {
        t = room_tile_at_px((i16)tx << 3, (i16)ty << 3);
        if (t != BGT_FLOOR && t != BGT_FLOOR2 && t != BGT_FLOOR3) continue;
        // A huge boss's body (golem_huge.c) is drawn into VRAM only, over
        // tilemap floor: never paint over it.
        if (GOLEM_STATUE_FLAG() && tx >= gh_box_x && tx < gh_box_x + gh_box_w
            && ty >= gh_box_y && ty < gh_box_y + gh_box_h) continue;
        lvl = zone_level(tx, ty);
        // Warned: spikes still down (dim). Burning: spikes up, glowing.
        attr = lvl == 2 ? BGPAL_CRACK : lvl ? BGPAL_DOOR : BGPAL_FLOOR;
        if (lvl) t = BGT_SPIKES;
        // Columns 20..26 are drawn by tiles_prepare_crystal_wide_arena, which
        // adds six border inlays that room_tile_at_px reports as plain floor.
        // Put them back exactly when the floor clears.
        else if (tx >= 20) {
            if ((ty == 2 || ty == 14) && (tx == 21 || tx == 25)) t = BGT_FLOOR2;
            else if ((ty == 1 || ty == 15) && tx == 23) t = BGT_FLOOR3;
        }
        VBK_REG = 0;
        set_bkg_tiles(ROOM_BG_MAP_X(tx), my, 1, 1, &t);
        VBK_REG = 1;
        set_bkg_tiles(ROOM_BG_MAP_X(tx), my, 1, 1, &attr);
    }
    VBK_REG = 0;
}

static void zone_set(u8 stage) {
    rush_zone_stage = stage;
    zone_cursor = 0;
}

static void zone_service(void) {
    u8 tx, ty;
    if (zone_cursor < ZONE_ROWS) paint_row(zone_cursor++);
    if (!rush_zone_stage) return;
    tx = (u8)((player.x + 8) >> 3);
    ty = (u8)((player.y + 12) >> 3);
    // Only rows already painted hot can hurt.
    if (ty < zone_cursor && zone_level(tx, ty) == 2) hurt(2);
}

static void clear_enemy_shots(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_PROJECTILE && !(entities[i].flags & EF_PLAYER_PROJ))
            entity_kill(i);
}

static u8 minions_alive(u8 id) {
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_ENEMY && (entities[i].flags & EF_ACTIVE)
            && entities[i].ai_data[0] == id) n++;
    return n;
}

static void rally_start(entity_t *e, u8 bit) {
    u8 near = (u8)((player.x + 8 >= room_camera_x + 80 ? 1 : 0)
        | (player.y + 12 >= room_camera_y + 68 ? 2 : 0));
    esc_rallies |= bit;
    rush_ward_slot1 = (u8)(e - entities) + 1;
    esc_ward_hp = e->hp;
    esc_ward_timer = 240;
    esc_roar = 40;
    // Never the corner the hero is in. The first rally (and every Easy
    // rally) also spares the far corner: two minions from the sides.
    esc_sites = (u8)(0x0F & ~(1 << near));
    if (bit == 1 || RUN_IS_EASY()) esc_sites &= (u8)~(1 << (near ^ 3));
    rush_esc_atk_t = 0;                    // a rally cancels a strike or a grid
    if (zone_shape == ZONE_GRID && rush_zone_stage) zone_set(0);
    e->ai_data[7] = 16;
    clear_enemy_shots();
    boss_voice(e->ai_data[2], BOSS_VOICE_PHASE);
    room_shake(2, 24);
}

static void rally_spawn(u8 id) {
    u8 i, idx;
    for (i = 0; i < 4; ++i) {
        if (!(esc_sites & (1 << i))) continue;
        idx = enemy_spawn(id, (u8)(site_x(i) >> 3), (u8)(site_y(i) >> 3));
        if (idx == 0xFF) break;
        fx_spawn(SPR_SHIELD_AURA, 5, site_x(i), site_y(i), 24);
    }
}

// The ward: HP floor, shimmer, and its two ways down.
static void ward_tick(entity_t *e, u8 id) {
    static const i8 shim_x[4] = { 12, 28, 12, -4 };
    static const i8 shim_y[4] = { -4, 12, 28, 12 };
    u8 k;
    if (e->hp < esc_ward_hp) e->hp = esc_ward_hp;
    if (!(esc_clock & 7)) {
        k = (u8)((esc_clock >> 3) & 3);
        fx_spawn(SPR_SHIELD_AURA, 3, e->x + shim_x[k], e->y + shim_y[k], 8);
    }
    if (esc_clock & 1) esc_ward_timer--;
    if (esc_ward_timer && minions_alive(id)) return;
    rush_ward_slot1 = 0;
    e->ai_data[7] = 16;
    sfx_play(SFX_WEAK);
}

// ---- Serpent: Fang Strike -------------------------------------------------
// The lane locks when the warning appears: the head holds, markers run from
// its mouth to where the hero stood, then it lunges to that point. Stepping
// off the lane during the warning is always enough. The Serpent has no floor
// zone, so zone_param / zone_cursor hold the locked point (centre pixels).

static i16 lane_x(entity_t *e) { return (i16)zone_param - (e->x + 12); }
static i16 lane_y(entity_t *e) { return (i16)zone_cursor - (e->y + 12); }

// One pixel toward the locked point; 0 when there or blocked.
static u8 lunge_step(entity_t *e) {
    i16 dx = lane_x(e), dy = lane_y(e);
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    i8 sx = dx < 0 ? -1 : dx > 0 ? 1 : 0;
    i8 sy = dy < 0 ? -1 : dy > 0 ? 1 : 0;
    if (ax + ay < 2) return 0;
    if (ax >= ay) { if ((ay << 1) <= ax) sy = 0; }
    else if ((ax << 1) <= ay) sx = 0;
    return enemy_try_step(e, sx, sy);
}

static u8 strike_tick(entity_t *e) {
    u8 w = RUN_IS_EASY() ? 60 : 40, k;
    i16 hx, hy;
    if (rush_esc_atk_t == 1) {
        zone_param = (u8)(player.x + 8);
        zone_cursor = (u8)(player.y + 12);
        e->ai_data[7] = 8;
        boss_voice(STAGE_SERPENT, BOSS_VOICE_ATTACK);
    }
    serpent_tail_contact();
    if (rush_esc_atk_t < w) {
        if (!((rush_esc_atk_t - 1) & 7)) {
            hx = lane_x(e);
            hy = lane_y(e);
            for (k = 1; k < 6; ++k)
                fx_spawn(SPR_SHIELD_AURA, 5, e->x + 8 + hx * k / 5,
                    e->y + 8 + hy * k / 5, 8);
        }
    } else if (rush_esc_atk_t < w + 24) {
        if (rush_esc_atk_t == w) sfx_play(SFX_DASH);
        for (k = 0; k < 5; ++k)
            if (!lunge_step(e)) { rush_esc_atk_t = w + 23; break; }
        serpent_tail_update(e);
        hx = (i16)(player.x + 8) - (e->x + 12);
        hy = (i16)(player.y + 12) - (e->y + 12);
        if (hx > -16 && hx < 16 && hy > -16 && hy < 16) hurt(2);
    } else if (rush_esc_atk_t == w + 36) {
        if (--rush_zone_stage) { rush_esc_atk_t = 1; return 1; }
        rush_esc_atk_t = 0;
        esc_clock = 0;
        return 1;
    }
    rush_esc_atk_t++;
    return 1;
}

// ---- Sun Golem: Solar Grid ----------------------------------------------
static void grid_tick(void) {
    u8 w = warn_frames();
    if (!rush_esc_atk_t) {
        if (esc_clock < (RUN_IS_EASY() ? 240 : 180)) return;
        esc_clock = 0;
        rush_esc_atk_t = 1;
        zone_shape = ZONE_GRID;
        // A fresh parity each cast; after the 1/3 rally a flipped second
        // cast follows straight on (bit 1).
        zone_param = (u8)(((zone_param ^ 1) & 1) | ((esc_rallies & 2) ? 2 : 0));
        zone_set(1);
        boss_voice(STAGE_GOLEM, BOSS_VOICE_ATTACK);
        return;
    }
    rush_esc_atk_t++;
    if (rush_esc_atk_t == w) {
        zone_set(2);
        sfx_play(SFX_FIRE);
        room_shake(1, 16);
    } else if (rush_esc_atk_t == w + 40) {
        if (zone_param & 2) {
            zone_param ^= 3;
            zone_set(1);
            rush_esc_atk_t = 1;
        } else {
            zone_set(0);
            rush_esc_atk_t = 0;
        }
    }
}

// ---- The Unnamer: Unmaking ----------------------------------------------
// Rides World Collapse (enemy_boss_volley.c case 8): ai_data[4] == 1 while
// it charges, ai_data[1] counts down to the blast, ai_data[5] & 3 is the
// announced pocket. The three other quadrants are warned at once, the one
// diagonal from the pocket burns at 80 (Easy 64) frames to go, the rest at
// 36 (Easy 24), and the blast itself still needs the corner.
static void unmake_tick(entity_t *e) {
    u8 c = e->ai_data[1];
    if (e->ai_data[4] != 1) {
        if (rush_zone_stage) zone_set(0);
        return;
    }
    if (!rush_zone_stage) {
        zone_shape = ZONE_UNMAKE;
        zone_param = e->ai_data[5] & 3;
        zone_set(1);
    }
    if (rush_zone_stage == 1 && c <= (RUN_IS_EASY() ? 64 : 80)) {
        zone_set(2);
        sfx_play(SFX_FIRE);
    } else if (rush_zone_stage == 2 && c <= (RUN_IS_EASY() ? 24 : 36)) {
        zone_set(3);
        sfx_play(SFX_FIRE);
        room_shake(1, 16);
    }
}

static u8 esc_tick(entity_t *e) {
    u8 stage = e->ai_data[2], id, max, hp = e->hp;
    if (!e->x_frac) {
        // First tick of a fight (boss_phase_tick resets the same way). The
        // scratch held another room's state until now: clear all of it.
        u8 k;
        for (k = 0; k < RUSH_ESC_BYTES; ++k) SCRATCH_RUSH_ESC[k] = 0;
        zone_cursor = ZONE_ROWS;
    }
    if (stage > STAGE_VOID) return 0;
    id = minion_of[stage];
    if (!id) return 0;
    esc_clock++;
    // The Serpent has no floor zone: rush_zone_stage counts its strikes there.
    if (zone_shape && (rush_zone_stage || zone_cursor < ZONE_ROWS)) zone_service();

    max = e->ai_data[6];
    if (rush_ward_slot1) {
        if (hp < esc_ward_hp) e->hp = esc_ward_hp;
    } else if (!(esc_rallies & 1) && hp <= (u8)(max - max / 3)) rally_start(e, 1);
    else if (esc_rallies == 1 && hp <= (u8)(max / 3)) rally_start(e, 2);

    if (rush_ward_slot1) {
        if (esc_roar) {
            if (!((esc_roar - 1) & 7)) {
                u8 i;
                for (i = 0; i < 4; ++i)
                    if (esc_sites & (1 << i))
                        fx_spawn(SPR_SHIELD_AURA, 5, site_x(i), site_y(i), 9);
            }
            if (!--esc_roar) rally_spawn(id);
            return 1;
        }
        ward_tick(e, id);
        // The first closer or strike comes soon after the ward drops.
        if (!rush_ward_slot1) esc_clock = 120;
    }
    if (!esc_rallies) return 0;
    if (stage == STAGE_SERPENT) {
        if (!rush_esc_atk_t && esc_clock >= (RUN_IS_EASY() ? 200 : 150)) {
            rush_esc_atk_t = 1;
            rush_zone_stage = (esc_rallies & 2) ? 2 : 1;   // strikes this attack
        }
        if (rush_esc_atk_t) return strike_tick(e);
    } else if (stage == STAGE_GOLEM) {
        grid_tick();
    } else if (stage == STAGE_VOID) {
        unmake_tick(e);
    }
    return 0;
}

u8 rush_esc_tick(entity_t *e) BANKED {
    if (!(e->ai_data[3] & 1) || !esc_tick(e)) return 0;
    // A rally roar or a Fang Strike holds the boss: as for the phase
    // stagger, a huge boss's fists rest rather than freeze mid-attack.
    if (e->ai_data[2] == GOLEM_SKIN) golem_huge_tick(e, 1);
    else if (e->ai_data[2] == HYDRA_SKIN) hydra_huge_tick(e, 1);
    return 1;
}
