#pragma bank 67   /* pinned: autobank packs into the first bank with room and ignores its floor */

// Riftwild field secrets: one small optional secret in each ordinary field
// that hosts no fixture, den or cave merchant (14 per region). Ten need a
// tool or hero verb that already exists; four open by walking the right
// spot or a short sequence. Spec:
// docs/superpowers/specs/2026-12-14-riftwild-field-secrets.md.
//
// State costs zero new save bytes: claim bit i rides run_state.rift_caves
// bit 18 + i (bits 0..17 belong to the cave merchants). A new region clears
// rift_caves, so every region brings fresh secrets. The claim bit is set the
// moment the reward appears (the Riftwild vault rule), so re-entering a
// field never refills it.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/projectile.h"
#include "game/riftwild_den.h"
#include "game/riftwild_hidden.h"
#include "game/riftwild_secret.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/secret_merchant.h"
#include "game/waygear.h"
#include "input/input.h"
#include "render/hud.h"
#include "render/tiles.h"

u8 riftwild_secret_armed;
u8 riftwild_secret_fa = 0xFF;

// WRAM is full (spawn_reach.h), so the per-region plan is recomputed from
// the seed on demand and only five bytes describe the current field:
// riftwild_secret_fa = field << 2 | anchor, riftwild_secret_ik = index << 4
// | kind. Exported (not static) so the live-ROM test can read them.
u8 riftwild_secret_ik;
#define cur_field ((u8)(riftwild_secret_fa >> 2))
#define cur_i ((u8)(riftwild_secret_ik >> 4))
#define cur_kind ((u8)(riftwild_secret_ik & 0x0F))
#define cur_at ((u8)(riftwild_secret_fa & 3))
static u8 cur_count, cur_last;   // walk progress; CIRCLE keeps its lap in
                                 // cur_count as a signed sum

static u8 next_hash(u32 *h) {
    *h ^= *h << 13;
    *h ^= *h >> 17;
    *h ^= *h << 5;
    return (u8)(*h >> 8);
}

// Four 7x7 anchors (top-left), all off the trail cross, the six-tile edge
// mouths, the den clearing's fields and the Waygear groves. The set-piece
// pass keeps the same footprints and approaches clear (riftwild_setpiece.c).
static const u8 anchor_x[4] = { 21, 2, 21, 21 };
static const u8 anchor_y[4] = { 19, 19, 10, 1 };
// Always-open approach from the trail cross: up to two rectangles each.
static const u8 approach[4][8] = {
    { 9, 10, 10, 22,   9, 20, 21, 22 },
    { 9, 10, 10, 25,   0xFF, 0, 0, 0 },
    { 11, 27, 8, 9,    0xFF, 0, 0, 0 },
    { 11, 27, 8, 9,    0xFF, 0, 0, 0 },
};

// Two of every item verb, one of each walk verb (the ask: "almost one for
// every area, most require items; some just walking in the right place or
// sequence").
static const u8 deck[RIFT_SECRET_COUNT] = {
    RS_STEP_A, RS_BLAST, RS_ISLAND, RS_SEQ, RS_CHASM, RS_POCKET, RS_CHIME,
    RS_STEP_B, RS_BLAST, RS_ISLAND, RS_CIRCLE, RS_CHASM, RS_POCKET, RS_HOLLOW,
};
static const u8 deck_mult[6] = { 1, 3, 5, 9, 11, 13 };

static u8 candidate(u8 f) {
    u8 d;
    switch (f) {
        // Discovery, Riftwell, Warden groves, cave, gates, class groves,
        // boss landmark, vault, and the Hollow relic fields (the same list
        // the cave merchants skip).
        case 0: case 1: case 3: case 5: case 8: case 16: case 17: case 21:
        case 22: case 23: case 27: case 29: case 30: case 32: case 34:
        case 35:
            return 0;
    }
    for (d = 0; d < RIFT_DEN_COUNT; ++d)
        if (riftwild_den_field_of(d) == f) return 0;
    return secret_cave_field_index(f) == 0xFF ? 1 : 0;
}

u8 riftwild_secret_index(u8 field) BANKED {
    u8 f, n = 0;
    if (field >= 36 || !candidate(field)) return 0xFF;
    for (f = 0; f < field; ++f) if (candidate(f)) n++;
    return n < RIFT_SECRET_COUNT ? n : 0xFF;
}

