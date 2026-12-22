#pragma bank 52   // own bank, clear of Harkstone's 49 and Briar Crown's 51
// The Kiln King (#1480): stage 3's Colossus once the Kilnback pack has
// fused. A 64x48 walking kiln drawn in BG tiles; the firebox door is its one
// weak point. Three routes open the door: Stoke (it opens to breathe fire),
// Backdraft (shoot all three smoking chimneys shut) and, in Act IV, a
// meltdown charge into a wall that cracks it open. See kiln.h and the design
// doc (docs/superpowers/specs/2026-12-17-kiln-king-overhaul.md).
#include <gb/gb.h>
#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/cinder_big.h"
#include "game/entity.h"
#include "game/boss_doom.h"
#include "game/fight_relief.h"
#include "game/kiln.h"
#include "game/kiln_bar.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "game/kiln_tiles_gen.h"

u8 kiln_on;
u8 kiln_dead;
u8 kiln_tx, kiln_ty;
u8 kiln_mode;
u8 kiln_t;
u8 kiln_door;
u8 kiln_chim[3];
u8 kiln_chim_t[3];
u8 kiln_heat;

static u8 kset;                      // 0 standing, 1 cracked, 2 wreck
static u8 act_seen;
static u8 next_chim;                 // Act II: the next chimney to smoke
static u8 beat;                      // Stokes and charges so far this act
static u8 idle_t;                    // the idle cycle's clock
static u8 charge_dir;                // 0 E, 1 W, 2 S, 3 N
static u8 clink_cool;
static u8 dead_room;
static u8 anchor_j;                  // the Colossus anchor's slot
static u8 last_hp;
static u8 hurt_flash;
static u8 doom_d;                    // kiln_bar_tick's answer this frame
// The pack's armour counters (enemy_cinder.c), kept by the kiln's armour
// too: headless tests tell a clink from SFX_HIT by them.
extern u8 cinder_armor_sparks;
extern u8 cinder_clink_count;

#define EASY RUN_IS_EASY()
// Easy (§9): the windows and the smoke last half again as long.
#define LONG(n) (EASY ? (u8)((n) + ((n) >> 1)) : (u8)(n))
#define STOKE_TELL   24
#define STOKE_OPEN   72
#define STOKE_OPEN3  56          // Act III: the kiln is hot, it breathes short
#define BACKDRAFT    150
#define PUFF         16
#define SMOKE        96
#define RING_EVERY   32
#define LURCH_TELL   12
#define CHARGE_TELL  20
#define CRACKED      90
#define CHANNEL_BURN 64
#define SLAG_WARN    32

// ------------------------------------------------------------ BG cells

static void put(u8 x, u8 y, u8 t, u8 a) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    __critical {
        VBK_REG = 0;
        while (STAT_REG & 2) ;
        *p = t;
        VBK_REG = 1;
        while (STAT_REG & 2) ;
        *p = a;
        VBK_REG = 0;
    }
}

static void upload(void) {
    const u8 *runs, *data;
    u8 n, i;
    if (kset == 0) { runs = kiln_runs; data = kiln_tiles; n = KILN_RUNS; }
    else if (kset == 1) { runs = kcrack_runs; data = kcrack_tiles; n = KCRACK_RUNS; }
    else { runs = kwreck_runs; data = kwreck_tiles; n = KWRECK_RUNS; }
    VBK_REG = 1;
    for (i = 0; i < n; ++i) {
        set_bkg_data(runs[i * 2], runs[i * 2 + 1], data);
        data += (u16)runs[i * 2 + 1] << 4;
    }
    VBK_REG = 0;
}

// Colour 0 is the arena floor's main shade, so the art's open pixels read
// as floor (as the Golem's). 1 brick, 2 outline, 3 ember. Palette 6 is the
// firebox door's: it glows on the Stoke tell and burns white when open.
static const u16 heat_brick[5] = {
    BGR555(17, 6, 3), BGR555(22, 8, 3), BGR555(27, 11, 4), BGR555(31, 16, 6), BGR555(31, 24, 14)
};
static const u16 heat_line[5] = {
    BGR555(3, 0, 0), BGR555(6, 1, 0), BGR555(9, 2, 0), BGR555(12, 3, 0), BGR555(16, 6, 1)
};

