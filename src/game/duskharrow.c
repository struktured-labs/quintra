#pragma bank 55   /* pinned: banks 1-31 are full; 50/51 are the bar's, 54 Bogheart's */
// Duskharrow, the Shadow Reaper: the boss bar v2 overhaul (#1582). See
// duskharrow.h and docs/superpowers/specs/2026-12-19-duskharrow-overhaul.md.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/bullet_kit.h"
#include "game/boss_rush.h"
#include "game/duskharrow.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/palette.h"
#include "render/reaper_anim.h"
#include "render/tiles.h"
#include "content.h"
#include "game/dusk_tiles_gen.h"

#define EASY RUN_IS_EASY()
#define DM_NONE    0
#define DM_ARRIVE  1      // folding out and back in at the north centre
#define DM_OMEN    2
#define DM_RECOVER 3
#define ARRIVE_TICKS 14

u8 dusk_pose = 0xFF;
u8 dk_mode, dk_layout, dk_open, dk_dead;
u8 dk_wisp[2];
static u8 dk_live;              // a fight is on in dk_room
static u8 dk_room;              // run_state.room_counter of the fight / wreck
u8 dk_act;               // the act last seen
static u8 dk_t;                 // the Harvest's own clock
u8 dk_warps;             // teleports into this act
u8 dk_harvests;          // Harvests this act
u16 dk_since;            // ticks since the last Harvest
u8 dk_hits, dk_hp;       // link hits taken in this omen; the hero's HP
static u8 dk_heal_t, dk_orbit, dk_tether_t;
static u8 dk_trail_x[4], dk_trail_y[4], dk_trail_i, dk_trail_t, dk_pool_t;
u8 dk_night;             // Nightfall's step (0 none .. 4 full)
static u8 dk_night_t;
static u8 dk_slacked;           // this volley pause is already stretched
static u8 dk_warp_seen;         // this teleport is counted
u8 dk_wreck_tx, dk_wreck_ty;
static u16 dk_pal[2][4];        // the room's own floor and wall colours
static u8 dk_dark;               // the room wears dimmed colours (dk_pal: its own)

// ------------------------------------------------------------ lantern path

// Three layouts, each three safe rectangles of the doom (tiles), clear of
// the arrival box and of the arena's walls. Every floor cell is within
// 120 px of one (test_duskharrow.py): columns, a diagonal, low bars.
static const u8 lay_x[3][3] = { { 4, 13, 22 }, { 3, 12, 21 }, { 2, 11, 20 } };
static const u8 lay_y[3][3] = { { 6, 9, 6 }, { 11, 7, 11 }, { 12, 12, 12 } };
static const u8 lay_w[3] = { 2, 3, 6 };
static const u8 lay_h[3] = { 6, 3, 2 };
// Nightfall's lantern posts: the arena's four corners (tiles).
static const u8 post_x[4] = { 2, 24, 2, 24 };
static const u8 post_y[4] = { 2, 2, 13, 13 };

static u8 is_reaper(const entity_t *e) {
    return e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
        && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
        && e->ai_data[2] == DUSK_SKIN;
}

static u8 normal_campaign(void) {
    return !EASY && !rush_active && run_state.bosses_beaten < BOSSES_TO_WIN;
}

// ------------------------------------------------------------ VRAM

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

// Art (lo, hi, mask a row) drawn over the arena's floor tile into bank-1
// tiles from `id`: a '.' pixel keeps the floor's.
static void art_upload(const u8 *art, u8 count, u8 id) {
    u8 floor_tile[16], out[16], k, r;
    VBK_REG = 0;
    get_bkg_data(BGT_FLOOR, 1, floor_tile);
    VBK_REG = 1;
    for (k = 0; k < count; ++k) {
        for (r = 0; r < 8; ++r) {
            u8 m = art[2], keep = (u8)~m;
            out[r << 1] = (u8)((floor_tile[r << 1] & keep) | art[0]);
            out[(r << 1) + 1] = (u8)((floor_tile[(r << 1) + 1] & keep) | art[1]);
            art += 3;
        }
        set_bkg_data((u8)(id + k), 1, out);
    }
    VBK_REG = 0;
}

