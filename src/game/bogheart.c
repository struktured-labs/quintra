#pragma bank 54   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Bogheart (#1575): the stage-5 Colossus as an 80x56 BG-tile swamp heart.
// Spec: docs/superpowers/specs/2026-12-18-bogheart-overhaul.md
//
// The body is the pipeline art (scripts/gen_bog_tiles.py) on bank-1 BG
// tiles, drawn straight to VRAM and never into room_tilemap (the Frost
// Wyrm's rule): procgen parity is untouched, the hero is kept out by the
// statue box, and a cell the body leaves is rebuilt by room_floor_cell.
// The heart never moves. It beats: a swell (the tell), a thump (a sludge
// ring at its foot), then the slack, when its valve is open. Each thump
// sends a pulse down the floor veins (the root tiles) to the sap bladders.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/bogheart.h"
#include "game/bog_roots.h"
#include "game/bog_leech.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/bullet_kit.h"
#include "game/boss_rush.h"
#include "game/cinder_big.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/fight_relief.h"
#include "game/mire_roots.h"
#include "game/player.h"
#include "game/puzzle_spawner.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/hud.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "generated/enemies.h"
#include "generated/stages.h"

#include "game/bogheart_tiles_gen.h"

#define EASY RUN_IS_EASY()
#define LONG(t) (EASY ? stretch(t) : (u8)(t))
#define ATTR_BODY (0x08 | 5)
#define ATTR_CORE (0x08 | 6)
#define ATTR_WRECK (0x08 | BGPAL_FLOOR)
#define ATTR_BL (0x08 | 6)       // a bladder glows with the core's palette
#define FOOT_TY (BOG_TY + BOG_H) // the thump's ring: the two rows under it

// The beat, by act: the whole beat, the swell's tell, the valve's slack.
static const u8 beat_len[4]  = { 120, 102, 90, 60 };
static const u8 swell_len[4] = {  30,  26, 24, 20 };
static const u8 slack_len[4] = {  42,  36, 32, 24 };
static const u8 act_mask[4]  = { 0x03, 0x07, 0x0F, 0x00 };   // the act's bladders
#define GASP_TICKS 240
#define RIPE_TICKS 180
#define TEAR_TICKS 64
#define SPORE_TICKS 40
#define FLOOD_EVERY 255          // ticks between floods (Act III)
#define FLOOD_BURN 200

// The bladders (top-left tiles) and their veins: the root tiles, a cell
// at a time from the heart's base. Kinds as mire_roots' (1 across,
// 2 down, 3 and 4 the diagonals); 0 ends a vein.
u8 bog_bl_x[BOG_BLADDERS] = { 3, 23, 13, 5 };
u8 bog_bl_y[BOG_BLADDERS] = { 7, 7, 12, 12 };
#define VEIN_MAX 5
static const u8 vein_x[BOG_BLADDERS][VEIN_MAX] = {
    { 8, 7, 6, 5, 0 }, { 19, 20, 21, 22, 0 }, { 13, 13, 13, 0, 0 }, { 8, 7, 6, 0, 0 } };
static const u8 vein_y[BOG_BLADDERS][VEIN_MAX] = {
    { 8, 8, 8, 8, 0 }, { 8, 8, 8, 8, 0 }, { 9, 10, 11, 0, 0 }, { 9, 10, 11, 0, 0 } };
static const u8 vein_k[BOG_BLADDERS][VEIN_MAX] = {
    { 1, 1, 1, 1, 0 }, { 1, 1, 1, 1, 0 }, { 2, 2, 2, 0, 0 }, { 4, 4, 4, 0, 0 } };

u8 bog_mode;
u8 bog_t;
u8 bog_open;
u8 bog_dead;
u8 bog_set;
u8 bog_bl[BOG_BLADDERS];
// bog_bl_t, bog_sp_x, bog_sp_y, bog_sp_t and bog_hurts: boss_overlay.
static u8 bog_act;           // the act the heart has set up
static u8 bog_loaded;
static u8 bog_lit;
static u8 bog_clock;
static u8 bog_clink;
u8 bog_beats;                // beats this act: spores by count
static u8 bog_tri;           // 0..2 each beat: a third-beat cadence with no %
static u8 bog_drunk;         // HP the drains gave back this act
extern u8 bog_pulse[BOG_BLADDERS];   // the pulse's cell + 1 down each vein (0 none)
static u8 bog_flood_t;
static u8 bog_flood_k;
extern u16 bog_crack_pal[4]; // the room's own BGPAL_CRACK (the flood borrows it)
static u8 bog_bog_pal;
u8 bog_doom;
u8 bog_doom_burst;
static u8 bog_doomed;        // Swallows this act
static u16 bog_doom_wait;    // ticks before another may start
u8 bog_water_t;
static u8 bog_water_k;       // the next vein to flood
// In boss_overlay (BOV_ROOTS_*), work RAM being full:
extern u8 bog_floor_run;     // draw_floor is running
extern u8 bog_web_px, bog_web_py;   // where the hero stood for the last web
extern u8 bog_flood_left;    // ticks the pools still lie
                             // and bog_roots_due: a web waits for a dry floor

// Swallow's safe islands (tiles): west, east and south, round bladders
// 0, 1 and 2 and clear of the heart's body and its thump rows.
const u8 bog_isle_x[BOG_ISLES] = { 2, 21, 12 };
const u8 bog_isle_y[BOG_ISLES] = { 6, 6, 11 };

// ------------------------------------------------------------ palettes