static void load_palettes(void) {
    u16 body[4], door[4];
    u8 h = kiln_heat > 4 ? 4 : kiln_heat;
    body[0] = door[0] = boss_arena_floor_palette[2];
    body[1] = door[1] = heat_brick[h];
    body[2] = door[2] = heat_line[h];
    body[3] = door[3] = BGR555(31, 30, 10);
    if (kset == 2) {
        // The wreck has cooled: ash brick, cold dark eyes.
        body[1] = BGR555(11, 7, 6);
        body[2] = BGR555(3, 1, 1);
        body[3] = BGR555(20, 18, 14);
    } else if (hurt_flash & 2) {
        body[1] = door[1] = BGR555(31, 31, 31);
        body[3] = door[3] = BGR555(31, 31, 31);
    }
    if (kiln_door) {
        door[1] = BGR555(31, 26, 8);
        door[3] = (sys_time & 4) ? BGR555(31, 31, 31) : BGR555(31, 31, 20);
    } else if (kiln_mode == KM_STOKE && (kiln_t & 4)) {
        door[3] = BGR555(31, 12, 2);
    } else if (kiln_mode == KM_DOOM) {
        door[1] = BGR555(31, 26, 8);
        door[3] = (kiln_t & 4) ? BGR555(31, 31, 31) : BGR555(31, 20, 4);
    }
    palette_bg_load(KILN_PAL_BODY, body);
    palette_bg_load(KILN_PAL_GLOW, kset == 2 ? body : door);
}

static u8 is_door_cell(u8 i, u8 *k) {
    const u8 *cells = kset ? kcrack_door_cells : kiln_door_cells;
    u8 n = kset ? 12 : 8, j;
    if (kset == 2) return 0;
    for (j = 0; j < n; ++j)
        if (cells[j] == i) { *k = j; return 1; }
    return 0;
}

// The tile and attribute one body cell shows now.
static u8 cell_tile(u8 i, u8 *attr) {
    const u8 *map = kset == 0 ? kiln_map : kset == 1 ? kcrack_map : kwreck_map;
    u8 t = map[i], k;
    *attr = 0x08 | KILN_PAL_BODY;
    if (is_door_cell(i, &k)) {
        *attr = 0x08 | KILN_PAL_GLOW;
        if (!kiln_door) t = kset ? kcrack_door_shut[k] : kiln_door_shut[k];
    } else if (kset == 0 && i >= 1 && i <= 6) {
        u8 c = (u8)((i - 1) >> 1), s = kiln_chim[c];
        if (s == KC_SMOKE || (s == KC_PUFF && (kiln_chim_t[c] & 4)))
            t = kiln_smoke[i - 1];
        else if (s == KC_CHOKED) t = kiln_choke[i - 1];
    }
    return t;
}

static void draw_cell(u8 i) {
    u8 a, t = cell_tile(i, &a);
    u8 x = (u8)(kiln_tx + (i & 7)), y = (u8)(kiln_ty + (i >> 3));
    if (t == 0xFF) room_floor_cell(x, y, &t, &a);   // the floor shows
    put(x, y, t, a);
}

static void draw_all(void) {
    u8 i;
    for (i = 0; i < KILN_W * KILN_H; ++i) draw_cell(i);
}

static void draw_door(void) {
    const u8 *cells = kset ? kcrack_door_cells : kiln_door_cells;
    u8 n = kset ? 12 : 8, j;
    if (kset == 2) return;
    for (j = 0; j < n; ++j) draw_cell(cells[j]);
}

static void draw_chimney(u8 c) {
    draw_cell((u8)(1 + c * 2));
    draw_cell((u8)(2 + c * 2));
}

// The floor under the body, rebuilt as the room draw made it (room_floor_cell):
// WRAM has no room for a copy. Pools under the body were cleared on arrival.
static void restore_floor(void) {
    u8 i, t, a;
    for (i = 0; i < KILN_W * KILN_H; ++i) {
        u8 x = (u8)(kiln_tx + (i & 7)), y = (u8)(kiln_ty + (i >> 3));
        room_floor_cell(x, y, &t, &a);
        put(x, y, t, a);
    }
}