// The seeded plan for secret i: kind, anchor, reward variant, SEQ order.
#define PLAN_KIND   0
#define PLAN_ANCHOR 1
#define PLAN_BIT    2
#define PLAN_SEQ    3
static u8 plan(u8 i, u8 what) {
    u32 h = run_state.run_seed ^ 0x53454352UL
        ^ ((u32)run_state.riftwild_region * 0x9E3779B9UL);
    u8 rot, mult, k, v = 0;
    if (!h) h = 0x2545F491UL;
    rot = (u8)(next_hash(&h) % RIFT_SECRET_COUNT);
    mult = deck_mult[next_hash(&h) % 6];
    if (what == PLAN_KIND)
        return deck[(u8)((u8)(i * mult + rot) % RIFT_SECRET_COUNT)];
    for (k = 0; k <= i; ++k) v = next_hash(&h);
    if (what == PLAN_ANCHOR) return (u8)(v & 3);
    if (what == PLAN_BIT) return (u8)((v >> 2) & 1);
    return (u8)((u8)(v >> 3) % 6);
}

static u8 claimed(u8 i) {
    return (run_state.rift_caves & RIFT_SECRET_BIT(i)) ? 1 : 0;
}

void riftwild_secret_plan(void) BANKED {
    u8 i;
    riftwild_secret_fa = 0xFF;
    if (!run_state.world_mode) return;
    i = riftwild_secret_index(run_state.world_screen);
    if (i != 0xFF) riftwild_secret_fa =
        (u8)((run_state.world_screen << 2) | plan(i, PLAN_ANCHOR));
}

// ---------------------------------------------------------------- terrain

#define cur_ax anchor_x[cur_at]
#define cur_ay anchor_y[cur_at]