// Palette 5: 0 the floor's base, 1 moss, 2 outline, 3 pink (the art's own
// order). Palette 6 is the core's (the valve, the gasp, the bladders): it
// burns while the core is open and flashes on the swell.
static void load_palettes(u8 lit) {
    u16 body[4], core[4];
    // The art's own colours: moss, a near-black outline, the valve's pink.
    body[0] = core[0] = palette_bg_shadow[BGPAL_FLOOR][2];   // the floor's main shade
    body[1] = core[1] = 0x1E2B;
    body[2] = core[2] = 0x0842;
    body[3] = core[3] = 0x621E;
    if (lit & 2) {                       // the hit flash
        body[1] = core[1] = 0x7FFF;
        core[3] = 0x7FFF;
    } else if (lit & 4) {                // the swell: the heart flushes
        body[1] = core[1] = 0x2EB2;
        core[3] = 0x7E7F;
    } else if (lit & 1) {                // open: the core burns
        core[3] = 0x7EFF;               // only the pink: the cells' edges stay hidden
    }
    palette_bg_load(5, body);
    palette_bg_load(6, core);
    bog_lit = lit;
}

// Act III: the pools wear the bog's green while the flood is up.
static void bog_palette(u8 on) {
    static const u16 bog[4] = { 0x0C63, 0x1A07, 0x0421, 0x2F6B };
    u8 k;
    if (on == bog_bog_pal) return;
    if (on) {
        for (k = 0; k < 4; ++k) bog_crack_pal[k] = palette_bg_shadow[BGPAL_CRACK][k];
        palette_bg_load(BGPAL_CRACK, bog);
    } else {
        palette_bg_load(BGPAL_CRACK, bog_crack_pal);
    }
    bog_bog_pal = on;
}

// ------------------------------------------------------------ the body

static const u8 *const bog_set_tiles[4] = { bog_tiles_0, bog_tiles_1, bog_tiles_2, bog_tiles_3 };
static const u8 *const set_runs[4] = { bog_runs_0, bog_runs_1, bog_runs_2, bog_runs_3 };
static const u8 set_nruns[4] = { BOG_RUNS_0, BOG_RUNS_1, BOG_RUNS_2, BOG_RUNS_3 };
static const u8 *const set_map[4] = { bog_map_0, bog_map_1, bog_map_2, bog_map_3 };

static void upload(u8 set) {
    const u8 *src = bog_set_tiles[set];
    const u8 *runs = set_runs[set];
    u8 n = set_nruns[set];
    VBK_REG = 1;
    while (n--) {
        set_bkg_data(runs[0], runs[1], src);
        src += (u16)runs[1] * 16;
        runs += 2;
    }
    set_bkg_data(BOG_BL_TILE, BOG_BL_TILES, bog_bl_art);
    VBK_REG = 0;
    bog_set = set;
}

static u8 is_core(u8 i) {
    u8 k;
    for (k = 0; k < BOG_CORE_N; ++k)
        if (bog_core_cells[k] == i) return 1;
    return 0;
}

// The tile at map cell i: the set's picture, the open valve on the slack.
static u8 cell_tile(u8 i) {
    u8 k;
    if (bog_set == 0 && (bog_mode == BM_SLACK)) {
        for (k = 0; k < BOG_VALVE_N; ++k)
            if (bog_valve_cells[k] == i) return bog_valve_open[k];
    }
    return set_map[bog_set][i];
}

static void draw_row(u8 r) {
    u8 x, tile[BOG_W], at[BOG_W];
    u8 i = (u8)(r * BOG_W);
    for (x = 0; x < BOG_W; ++x, ++i) {
        u8 t = cell_tile(i);
        if (t == 0xFF) {
            room_floor_cell((u8)(BOG_TX + x), (u8)(BOG_TY + r), &tile[x], &at[x]);
            continue;
        }
        tile[x] = t;
        at[x] = bog_set == 3 ? ATTR_WRECK : (bog_set == 1 || is_core(i)) ? ATTR_CORE : ATTR_BODY;
    }
    VBK_REG = 0; set_bkg_tiles(BOG_TX, (u8)(BOG_TY + r), BOG_W, 1, tile);
    VBK_REG = 1; set_bkg_tiles(BOG_TX, (u8)(BOG_TY + r), BOG_W, 1, at);
    VBK_REG = 0;
}

static void draw_body(void) {
    u8 r;
    for (r = 0; r < BOG_H; ++r) draw_row(r);
}

// Only the valve's rows change on the slack.
static void draw_valve(void) {
    u8 r;
    for (r = BOG_VALVE_R0; r <= BOG_VALVE_R1; ++r) draw_row(r);
}

static void set_box(void) {
    gh_box_x = BOG_TX;
    gh_box_y = BOG_TY;
    gh_box_w = BOG_W;
    gh_box_h = BOG_H;
}

u8 bog_covers(u8 tx, u8 ty) BANKED {
    if (!BOG_LIVE()) return 0;
    return tx >= BOG_TX && tx < BOG_TX + BOG_W && ty >= BOG_TY && ty < BOG_TY + BOG_H;
}

// ------------------------------------------------------------ the floor

static void put(u8 tx, u8 ty, u8 t, u8 a) {
    VBK_REG = 0; set_bkg_tiles(tx, ty, 1, 1, &t);
    VBK_REG = 1; set_bkg_tiles(tx, ty, 1, 1, &a);
    VBK_REG = 0;
}

static void floor_at(u8 tx, u8 ty) {
    u8 t, a;
    room_floor_cell(tx, ty, &t, &a);
    put(tx, ty, t, a);
}