// ------------------------------------------------------------ geometry

// Body rectangle in world pixels.
#define BX ((u8)(kiln_tx << 3))
#define BY ((u8)(kiln_ty << 3))
#define TX_MIN 2
#define TX_MAX 18                // 28-tile arena: a tile of floor to the wall
#define TY_MIN 2
#define TY_MAX 9

// The champion's feet against the body, inset: the chimney tops and the
// corners are safe. ox/oy test a candidate position (in tiles).
static u8 body_touches_player(u8 tx, u8 ty) {
    u8 px = (u8)(player.x + 8), py = (u8)(player.y + 12);
    u8 x = (u8)(tx << 3), y = (u8)(ty << 3);
    return px >= (u8)(x + 4) && px < (u8)(x + 60)
        && py >= (u8)(y + 12) && py < (u8)(y + 46);
}

static void door_box(u8 *x0, u8 *y0, u8 *x1, u8 *y1) {
    *x0 = (u8)(BX + 22); *x1 = (u8)(BX + 42);
    *y0 = (u8)(BY + (kset ? 29 : 24)); *y1 = (u8)(BY + (kset ? 43 : 40));
}

// The anchor sits on the door; its 15x15 box is the door's centre.
static void place_anchor(entity_t *e) {
    e->x = FIX8((u8)(BX + 24));
    e->y = FIX8((u8)(BY + (kset ? 28 : 24)));
    e->hitbox = 0xFF;
}

static void hurt(void) {
    u8 taken;
    if (player.iframes || player.shield_timer) return;
    taken = fight_colossus_soak(1);
    player.hp = (player.hp > taken) ? (u8)(player.hp - taken) : 0;
    player.iframes = EASY ? 150 : 36;
    if (fight_hurt_feedback(taken, SFX_HURT))   // #1645: 0 is a block
        room_shake(1, 8);
}

// A burned champion is shoved out of the kiln to its nearest open face, so a
// dash or a knockback that ends inside the brick costs one hit, not a burn
// every time the i-frames run out. Pixel by pixel, under the push contract
// (room_player_push_clear: walls, pillars, never through an exit).
static void push_out(void) {
    i16 cx = (i16)player.x + 8, cy = (i16)player.y + 12;
    i16 d[4];
    u8 k, best, n;
    d[0] = (i16)(cx - (BX + 3));             // west: centre to BX + 3
    d[1] = (i16)((BX + 60) - cx);            // east: centre to BX + 60
    d[2] = (i16)(cy - (BY + 11));            // north: centre to BY + 11
    d[3] = (i16)((BY + 46) - cy);            // south: centre to BY + 46
    for (n = 0; n < 4; ++n) {
        static const i8 sx[4] = { -1, 1, 0, 0 }, sy[4] = { 0, 0, -1, 1 };
        i16 x, y;
        u8 left;
        best = 0xFF;
        for (k = 0; k < 4; ++k)
            if (d[k] > 0 && d[k] <= 32 && (best == 0xFF || d[k] < d[best]))
                best = k;
        if (best == 0xFF) return;
        x = player.x; y = player.y;
        for (left = (u8)d[best]; left; --left) {
            if (!room_player_push_clear((i16)(x + sx[best]), (i16)(y + sy[best])))
                break;
            x = (i16)(x + sx[best]);
            y = (i16)(y + sy[best]);
        }
        if (!left) { player.x = x; player.y = y; return; }
        d[best] = 0;                         // walled that way: next face
    }
}

// Metallic ping: a rejected shot must not sound like damage (as the pack's).
static void clink(void) {
    if (clink_cool || sfx_melody_locked() || sfx_will_active) return;
    sfx_claim_channels(8, 8);
    NR10_REG = 0x00;
    NR11_REG = 0x00;
    NR12_REG = 0xC1;
    NR13_REG = (u8)(2008 & 0xFF);
    NR14_REG = 0x80 | (u8)(2008 >> 8);
    NR42_REG = 0x91;
    NR43_REG = 0x14;
    NR44_REG = 0x80;
    clink_cool = 8;
    cinder_clink_count++;
}

