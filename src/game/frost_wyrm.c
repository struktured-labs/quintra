#pragma bank 53   /* pinned: banks 1-31 are full (CLAUDE.md) */
// The Frost Wyrm (#1505): the stage-4 Colossus as an 80x48 BG-tile wyrm.
// Spec: docs/superpowers/specs/2026-12-17-frost-wyrm-overhaul.md
//
// The body is the pipeline art (scripts/gen_wyrm_tiles.py) on bank-1 BG
// tiles 72.., drawn straight to VRAM and never into room_tilemap: procgen
// parity and tile behaviour are untouched, the hero is kept out by the
// statue box (golem_huge.h), and a cell the body leaves is rebuilt by
// room_floor_cell. The as-built fight moves the whole 10x6 body: it slides
// between three posts on the north wall (the sway) and lunges south (the
// bite). Its head opens after a bite (longer on a miss), when a throat
// shot chokes an inhale, and when it surfaces in the whiteout.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/boss_rush.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/fight_relief.h"
#include "game/frost_wyrm.h"
#include "game/wyrm_limbs.h"
#include "game/wyrm_claws.h"
#include "game/bullet_kit.h"
#include "game/bogheart.h"
#include "game/harkstone.h"
#include "game/hydra_bar.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/hud.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "generated/enemies.h"
#include "generated/stages.h"

#include "game/frost_wyrm_tiles_gen.h"
#include "game/duskharrow.h"

#define EASY RUN_IS_EASY()
#define LONG(t) (EASY ? (u8)((t) + ((t) >> 1)) : (u8)(t))
#define ATTR_BODY (0x08 | 5)
#define ATTR_HEAD (0x08 | 6)
#define ATTR_WRECK (0x08 | BGPAL_FLOOR)
// The eyes' OBJ tiles: the top of the stage's SPR_BOSS_BIG slot, whose
// generic 32x32 art no Frost draw uses.
#define EYE_TILE (SPR_BOSS_BIG + 14)
#define EYE_GAP 14                       // the right eye, px right of the left
#define TX_MIN 1
#define TX_MAX 17                        // 17 + 10: the east wall at 27

static const u8 post_tx[3] = { 2, 9, 16 };

u8 wy_mode;
u8 wy_open;
u8 wy_dead;
u8 wy_tx, wy_ty;
u8 wy_sunk;
u8 wy_set;
u8 wy_eye_x, wy_eye_y;
u8 wy_eye_hits;
u8 wy_t;                     // ticks in this mode (tests pin it)
static u8 wy_goal;           // post, bite row or pending recovery duration
static u8 wy_next;           // what follows a sway (WM_REAR or WM_INHALE)
static u8 wy_beat;           // cycles: picks bite or breath
u8 wy_act;                   // the act the wyrm has set up
static u8 wy_loaded;         // the body's tiles are in VRAM (and the eyes)
static u8 wy_lit;            // palette state loaded
static u8 wy_clock;
static u8 wy_rows;           // Act III: rows still standing while it sinks
static u8 wy_clink;          // clink cool-down
static u8 wy_white;          // the room palettes are the blizzard's
static u8 wy_ice_t;          // ticks to the next icicle volley
static u8 wy_tri;            // 0..2 each tick: a third-tick cadence with no %
static u8 wy_act_cycles;     // cycles begun in this act (the doom's clock)
static u8 wy_dooms;          // Doom Strikes this act
static u8 wy_slams;          // cycles since the last slam (#1904)
// Global for the pilots: the marks are on screen (SPR_SHIELD_AURA).
u8 wy_ic_x[ICICLES], wy_ic_y[ICICLES], wy_ic_t[ICICLES];
#define ic_t wy_ic_t
static u16 wy_bright[3][4];  // the room's own floor, wall and door colours
static void pillars_paint(void);

// ------------------------------------------------------------ palettes