// Vein b: live (the root tile, dim), dead (the dotted bud), or gone.
static void draw_vein(u8 b, u8 how) {
    u8 k;
    for (k = 0; k < VEIN_MAX && vein_k[b][k]; ++k) {
        u8 tx = vein_x[b][k], ty = vein_y[b][k];
        if (how == 2) floor_at(tx, ty);
        else put(tx, ty, how ? (u8)(BGT_COLOSSUS_VOID + vein_k[b][k]) : BGT_COLOSSUS_VOID,
                 BGPAL_WALL);    // dim: the pulse's glow runs along it
        if (!bog_floor_run) bog_roots_repaint(tx, ty, 1, 1);
    }
}

// Bladder b's 2x2 at its stage (a dead one is floor).
static void draw_bladder(u8 b) {
    u8 x = bog_bl_x[b], y = bog_bl_y[b], s = bog_bl[b];
    if (s == BL_DEAD) {
        floor_at(x, y); floor_at((u8)(x + 1), y);
        floor_at(x, (u8)(y + 1)); floor_at((u8)(x + 1), (u8)(y + 1));
    } else {
        u8 t = (u8)(BOG_BL_TILE + (s - 1) * 4);
        put(x, y, t, ATTR_BL); put((u8)(x + 1), y, (u8)(t + 1), ATTR_BL);
        put(x, (u8)(y + 1), (u8)(t + 2), ATTR_BL); put((u8)(x + 1), (u8)(y + 1), (u8)(t + 3), ATTR_BL);
    }
    if (!bog_floor_run) bog_roots_repaint(x, y, 2, 2);
}

static void draw_floor(void) {
    u8 b;
    bog_floor_run = 1;                   // the web once, at the end
    for (b = 0; b < BOG_BLADDERS; ++b) {
        if (!(act_mask[bog_act] >> b & 1)) continue;
        draw_vein(b, bog_bl[b] != BL_DEAD);
        draw_bladder(b);
    }
    bog_floor_run = 0;
    boss_floor_repaint();                // bog water stays over its vein (#1639)
    bog_roots_repaint(1, 1, 26, 15);
}

static void grow_bladders(void) {
    u8 b;
    for (b = 0; b < BOG_BLADDERS; ++b) {
        bog_pulse[b] = 0;
        bog_bl_t[b] = 0;
        bog_bl[b] = (act_mask[bog_act] >> b & 1) ? 1 : BL_DEAD;
    }
    draw_floor();
}

static void clear_floor(void) {
    u8 b, s;
    for (b = 0; b < BOG_BLADDERS; ++b) {
        s = bog_bl[b];
        bog_bl[b] = BL_DEAD;
        draw_bladder(b);
        draw_vein(b, 2);
        (void)s;
    }
}

// ------------------------------------------------------------ the hero

// Landed hits by source (1 thump, 2 spores, 3 a burst's splash, 4 the
// flood, 5 the roots): the balance probes read them.
extern u8 bog_hurts[6];

static void hurt(u8 damage, u8 src) {
    if (player.iframes || player.shield_timer) return;
    if (bog_hurts[src] < 255) ++bog_hurts[src];
    if (EASY) damage = 1;
    damage = fight_colossus_soak(damage);
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = 50;
    fight_hurt_feedback(damage, SFX_HURT);   // #1645: 0 is a block
}

static u8 hero_foot_ty(void) { return (u8)((player.y + 12) >> 3); }
static u8 hero_tx(void) { return (u8)((player.x + 8) >> 3); }

// The thump: the sludge ring at the heart's foot (its two rows under the
// body, one tile wider each side). It shoves the hero south.
static void thump(u8 ring) {
    u8 ty = hero_foot_ty(), tx = hero_tx();
    room_shake(1, 8);
    sfx_play(SFX_TICK);
    fx_spawn(SPR_FX_IMPACT, 5, (i16)BOG_TX * 8 + 8, (i16)FOOT_TY * 8, 10);
    fx_spawn(SPR_FX_IMPACT, 5, (i16)(BOG_TX + BOG_W) * 8 - 16, (i16)FOOT_TY * 8, 10);
    if (ty >= FOOT_TY && ty < (u8)(FOOT_TY + ring)
        && tx + 1 >= BOG_TX && tx <= BOG_TX + BOG_W) {
        hurt(2, 1);
        if (room_player_position_clear(player.x, (i16)(player.y + 16))) player.y += 16;
    }
}

// ------------------------------------------------------------ spores

// Easy's timers run half again as long, clamped: 180 and 240 tick timers
// must not wrap a u8 (a 180-tick ripe glow wrapped to 14).
static u8 stretch(u8 t) {
    u16 v = (u16)t + (t >> 1);
    return v > 255u ? 255u : (u8)v;
}

static void spore_mark(u8 k, u8 x, u8 y) {
    bog_sp_x[k] = x;
    bog_sp_y[k] = y;
    bog_sp_t[k] = LONG(SPORE_TICKS);
}

// A bomb on the hero (and, in Act IV, one either side).
static void spores_drop(u8 n) {
    u8 k, i = 0, x = (u8)(player.x + 8), y = (u8)(player.y + 12);
    for (k = 0; k < BOG_SPORES && i < n; ++k) {
        if (bog_sp_t[k]) continue;
        if (i == 0) spore_mark(k, x, y);
        else if (i == 1) spore_mark(k, x < 200 ? (u8)(x + 20) : (u8)(x - 40), y);
        else spore_mark(k, x > 28 ? (u8)(x - 20) : (u8)(x + 40), y);
        ++i;
    }
}