static void world_set(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

static u8 world_get(u8 x, u8 y) {
    if (y < ROOM_H) {
        if (x < ROOM_W) return room_tilemap[y][x];
        return room_world_extension[y][x - ROOM_W];
    }
    return room_world_bottom[y - ROOM_H][x];
}

static void live_set(u8 x, u8 y, u8 tile) {
    u8 attr = BGPAL_FLOOR;
    world_set(x, y, tile);
    wait_vbl_done();
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

// Never overwrite authored route fixtures.
static u8 keep(u8 t) {
    return t == BGT_PATH || t == BGT_PORTAL || t == BGT_PILLAR
        || t == BGT_CRYSTAL || t == BGT_SWITCH
        || (t >= BGT_GATE_BOULDER && t <= BGT_GATE_VENT);
}

static void put(u8 lx, u8 ly, u8 tile) {
    u8 x = (u8)(cur_ax + lx), y = (u8)(cur_ay + ly);
    if (!keep((u8)(world_get(x, y) & 0x7F))) world_set(x, y, tile);
}

static u8 field_floor(void) {
    u8 zone = (u8)(run_state.world_screen / 6);
    if (zone == 0) return BGT_WILD_SNOW;
    if (zone == 4) return BGT_WILD_MUD;
    if (zone == 5) return BGT_WILD_SAND;
    return BGT_GRASS;
}

// Pad counts for the SEQ secret: which pad (west, middle, east) carries
// one, two or three flowers.
static const u8 seq_perm[6][3] = {
    { 1, 2, 3 }, { 1, 3, 2 }, { 2, 1, 3 },
    { 2, 3, 1 }, { 3, 1, 2 }, { 3, 2, 1 },
};
static const u8 *seq_counts(void) {
    return seq_perm[plan(cur_i, PLAN_SEQ)];
}

// #2092: a stepped pad's marks glint gold while the count runs; a wrong pad
// puts them all out. Only the palette changes, so the pads keep their look.
// Callers wait for VBlank once before a batch.
static void seq_glint(u8 pad, u8 lit) {
    u8 y, attr = BGPAL_DOOR, x = (u8)(cur_ax + 1 + (pad << 1));
    const u8 *c = seq_counts();
    if (!lit)   // the marks' own palette: flowers and snow crystal, mud floor
        attr = (RUN_RIFTWILD_IS_HOLLOW() && field_floor() == BGT_WILD_SNOW)
            ? BGPAL_FLOOR : BGPAL_CRYSTAL;
    VBK_REG = 1;
    for (y = 0; y < c[pad]; ++y)
        set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y((u8)(cur_ay + 4 - y)),
            1, 1, &attr);
    VBK_REG = 0;
}

// Lap sectors for the CIRCLE secret, local (1..5, 1..5); 8 = the stone.
static const u8 lap_sector[25] = {
    7, 0, 0, 0, 1,
    6, 7, 0, 1, 2,
    6, 6, 8, 2, 2,
    6, 5, 4, 3, 2,
    5, 4, 4, 4, 3,
};

void riftwild_secret_stamp_field(void) BANKED {
    u8 i, x, y, a, floor, mark, done, t;
    const u8 *p;
    riftwild_secret_armed = 0;
    riftwild_secret_fa = 0xFF;
    if (!run_state.world_mode) return;
    i = riftwild_secret_index(run_state.world_screen);
    if (i == 0xFF) return;
    a = plan(i, PLAN_ANCHOR);
    riftwild_secret_fa = (u8)((run_state.world_screen << 2) | a);
    riftwild_secret_ik = (u8)((i << 4) | plan(i, PLAN_KIND));
    cur_count = 0;
    cur_last = 0xFF;
    done = claimed(i);
    floor = field_floor();
    // Hollow flowers turn to sinkholes, so its tells use pale ground.
    mark = RUN_RIFTWILD_IS_HOLLOW()
        ? (floor == BGT_WILD_SNOW ? BGT_WILD_MUD : BGT_WILD_SNOW)
        : BGT_WILD_FLOWER;
    // Approach: only solid ground is cleared, like the den approach.
    p = approach[a];
    for (t = 0; t < 2; ++t, p += 4) {
        if (p[0] == 0xFF) continue;
        for (y = p[2]; y <= p[3]; ++y)
            for (x = p[0]; x <= p[1]; ++x) {
                u8 w = (u8)(world_get(x, y) & 0x7F);
                if (!room_tile_walkable(w) && !keep(w)) world_set(x, y, floor);
            }
    }
    for (y = 0; y < 7; ++y)
        for (x = 0; x < 7; ++x) put(x, y, floor);
    switch (cur_kind) {
    case RS_STEP_A:
        for (y = 2; y <= 4; ++y)
            for (x = 2; x <= 4; ++x) put(x, y, mark);
        put(3, 3, BGT_FLOOR);
        break;
    case RS_STEP_B:
        put(1, 1, BGT_WILD_STONE); put(5, 1, BGT_WILD_STONE);
        put(1, 5, BGT_WILD_STONE); put(5, 5, BGT_WILD_STONE);
        break;
    case RS_SEQ: {
        const u8 *c = seq_counts();
        for (t = 0; t < 3; ++t) {
            x = (u8)(1 + (t << 1));
            put(x, 5, BGT_FLOOR);
            for (y = 0; y < c[t]; ++y) put(x, (u8)(4 - y), mark);
        }
        break;
    }
    case RS_CIRCLE:
        for (t = 1; t <= 5; ++t) {
            put(t, 1, BGT_FLOOR); put(t, 5, BGT_FLOOR);
            put(1, t, BGT_FLOOR); put(5, t, BGT_FLOOR);
        }
        put(3, 3, BGT_WILD_STONE);
        break;
    case RS_BLAST:
        for (y = 2; y <= 4; ++y)
            for (x = 2; x <= 4; ++x) put(x, y, BGT_RUBBLE);
        put(3, 3, done ? BGT_FLOOR : BGT_WILD_STONE);
        break;
    case RS_ISLAND:
        // A one-tile moat ring round the 3x3 island: the outer ring stays
        // floor so the field keeps its open ground (test_riftwild_tiles).
        for (y = 1; y < 6; ++y)
            for (x = 1; x < 6; ++x)
                if (x < 2 || x > 4 || y < 2 || y > 4)
                    put(x, y, BGT_WILD_WATER);
        put(3, 3, BGT_FLOOR);
        break;
    case RS_CHASM:
        // #1267: a 5x5 black pit with one standing stone of floor in it, a
        // two-tile gap on every side: the Hook's (or Corvin's) island, not
        // a ring to step over. The outer ring stays floor, as above.
        for (y = 1; y < 6; ++y)
            for (x = 1; x < 6; ++x)
                put(x, y, BGT_WILD_HOLE);
        put(3, 3, BGT_FLOOR);
        break;
    case RS_POCKET:
        for (y = 2; y <= 4; ++y)
            for (x = 2; x <= 4; ++x) put(x, y, BGT_WILD_STONE);
        put(3, 3, mark);
        if (done) put(3, 4, BGT_FLOOR);
        break;
    case RS_CHIME:
        if (!done) {
            put(3, 2, BGT_WILD_STONE);
            put(1, 5, BGT_WILD_STONE);
            put(5, 5, BGT_WILD_STONE);
        }
        put(3, 4, mark);
        break;
    default:   // RS_HOLLOW
        put(2, 2, BGT_WILD_STUMP); put(4, 2, BGT_WILD_STUMP);
        put(2, 4, BGT_WILD_STUMP); put(4, 4, BGT_WILD_STUMP);
        put(3, 3, RUN_RIFTWILD_IS_HOLLOW() ? BGT_FLOOR : BGT_WILD_REEDS);
        break;
    }
    // The Chime secret only listens for the Chime (riftwild_secret_chime).
    if (!done && cur_kind != RS_CHIME) riftwild_secret_armed = 1;
}

// ---------------------------------------------------------------- rewards

#define R_COINS    0
#define R_HEARTS   1
#define R_MP       2
#define R_SURGE    3
#define R_WILDCARD 4
#define R_TOOL     5
#define R_ROULETTE 6
#define R_CHART    7
#define R_CAPSULE  8
#define R_WELL     9
#define R_RARE     10
static const u8 reward_of[RS_KIND_COUNT][2] = {
    { R_COINS, R_HEARTS },      // STEP_A
    { R_HEARTS, R_MP },         // STEP_B
    { R_MP, R_SURGE },          // SEQ
    { R_WILDCARD, R_COINS },    // CIRCLE
    { R_TOOL, R_ROULETTE },     // BLAST
    { R_ROULETTE, R_TOOL },     // ISLAND
    { R_CHART, R_CAPSULE },     // CHASM
    { R_COINS, R_HEARTS },      // POCKET
    { R_WELL, R_CHART },        // CHIME
    { R_RARE, R_RARE },         // HOLLOW
};

static void mark(u8 idx) {
    if (idx != 0xFF) pickup_mark_persistent(idx);
}

// Wild Chart: the next dungeon's complete layout, OR-ed into any chart the
// village already queued (never a dud overwrite). Same as the dens.
static u8 wild_chart(void) {
    if ((run_state.next_dungeon_reveal & run_state.next_dungeon_reveal_hi
            & run_state.next_dungeon_reveal_xhi) == 0xFF) return 0;
    run_state.next_dungeon_reveal = 0xFF;
    run_state.next_dungeon_reveal_hi = 0xFF;
    run_state.next_dungeon_reveal_xhi = 0xFF;
    run_state.next_dungeon_reveal_xxhi = 0x3F;
    hud_show_word(NW_CHART);
    return 1;
}

// Never a permanent stat item: coins, hearts, MP, a Surge, a dungeon tool
// (Pack items 22..26), a Wildcard orb, a roulette or power-up capsule, a
// Wild Chart, or a Riftwell re-arm.
static void grant(void) {
    u8 r, x, y;
    u8 tool = (u8)(22 + cur_i % 5);
    run_state.rift_caves |= RIFT_SECRET_BIT(cur_i);
    riftwild_secret_armed = 0;
    x = (u8)((cur_ax + 3) << 3);
    y = (u8)((cur_ay + ((cur_kind == RS_ISLAND || cur_kind == RS_CHASM)
        ? 3 : 1)) << 3);
    r = reward_of[cur_kind][plan(cur_i, PLAN_BIT)];
    if (r == R_CHART && !wild_chart()) r = R_TOOL;
    if (r == R_WELL) {
        if (RUN_RIFTWELL_USED()) {
            run_state.riftwild_flags &= (u8)~RIFT_REGION_WELL_USED_BIT;
            run_state.world_return_screen &= (u8)~RIFTWELL_USED_FLAG;
            hud_show_word(NW_REARM);
            mark(pickup_spawn(PICKUP_COIN_5, FIX8(x), FIX8(y)));
        } else r = R_COINS;
    }
    switch (r) {
    case R_COINS:
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x - 8), FIX8(y)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x), FIX8(y)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x + 8), FIX8(y)));
        break;
    case R_HEARTS:
        mark(pickup_spawn(PICKUP_HEART_HALF, FIX8(x - 8), FIX8(y)));
        mark(pickup_spawn(PICKUP_HEART_HALF, FIX8(x + 8), FIX8(y)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x), FIX8(y)));
        break;
    case R_MP:
        mark(pickup_spawn_mp(FIX8(x - 8), FIX8(y)));
        mark(pickup_spawn_mp(FIX8(x), FIX8(y)));
        mark(pickup_spawn_mp(FIX8(x + 8), FIX8(y)));
        break;
    case R_SURGE:
        pickup_spawn_surge(FIX8(x - 8), FIX8(y));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x + 8), FIX8(y)));
        break;
    case R_WILDCARD:
        mark(pickup_spawn_wildcard(FIX8(x), FIX8(y)));
        break;
    case R_CHART:   // the chart itself is knowledge; a coin marks the spot
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x), FIX8(y)));
        break;
    case R_TOOL:
        mark(pickup_spawn_item(tool, FIX8(x - 8), FIX8(y)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(x + 8), FIX8(y)));
        break;
    case R_ROULETTE:
        mark(powerup_spawn_roulette(FIX8(x), FIX8(y), 0));
        break;
    case R_CAPSULE:
        mark(powerup_spawn((cur_i & 1) ? POWERUP_MEND : POWERUP_AEGIS,
            FIX8(x), FIX8(y)));
        break;
    case R_RARE:
        mark(powerup_spawn_roulette(FIX8(x - 8), FIX8(y), ROULETTE_UNCOMMON));
        mark(pickup_spawn_item(tool, FIX8(x + 8), FIX8(y)));
        break;
    }
    room_shake(1, 10);
    sfx_play(SFX_CLEAR);
}