// Colour 0 is the live floor's main shade (2 in every arena), so the art's
// open pixels read as floor, in the whiteout too; 1 ice, 2 outline, 3 frost (the stage's boss ramp). Palette 6 is the
// head's: it glows while the head is open and flashes on a tell.
static void load_palettes(u8 lit) {
    u16 body[4], head[4];
    const u16 *pal = boss_stage_pal[WYRM_SKIN];
    body[0] = head[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    body[1] = head[1] = pal[2];
    body[2] = head[2] = pal[1];
    body[3] = head[3] = pal[3];
    if (lit & 1) {
        // Only the centre 4x3 tiles take damage. Keep the coils icy and
        // the head gold through the closing pulse and white hit flash.
        head[1] = (lit & 8) ? 0x37BF : 0x069F;
        head[2] = 0x2007;
        head[3] = 0x7FFF;
        if (lit & 2) body[1] = 0x7FFF;
    } else if (lit & 2) {                // the hit flash
        body[1] = head[1] = 0x7FFF;
        head[3] = 0x7FFF;
    } else if (lit & 4) {                // a tell: the eyes and the jaw flash
        head[1] = 0x7F40;
        head[3] = 0x7FFF;
    }
    palette_bg_load(5, body);
    palette_bg_load(6, head);
    wy_lit = lit;
}

// Half way to a colour: the floor to the blue of deep ice, the walls and
// doors to a paler rim, so the room's edges read at a glance.
static u16 half_to(u16 c, u8 r, u8 g, u8 b) {
    r = (u8)((u8)(r + ((u8)c & 31)) >> 1);
    g = (u8)((u8)(g + ((u8)(c >> 5) & 31)) >> 1);
    b = (u8)((u8)(b + ((u8)(c >> 10) & 31)) >> 1);
    return (u16)(r | ((u16)g << 5) | ((u16)b << 10));
}
#define ICE(c) half_to((c), 6, 14, 25)
#define RIM(c) half_to((c), 16, 24, 31)

static const u8 white_slots[3] = { BGPAL_FLOOR, BGPAL_WALL, BGPAL_DOOR };

// Act III: the floor, wall and door go to the blue of deep ice while the wyrm
// is under it. It was a blizzard, bleached near white: with the body gone too,
// players took it for a broken, blank screen (#1720, #1902), and his white
// bullets were lost on it.
static void whiteout(u8 on) {
    u8 i, k;
    u16 c[4];
    palette_bg_defer = 1;
    if (on) {
        for (i = 0; i < 3; ++i) {
            for (k = 0; k < 4; ++k) {
                if (!wy_white) wy_bright[i][k] = palette_bg_shadow[white_slots[i]][k];
                c[k] = i ? RIM(wy_bright[i][k]) : ICE(wy_bright[i][k]);
            }
            palette_bg_load(white_slots[i], c);
        }
    } else if (wy_white) {
        // The room's own palettes, never wy_bright: it is read off the live
        // ones, so a Will wash on screen would come back for good (#1720).
        room_status_blind_visual(0);
    }
    palette_bg_defer = 0;
    wy_white = on;
}

// ------------------------------------------------------------ the body

static void upload(u8 set) {
    const u8 *src = set == 2 ? wwreck_tiles : set ? wcrack_tiles : wyrm_tiles;
    const u8 *runs = set == 2 ? wwreck_runs : set ? wcrack_runs : wyrm_runs;
    u8 n = set == 2 ? WWRECK_RUNS : set ? WCRACK_RUNS : WYRM_RUNS;
    VBK_REG = 1;
    while (n--) {
        set_bkg_data(runs[0], runs[1], src);
        src += (u16)runs[1] * 16;
        runs += 2;
    }
    VBK_REG = 0;
    set_sprite_data(EYE_TILE, 2, wyrm_eye_obj);
}

// The head: columns 3..6 of rows 3..5 (wyrm_head_cells; test_frost_wyrm.py
// holds the two together), and the throat its lowest row (wyrm_throat_cells).
#define HEAD_X 3
#define HEAD_Y 3
#define HEAD_W 4
#define HEAD_H 3

// One body row r at (tx, ty + r): the set's picture, the open throat while it
// inhales. Blank cells show the room's own floor. The whole body is drawn at
// each step of a sway or a bite.
static void draw_row(u8 tx, u8 ty, u8 r, u8 wreck) {
    u8 x, tile[WYRM_W], at[WYRM_W];
    u8 head = !wreck && (u8)(r - HEAD_Y) < HEAD_H;
    const u8 *m = wreck ? wwreck_map : wy_set ? wcrack_map : wyrm_map;
    m += (u8)(r * WYRM_W);
    for (x = 0; x < WYRM_W; ++x) {
        u8 t = *m++;
        if (head && (u8)(x - HEAD_X) < HEAD_W) {
            if (r == HEAD_Y + HEAD_H - 1
                && (wy_mode == WM_INHALE || wy_mode == WM_BREATH || wy_mode == WM_DOOM))
                t = (wy_set ? wcrack_throat : wyrm_throat)[(u8)(x - HEAD_X)];
            at[x] = ATTR_HEAD;
        } else {
            at[x] = wreck ? ATTR_WRECK : ATTR_BODY;
        }
        tile[x] = t;
        if (t == 0xFF) room_floor_cell((u8)(tx + x), (u8)(ty + r), &tile[x], &at[x]);
    }
    VBK_REG = 0; set_bkg_tiles(tx, (u8)(ty + r), WYRM_W, 1, tile);
    VBK_REG = 1; set_bkg_tiles(tx, (u8)(ty + r), WYRM_W, 1, at);
    VBK_REG = 0;
}

// The room's own cells back over row y, columns x0..x0+w-1.
static void floor_row(u8 x0, u8 y, u8 w) {
    u8 x, tile[WYRM_W], at[WYRM_W];
    for (x = 0; x < w; ++x)
        room_floor_cell((u8)(x0 + x), y, &tile[x], &at[x]);
    VBK_REG = 0; set_bkg_tiles(x0, y, w, 1, tile);
    VBK_REG = 1; set_bkg_tiles(x0, y, w, 1, at);
    VBK_REG = 0;
}

static void draw_body(void) {
    u8 r;
    for (r = 0; r < WYRM_H; ++r) draw_row(wy_tx, wy_ty, r, 0);
}

static void clear_body(void) {
    u8 r;
    for (r = 0; r < WYRM_H; ++r) floor_row(wy_tx, (u8)(wy_ty + r), WYRM_W);
}

static void set_box(void) {
    gh_box_x = wy_tx;
    gh_box_y = wy_ty;
    gh_box_w = wy_sunk ? 0 : WYRM_W;
    gh_box_h = wy_sunk ? 0 : WYRM_H;
}

// ------------------------------------------------------------ the hero

static void hurt(u8 damage) {
    if (player.iframes || player.shield_timer) return;
    if (EASY) damage = 1;
    damage = fight_colossus_soak(damage);
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = 50;
    fight_hurt_feedback(damage, SFX_HURT);   // #1645: 0 is a block
}

// The body came down on the hero: put them beside it (the nearest clear
// side) and, if `bite`, bite. The statue box's own test.
static u8 hero_in(u8 tx, u8 ty) {
    i16 bx = (i16)tx * 8, by = (i16)ty * 8;
    i16 px = player.x, py = player.y;
    return !(px + 13 < bx || px + 2 >= bx + WYRM_W * 8
             || py + 15 < by || py + 8 >= by + WYRM_H * 8);
}

static u8 crush(u8 bite) {
    i16 bx = (i16)wy_tx * 8, by = (i16)wy_ty * 8;
    i16 bw = WYRM_W * 8, bh = WYRM_H * 8;
    i16 px = player.x, py = player.y;
    i16 cx[4], cy[4];
    u8 k;
    // The fangs reach the hero's whole sprite, not only the feet box: a
    // hero against the south wall (feet at y 120, the deepest lunge's edge)
    // was never bitten, and every bite stuck 0 px above them (review).
    u8 fangs = bite && !(px + 13 < bx + 24 || px + 2 >= bx + 56
                         || py + 15 < by || py >= by + bh);
    if (!fangs && !hero_in(wy_tx, wy_ty)) return 0;
    // Only the jaws bite: the head's 32 columns (body px 24..56). A bite of
    // the whole 80px body could not be dodged from under the head in the
    // tell (48 px to clear). A lunge's coils chill for 2 (#1505 balance):
    // clear of the jaws is the quick dodge, clear of the whole column the
    // safe one.
    if (bite && !fangs) bite = 2;
    cx[0] = px; cy[0] = by + bh + 1;          // south first: the open floor
    cx[1] = bx - 17; cy[1] = py;
    cx[2] = bx + bw + 1; cy[2] = py;
    cx[3] = px; cy[3] = by - 17;
    if (px + 8 > bx + (bw >> 1)) { cx[1] = bx + bw + 1; cx[2] = bx - 17; }
    for (k = 0; k < 4; ++k)
        if (room_player_position_clear(cx[k], cy[k])) {
            player.x = cx[k];
            player.y = cy[k];
            break;
        }
    room_shake(2, 10);
    if (bite == 1) {
        if (wy_mode == WM_BITE) boss_touch_hurt(TOUCH_SIGNATURE);   // #1828
        else hurt(3);             // up through the ice, under the hero: its own
        return 2;                 // move, under the stage's share as ever
    }
    // The coils only brush a hero who stepped out of the jaws: the one body
    // hit that keeps the stage's share (#1756, #1828).
    if (bite == 2) hurt(2);
    return 1;                       // a shove: the coils, or no bite
}

// ------------------------------------------------------------ moves

// Move the body to (tx, ty): the new picture over the old, the uncovered
// cells back to floor. One tile at a time (a sway or a lunge step).
static u8 move_to(u8 tx, u8 ty, u8 bite) {
    u8 otx = wy_tx, oty = wy_ty, r;
    wy_tx = tx;
    wy_ty = ty;
    for (r = 0; r < WYRM_H; ++r) draw_row(tx, ty, r, 0);
    if (tx > otx) for (r = 0; r < WYRM_H; ++r) floor_row(otx, (u8)(oty + r), (u8)(tx - otx));
    else if (tx < otx) for (r = 0; r < WYRM_H; ++r)
        floor_row((u8)(tx + WYRM_W), (u8)(oty + r), (u8)(otx - tx));
    if (ty > oty) for (r = oty; r < ty; ++r) floor_row(tx, r, WYRM_W);
    else if (ty < oty) for (r = (u8)(ty + WYRM_H); r < (u8)(oty + WYRM_H); ++r)
        floor_row(tx, r, WYRM_W);
    set_box();
    r = crush(bite);
    boss_touch_arrived(WYRM_SKIN);
    return r;
}

static u8 hero_col(void) { return (u8)((player.x + 8) >> 3); }

// The post nearest the hero: the head's column (body x + 3..6) on them.
static u8 nearest_post(void) {
    u8 c = hero_col(), k, best = 0, bd = 255;
    for (k = 0; k < 3; ++k) {
        u8 h = (u8)(post_tx[k] + 5);
        u8 d = c > h ? (u8)(c - h) : (u8)(h - c);
        if (d < bd) { bd = d; best = k; }
    }
    return post_tx[best];
}

// Pin the core on the head (or the eyes, under the ice).
static void pin(entity_t *core) {
    if (wy_sunk) {
        core->x = wy_eye_x;
        core->y = wy_eye_y;
    } else {
        core->x = (i16)wy_tx * 8 + 28;
        core->y = (i16)wy_ty * 8 + 26;
    }
}

static void begin(u8 mode) {
    wy_mode = mode;
    wy_t = 0;
}

// ------------------------------------------------------------ icicles

// wyrm_icicles.c: the marks and their fall; a hit is dealt here.
#define icicles_tick() { if (wyrm_icicles_tick()) hurt(EASY ? 1 : 2); }
#define icicles_drop() wyrm_icicles_drop()
#define icicles_clear() (ic_t[0] = ic_t[1] = ic_t[2] = 0)

// ------------------------------------------------------------ breath

static void breath(entity_t *core) {
    u8 a, slot, lo = EASY ? 15 : 14, hi = EASY ? 17 : 18;
    i16 x = (i16)wy_tx * 8 + 40, y = (i16)wy_ty * 8 + 48;
    (void)core;
    boss_projectile_batch(1);
    for (a = lo; a <= hi; ++a) {
        slot = boss_projectile_spawn(x, y, a, BOSS_SHOT_WAVE, 0, 1);
        if (slot != 0xFF) entities[slot].ai_data[5] = (u8)(0x80 | QSTATUS_SLOW);
    }
    boss_projectile_batch(0);
    // Its own voice, never the shared roar (test_boss_motion_voices).
    boss_voice(WYRM_SKIN, BOSS_VOICE_ATTACK);
}

// ------------------------------------------------------------ the acts

static void surface(u8 tx, u8 ty, u8 bite) {
    // Brought up early (a new act, his eyes hit, a batted core): no strike comes,
    // so the crack's wind-up stops too, unless an icicle shares it.
    if (!bite && wy_mode == WM_CRACK && wy_t < FLOOR_SMALL_FRAMES
        && !(ic_t[0] | ic_t[1] | ic_t[2])) sfx_floor_stop();
    boss_floor_clear_all();              // the ice closes as it breaks out
    wy_sunk = 0;
    wy_tx = tx;
    wy_ty = ty;
    draw_body();
    set_box();
    crush(bite);
    room_shake(2, 16);
    boss_voice(WYRM_SKIN, BOSS_VOICE_PHASE);
}

static u8 clamp_tx(i16 v) {
    if (v < TX_MIN) return TX_MIN;
    if (v > TX_MAX) return TX_MAX;
    return (u8)v;
}

static u8 clamp_ty(i16 v) {
    if (v < WYRM_REST_TY) return WYRM_REST_TY;
    if (v > WYRM_BITE_TY) return WYRM_BITE_TY;
    return (u8)v;
}

// Surface with the head on the eyes (the head's cells are body x 3..6,
// y 3..5; the left eye sits at body px 29, 28).
static void surface_at_eyes(u8 bite) {
    surface(clamp_tx(((i16)wy_eye_x - 29) >> 3), clamp_ty(((i16)wy_eye_y - 28) >> 3), bite);
    wy_open = LONG(WY_SURFACE_TICKS);
    begin(WM_STUCK);
}

// Thin Ice (#1581): under the whiteout, the floor cracks round the hero and
// opens as freezing water (boss_floor BF_WATER: it slows, and chills for 1
// every second). Three by two tiles centred on the hero's feet.
static void thin_ice(void) {
    i16 tx = (((i16)player.x + 8) >> 3) - 1, ty = (((i16)player.y + 12) >> 3);
    if (tx < 1) tx = 1;
    if (tx > 24) tx = 24;
    if (ty < 2) ty = 2;
    if (ty > 14) ty = 14;
    boss_floor_add(BF_WATER, (u8)tx, (u8)ty, 3, 2, 48, 150);
}

// Rimelings (#1581): two Frost Lancers come out of the north corners when
// Acts II and IV begin, unless two adds already stand. Each keeps its own
// telegraphed ice charge; a lancer's hit slows.
static void rimelings(void) {
    static const u8 rx[2] = { 3, 24 };
    u8 i, k, alive = 0;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] != ENEMY_STONE_SENTINEL) alive++;
    if (alive >= 2) return;
    tiles_load_frost_lancer_sprite();
    for (k = 0; k < 2 && alive < 2; ++k) {
        i16 dx = (i16)rx[k] * 8 - player.x, dy = 13 * 8 - player.y;
        u8 idx;
        if (dx > -32 && dx < 32 && dy > -32 && dy < 32) continue;
        idx = enemy_spawn(ENEMY_FROST_LANCER, rx[k], 13);
        if (idx == 0xFF) break;
        entities[idx].hp = EASY ? 4 : 8;
        fx_spawn(SPR_SHIELD_AURA, 5, (i16)rx[k] * 8, 13 * 8, 24);
        alive++;
    }
}