static void spores_tick(void) {
    u8 k;
    for (k = 0; k < BOG_SPORES; ++k) {
        if (!bog_sp_t[k]) continue;
        if ((bog_sp_t[k] & 7) == 0)
            fx_spawn(SPR_SHIELD_AURA, 5, (i16)bog_sp_x[k] - 4, (i16)bog_sp_y[k] - 4, 8);
        if (--bog_sp_t[k]) continue;
        fx_spawn(SPR_FX_IMPACT, 5, (i16)bog_sp_x[k] - 4, (i16)bog_sp_y[k] - 4, 12);
        {
            i16 dx = (i16)player.x + 8 - bog_sp_x[k], dy = (i16)player.y + 12 - bog_sp_y[k];
            if (dx > -10 && dx < 10 && dy > -10 && dy < 10) hurt(EASY ? 1 : 2, 2);
        }
    }
}

static void spores_clear(void) {
    u8 k;
    CURTAIN_STOP();                      // an act change, a Swallow, the kill
    for (k = 0; k < BOG_SPORES; ++k) bog_sp_t[k] = 0;
}

// ------------------------------------------------------------ bog water

// A vein's run as a rectangle of whole tiles: the root cells and the row
// (or column) beside them, never the heart's body or the bladder.
static const u8 water_x[BOG_BLADDERS] = { 5, 19, 13, 6 };
static const u8 water_y[BOG_BLADDERS] = { 8, 8, 9, 9 };
static const u8 water_w[BOG_BLADDERS] = { 4, 4, 2, 3 };
static const u8 water_h[BOG_BLADDERS] = { 2, 2, 3, 3 };

// Every fourth beat of Acts I-II, a beat before the roots': the next of the act's veins runs with bog.
static void water_beat(void) {
    u8 k, b, warn;
    if (bog_water_t || bog_act >= 2 || br_stage) return;
    for (k = 0; k < BOG_BLADDERS; ++k) {
        b = (u8)((bog_water_k + k) & 3);
        if (act_mask[bog_act] >> b & 1) break;
    }
    if (k == BOG_BLADDERS) return;
    bog_water_k = (u8)(b + 1);
    if (boss_floor_add(BF_WATER, water_x[b], water_y[b], water_w[b], water_h[b],
                       BOG_WATER_WARN, BOG_WATER_LIVE) == 0xFF)
        return;
    warn = LONG(BOG_WATER_WARN);
    bog_water_t = (u8)(warn + BOG_WATER_LIVE + 2);
}

// The patch put the room's floor back over the vein: draw the act's own.
static void water_tick(void) {
    if (bog_water_t && --bog_water_t == 0) draw_floor();
}

static void water_clear(void) {
    boss_floor_clear_all();
    if (bog_water_t) {
        bog_water_t = 0;
        draw_floor();
    }
}

// ------------------------------------------------------------ the flood

// Act III: eight 24px pools of bog, in two patterns that each leave the
// bladders' islands and a lane to them dry. 40 ticks of bubbles first.
// Neither pattern floods the valve's approach (the bladder route is the
// alternative, not a forced one): pattern 0's last two take the corners.
static const u8 flood_x[2][8] = {
    { 36, 60, 84, 196, 172, 148, 20, 220 },
    { 28, 52, 196, 220, 76, 172, 60, 172 } };
static const u8 flood_y[2][8] = {
    { 100, 100, 116, 100, 100, 116, 124, 124 },
    { 84, 124, 84, 124, 100, 100, 76, 76 } };

static void flood(void) {
    u8 k, warn = LONG(40), p = bog_flood_k & 1;
    u16 end = (u16)warn + FLOOD_BURN;    // Easy's 60 + 200 must not wrap
    u8 ttl = end > 255u ? 255u : (u8)end;
    cinder_fire_tiles_load();
    bog_palette(1);
    for (k = 0; k < 8; ++k)
        cinder_fire_add(flood_x[p][k], flood_y[p][k], warn, ttl, 3);
    ++bog_flood_k;
    bog_flood_left = ttl;
    cinder_fire_loud();
    room_shake(1, 12);
    boss_voice(BOG_SKIN, BOSS_VOICE_ATTACK);
}

// ------------------------------------------------------------ the beat

// The roots (#1905): every fourth beat (calm(): every eighth), in place of the
// curtain. The web waits for bog water and Act III's pools to drain, and a
// new flood waits for the web, so the floor asks one thing at a time.
static void roots_clear(void) {
    bog_roots_due = 0;
    if (!br_stage) return;
    bog_roots_clear();
    draw_floor();
}

// The hero is back where the last web caught them (or never left).
static u8 lurks(void) {
    u8 dx = (u8)((u8)player.x - bog_web_px + 20), dy = (u8)((u8)player.y - bog_web_py + 20);
    return dx <= 40 && dy <= 40;
}

static void roots_tick(void) {
    u8 r;
    if (bog_roots_due && !br_stage && !bog_water_t && !bog_flood_left
        && !bog_doom && (bog_mode == BM_REST || bog_mode == BM_SLACK)) {
        bog_roots_due = 0;
        bog_palette(0);                  // the web borrows the same slot
        bog_roots_cast(bog_act);
        bog_web_px = (u8)player.x;
        bog_web_py = (u8)player.y;
        boss_voice(BOG_SKIN, BOSS_VOICE_ATTACK);
    }
    r = bog_roots_tick();
    // Raw: the hero's share (fight_relief.c, a fifth to a half) leaves about
    // a heart of it in Acts III and IV and half of one before. Easy pays 1.
    if (r & BR_TICK_HURT) hurt(bog_act >= 2 ? BOG_ROOT_LATE : BOG_ROOT_EARLY, 5);
    if (r & BR_TICK_DONE) draw_floor();
}