// ------------------------------------------------------------ moving

// Pools never lie under the body: a pool's saved floor would be brick.
static void clear_pools_at(u8 tx, u8 ty) {
    cinder_fire_clear_rect(tx, ty, KILN_W, KILN_H);
}

static void move_to(entity_t *e, u8 tx, u8 ty) {
    clear_pools_at(kiln_tx, kiln_ty);
    clear_pools_at(tx, ty);
    restore_floor();
    kiln_tx = tx;
    kiln_ty = ty;
    draw_all();
    place_anchor(e);
}

// One tile toward dir. Returns 0 at the wall, 2 when the champion is in the
// way (the step is not taken: the body never lands on the champion), 1 on a
// step.
static u8 step(entity_t *e, u8 dir) {
    u8 tx = kiln_tx, ty = kiln_ty;
    if (dir == 0) { if (tx >= TX_MAX) return 0; tx++; }
    else if (dir == 1) { if (tx <= TX_MIN) return 0; tx--; }
    else if (dir == 2) { if (ty >= TY_MAX) return 0; ty++; }
    else { if (ty <= TY_MIN) return 0; ty--; }
    if (body_touches_player(tx, ty)) return 2;
    move_to(e, tx, ty);
    return 1;
}

static u8 dir_to_player(void) {
    i16 dx = (i16)player.x + 8 - (i16)(BX + 32);
    i16 dy = (i16)player.y + 12 - (i16)(BY + 28);
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    if (ax >= ay) return dx >= 0 ? 0 : 1;
    return dy >= 0 ? 2 : 3;
}

// ------------------------------------------------------------ attacks

static void set_door(u8 open) {
    if (kiln_door == open) return;
    kiln_door = open;
    draw_door();
    if (open) sfx_play(SFX_DOOR);
}

// Stoke's flame tongue: two pools straight out under the door, lit once
// the door is open. Close heroes stand beside it, ranged ones beyond it.
static void tongue(u8 ttl) {
    u8 x = (u8)(BX + 32), y = (u8)(BY + 56);
    if (kiln_ty >= TY_MAX) return;          // flush to the south wall
    cinder_fire_add(x, y, 0, ttl, 2);
    if (kiln_ty < TY_MAX - 1) cinder_fire_add(x, (u8)(y + 16), 4, ttl, 2);
}

static void smoke_ring(u8 c) {
    u8 k;
    i16 x = (i16)BX + 16 + (i16)c * 16, y = (i16)BY + 4;
    boss_projectile_batch(1);
    for (k = 0; k < 6; ++k)
        boss_projectile_spawn(x, y, (u8)(k * 5 + (c << 1)), BOSS_SHOT_WAVE, 0, 1);
    boss_projectile_batch(0);
}

static void chimneys_tick(void) {
    u8 c;
    for (c = 0; c < 3; ++c) {
        u8 s = kiln_chim[c];
        if (s == KC_PUFF) {
            kiln_chim_t[c]++;
            if ((kiln_chim_t[c] & 3) == 0) draw_chimney(c);
            if (kiln_chim_t[c] >= PUFF) {
                kiln_chim[c] = KC_SMOKE;
                kiln_chim_t[c] = 0;
                draw_chimney(c);
            }
        } else if (s == KC_SMOKE) {
            kiln_chim_t[c]++;
            if ((kiln_chim_t[c] % RING_EVERY) == 1) smoke_ring(c);
            if (kiln_chim_t[c] >= LONG(SMOKE)) {
                kiln_chim[c] = KC_COLD;
                kiln_chim_t[c] = 0;
                draw_chimney(c);
            }
        }
    }
    // One chimney smokes at a time, then the next lights: a choked one
    // waits for the backdraft.
    for (c = 0; c < 3; ++c)
        if (kiln_chim[c] == KC_PUFF || kiln_chim[c] == KC_SMOKE) return;
    for (c = 0; c < 3; ++c) {
        u8 k = (u8)((next_chim + c) % 3);
        if (kiln_chim[k] == KC_COLD) {
            kiln_chim[k] = KC_PUFF;
            kiln_chim_t[k] = 0;
            next_chim = (u8)((k + 1) % 3);
            return;
        }
    }
}