static void act_begin(u8 act) {
    boss_doom_cancel();                  // the vault refreezes: no strike
    boss_floor_clear_all();
    if (wy_mode == WM_DOOM) begin(WM_IDLE);
    if (act == 1 || act == 3) rimelings();
    wy_act = act;
    wy_act_cycles = 0;
    wy_dooms = 0;
    if (act == 2 && !wy_sunk) {
        whiteout(1);
        wy_set = 1;                      // the shell cracks (#1904), then he sinks
        upload(1);
        draw_body();
        wy_rows = WYRM_H;
        wy_open = 0;
        begin(WM_SINK);
        wy_eye_hits = 0;
    }
    if (act == 3) {
        if (wy_white) whiteout(0);
        wy_set = 1;
        upload(1);
        wy_open = 0;
        if (wy_sunk) surface(post_tx[1], WYRM_REST_TY, 0);
        else draw_body();
        begin(WM_IDLE);                  // after it: surface asks if he was cracking
        if (wy_ty > WYRM_REST_TY) begin(WM_RETRACT);
    }
}

// ------------------------------------------------------------ the fight

void wyrm_spawn(entity_t *core) BANKED {
    // The generic Crucifix and its quarter-health repeat are spent: the
    // wyrm's acts are its crises (colossus_signature.c, bits 7 and 5).
    core->ai_data[3] |= 0xA0;
    // The table's 112 lasted a minute against the arena pilot once it read
    // the fight (#1505 balance): the wyrm takes WYRM_HP outside Boss Rush.
    if (!rush_active) {
        core->hp = WYRM_HP;
        if (core->ai_data[6]) core->ai_data[6] = core->hp;
    }
    if (RUN_IS_EASY() && !rush_active) {
        core->hp = (u8)((u16)core->hp * WYRM_EASY_HP_PCT / 100u);
        if (core->ai_data[6]) core->ai_data[6] = core->hp;
    }
    wy_limb[0] = wy_limb[1] = wy_slams = wy_claws = 0;
    wy_mode = WM_IDLE;
    wy_t = 0;
    wy_open = 0;
    wy_dead = 0;
    wy_sunk = 0;
    wy_set = 0;
    wy_beat = 0;
    wy_act = 0;
    wy_loaded = 0;
    wy_lit = 0;
    wy_clock = 0;
    wy_rows = 0;
    wy_clink = 0;
    wy_white = 0;
    wy_eye_hits = 0;
    wy_ice_t = 120;
    wy_act_cycles = 0;
    wy_dooms = 0;
    boss_doom_reset();
    boss_floor_reset();
    wy_tx = post_tx[1];
    wy_ty = WYRM_REST_TY;
    icicles_clear();
    pin(core);
}