// The art's cells at tile x,y: bank-1 tiles, palette `pal`. Blank cells
// keep the room's floor.
static void art_cells(u8 x, u8 y, u8 w, u8 h, u8 id, const u8 *blank, u8 pal) {
    u8 cx, cy, k = 0;
    for (cy = 0; cy < h; ++cy)
        for (cx = 0; cx < w; ++cx, ++k) {
            if (blank[k]) continue;
            vram_poke(0, (u8)(x + cx), (u8)(y + cy), (u8)(id + k));
            vram_poke(1, (u8)(x + cx), (u8)(y + cy), (u8)(0x08 | pal));
        }
}

static void floor_cells(u8 x, u8 y, u8 w, u8 h) {
    u8 cx, cy, t, a;
    for (cy = 0; cy < h; ++cy)
        for (cx = 0; cx < w; ++cx) {
            room_floor_cell((u8)(x + cx), (u8)(y + cy), &t, &a);
            vram_poke(0, (u8)(x + cx), (u8)(y + cy), t);
            vram_poke(1, (u8)(x + cx), (u8)(y + cy), a);
        }
}

static void lantern_at(u8 x, u8 y) {
    art_cells(x, y, DK_LANTERN_W, DK_LANTERN_H, DK_LANTERN_TILE,
              dk_lantern_blank, BGPAL_CRYSTAL);
}

// The path's lanterns: one at the top of each safe rectangle, inside it, so
// the omen's calm light is the lantern's own.
static void path_lanterns(void) {
    u8 k;
    for (k = 0; k < 3; ++k)
        lantern_at(lay_x[dk_layout][k], lay_y[dk_layout][k]);
}

// The path's lanterns back to floor (the doom restores only its own cells'
// attributes; the lantern tiles are this module's).
static void path_lanterns_clear(void) {
    u8 k;
    for (k = 0; k < 3; ++k)
        floor_cells(lay_x[dk_layout][k], lay_y[dk_layout][k], DK_LANTERN_W, DK_LANTERN_H);
}

static void night_lanterns(void) {
    u8 k;
    for (k = 0; k < 4 && k < dk_night; ++k) lantern_at(post_x[k], post_y[k]);
}

// ------------------------------------------------------------ the dark

// A colour scaled by n/4 toward black, with a little blue kept: night.
static u16 dim(u16 c, u8 n) {
    u16 r = c & 31, g = (c >> 5) & 31, b = (c >> 10) & 31;
    r = (u16)((r * n) >> 2);
    g = (u16)((g * n) >> 2);
    b = (u16)(((b * n) >> 2) + ((4 - n) << 1));
    if (b > 31) b = 31;
    return (u16)(r | (g << 5) | (b << 10));
}

// The walls (and at Nightfall the floor) by how dark the room is now:
// the omen takes the walls to an eighth; Nightfall's step takes both.
static void darkness_load(void) {
    u16 c[4];
    u8 k, wall = 4, floor_n = 4;
    // The walls keep a quarter of their light: the arena's edge stays read.
    if (dk_night) { wall = dk_night >= 3 ? 1 : (u8)(4 - dk_night); floor_n = (u8)(4 - (dk_night >> 1)); }
    if (dk_mode == DM_OMEN) wall = 1;
    if (wall == 4 && !dk_night) return;
    // The room's own colours are saved as it goes dark, as Harkstone does:
    // at spawn the arena is still fading in, and a save then kept it dim.
    if (!dk_dark) {
        for (k = 0; k < 4; ++k) {
            dk_pal[0][k] = palette_bg_shadow[BGPAL_FLOOR][k];
            dk_pal[1][k] = palette_bg_shadow[BGPAL_WALL][k];
        }
        dk_dark = 1;
    }
    {
        for (k = 0; k < 4; ++k) c[k] = dim(dk_pal[1][k], wall);
        palette_bg_defer = 1;
        palette_bg_load(BGPAL_WALL, c);
        palette_bg_defer = 0;
    }
    // The omen's floor is the doom's amber, over whatever floor it saved.
    if (dk_night && dk_mode != DM_OMEN) {
        for (k = 0; k < 4; ++k) c[k] = dim(dk_pal[0][k], floor_n);
        palette_bg_defer = 1;
        palette_bg_load(BGPAL_FLOOR, c);
        palette_bg_defer = 0;
    }
}