static void solve(void) {
    if (cur_field != run_state.world_screen || claimed(cur_i)) return;
    if (cur_kind == RS_BLAST)
        live_set((u8)(cur_ax + 3), (u8)(cur_ay + 3), BGT_FLOOR);
    else if (cur_kind == RS_POCKET)
        live_set((u8)(cur_ax + 3), (u8)(cur_ay + 4), BGT_FLOOR);
    else if (cur_kind == RS_CHIME) {
        live_set((u8)(cur_ax + 3), (u8)(cur_ay + 2), BGT_FLOOR);
        live_set((u8)(cur_ax + 1), (u8)(cur_ay + 5), BGT_FLOOR);
        live_set((u8)(cur_ax + 5), (u8)(cur_ay + 5), BGT_FLOOR);
    }
    grant();
}

// ---------------------------------------------------------------- verbs

static u8 here(void) {
    return run_state.world_mode && run_state.world_screen < 36
        && run_state.world_screen == cur_field && !claimed(cur_i);
}

#define DPAD (J_LEFT | J_RIGHT | J_UP | J_DOWN)

static void tick_pocket(void) {
    u8 k, tx, ty;
    entity_t *e;
    for (k = 0; k < MAX_ENTITIES; ++k) {
        e = &entities[k];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PROJECTILE
            || (e->ai_data[6] != PROJ_AUX_BOOMERANG
                && e->ai_data[6] != PROJ_AUX_HOOKSHOT)) continue;
        tx = (u8)((u8)((e->x + 4) >> 3) - cur_ax);
        ty = (u8)((u8)((e->y + 4) >> 3) - cur_ay);
        if (tx >= 2 && tx <= 4 && ty >= 2 && ty <= 4) { solve(); return; }
    }
}