void colossus_body_spawn(entity_t *core) BANKED {
    if (core->ai_data[2] == HARK_SKIN) harkstone_spawn(core);
    else if (core->ai_data[2] == WYRM_SKIN) wyrm_spawn(core);
    else if (core->ai_data[2] == BOG_SKIN) bog_spawn(core);
    // #1582: Duskharrow keeps its OBJ body; the module runs the room.
    else if (core->ai_data[2] == DUSK_SKIN) dusk_spawn(core);
    // #1659: the Blood Hydra's campaign HP (hydra_bar.c).
    else if (core->ai_data[2] == HYDRA_SKIN) hydra_bar_hp(core);
}

static entity_t *find_core(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
            && e->ai_data[2] == WYRM_SKIN)
            return e;
    return 0;
}

void wyrm_stamp(void) BANKED {
    u8 r;
    if (wy_dead) {
        upload(2);
        for (r = 0; r < WYRM_H; ++r) draw_row(wy_tx, wy_ty, r, 1);
        return;
    }
    if (!find_core()) return;
    upload(wy_set);
    load_palettes(wy_open ? 1 : 0);
    if (!wy_sunk) {
        if (wy_mode == WM_SINK) {
            for (r = (u8)(WYRM_H - wy_rows); r < WYRM_H; ++r) draw_row(wy_tx, wy_ty, r, 0);
        } else {
            draw_body();
        }
    }
    set_box();
    if (wy_loaded) wyrm_limbs_stamp();   // else the first tick loads them
    if (wy_white) {
        wy_white = 0;                    // the room draw relit the room
        whiteout(1);
    }
    boss_floor_repaint();
    if (wy_mode == WM_DOOM && boss_doom_live()) {
        boss_doom_repaint();
        pillars_paint();
    }
}