static void begin(u8 mode) {
    bog_mode = mode;
    bog_t = 0;
}

static void pin(entity_t *core) {
    core->x = (i16)BOG_TX * 8 + BOG_VALVE_PX;
    core->y = (i16)BOG_TY * 8 + BOG_VALVE_PY;
}

static u8 all_burst(void) {
    u8 b, any = 0;
    for (b = 0; b < BOG_BLADDERS; ++b) {
        if (!(act_mask[bog_act] >> b & 1)) continue;
        any = 1;
        if (bog_bl[b] != BL_DEAD) return 0;
    }
    return any;
}

static void gasp(void) {
    u8 b;
    for (b = 0; b < BOG_BLADDERS; ++b) bog_pulse[b] = 0;
    roots_clear();                       // the gasp is the hero's reward
    upload(1);
    begin(BM_GASP);
    bog_open = LONG(GASP_TICKS);
    draw_body();
    room_shake(2, 16);
    boss_voice(BOG_SKIN, BOSS_VOICE_PHASE);
}

static void end_gasp(void) {
    upload(0);
    bog_open = 0;
    begin(BM_REST);
    draw_body();
    grow_bladders();
}

// A pulse reaches bladder b: it swells a stage (a ripe one holds).
static void swell_bladder(u8 b) {
    if (bog_bl[b] == BL_DEAD || bog_bl[b] == BL_RIPE) return;
    if (++bog_bl[b] == BL_RIPE) bog_bl_t[b] = LONG(RIPE_TICKS);
    draw_bladder(b);
}

// A ripe bladder's glow ran out: the sap drains back, the heart heals and,
// from Act II, the bladder lobs a spore bomb at the hero.
static void drain(entity_t *core, u8 b) {
    bog_bl[b] = 1;
    draw_bladder(b);
    // Each act the heart drinks back at most BOG_ACT_HEAL: past that a
    // drain only drops its bomb, so a missed bladder costs time, never the
    // fight (uncapped, Act III's four drains matched a hero's damage).
    if (!EASY && !rush_active && bog_drunk < BOG_ACT_HEAL) {
        u16 h = (u16)core->hp + BOG_HEAL;
        u8 top = core->ai_data[6] ? core->ai_data[6] : BOG_HP;
        bog_drunk += BOG_HEAL;
        core->hp = h > top ? top : (u8)h;
    }
    if (bog_act >= 1) spores_drop(1);
    if (bog_act == 1 || bog_act == 2) bog_leech_rise(b);
}

static void pulses_tick(void) {
    u8 b;
    for (b = 0; b < BOG_BLADDERS; ++b) {
        u8 p = bog_pulse[b], c;
        if (!p) continue;
        c = (u8)(p - 1);
        if (bog_t & 1) continue;             // a cell every second tick
        if (c >= VEIN_MAX || !vein_k[b][c]) {
            bog_pulse[b] = 0;
            swell_bladder(b);
            continue;
        }
        fx_spawn(SPR_SHIELD_AURA, 6, (i16)vein_x[b][c] * 8, (i16)vein_y[b][c] * 8, 6);
        bog_pulse[b] = (u8)(p + 1);
    }
}

// Easy, Boss Rush and the post-win descent: every other curtain (#1823) and
// a web every eighth beat (#1905).
static u8 calm(void) {
    return EASY || rush_active || run_state.bosses_beaten != 4;
}

static void beat_start(void) {
    u8 b;
    for (b = 0; b < BOG_BLADDERS; ++b)
        if (bog_bl[b] != BL_DEAD && bog_bl[b] != BL_RIPE) bog_pulse[b] = 1;
    ++bog_beats;
    if (++bog_tri == 3) bog_tri = 0;
    // Act II on: the miasma's bombs land on the beat (every third; every
    // second in Act IV, three wide).
    if (bog_act == 1 && bog_tri == 0) spores_drop(1);
    if ((bog_beats & 3) == 3) water_beat();
    // Back on the last web's spot, the next one comes with the next beat: the
    // old spot is never the safe one.
    if (!(bog_beats & (calm() ? 7 : 3))
        || (!calm() && !br_stage && lurks())) bog_roots_due = 1;
    else if (bog_act == 3 && !(bog_beats & 1)) spores_drop(EASY ? 1 : 3);
}

// As the valve shuts, the heart pumps a curtain out (#1766): thump, strike,
// then weave. On the thump itself it burst in the face of whoever stood under
// the open valve. Every beat in the campaign on Normal (#1823: at every other
// beat the average tier won 72 of 80); Easy, Boss Rush and the descent keep
// every other one.
static void curtain(void) {
    u8 k = bog_beats;
    if (calm()) {
        if (!(k & 1)) return;
        k >>= 1;
    }
    // The web is this beat's attack; the strand it leaves behind is not.
    if ((br_stage && br_stage < BR_STAYS) || bog_roots_due) return;
    if (!kit_ready()) return;
    ct_x = (BOG_TX + BOG_W / 2) * 8;
    ct_y = FOOT_TY * 8 - 8;
    // The ring opens over the floor, east round by the south, shifted half a
    // gap from one to the next.
    ct_a = (k & 1) ? kit_aim(ct_x, ct_y) : (u8)(8 - ((k >> 1) & 1));
    kit_curtain((u8)(CURTAIN_BOG + bog_act), (u8)~k);
}