static void chimneys_reset(void) {
    u8 c;
    for (c = 0; c < 3; ++c) {
        kiln_chim[c] = KC_COLD;
        kiln_chim_t[c] = 0;
        if (kset == 0) draw_chimney(c);
    }
}

// Act III's lava channels: three arms of pools pour from the kiln's foot
// (west, east, south); north of the kiln stays dry. 40 frames of warning
// (a pool's ttl counts its warning too).
static void channels(void) {
    u8 warn = EASY ? 60 : 40, k;
    u8 y = (u8)(BY + 40), cx = (u8)(BX + 32);
    for (k = 0; k < 3; ++k) {
        if (BX >= (u8)(28 + k * 24))
            cinder_fire_add((u8)(BX - 12 - k * 24), y, warn, (u8)(warn + CHANNEL_BURN), 3);
        if ((u16)BX + 76 + k * 24 < 216)
            cinder_fire_add((u8)(BX + 76 + k * 24), y, warn, (u8)(warn + CHANNEL_BURN), 3);
    }
    if (kiln_ty < TY_MAX - 1) cinder_fire_add(cx, (u8)(BY + 60), warn, (u8)(warn + CHANNEL_BURN), 3);
    if (kiln_ty < TY_MAX - 3) cinder_fire_add(cx, (u8)(BY + 84), warn, (u8)(warn + CHANNEL_BURN), 3);
    boss_voice(2, BOSS_VOICE_ATTACK);
}

// Slag bombs (Act III) and falling bricks (Act IV): marked where the
// champion stands, landing SLAG_WARN frames later.
static void bomb(u8 size, u8 ttl) {
    u8 x = (u8)(player.x + 8), y = (u8)(player.y + 12);
    cinder_fire_add_fair(x, y, SLAG_WARN, (u8)(SLAG_WARN + ttl), size, 0xFF, 0xFF);
}

// Act III opens on the stunner: the kiln ramps to white heat and a mortar
// seam wave bursts from every side.
static void seam_wave(void) {
    u8 k;
    i16 x = (i16)BX + 32, y = (i16)BY + 28;
    boss_projectile_batch(1);
    for (k = 0; k < 12; ++k)
        boss_projectile_spawn(x, y, (u8)((k * 8 + 1) / 3), BOSS_SHOT_ARC, 0, 1);
    boss_projectile_batch(0);
    room_shake(2, 24);
}

// ------------------------------------------------------------ the fight

static void begin(u8 mode) {
    kiln_mode = mode;
    kiln_t = 0;
    if (mode == KM_IDLE) idle_t = 0;
}

static void act_change(entity_t *e) {
    act_seen = boss_act;
    set_door(0);
    begin(KM_IDLE);
    beat = 0;
    kiln_bar_act();
    if (boss_act >= 3) {
        // Act IV: bricks fall off, the chimneys collapse: the cracked kiln.
        clear_pools_at(kiln_tx, kiln_ty);
        kset = 1;
        kiln_heat = 2;
        chimneys_reset();
        upload();
        draw_all();
        place_anchor(e);
        room_shake(3, 30);
    } else if (boss_act == 2) {
        chimneys_reset();
        kiln_heat = 0;
    }
    load_palettes();
}

// Kiln Eruption (#1580, boss bar v2): the door burns white, every chimney
// smokes, and the floor floods with lava but for three slag islands.
// Choking all three chimneys smothers it (armor()); Act IV has none.
static void doom_begin(void) {
    u8 c;
    begin(KM_DOOM);
    kiln_bar_doom_begin();
    if (kset == 0)
        for (c = 0; c < 3; ++c) {
            kiln_chim[c] = KC_SMOKE;
            kiln_chim_t[c] = 0;
            draw_chimney(c);
        }
    load_palettes();
}