// ------------------------------------------------------------ Absolute Zero

// The three ice pillars: crystal tiles in the doom's calm palette, the top
// two rows of each shelter (the doom's own cells() paints the floor below).
static const u8 shelter_tx[3] = { WY_DOOM_TX0, WY_DOOM_TX1, WY_DOOM_TX2 };
static const u8 shelter_ty[3] = { WY_DOOM_TY0, WY_DOOM_TY1, WY_DOOM_TY2 };

static void pillars_paint(void) {
    u8 tile[WY_DOOM_W], at[WY_DOOM_W], k, r;
    tile[0] = tile[1] = BGT_CRYSTAL;
    at[0] = at[1] = BGPAL_CRYSTAL;
    for (k = 0; k < 3; ++k)
        for (r = 0; r < 2; ++r) {
            u8 tx = shelter_tx[k], ty = (u8)(shelter_ty[k] + r);
            VBK_REG = 0; set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), WY_DOOM_W, 1, tile);
            VBK_REG = 1; set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), WY_DOOM_W, 1, at);
            VBK_REG = 0;
        }
}

// Acts II and IV (not the whiteout), on the act's third cycle; Act IV's
// thaw brings it a second time three cycles later. Never on a sunk wyrm.
static u8 doom_due(void) {
    if (wy_sunk || (wy_act != 1 && wy_act != 3)) return 0;
    if (wy_dooms >= (wy_act == 3 ? 2 : 1)) return 0;
    return wy_act_cycles == (u8)(WY_DOOM_CYCLE + wy_dooms * WY_DOOM_CYCLE);
}

static void doom_start(void) {
    u8 i;
    entity_t *e = entities;
    // The cold takes the Rimelings: the omen is the only thing to read.
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_FROST_LANCER) {
            fx_spawn(SPR_FX_IMPACT, 5, e->x, e->y, 10);
            entity_kill(i);
        }
    icicles_clear();
    wy_dooms++;
    {
        u8 k;
        for (k = 0; k < 3; ++k)
            boss_doom_safe(shelter_tx[k], shelter_ty[k], WY_DOOM_W, WY_DOOM_H);
    }
    boss_doom_begin();
    pillars_paint();
    draw_body();                         // the throat opens
    room_shake(1, 12);
    boss_voice(WYRM_SKIN, BOSS_VOICE_PHASE);
}

// The next cycle: sway to the hero's post if the head is not on them, then
// a bite, or (Act II on, every other cycle) an inhale. The act's doom cycle
// sways to the centre post and breathes Absolute Zero instead.
static void next_cycle(void) {
    u8 breathes = wy_act == 1 || (wy_act == 3 && !EASY);
    wy_beat++;
    wy_act_cycles++;
    if (doom_due()) {
        wy_next = WM_DOOM;
        wy_goal = post_tx[1];
        if (wy_goal != wy_tx) begin(WM_SWAY);
        else begin(WM_DOOM);
        return;
    }
    wy_next = (breathes && (wy_beat & 1)) ? WM_INHALE : WM_REAR;
    if (wy_act < 2 && ++wy_slams >= 3) {     // every third cycle (#1904)
        wy_slams = 0;
        wy_next = WM_SLAM;
    }
    wy_goal = nearest_post();
    if (wy_goal != wy_tx) begin(WM_SWAY);
    else begin(wy_next);
}