static void mode_tick(entity_t *core) {
    u8 a = bog_act;
    ++bog_t;
    switch (bog_mode) {
    case BM_REST:
        if (bog_t >= (u8)(LONG(beat_len[a]) - LONG(swell_len[a]) - LONG(slack_len[a])))
            begin(BM_SWELL);
        break;
    case BM_SWELL:
        if (bog_t >= LONG(swell_len[a])) {
            // Not over a web: the shove would throw the hero onto a root.
            if (!br_stage || br_stage == BR_STAYS) thump(a == 3 && !EASY ? 3 : 2);
            else sfx_play(SFX_TICK);
            beat_start();
            begin(BM_SLACK);
            bog_open = LONG(slack_len[a]);
            draw_valve();
        }
        break;
    case BM_SLACK:
        if (!bog_open) {
            curtain();
            begin(BM_REST);
            draw_valve();
        }
        break;
    case BM_GASP:
        if (bog_open) break;
        if (bog_act >= 3) begin(BM_REST);   // Act IV's answered Swallow
        else end_gasp();
        break;
    case BM_TEAR:
        // The roots rip out a vein a step at a time, then the raw heart beats.
        if (bog_t == 1) clear_floor();
        if (!(bog_t & 15)) room_shake(1, 6);
        if (bog_t >= TEAR_TICKS) {
            upload(2);
            draw_body();
            begin(BM_REST);
        }
        break;
    }
    (void)core;
}

static void act_begin(u8 act) {
    if (bog_doom) {
        boss_doom_cancel_now();
        bog_doom = 0;
        bog_doom_wait = BOG_DOOM_GAP;
    }
    bog_doomed = 0;
    bog_leeches_risen = 0;
    roots_clear();
    bog_flood_left = 0;
    boss_floor_clear_all();
    bog_water_t = 0;
    if (act >= 3) bog_leeches_clear();
    bog_act = act;
    bog_beats = 0;
    bog_tri = 0;
    bog_drunk = 0;
    bog_open = 0;
    spores_clear();
    if (bog_set == 1) upload(0);
    if (act == 3) {
        cinder_fire_clear_all();
        cinder_fire_reset();
        bog_palette(0);
        begin(BM_TEAR);
        draw_body();                     // a gasp's or slack's cells: set 0 now
        boss_voice(BOG_SKIN, BOSS_VOICE_PHASE);
        return;
    }
    begin(BM_REST);
    draw_body();
    clear_floor();
    grow_bladders();
    if (act == 2) {
        bog_flood_t = 1;                 // the stunner: the mire rises now
        boss_voice(BOG_SKIN, BOSS_VOICE_PHASE);
    }
}

// ------------------------------------------------------------ Swallow

// The omen (#1639): the bog rises from the walls until only the root
// islands are dry, and the heart's double contraction pulls under whatever
// stands in it. Every other attack stops: spores, the flood and the beat
// hold, and two bladders (west, east) ripen for the vein answer.
static void doom_begin(void) {
    u8 b;
    roots_clear();
    spores_clear();
    water_clear();
    bog_leeches_clear();
    if (bog_act == 2) {
        cinder_fire_clear_all();
        cinder_fire_reset();
        bog_palette(0);
        bog_flood_t = FLOOD_EVERY;
        bog_flood_left = 0;
    }
    if (bog_mode == BM_SLACK) draw_valve();
    begin(BM_REST);
    bog_open = 0;
    boss_doom_reset();
    for (b = 0; b < BOG_ISLES; ++b)
        boss_doom_safe(bog_isle_x[b], bog_isle_y[b], BOG_ISLE_W, BOG_ISLE_H);
    for (b = 0; b < 2; ++b) {
        bog_pulse[b] = 0;
        bog_bl[b] = BL_RIPE;
        bog_bl_t[b] = 255;               // it holds through the omen
        draw_vein(b, 1);
        draw_bladder(b);
    }
    boss_doom_begin();
    bog_doom = 1;
    bog_doom_burst = 0;
    ++bog_doomed;
    boss_voice(BOG_SKIN, BOSS_VOICE_ATTACK);
}

// The strike's end, or the cancel: the act's own bladders come back (the
// doom's restore puts the room's floor over the islands), and the gap runs.
static void doom_done(void) {
    u8 b;
    bog_doom = 0;
    bog_doom_wait = BOG_DOOM_GAP;
    if (bog_act >= 3) {
        clear_floor();
        return;
    }
    if (bog_mode == BM_GASP) {
        draw_floor();
        return;
    }
    for (b = 0; b < BOG_BLADDERS; ++b) bog_pulse[b] = 0;
    grow_bladders();
}

// A vein burst in the omen. The second drains the bog: no strike, and the
// heart gasps (Act IV's raw heart, with no bladders of its own, opens).
static void doom_burst(void) {
    u8 b;
    if (++bog_doom_burst < 2) {
        boss_doom_repaint();             // the burst's floor keeps the island's calm
        return;
    }
    boss_doom_cancel();
    bog_doom = 2;
    // The bog drains: every bladder left goes with it, so none is ripe in
    // the gasp (a second burst there would gasp again).
    for (b = 0; b < BOG_BLADDERS; ++b) {
        bog_pulse[b] = 0;
        if (bog_bl[b] == BL_DEAD) continue;
        bog_bl[b] = BL_DEAD;
        draw_bladder(b);
        draw_vein(b, 0);
    }
    if (bog_act < 3) {
        gasp();
        return;
    }
    // The raw heart has no gasp art: it holds the beat, wide open.
    begin(BM_GASP);
    bog_open = LONG(GASP_TICKS);
    room_shake(2, 16);
    boss_voice(BOG_SKIN, BOSS_VOICE_PHASE);
}