static void light_back(void) {
    if (!dk_dark) {
        room_reload_crystal_palette();
        return;
    }
    dk_dark = 0;
    palette_bg_defer = 1;
    // The room's own palettes, the crystal slot included: dk_pal may hold a
    // Will wash (#1720).
    room_status_blind_visual(0);
    palette_bg_defer = 0;
}

// ------------------------------------------------------------ soul wisps

static u8 wisp_live(u8 k) {
    u8 s = dk_wisp[k];
    entity_t *w;
    if (!s) return 0;
    w = &entities[s - 1];
    return w->type == ENT_ENEMY && (w->flags & EF_ACTIVE)
        && w->ai_data[0] == ENEMY_WISP;
}

static void wisps_clear(void) {
    u8 k;
    for (k = 0; k < 2; ++k) {
        if (wisp_live(k)) {
            entity_t *w = &entities[dk_wisp[k] - 1];
            fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(w->x), FIX8_TO_INT(w->y), 10);
            entity_kill((u8)(dk_wisp[k] - 1));
        }
        dk_wisp[k] = 0;
    }
}

static void wisps_summon(entity_t *e) {
    u8 k, adds = 0, i;
    entity_t *o = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_ENEMY && (o->flags & EF_ACTIVE) && !is_reaper(o)) adds++;
    for (k = 0; k < 2 && adds < 2; ++k) {
        u8 idx, tx = (u8)((FIX8_TO_INT(e->x) + 4) >> 3), ty = (u8)((FIX8_TO_INT(e->y) + 8) >> 3);
        if (wisp_live(k)) continue;
        idx = enemy_spawn(ENEMY_WISP, tx, ty);
        if (idx == 0xFF) break;
        entities[idx].hp = EASY ? DK_WISP_HP_EASY : DK_WISP_HP;
        entities[idx].damage = 1;
        entities[idx].palette = 2;
        entities[idx].ai_data[1] = 255;
        dk_wisp[k] = (u8)(idx + 1);
        adds++;
        fx_spawn(SPR_SHIELD_AURA, 2, FIX8_TO_INT(e->x) + 4, FIX8_TO_INT(e->y) + 8, 20);
    }
    sfx_play(SFX_PORTAL);
}

// Sixteen points on the tether's circle (radius 28, from the 16-way grid).
static const i8 orbit_x[16] = { 0, 11, 20, 26, 28, 26, 20, 11, 0, -11, -20, -26, -28, -26, -20, -11 };
static const i8 orbit_y[16] = { -28, -26, -20, -11, 0, 11, 20, 26, 28, 26, 20, 11, 0, -11, -20, -26 };