static void mode_tick(entity_t *core) {
    u8 t = ++wy_t;
    if (++wy_tri >= 3) wy_tri = 0;
    switch (wy_mode) {
    case WM_IDLE:
        // Acts I and II: his limbs spread first (#1904), the curtains wait.
        if (wy_act < 2) {
            u8 tell = wyrm_spread_ticks();
            if (t < tell) break;
            t -= tell;
            if (t < 21) wyrm_volley((u8)(t + 4), wy_beat);
            if (t >= LONG(50)) next_cycle();
            break;
        }
        if (wyrm_beat_tick(t)) next_cycle();    // the claws' beats (#1904)
        break;
    case WM_SWAY:
        if (t < 16) break;                       // the lean
        if (t & 3) break;                        // a tile every 4 ticks
        if (wy_tx != wy_goal) {
            move_to(wy_tx < wy_goal ? (u8)(wy_tx + 1) : (u8)(wy_tx - 1), wy_ty, 0);
        } else {
            begin(wy_next);
        }
        break;
    case WM_SLAM:
        if (wyrm_slam_tick(t)) begin(WM_REAR);
        break;
    case WM_REAR:
        if (t == 1) {
            // The bite's row: the head's lowest row onto the hero's.
            i16 row = (((i16)player.y + 12) >> 3) - 5;
            if (row < WYRM_REST_TY + 2) row = WYRM_REST_TY + 2;
            wy_goal = clamp_ty(row);
            boss_voice(WYRM_SKIN, BOSS_VOICE_ATTACK);
        }
        if (t >= LONG(WY_REAR_TICKS)) begin(WM_BITE);
        break;
    case WM_BITE:
        if (t & 1) break;                        // a row every 2 ticks
        // A clean dodge earns a longer counter. Even a landed bite has
        // a recovery so a player learning the fight sees the target.
        if (move_to(wy_tx, (u8)(wy_ty + 1), 1) == 2) {
            wy_goal = LONG(WY_BITTEN_TICKS);
        } else if (wy_ty >= wy_goal) {
            wy_goal = LONG(WY_STUCK_TICKS);
            room_shake(1, 8);
        } else break;
        begin(WM_RECOVER);
        break;
    case WM_RECOVER:
        // The lunge still reaches the back wall. Pull clear before
        // starting the timer so the player can actually get underneath.
        if (wy_ty > WY_RECOVER_TY) {
            if (!(t & 1)) move_to(wy_tx, (u8)(wy_ty - 1), 0);
            break;
        }
        wy_open = wy_goal;
        sfx_play(SFX_WEAK);
        begin(WM_STUCK);
        break;
    case WM_STUCK:
    case WM_CHOKE:
        wyrm_guard_tick(t);
        if (!wy_open) begin(wy_sunk ? WM_GLIDE : wy_act == 2 ? WM_SINK : WM_RETRACT);
        if (wy_mode == WM_SINK) wy_rows = WYRM_H;
        break;
    case WM_RETRACT:
        if (wy_tri) break;
        if (wy_ty > WYRM_REST_TY) move_to(wy_tx, (u8)(wy_ty - 1), 0);
        else begin(WM_IDLE);
        break;
    case WM_INHALE:
        if (t == 1) { draw_body(); sfx_play(SFX_TICK); }
        if ((t & 7) == 0) {
            i16 x = (i16)wy_tx * 8 + 40, y = (i16)wy_ty * 8 + 56;
            fx_spawn(SPR_SHIELD_AURA, 5, x - 4 + (i16)(rng_next_u8() & 15) - 8,
                     y + (i16)(rng_next_u8() & 15), 8);
        }
        // Act IV's thaw breathes sooner: a choke needs the hero in place.
        if (t >= (wy_act >= 3 && !EASY ? 40 : LONG(WY_INHALE_TICKS))) begin(WM_BREATH);
        break;
    case WM_DOOM:
        // boss_doom_tick (wyrm_tick) runs the omen and the strike; the
        // frost gathers in front of the jaws meanwhile.
        if (t == 1) doom_start();
        if ((t & 3) == 0) {
            i16 x = (i16)wy_tx * 8 + 40, y = (i16)wy_ty * 8 + 56;
            fx_spawn(SPR_SHIELD_AURA, 5, x - 12 + (i16)(rng_next_u8() & 31) - 8,
                     y + (i16)(rng_next_u8() & 31), 8);
        }
        break;
    case WM_BREATH:
        if (t == 16) breath(core);
        if (t >= 20) { begin(WM_IDLE); draw_body(); }
        break;
    case WM_SINK:
        // One row a 3 ticks goes under, top first.
        if (wy_tri) break;
        if (wy_rows) {
            floor_row(wy_tx, (u8)(wy_ty + WYRM_H - wy_rows), WYRM_W);
            --wy_rows;
        }
        if (!wy_rows) {
            wy_sunk = 1;
            set_box();
            wy_eye_x = (u8)(wy_tx * 8 + 29);
            wy_eye_y = (u8)(wy_ty * 8 + 28);
            begin(WM_GLIDE);
        }
        break;
    case WM_GLIDE:
        if (t == 30 || t == 70) thin_ice();
        // A beat first (#1904): his eyes draw back north, out of the hero's
        // reach. Then they glide in, a pixel every other tick.
        if (!wyrm_beat_tick(t)) {
            wy_goal = t;
            if (wy_eye_y > 37) wy_eye_y -= 2;
            break;
        }
        if (!(t & 1)) {
            u8 hx = (u8)(player.x + 1), hy = (u8)(player.y + 4);
            if (wy_eye_x < hx) wy_eye_x++; else if (wy_eye_x > hx) wy_eye_x--;
            if (wy_eye_y < hy) wy_eye_y++; else if (wy_eye_y > hy) wy_eye_y--;
            if (wy_eye_y < 36) wy_eye_y = 36;
            if (wy_eye_y > 76) wy_eye_y = 76;
        }
        if (t >= (u8)(wy_goal + LONG(40))) begin(WM_CRACK);
        break;
    case WM_CRACK:
        if ((t & 7) == 0)
            fx_spawn(SPR_FX_IMPACT, 1, (i16)wy_eye_x + 3, (i16)wy_eye_y + 12, 10);
        if (t == 1) sfx_floor_wind();
        if (t >= LONG(WY_CRACK_TICKS)) { sfx_floor_strike(); surface_at_eyes(1); }
        break;
    }
}