// Every tick of the heart while a Swallow runs. 1 while the omen holds.
static u8 doom_tick(void) {
    u8 d = boss_doom_tick(), b;
    if (d == DOOM_STRUCK || d == DOOM_SPARED) {
        // The bog drops back; the heart lies open on its slack.
        bog_doom = 2;
        for (b = 0; b < BOG_BLADDERS; ++b) {
            bog_pulse[b] = 0;
            bog_bl_t[b] = 0;
            bog_bl[b] = (act_mask[bog_act] >> b & 1) ? 1 : BL_DEAD;
        }
        begin(BM_SLACK);
        bog_open = DOOM_RECOVER_TICKS;
        draw_valve();
        return 0;
    }
    if (d == DOOM_IDLE) {
        doom_done();
        return 0;
    }
    return d == DOOM_OMEN;
}

// ------------------------------------------------------------ the fight

void bog_spawn(entity_t *core) BANKED {
    // The generic Miasma Bloom and its quarter-health repeat are spent: the
    // heart's acts are its crises (colossus_signature.c, bits 7 and 5).
    core->ai_data[3] |= 0xA0;
    // The campaign heart is BOG_HP (Easy keeps BOG_EASY_HP_PCT of it). Boss
    // Rush and the post-win descent (bosses_beaten >= 9, #1523) keep the HP
    // colossus_spawn_hp gave it.
    if (!rush_active && run_state.bosses_beaten < BOG_DESCENT_STAGE) {
        core->hp = BOG_HP;
        if (core->ai_data[6]) core->ai_data[6] = core->hp;
    }
    if (RUN_IS_EASY() && !rush_active && run_state.bosses_beaten < BOG_DESCENT_STAGE) {
        core->hp = (u8)((u16)core->hp * BOG_EASY_HP_PCT / 100u);
        if (core->ai_data[6]) core->ai_data[6] = core->hp;
    }
    cinder_fire_reset();                 // boss_overlay rule 4: the pools are ours
    bog_mode = BM_REST;
    bog_t = 0;
    bog_open = 0;
    bog_dead = 0;
    bog_set = 0;
    bog_act = 0;
    bog_loaded = 0;
    bog_lit = 0;
    bog_clock = 0;
    bog_clink = 0;
    bog_beats = 0;
    bog_tri = 0;
    bog_drunk = 0;
    bog_flood_t = 0;
    bog_flood_k = 0;
    bog_bog_pal = 0;
    bog_doom = 0;
    bog_doom_burst = 0;
    bog_doomed = 0;
    bog_leeches_risen = 0;
    bog_doom_wait = 0;
    bog_water_t = 0;
    bog_water_k = 0;
    bog_roots_due = 0;
    bog_web_px = bog_web_py = 0;         // no spot yet: the hero is never there
    bog_flood_left = 0;
    bog_floor_run = 0;
    bog_roots_reset();
    boss_doom_reset();
    boss_floor_reset();
    {
        u8 b;
        for (b = 0; b < 6; ++b) bog_hurts[b] = 0;
        for (b = 0; b < BOG_BLADDERS; ++b) {
            bog_pulse[b] = 0;
            bog_bl_t[b] = 0;
            bog_bl[b] = (act_mask[0] >> b & 1) ? 1 : BL_DEAD;
        }
    }
    spores_clear();
    pin(core);
}

static entity_t *find_core(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
            && e->ai_data[2] == BOG_SKIN)
            return e;
    return 0;
}

void bog_stamp(void) BANKED {
    if (bog_dead) {
        upload(3);
        draw_body();
        return;
    }
    if (!find_core()) return;
    upload(bog_set);
    load_palettes(bog_open ? 1 : 0);
    draw_body();
    if (bog_mode != BM_TEAR && bog_act < 3) draw_floor();
    set_box();
    if (bog_bog_pal) {
        bog_bog_pal = 0;                 // the room draw relit the room
        bog_palette(1);
        cinder_fire_repaint();
    }
    if (bog_doom == 1) {
        u8 b;
        for (b = 0; b < 2; ++b)
            if (bog_bl[b] != BL_DEAD) {
                draw_vein(b, 1);
                draw_bladder(b);
            }
        boss_doom_repaint();
    } else {
        boss_floor_repaint();
        bog_roots_repaint(0, 0, 0, 0);
    }
}