static void wisps_tick(entity_t *e, u8 heal) {
    u8 k, alive = 0;
    i16 cx = FIX8_TO_INT(e->x) + 4, cy = FIX8_TO_INT(e->y) + 8;
    dk_orbit++;
    if (++dk_tether_t >= 8) dk_tether_t = 0;
    for (k = 0; k < 2; ++k) {
        entity_t *w;
        u8 a;
        if (!dk_wisp[k]) continue;
        if (!wisp_live(k)) {
            // Shot: the tether snaps.
            dk_wisp[k] = 0;
            sfx_play(SFX_WEAK);
            continue;
        }
        alive++;
        w = &entities[dk_wisp[k] - 1];
        a = (u8)(((dk_orbit >> 2) + (k << 3)) & 15);
        w->x = FIX8(cx + orbit_x[a]);
        w->y = FIX8(cy + orbit_y[a]);
        w->ai_data[1] = 255;              // it never shoots
        w->palette = 2;
        // The tether's shimmer waits while the last build filled the 40 OBJ:
        // a bullet without one is unseen and still hits (#1883).
        if (!dk_tether_t && entity_oam_high < 40)
            fx_spawn(SPR_SHIELD_AURA, 2, cx + (orbit_x[a] >> 1),
                     cy + (orbit_y[a] >> 1), 7);
    }
    if (!alive || !heal) { dk_heal_t = 0; return; }
    if (++dk_heal_t < DK_HEAL_TICKS) return;
    dk_heal_t = 0;
    for (k = 0; k < alive; ++k)
        if (e->hp < e->ai_data[6]) e->hp++;
    fx_spawn(SPR_SHIELD_AURA, 7, cx, cy, 10);
}

// ------------------------------------------------------------ shadow pools

static void pools_tick(void) {
    u8 hx = (u8)((u8)(player.x + 8) >> 3), hy = (u8)((u8)(player.y + 12) >> 3);
    u8 old, ox, oy;
    if (++dk_trail_t >= 20) {
        dk_trail_t = 0;
        dk_trail_x[dk_trail_i] = hx;
        dk_trail_y[dk_trail_i] = hy;
        dk_trail_i = (u8)((dk_trail_i + 1) & 3);
    }
    if (++dk_pool_t < (dk_act >= 3 ? DK_POOL_TICKS_IV : DK_POOL_TICKS)) return;
    old = dk_trail_i;                     // the oldest of the four
    ox = dk_trail_x[old];
    oy = dk_trail_y[old];
    // Never on the hero's feet now. A pool lives 160 ticks (Easy 180) and
    // they open 100 or 150 apart, so two are open at most (DK_POOLS).
    if (!ox
        || ((u8)(ox - hx + 3) < 7 && (u8)(oy - hy + 3) < 7)) {
        dk_pool_t = (u8)((dk_act >= 3 ? DK_POOL_TICKS_IV : DK_POOL_TICKS) - 30);
        return;
    }
    dk_pool_t = 0;
    if (ox < 2) ox = 2;
    if (ox > 24) ox = 24;
    if (oy < 2) oy = 2;
    if (oy > 13) oy = 13;
    boss_floor_add(BF_VOID, (u8)(ox - 1), (u8)(oy - 1), 2, 2, DK_POOL_WARN, DK_POOL_LIVE);
}

// ------------------------------------------------------------ the Harvest

static void harvest_begin(entity_t *e) {
    dk_mode = DM_ARRIVE;
    kit_stream.left = 0;
    dk_t = 0;
    dk_hits = 0;
    dk_since = 0;
    dk_harvests++;
    dusk_pose = REAPER_POSE_FOLD;
    wisps_clear();
    boss_floor_clear_all();
    boss_link_active = 0;
    e->ai_data[3] &= (u8)~0x40;           // no Death Sweep charge under it
    sfx_play(SFX_TICK);
}

static void omen_begin(entity_t *e) {
    u8 k;
    dk_mode = DM_OMEN;
    dk_t = 0;
    dk_hp = player.hp;
    dk_layout = (u8)(dk_harvests + dk_act);   // no u8 % (SDCC)
    while (dk_layout >= 3) dk_layout -= 3;
    boss_doom_reset();
    for (k = 0; k < 3; ++k)
        boss_doom_safe(lay_x[dk_layout][k], lay_y[dk_layout][k],
                       lay_w[dk_layout], lay_h[dk_layout]);
    // The dark first: it saves the room's own floor before the doom paints
    // it amber.
    darkness_load();
    boss_doom_begin_len(DK_OMEN);
    path_lanterns();
    dusk_pose = REAPER_POSE_RAISE;
    // The Soul Link holds through the omen: hits taken share back.
    boss_link_active = 1;
    boss_voice(DUSK_SKIN, BOSS_VOICE_PHASE);
    (void)e;
}