void wyrm_tick(entity_t *core, u8 busy) BANKED {
    u8 lit;
    if (!WYRM_LIVE()) return;
    // The old Spider's blink (enemy_boss_motion.c case 3) and web volley
    // never run: their timers are held.
    core->vx = 90;
    core->ai_data[1] = 200;
    BOSS_LIES_OPEN(wy_open || wy_sunk);
    if (!wy_loaded) {
        // The stage's art lands after the room draw on a stage change
        // (room.c): the tiles go up on the first tick.
        // Rise at a post clear of the hero (the arena door can be under one).
        u8 k;
        // The room draw stamped the body at the centre post: take it back
        // to floor before rising elsewhere, or it stays as a ghost (review).
        if (hero_in(wy_tx, wy_ty)) clear_body();
        for (k = 0; k < 3 && hero_in(wy_tx, wy_ty); ++k)
            wy_tx = post_tx[(u8)(2 - k)];
        upload(wy_set);
        draw_body();
        set_box();
        load_palettes(0);
        wyrm_limbs_stamp();
        wy_loaded = 1;
    } else if (wy_act < 2) {             // not on the first tick: the HUD
        wyrm_limbs_tick();               // must leave his palettes that frame
    } else {
        wyrm_limbs_clear();
        wyrm_claws_tick();
    }
    if (boss_act != wy_act) {
        if (boss_act > wy_act && !EASY && !rush_active) {
            u16 h = (u16)core->hp + WY_PHASE_HP;
            u8 top = core->ai_data[6] ? core->ai_data[6] : WYRM_HP;
            core->hp = h > top ? top : (u8)h;     // the vault refreezes it
        }
        act_begin(boss_act);
    }
    if (wy_open) --wy_open;
    if (wy_clink) --wy_clink;
    {
        u8 d = boss_doom_tick();
        if (wy_mode == WM_DOOM && (d == DOOM_STRUCK || d == DOOM_SPARED)) {
            // The breath froze the room: the jaws hang open, spent.
            boss_voice(WYRM_SKIN, BOSS_VOICE_ATTACK);
            wy_open = LONG(WY_DOOM_OPEN);
            begin(WM_STUCK);
            draw_body();
        }
    }
    icicles_tick();
    boss_floor_tick();
    if (!busy) {
        if (wy_mode == WM_DOOM) {
            // No icicles under the omen: it is the only thing to read.
        } else if (!busy && !wy_sunk && --wy_ice_t == 0) {
            wy_ice_t = wy_act >= 3 ? (EASY ? LONG(60) : WY_ICE_EVERY_4) : LONG(90);
            icicles_drop();
        } else if (!busy && wy_sunk && --wy_ice_t == 0) {
            wy_ice_t = EASY ? LONG(120) : WY_ICE_EVERY_SUNK;
            icicles_drop();
        }
        mode_tick(core);
    }
    pin(core);
    if (!wy_open) {
        // Shut, the wyrm shrugs off a poison or a burn.
        // The core is the large boss (procgen.c): its index, not
        // core - entities, which SDCC divides by 28 every frame.
        u8 j = large_boss_index;
        if (j < MAX_ENTITIES) {
            enemy_status_kind[j] = 0;
            enemy_status_ticks[j] = 0;
        }
    }
    lit = wy_open ? 1 : 0;
    if (wy_open && wy_open <= WY_CLOSE_WARN && (wy_open & 4)) lit |= 8;
    if (!wy_open && (wy_mode == WM_REAR || wy_mode == WM_INHALE || wy_mode == WM_DOOM
         || (wy_mode == WM_SWAY && wy_t < 16))
        && (wy_t & 4)) lit = 4;
    if ((core->ai_data[7] & 1) && !boss_flash_t) lit |= 2;
    if (lit != wy_lit || (!(++wy_clock & 7) && !boss_flash_t)) {
        load_palettes(lit);
        // A Will wash or a Pack close reloads the room's palettes.
        if (wy_white && palette_bg_shadow[BGPAL_FLOOR][3] != ICE(wy_bright[0][3])) {
            wy_white = 0;
            whiteout(1);
        }
    }
}

// ------------------------------------------------------------ combat

static u8 overlap(const entity_t *s, i16 x0, i16 y0, i16 w, i16 h) {
    // Each axis: -size < shot - box < extent, as one unsigned range test.
    u8 r = (u8)(s->hitbox & 15);
    if ((u16)(s->y - y0 + r - 1) >= (u16)(h + r - 1)) return 0;
    r = (u8)(s->hitbox >> 4);
    return (u16)(s->x - x0 + r - 1) < (u16)(w + r - 1);
}