static void doom_tick(void) {
    if (kiln_t < 255) kiln_t++;
    if ((kiln_t & 3) == 0) load_palettes();
    if ((kiln_t & 15) == 0) room_shake(1, 4);
    if (doom_d == DOOM_STRUCK || doom_d == DOOM_SPARED) {
        // Spent: it stands split open, the door wide.
        chimneys_reset();
        begin(KM_CRACKED);
        set_door(1);
        load_palettes();
    } else if (!boss_doom_live()) {
        chimneys_reset();
        begin(KM_IDLE);
    }
}

static void idle_tick(entity_t *e) {
    u8 act = boss_act;
    u8 t = ++idle_t;
    kiln_t = t;
    // Act III's opening ramp: brick to white heat over 48 frames.
    if (act == 2 && kiln_heat < 4 && (t & 15) == 0) {
        kiln_heat++;
        load_palettes();
        if (kiln_heat == 4) seam_wave();
    }
    // The white flash lasts a beat, then the kiln glows orange-hot.
    if (act == 2 && kiln_heat == 4 && t == 72) {
        kiln_heat = 3;
        load_palettes();
    }
    if (act == 2 && t == 20) channels();
    if (act == 2 && (t == 70 || (!EASY && t == 86))) bomb(2, 40);
    if (act >= 3 && (t & 31) == 16) bomb(2, 24);
    if (act >= 3 && t == 60) kiln_bar_brick_fall();      // #1580
    if (t == 40 || t == 100) {
        // The lurch keeps idle_t: the cycle resumes where it left off.
        kiln_mode = KM_LURCH;
        kiln_t = 0;
        return;
    }
    if (t >= 120) {
        beat++;
        if (kiln_bar_doom_due(beat)) {
            doom_begin();
            return;
        }
        if (act >= 3 && !EASY && (beat & 1)) begin(KM_CHARGE);
        else begin(KM_STOKE);
        boss_voice(2, BOSS_VOICE_ATTACK);
    }
    (void)e;
}

static void stoke_tick(void) {
    u8 tell = LONG(STOKE_TELL);
    u8 open = boss_act == 2 ? LONG(STOKE_OPEN3) : LONG(STOKE_OPEN);
    kiln_t++;
    if (kiln_t < tell) {
        if ((kiln_t & 3) == 0) load_palettes();
        if ((kiln_t & 7) == 0) sfx_play(SFX_TICK);
        return;
    }
    if (kiln_t == tell) {
        set_door(1);
        tongue(open);
        load_palettes();
        return;
    }
    if (kiln_t >= (u8)(tell + open)) {
        set_door(0);
        load_palettes();
        begin(KM_IDLE);
    }
}

static void backdraft_tick(void) {
    kiln_t++;
    if (kiln_t == 1) {
        set_door(1);
        load_palettes();
        room_shake(2, 20);
        boss_voice(2, BOSS_VOICE_PHASE);
    }
    if (kiln_t >= LONG(BACKDRAFT)) {
        set_door(0);
        chimneys_reset();
        load_palettes();
        begin(KM_IDLE);
    }
}

static void lurch_tick(entity_t *e) {
    kiln_t++;
    if (kiln_t == 1) charge_dir = dir_to_player();
    if (kiln_t < LURCH_TELL) return;
    step(e, charge_dir);
    room_shake(1, 6);
    kiln_mode = KM_IDLE;         // idle_t was kept
}

static void charge_tick(entity_t *e) {
    u8 r;
    kiln_t++;
    if (kiln_t == 1) { charge_dir = dir_to_player(); sfx_play(SFX_ROAR); }
    if (kiln_t < CHARGE_TELL) {
        if ((kiln_t & 3) == 0) room_shake(1, 4);
        return;
    }
    if (kiln_t & 1) return;                  // 4 px a frame, one tile a pair
    r = step(e, charge_dir);
    if (r == 1) return;
    if (r == 2) {                            // ran into the champion
        hurt();
        begin(KM_IDLE);
        return;
    }
    // The wall: it cracks open.
    room_shake(3, 24);
    sfx_play(SFX_DEATH);
    begin(KM_CRACKED);
    set_door(1);
    load_palettes();
}