void riftwild_secret_tick(void) BANKED {
    u8 lx, ly, s, d;
    if (!here()) { riftwild_secret_armed = 0; return; }
    if (riftwild_secret_armed == 2) {   // a chime rung in the Pack
        riftwild_secret_armed = 1;
        if (cur_kind == RS_CHIME) { solve(); return; }
        fx_spawn(SPR_FX_IMPACT, 6, (i16)((cur_ax + 3) << 3),
            (i16)((cur_ay + 3) << 3), 24);
        hud_show_word(NW_SCOUT);
        return;
    }
    lx = (u8)((u8)((player.x + 8) >> 3) - cur_ax);
    ly = (u8)((u8)((player.y + 12) >> 3) - cur_ay);
    switch (cur_kind) {
    case RS_HOLLOW:
        if (!RUN_RIFTWILD_IS_HOLLOW()) return;
        // fall through: the Hollow step-stone is a stand-still secret
    case RS_STEP_A:
    case RS_STEP_B:
        // Stand still on the spot for a moment.
        if (lx == 3 && ly == 3 && !(input_keys & DPAD)) {
            if (++cur_count >= 40) solve();
        } else cur_count = 0;
        break;
    case RS_SEQ:
        s = (ly == 5 && (lx == 1 || lx == 3 || lx == 5)) ? lx : 0xFF;
        if (s == cur_last) break;
        cur_last = s;
        if (s == 0xFF) break;
        d = seq_counts()[s >> 1];
        if (d == (u8)(cur_count + 1)) {
            // #2092: each step a rising note with a sparkle (C5, E5), and
            // the third the clear sting that starts on G5, with its reward.
            cur_count = d;
            wait_vbl_done();
            seq_glint(s >> 1, 1);
            if (d == 3) solve();
            else sfx_play_step(d == 1 ? 0 : 2);
        } else {
            // A wrong pad restarts the count (pad one starts it again): the
            // refusal, and every glint goes out but pad one's.
            cur_count = d == 1 ? 1 : 0;
            wait_vbl_done();
            for (d = 0; d < 3; ++d)
                seq_glint(d, (u8)(cur_count && seq_counts()[d] == 1));
            sfx_play(SFX_REFUSE);
        }
        break;
    case RS_CIRCLE:
        lx--; ly--;
        s = (lx < 5 && ly < 5) ? lap_sector[(u8)(ly * 5 + lx)] : 8;
        if (s == 8) { cur_last = 0xFF; cur_count = 0; break; }
        if (cur_last != 0xFF) {
            d = (u8)((s - cur_last) & 7);
            if (d == 1 || d == 2) cur_count += d;
            else if (d == 7 || d == 6) cur_count -= (u8)(8 - d);
            else if (d == 4) cur_count = 0;
        }
        cur_last = s;
        // One full lap, either way round.
        if ((i8)cur_count >= 8 || (i8)cur_count <= -8) solve();
        break;
    case RS_BLAST:
        // Titan Glove (or a Sauran's grip) heaves the cracked stone aside.
        if (!(player.class_id == 1
                || (player.waygear_owned & WAYGEAR_BIT(WAYGEAR_GLOVE))))
            break;
        if (lx + 1 >= 3 && lx <= 4 && ly + 1 >= 3 && ly <= 4
            && (input_keys & DPAD)) {
            if (++cur_count >= 12) solve();
        } else cur_count = 0;
        break;
    case RS_ISLAND:
    case RS_CHASM:
        if (lx >= 2 && lx <= 4 && ly >= 2 && ly <= 4) solve();
        break;
    case RS_POCKET:
        tick_pocket();
        break;
    }
}