// Three soul motes fall from the reaper over the omen, each aimed once at
// where the hero is when it leaves: slow, and never homing.
static void mote(entity_t *e) {
    i16 cx = FIX8_TO_INT(e->x) + 4, cy = FIX8_TO_INT(e->y) + 10;
    i16 dx = (i16)player.x + 8 - cx, dy = (i16)player.y + 8 - cy;
    i8 vx = dx > 12 ? 1 : dx < -12 ? -1 : 0;
    i8 vy = dy > 12 ? 1 : dy < -12 ? -1 : 0;
    if (!vx && !vy) vy = 1;
    boss_projectile_vector(cx, cy, vx, vy, 1, BOSS_SHOT_LANE, 0);
    sfx_play(SFX_TICK);
}

static void recover_begin(entity_t *e, u8 shared) {
    dk_mode = DM_RECOVER;
    dk_t = 0;
    dk_open = DK_OPEN;
    dusk_pose = REAPER_POSE_CAST;
    boss_link_active = 0;
    if (shared) {
        // The harvest shared back through the link: a tenth of its health.
        u8 cut = (u8)(e->ai_data[6] / 10);
        if (!cut) cut = 1;
        e->hp = e->hp > cut ? (u8)(e->hp - cut) : 1;
        e->ai_data[7] = 12;
        fx_spawn(SPR_FX_IMPACT, 3, FIX8_TO_INT(e->x) + 8, FIX8_TO_INT(e->y) + 12, 16);
        boss_voice(DUSK_SKIN, BOSS_VOICE_PAIN);
    } else {
        boss_voice(DUSK_SKIN, BOSS_VOICE_ATTACK);
    }
    // The scythe's sweep: a crescent of blades across the room.
    {
        u8 k;
        for (k = 0; k < 6; ++k)
            fx_spawn(SPR_FX_MORTAL_SCYTHE, 4, (i16)(16 + k * 36), (i16)(40 + (k & 1) * 32), 14);
    }
}

static void harvest_end(entity_t *e) {
    dk_mode = DM_NONE;
    dusk_pose = 0xFF;
    dk_open = 0;
    e->vx = REAPER_WARP_TICKS;            // a full countdown before it warps
    path_lanterns_clear();
    darkness_load();
    if (!dk_night) light_back();
    else night_lanterns();
}

static u8 harvest_due(entity_t *e) {
    u8 limit = dk_act >= 3 ? 2 : 1;
    if (!dk_act || dk_harvests >= limit || dk_since < DK_HARVEST_GAP) return 0;
    if (e->ai_data[3] & 0x40) return 0;    // a Death Sweep is charging
    return dk_warps >= (u8)(DK_HARVEST_WARPS * (dk_harvests + 1));
}

static void harvest_tick(entity_t *e) {
    u8 d;
    dk_t++;
    if (dk_mode == DM_ARRIVE) {
        if (dk_t == 6) {
            e->x = FIX8(DK_HX);
            e->y = FIX8(DK_HY);
            e->vx = 0;
            entity_refresh_visibility_of(e);
            dusk_pose = REAPER_POSE_WISP;
        }
        if (dk_t >= ARRIVE_TICKS) omen_begin(e);
        return;
    }
    d = boss_doom_tick();
    if (dk_mode == DM_OMEN) {
        if (player.hp < dk_hp) dk_hits++;
        dk_hp = player.hp;
        if (dk_t == 30 || dk_t == 70 || dk_t == 110) mote(e);
        if (boss_doom_left() == 16) dusk_pose = REAPER_POSE_CAST;
        if (dk_hits >= DK_CANCEL_HITS && boss_doom_live()) {
            boss_doom_cancel();
            recover_begin(e, 1);
            return;
        }
        if (d == DOOM_STRUCK || d == DOOM_SPARED) recover_begin(e, 0);
        return;
    }
    // The recovery.
    if (dk_open) dk_open--;
    if (dk_t >= DK_OPEN) harvest_end(e);
}