static void cracked_tick(void) {
    if (++kiln_t >= CRACKED) {
        set_door(0);
        load_palettes();
        begin(KM_IDLE);
    }
}

// Player shots (§4, the readable rule). Over the brick line, only a smoking
// chimney catches a shot, and it chokes; anything else up there flies past.
// Below it the body is armour, except the open firebox door, which is left
// to combat. The door is in the kiln's face: only a shot from the front (or
// a steep diagonal) reaches it, as the brick around it takes side shots.
// The shared shot pipeline (combat_shot_hit.c): damage, flash, SFX_HIT,
// caps. magic.c, will_maxfx.c and hookshot.c call it the same way.
extern u8 combat_apply_player_shot_hit(entity_t *shot, u8 i, entity_t *ej,
                                       u8 j, u8 *giant_hits) BANKED;
static u8 soft_hits;

static void armor(entity_t *e) {
    u8 i, dx0, dy0, dx1, dy1;
    u8 j = (u8)(e - entities);
    soft_hits = 0;       // the pipeline's per-frame Convergence cap (#1480 review)
    door_box(&dx0, &dy0, &dx1, &dy1);
    (void)dy1;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *s = &entities[i];
        u8 x, y, rx;
        if (!(s->flags & EF_ACTIVE) || s->type != ENT_PROJECTILE
            || !(s->flags & EF_PLAYER_PROJ)) continue;
        x = (u8)(FIX8_TO_INT(s->x) + 3);
        y = (u8)(FIX8_TO_INT(s->y) + 3);
        if (x < BX || x >= (u8)(BX + 64) || y < BY || y >= (u8)(BY + 46))
            continue;
        if (y < (u8)(BY + 12)) {
            rx = (u8)(x - BX);
            if (kset == 0 && rx >= 10 && rx < 55) {
                u8 c = (u8)((rx - 10) / 15);
                if (kiln_chim[c] == KC_SMOKE) {
                    kiln_chim[c] = KC_CHOKED;
                    kiln_chim_t[c] = 0;
                    draw_chimney(c);
                    entity_kill(i);
                    sfx_play(SFX_WEAK);
                    fx_spawn(SPR_FX_IMPACT, 3, (i16)x - 3, (i16)y - 3, 10);
                    if (kiln_chim[0] == KC_CHOKED && kiln_chim[1] == KC_CHOKED
                        && kiln_chim[2] == KC_CHOKED && kiln_mode != KM_CHARGE) {
                        if (kiln_mode == KM_DOOM) kiln_bar_smother(e);
                        begin(KM_BACKDRAFT);
                    }
                }
            }
            continue;
        }
        if (x < (u8)(BX + 4) || x >= (u8)(BX + 60)) continue;
        // The open door and the sill under it: a shot from the front
        // passes the legs' row to the fire.
        if (kiln_door && x >= dx0 && x < dx1 && y >= dy0) continue;
        // Backdraft: the choked kiln is staggered and its whole brick is
        // soft, so the ranged route (choke from range) pays from any side.
        if (kiln_mode == KM_BACKDRAFT) {
            combat_apply_player_shot_hit(s, i, e, j, &soft_hits);
            if (s->flags & EF_ACTIVE) entity_kill(i);
            continue;
        }
        fx_spawn(SPR_FX_IMPACT, 1, (i16)x - 3, (i16)y - 3, 8);
        entity_kill(i);
        clink();
        if (cinder_armor_sparks < 255) cinder_armor_sparks++;
    }
}

void kiln_start(entity_t *e) BANKED {
    kiln_on = 1;
    kiln_dead = 0;
    anchor_j = (u8)(e - entities);
    kset = 0;
    kiln_heat = 0;
    kiln_door = 0;
    hurt_flash = 0;
    clink_cool = 0;
    next_chim = 0;
    beat = 0;
    act_seen = boss_act;
    begin(KM_IDLE);
    kiln_bar_start();
    kiln_chim[0] = kiln_chim[1] = kiln_chim[2] = KC_COLD;
    kiln_chim_t[0] = kiln_chim_t[1] = kiln_chim_t[2] = 0;
    // Stand up mid-arena, north of the champion's usual lane.
    kiln_tx = 10;
    kiln_ty = 3;
    if (body_touches_player(kiln_tx, kiln_ty)) kiln_ty = TY_MAX;
    clear_pools_at(kiln_tx, kiln_ty);
    upload();
    load_palettes();
    draw_all();
    place_anchor(e);
    last_hp = e->hp;
    e->state = 0;
}