u8 riftwild_secret_strike(u8 tx, u8 ty) BANKED {
    if (riftwild_den_strike(tx, ty)) return 1;
    // #1278: a secret rock breaks to a bomb tile or the Morningstar head.
    if ((riftwild_den_armed & RIFT_HIDDEN_ARMED)
        && riftwild_rock_strike(tx, ty, 0)) return 1;
    if (!here() || cur_kind != RS_BLAST
        || tx != (u8)(cur_ax + 3) || ty != (u8)(cur_ay + 3)) return 0;
    solve();
    return 1;
}

void riftwild_secret_burst(u8 tx, u8 ty) BANKED {
    u8 cx, cy;
    riftwild_den_burst(tx, ty);
    if (riftwild_den_armed & RIFT_HIDDEN_ARMED)
        riftwild_rock_strike(tx, ty, 3);   // #1278: and to a Rift Bomb
    if (!here() || cur_kind != RS_BLAST) return;
    cx = (u8)(cur_ax + 3);
    cy = (u8)(cur_ay + 3);
    if (tx + 3 >= cx && tx <= cx + 3 && ty + 3 >= cy && ty <= cy + 3)
        solve();
}

// The Echo Chime sinks the Chime stones; any other unclaimed secret in the
// field answers with a glint at its heart.
// The Echo Chime is rung from the Pack screen, where the field's tiles and
// entities are not live: only note it here, and let the next field frame
// (riftwild_secret_tick, armed == 2) open the stones or show the hint.
void riftwild_secret_chime(void) BANKED {
    riftwild_den_chime();
    riftwild_ring_chime();   // #1274: the fairy ring's heart glints
    if (here()) riftwild_secret_armed = 2;
}