void bog_tick(entity_t *core, u8 busy) BANKED {
    u8 lit, b;
    if (bog_dead) return;
    BOSS_LIES_OPEN(bog_open);
    if (!bog_loaded) {
        upload(bog_set);
        draw_body();
        draw_floor();
        set_box();
        load_palettes(0);
        bog_loaded = 1;
    }
    if (boss_act != bog_act) {
        if (boss_act > bog_act && !EASY && !rush_active) {
            u16 h = (u16)core->hp + BOG_PHASE_HP;
            u8 top = core->ai_data[6] ? core->ai_data[6] : BOG_HP;
            core->hp = h > top ? top : (u8)h;
        }
        act_begin(boss_act);
    }
    if (bog_open) --bog_open;
    if (bog_clink) --bog_clink;
    if (bog_doom_wait) --bog_doom_wait;
    if (bog_doom && doom_tick()) {
        // The omen: the heart holds its double contraction, flushing.
        pin(core);
        lit = (boss_doom_left() & 8) ? 4 : 0;
        if ((core->ai_data[7] & 1) && !boss_flash_t) lit = 2;
        if (lit != bog_lit || (!(++bog_clock & 7) && !boss_flash_t)) load_palettes(lit);
        return;
    }
    if (!bog_doom && bog_act && bog_doomed == 0 && !bog_doom_wait && !busy
        && bog_mode == BM_REST && bog_beats >= BOG_DOOM_BEAT
        && (!br_stage || br_stage == BR_STAYS)) {
        doom_begin();
        pin(core);
        return;
    }
    spores_tick();
    boss_floor_tick();
    water_tick();
    if (bog_flood_left) --bog_flood_left;
    if (bog_act == 2 && bog_flood_t && --bog_flood_t == 0) {
        if (br_stage || bog_roots_due) {
            bog_flood_t = 1;             // the web first
        } else {
            flood();
            bog_flood_t = FLOOD_EVERY;
        }
    }
    if (bog_act == 2 && cinder_fire_tick()) hurt(1, 4);
    if (!busy) {
        if (CURTAIN_LIVE()) kit_curtain_tick();
        pulses_tick();
        for (b = 0; b < BOG_BLADDERS; ++b)
            if (bog_bl[b] == BL_RIPE && bog_mode != BM_GASP && --bog_bl_t[b] == 0)
                drain(core, b);
        mode_tick(core);
        roots_tick();
    }
    pin(core);
    if (!bog_open) {
        u8 j = large_boss_index;
        if (j < MAX_ENTITIES) {
            enemy_status_kind[j] = 0;
            enemy_status_ticks[j] = 0;
        }
    }
    lit = bog_open ? 1 : 0;
    if (bog_mode == BM_SWELL && (bog_t & 4)) lit = 4;
    if ((core->ai_data[7] & 1) && !boss_flash_t) lit = 2;
    if (lit != bog_lit || (!(++bog_clock & 7) && !boss_flash_t)) load_palettes(lit);
}

// ------------------------------------------------------------ combat

static u8 overlap(const entity_t *s, i16 x0, i16 y0, i16 w, i16 h) {
    i16 sx = s->x, sy = s->y;
    return sx + (s->hitbox >> 4) > x0 && sx < x0 + w
        && sy + (s->hitbox & 15) > y0 && sy < y0 + h;
}

static void clink(void) {
    if (bog_clink) return;
    bog_clink = 8;
    sfx_play(SFX_TICK);
}

u8 bog_shot(const entity_t *shot) BANKED {
    i16 bx = (i16)BOG_TX * 8, by = (i16)BOG_TY * 8;
    u8 b;
    if (bog_dead) return 0;
    // A ripe bladder bursts; a growing one is stiff and lets the shot by.
    for (b = 0; b < BOG_BLADDERS; ++b) {
        if (bog_bl[b] != BL_RIPE) continue;
        if (!overlap(shot, (i16)bog_bl_x[b] * 8, (i16)bog_bl_y[b] * 8, 16, 16)) continue;
        bog_bl[b] = BL_DEAD;
        draw_bladder(b);
        draw_vein(b, 0);
        boss_floor_repaint();            // a vein under bog water stays water
        fx_spawn(SPR_FX_IMPACT, 6, (i16)bog_bl_x[b] * 8 + 4, (i16)bog_bl_y[b] * 8 + 4, 12);
        sfx_play(SFX_WEAK);
        {   // the vein withers back into the bark and splits it (never the kill)
            entity_t *c = &entities[large_boss_index];
            c->hp = c->hp > BOG_BURST_DMG ? (u8)(c->hp - BOG_BURST_DMG) : 1;
            c->ai_data[7] = 8;
        }
        if (bog_doom == 1) doom_burst();
        else if (all_burst() && bog_act < 3) gasp();
        return BOG_SHOT_ARMOUR;
    }
    if (!overlap(shot, bx, by, BOG_W * 8, BOG_H * 8)) return 0;
    if (bog_mode == BM_GASP && bog_open) return 1;
    if (bog_open && overlap(shot, bx + BOG_VALVE_PX - 8, by + BOG_VALVE_PY - 8,
                           BOG_VALVE_PW + 16, BOG_VALVE_PH + 16))
        return 1;
    clink();
    return BOG_SHOT_ARMOUR;
}

u8 bog_draw(u8 oam) BANKED {
    entity_t *e = &entities[large_boss_index];
    large_boss_oam_base = 255;
    if (e->ai_data[7]) --e->ai_data[7];
    return oam;
}

u8 bog_shut(u8 j) BANKED {
    entity_t *e = &entities[j];
    if (!BOG_LIVE() || e->ai_data[0] != ENEMY_STONE_SENTINEL
        || !(e->ai_data[3] & 1) || e->ai_data[2] != BOG_SKIN) return 0;
    return !bog_open;
}

void bog_fall(void) BANKED {
    if (!BOG_LIVE() || bog_dead) return;
    if (bog_doom) {
        boss_doom_cancel_now();
        bog_doom = 0;
    }
    spores_clear();
    bog_roots_clear();
    bog_roots_due = 0;
    boss_floor_clear_all();
    boss_floor_live = 0;
    bog_water_t = 0;
    bog_leeches_clear();
    cinder_fire_clear_all();
    cinder_fire_reset();
    bog_palette(0);
    clear_floor();
    bog_dead = 1;
    bog_open = 0;
    begin(BM_REST);
    upload(3);
    draw_body();
    gh_box_w = gh_box_h = 0;
}