void kiln_tick(entity_t *e, u8 damage) BANKED {
    (void)damage;
    if (!kiln_on) return;
    if (boss_act != act_seen) act_change(e);
    if (e->hp < last_hp) { hurt_flash = 8; }
    last_hp = e->hp;
    if (hurt_flash) {
        hurt_flash--;
        if (!(hurt_flash & 1)) load_palettes();
    } else if ((kiln_door && (sys_time & 3) == 0) || (sys_time & 15) == 0) {
        // Also every 16 frames: a room-wide palette restore (the act
        // change's flash) may have put another slot 5/6 back.
        load_palettes();
    }
    if (clink_cool) clink_cool--;
    doom_d = kiln_bar_tick();
    if (boss_act == 1 || boss_act == 2) {
        if (kiln_mode != KM_BACKDRAFT && kiln_mode != KM_DOOM) chimneys_tick();
    }
    switch (kiln_mode) {
        case KM_STOKE: stoke_tick(); break;
        case KM_BACKDRAFT: backdraft_tick(); break;
        case KM_LURCH: lurch_tick(e); break;
        case KM_CHARGE: charge_tick(e); break;
        case KM_CRACKED: cracked_tick(); break;
        case KM_DOOM: doom_tick(); break;
        default: idle_tick(e); break;
    }
    e->state = kiln_mode;
    if (body_touches_player(kiln_tx, kiln_ty)) {
        u8 was = player.iframes | player.shield_timer;
        hurt();
        if (!was) push_out();
    }
    armor(e);
    if (kiln_door) e->flags |= EF_ON_SCREEN;
    else e->flags &= (u8)~EF_ON_SCREEN;
}

void kiln_repaint(void) BANKED {
    if (!procgen_current_room_is_boss) return;
    if (!kiln_on && !(kiln_dead && dead_room == run_state.room_counter)) return;
    upload();
    load_palettes();
    draw_all();
    if (kiln_on) kiln_bar_repaint();
}

void kiln_fall(void) BANKED {
    if (!kiln_on) return;
    kiln_bar_off();
    clear_pools_at(kiln_tx, kiln_ty);
    kiln_door = 0;
    kiln_heat = 0;
    kset = 2;
    upload();
    load_palettes();
    draw_all();
    kiln_on = 0;
    kiln_dead = 1;
    dead_room = run_state.room_counter;
    room_shake(3, 30);
}

void kiln_off(void) BANKED {
    if (kiln_on) kiln_bar_forget();
    kiln_on = 0;
}

// A new stage-3 fight: no wreck from an earlier one (the boss room's
// room_counter repeats in the next run and in Boss Rush).
void kiln_reset(void) BANKED {
    kiln_on = 0;
    kiln_dead = 0;
}

// The shut kiln turns the hookshot away (it calls the shot pipeline
// directly, so armor() may not have seen it yet).
u8 kiln_shut(u8 j) BANKED {
    return kiln_on && j == anchor_j && !kiln_door && kiln_mode != KM_BACKDRAFT;
}

// The kiln's own cell at (x, y), if the standing kiln or its wreck covers
// it there: a pool that expires on the body gives back brick, not floor.
u8 kiln_cell(u8 x, u8 y, u8 *tile, u8 *attr) BANKED {
    u8 i;
    if (!kiln_on && !(kiln_dead && dead_room == run_state.room_counter)) return 0;
    if (x < kiln_tx || x >= (u8)(kiln_tx + KILN_W)
        || y < kiln_ty || y >= (u8)(kiln_ty + KILN_H)) return 0;
    i = (u8)(((u8)(y - kiln_ty) << 3) + (u8)(x - kiln_tx));
    *tile = cell_tile(i, attr);
    return *tile != 0xFF;
}