static void clink(void) {
    if (wy_clink) return;
    wy_clink = 8;
    sfx_play(SFX_TICK);
}

u8 wyrm_shot(const entity_t *shot) BANKED {
    i16 bx = (i16)wy_tx * 8, by = (i16)wy_ty * 8;
    if (wy_dead) return 0;
    // A batted core flies on to his head, or his eyes (#1904).
    if (shot->ai_data[6] == KIT_BATTED)
        return wy_sunk ? overlap(shot, wy_eye_x, wy_eye_y, EYE_GAP + 8, 8)
                       : overlap(shot, bx + 24, by + 24, 32, 24);
    if (wy_sunk) {
        if (wy_mode != WM_GLIDE && wy_mode != WM_CRACK) return 0;
        if (!overlap(shot, wy_eye_x, wy_eye_y, EYE_GAP + 8, 8)) return 0;
        sfx_play(SFX_WEAK);
        if (++wy_eye_hits >= WY_EYE_HITS) {
            wy_eye_hits = 0;
            surface_at_eyes(0);              // stunned: no bite
        }
        return WYRM_SHOT_ARMOUR;
    }
    if (wy_mode == WM_SINK && wy_rows < WYRM_H)
        by += (i16)(WYRM_H - wy_rows) * 8;   // only what still stands
    if (!overlap(shot, bx, by, WYRM_W * 8, (i16)(wy_ty * 8 + WYRM_H * 8) - by)) return 0;
    // The head: body px 24..56 x 24..48.
    if (overlap(shot, bx + 24, (i16)wy_ty * 8 + 24, 32, 24)) {
        if (wy_open) return 1;
        // The open throat (the head's lowest row) chokes the inhale.
        if ((wy_mode == WM_INHALE || (wy_mode == WM_DOOM && boss_doom_live()))
            && overlap(shot, bx + 24, (i16)wy_ty * 8 + 40, 32, 8)) {
            // Absolute Zero chokes too (#1581): no strike, a longer stun.
            if (wy_mode == WM_DOOM) {
                boss_doom_cancel();
                wy_open = LONG(WY_DOOM_CHOKE);
            } else {
                wy_open = LONG(WY_CHOKE_TICKS);
            }
            wy_mode = WM_CHOKE;
            wy_t = 0;
            draw_body();                         // the throat shuts
            sfx_play(SFX_WEAK);
            room_shake(1, 8);
            return WYRM_SHOT_ARMOUR;
        }
    }
    clink();
    return WYRM_SHOT_ARMOUR;
}

extern u8 boss_bar_prop;  // reset by boss_bar_track before every draw

u8 wyrm_draw(u8 oam) BANKED {
    entity_t *e = &entities[large_boss_index];
    i16 x, y;
    large_boss_oam_base = 255;
    if (wy_open) boss_bar_prop = 0x0D;  // Harkstone's gold bar, even off camera
    if (e->ai_data[7]) --e->ai_data[7];
    if (wy_claws) oam = wyrm_claws_draw(oam, e->palette);
    if (!wy_sunk) return oam;
    x = (i16)wy_eye_x - room_camera_x + 8;
    y = (i16)wy_eye_y - room_camera_y + 16;
    if (x < 0 || x > 160 + EYE_GAP || y < 8 || y > 160) return oam;
    set_sprite_tile(oam, EYE_TILE);
    set_sprite_prop(oam, e->palette);
    move_sprite(oam, (u8)x, (u8)y);
    set_sprite_tile((u8)(oam + 1), EYE_TILE + 1);
    set_sprite_prop((u8)(oam + 1), e->palette);
    move_sprite((u8)(oam + 1), (u8)(x + EYE_GAP), (u8)y);
    return (u8)(oam + 2);
}

void wyrm_core_home(void) BANKED {
    if (wy_dead) return;
    sfx_play(SFX_WEAK);
    room_shake(2, 10);
    if (wy_sunk) {
        surface_at_eyes(0);              // knocked up through the ice
        return;
    }
    if (wy_open < LONG(WY_CORE_OPEN)) wy_open = LONG(WY_CORE_OPEN);
    if (wy_mode != WM_DOOM && wy_mode != WM_SINK) begin(WM_STUCK);
}

u8 wyrm_shut(u8 j) BANKED {
    entity_t *e = &entities[j];
    if (!WYRM_LIVE() || e->ai_data[0] != ENEMY_STONE_SENTINEL
        || !(e->ai_data[3] & 1) || e->ai_data[2] != WYRM_SKIN) return 0;
    return !wy_open;
}

void wyrm_fall(void) BANKED {
    u8 r;
    if (!WYRM_LIVE() || wy_dead) return;
    boss_doom_cancel_now();
    boss_floor_clear_all();
    boss_floor_live = 0;                 // the FLOOR guest is free again
    icicles_clear();
    wyrm_limbs_clear();
    if (wy_white) whiteout(0);
    if (!wy_sunk) clear_body();
    wy_dead = 1;
    wy_claws = 0;
    wy_open = 0;
    wy_sunk = 0;
    // The wreck stands where the body was (or, under the ice, where the
    // head would have surfaced), in the floor palette: 5 and 6 are the
    // HUD's again.
    if (wy_mode == WM_GLIDE || wy_mode == WM_CRACK) {
        wy_tx = clamp_tx(((i16)wy_eye_x - 29) >> 3);
        wy_ty = clamp_ty(((i16)wy_eye_y - 28) >> 3);
    }
    upload(2);
    for (r = 0; r < WYRM_H; ++r) draw_row(wy_tx, wy_ty, r, 1);
    gh_box_w = gh_box_h = 0;
}