// ------------------------------------------------------------ acts

static void act_begin(entity_t *e, u8 act) {
    // A new act ends any Harvest: no strike. The floor goes back at once:
    // with dk_mode cleared nothing ticks the doom again, so a deferred
    // cancel would leave the lantern path painted (review, #1582).
    if (dk_mode) {
        boss_doom_cancel_now();
        // boss_doom's finish() restores only a pending cell job; once the
        // omen's paint is done there is none, so the path stays calm-
        // painted (reported on #1589). Put the whole path back here.
        {
            u8 k;
            for (k = 0; k < 3; ++k)
                floor_cells(lay_x[dk_layout][k], lay_y[dk_layout][k],
                            lay_w[dk_layout], lay_h[dk_layout]);
        }
        dk_mode = DM_NONE;
        dusk_pose = 0xFF;
        dk_open = 0;
        boss_link_active = 0;
        if (!dk_night) light_back();
    }
    boss_floor_clear_all();
    dk_act = act;
    dk_warps = 0;
    dk_harvests = 0;
    dk_pool_t = 0;
    if (normal_campaign()) {
        u16 hp = (u16)e->hp + DK_PHASE_HP;
        e->hp = hp > 255u ? 255u : (u8)hp;
    }
    if (act == 1 || act == 3) wisps_summon(e);
    if (act == 3 && !dk_night) { dk_night = 0; dk_night_t = 1; }
    darkness_load();
    if (!dk_night) light_back();
}

// ------------------------------------------------------------ the API

void dusk_spawn(entity_t *e) BANKED {
    u8 k;
    dk_live = 1;
    dk_slacked = 0;
    dk_warp_seen = 0;
    dk_dead = 0;
    dk_room = run_state.room_counter;
    dk_mode = DM_NONE;
    dusk_pose = 0xFF;
    dk_act = 0;
    dk_warps = dk_harvests = 0;
    dk_since = DK_HARVEST_GAP;
    dk_open = 0;
    dk_night = dk_night_t = 0;
    dk_trail_t = dk_pool_t = dk_trail_i = 0;
    for (k = 0; k < 4; ++k) dk_trail_x[k] = dk_trail_y[k] = 0;
    dk_wisp[0] = dk_wisp[1] = 0;
    dk_dark = 0;
    kit_stream.left = 0;
    boss_doom_reset();
    boss_floor_reset();
    art_upload(dk_lantern_art, DK_LANTERN_W * DK_LANTERN_H, DK_LANTERN_TILE);
    if (normal_campaign()) e->hp = e->ai_data[6] = DK_HP;
}

// The hunt keeps its distance (#1582 balance). The old reaper walked into
// the hero between teleports and fired a three-shot burst every 88 ticks:
// half of all hits were its body, and an average player lasted 30 seconds.
// Inside DK_STALK px it stops stepping (boss_chase_tick counts state_timer up
// to its divider), and every burst's pause gets DK_VOLLEY_SLACK more ticks.
static void stalk(entity_t *e) {
    i16 dx = (i16)player.x - (FIX8_TO_INT(e->x) + 8);
    i16 dy = (i16)player.y - (FIX8_TO_INT(e->y) + 12);
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    if (dx < DK_STALK && dy < DK_STALK) e->state_timer = 0;
    // boss_volley_tick sets the pause (54 or 72; 36 or 54 under half
    // health); the burst's own gaps are 8. Stretch each pause once.
    if (e->ai_data[1] > 30) {
        if (!dk_slacked) {
            u16 c = (u16)e->ai_data[1] + DK_VOLLEY_SLACK;
            e->ai_data[1] = c > 250 ? 250 : (u8)c;
            dk_slacked = 1;
        }
    } else dk_slacked = 0;
}

u8 dusk_tick(entity_t *e) BANKED {
    if (!dk_live || dk_room != run_state.room_counter) return 0;
    if (boss_act != dk_act && boss_act > dk_act) act_begin(e, boss_act);
    if (dk_since < 0xFFF0u) dk_since++;
    // Nightfall: four steps, twelve ticks apart, a lantern lit on each.
    if (dk_night_t && !--dk_night_t) {
        if (dk_night < 4) {
            dk_night++;
            dk_night_t = 12;
            sfx_play(SFX_TICK);
        }
        if (dk_mode != DM_OMEN) {
            darkness_load();
            night_lanterns();
        }
    }
    boss_floor_tick();
    if (dk_mode) {
        harvest_tick(e);
        return dk_mode != DM_NONE;
    }
    wisps_tick(e, 1);
    stalk(e);
    kit_stream_tick((u8)(e->x + 8), (u8)(e->y + 12));
    if (dk_act >= 2) pools_tick();
    // A teleport lands when the countdown runs out (enemy_boss_motion.c).
    // Latched: a tick whose motion did not run (hit-stop) keeps vx at 1.
    if ((u8)e->vx == 1 && !e->x_pad) {
        if (!dk_warp_seen) dk_warps++;
        dk_warp_seen = 1;
    } else dk_warp_seen = 0;
    if (!e->x_pad && harvest_due(e)) {
        harvest_begin(e);
        return 1;
    }
    return 0;
}

void dusk_fall(u8 j) BANKED {
    entity_t *e = &entities[j];
    i16 x = (FIX8_TO_INT(e->x) >> 3), y = (FIX8_TO_INT(e->y) >> 3) + 2;
    if (!dk_live) return;
    boss_doom_cancel_now();
    boss_floor_clear_all();
    wisps_clear();
    dk_mode = DM_NONE;
    dusk_pose = 0xFF;
    dk_open = 0;
    dk_live = 0;
    // Nightfall's posts go out with the light.
    if (dk_night) {
        u8 k;
        for (k = 0; k < 4; ++k) floor_cells(post_x[k], post_y[k], DK_LANTERN_W, DK_LANTERN_H);
    }
    dk_night = dk_night_t = 0;
    light_back();
    if (x < 1) x = 1;
    if (x > 23) x = 23;
    if (y < 1) y = 1;
    if (y > 13) y = 13;
    dk_wreck_tx = (u8)x;
    dk_wreck_ty = (u8)y;
    dk_dead = 1;
    dk_room = run_state.room_counter;
    art_upload(dk_wreck_art, DK_WRECK_W * DK_WRECK_H, DK_WRECK_TILE);
    art_cells(dk_wreck_tx, dk_wreck_ty, DK_WRECK_W, DK_WRECK_H, DK_WRECK_TILE,
              dk_wreck_blank, BGPAL_FLOOR);
}

void dusk_stamp(void) BANKED {
    if (!procgen_current_room_is_boss || dk_room != run_state.room_counter) return;
    if (dk_dead) {
        art_upload(dk_wreck_art, DK_WRECK_W * DK_WRECK_H, DK_WRECK_TILE);
        art_cells(dk_wreck_tx, dk_wreck_ty, DK_WRECK_W, DK_WRECK_H, DK_WRECK_TILE,
                  dk_wreck_blank, BGPAL_FLOOR);
        return;
    }
    if (!dk_live) return;
    // The room draw relit it with its own colours: save them again as the
    // dark goes back on top.
    dk_dark = 0;
    art_upload(dk_lantern_art, DK_LANTERN_W * DK_LANTERN_H, DK_LANTERN_TILE);
    boss_floor_repaint();
    darkness_load();
    if (dk_mode == DM_OMEN && boss_doom_live()) {
        boss_doom_repaint();
        path_lanterns();
    } else if (dk_night) {
        night_lanterns();
    }
}

u8 dusk_dealt(u8 j, u8 dmg) BANKED {
    if (!dk_open || !is_reaper(&entities[j])) return dmg;
    return dmg > 127 ? 255 : (u8)(dmg << 1);
}
