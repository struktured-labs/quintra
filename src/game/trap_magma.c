#pragma bank 44   // beside trap_hazards.c; banks 1-31 are full
// Magma swells (#1374). A swell is a patch of floor, 4x2, 2x4 or (from
// Shadow Keep) 4x4 tiles, that cycles on a beat:
//   crust    the stage's cracked floor, safe          MAGMA_CRUST_PASSES
//   glow     its cracks light up amber: the warning   MAGMA_GLOW_PASSES
//   molten   bubbling lava: a hero standing in it loses a heart and
//            stumbles to safe floor                   MAGMA_MOLTEN_PASSES
//   cooling  the cracks again, safe                   MAGMA_COOLING_PASSES
// Each swell starts its beat at a different point, so the room's safe floor
// moves as you fight. Swells are authored after the room's terrain from the
// run seed and the dungeon cell (trap_seed, #1152's hash with its own
// salts), so a revisit or a Continue rebuilds the same swells without
// touching procgen's RNG stream (the C/Rust parity check).
//
// Tiles: glow and molten are logical tiles 4 and 6, the full and empty
// HUD hearts in VRAM bank 0, which only the window draws. Their art lives
// at bank-1 tiles 4 and 6 (Riftwild atlas only), drawn in the amber crack
// palette (tiles_area.c), and is uploaded again every few passes, which
// also animates the boil. Only the hero may step onto them (room_step.c,
// room_collision.c, as with a pit); monsters treat them as solid, and a
// swell waits to glow while a monster stands on it. Tile ids under
// BGT_FLOOR3 let shots fly over (projectile.c).

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/combat.h"
#include "game/entity.h"
#include "game/kite_room.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "game/trap_magma.h"
#include "game/trap_floor.h"
#include "render/hud.h"
#include "render/tiles.h"

#include "game/trap_magma_art.h"

#define MS MAGMA_S

// ---- Tile access (the same streamed-room layout trap_hazards.c uses) -------

// World size in tiles (no WRAM of its own: WRAM is at its stack floor).
#define magma_w ((u8)(room_world_width >> 3))
#define magma_h ((u8)(room_world_height >> 3))

u8 tf_tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

void tf_set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

u8 tf_plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3;
}

// ---- Art -------------------------------------------------------------------

// Glow and the current boil frame into VRAM bank 1. Every 12 passes the
// boil flips frames (anim 0..11 frame A, 12..23 frame B); the glow rides along, so anything that overwrote the
// tiles (a resume, a vignette) heals within a fifth of a second.
static void magma_upload(void) {
    VBK_REG = 1;
    set_bkg_data(BGT_MAGMA_GLOW, 1, magma_glow_art);
    set_bkg_data(BGT_MAGMA_MOLTEN, 1, magma_molten_art[MS->anim >= 12]);
    VBK_REG = 0;
}

// ---- Placement -------------------------------------------------------------

// Ambient Law architecture rewrites these cells when its altar turns
// (the same cells trap_hazards.c keeps pits off).
u8 tf_law_cell(u8 x, u8 y) {
    return (y >= 3 && y <= 7 && x >= 19) || (x >= 24 && x <= 28 && y >= 22);
}

u8 tf_door_near(i8 x0, i8 y0, i8 x1, i8 y1) {
    i8 x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= (i8)magma_w) x1 = (i8)(magma_w - 1);
    if (y1 >= (i8)magma_h) y1 = (i8)(magma_h - 1);
    for (y = y0; y <= y1; ++y)
        for (x = x0; x <= x1; ++x) {
            u8 t = tf_tile_at((u8)x, (u8)y);
            if (t == BGT_DOOR) return 1;
            if (t == BGT_PILLAR && (x == 0 || y == 0
                || x == (i8)(magma_w - 1) || y == (i8)(magma_h - 1))) return 1;
        }
    return 0;
}

// Any live enemy whose 16x16 box touches tiles x0..x1, y0..y1. Pickups
// don't count: a coin on the crust must not hold a swell off forever.
u8 tf_enemy_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 i;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 r = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_ENEMY) continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        if (ex + 16 > l && ex < r && ey + 16 > t && ey < b) return 1;
    }
    return 0;
}

u8 tf_hero_within(u8 x0, u8 y0, u8 x1, u8 y1, u8 margin) {
    u8 hx = (u8)((player.x + 8) >> 3);
    u8 hy = (u8)((player.y + 12) >> 3);
    return (u8)(hx + margin) >= x0 && hx <= (u8)(x1 + margin)
        && (u8)(hy + margin) >= y0 && hy <= (u8)(y1 + margin);
}

// A swell at (x,y) of w x h tiles needs a ring of plain floor a tile wide
// round it. Unlike a pit it may close a lane, but only while molten (under a
// third of its beat): the hero waits for the crust, it never seals a route. It keeps four tiles from every door,
// five from where the hero stands, off the door-to-door cross lanes
// (columns 9-10, rows 8-9) and off the Law cells, and two tiles from
// another swell. No enemy may spawn on it or its ring; one that walks onto
// the crust later holds it from melting (trap_magma_tick).
static u8 site_ok(u8 x, u8 y, u8 w, u8 h) {
    u8 i, j, k;
    u8 x1 = (u8)(x + w - 1), y1 = (u8)(y + h - 1);
    if (x < 3 || y < 3 || (u8)(x1 + 4) > magma_w || (u8)(y1 + 4) > magma_h)
        return 0;
    if (x <= 10 && x1 >= 9) return 0;
    if (y <= 9 && y1 >= 8) return 0;
    for (k = 0; k < magma_count; ++k) {
        if ((u8)(MS->x[k] + MS->w[k] + 2) > x && (u8)(x1 + 3) > MS->x[k]
            && (u8)(MS->y[k] + MS->h[k] + 2) > y && (u8)(y1 + 3) > MS->y[k])
            return 0;
    }
    for (j = (u8)(y - 1); j <= (u8)(y1 + 1); ++j)
        for (i = (u8)(x - 1); i <= (u8)(x1 + 1); ++i) {
            if (!tf_plain_floor(tf_tile_at(i, j))) return 0;
            if (procgen_current_room_is_large && tf_law_cell(i, j)) return 0;
        }
    if (tf_hero_within(x, y, x1, y1, 5)) return 0;
    // Nor on another hazard's ground (#1439): a press plate or a pendulum's
    // swing reads as plain floor. The swell's own tiles only, not its ring,
    // so a swell beside a plate (no shared tile) stays where it was.
    if (!trap_box_clear(x, y, x1, y1)) return 0;
    // Never on a spawn: no enemy may start on the swell or its ring.
    if (tf_enemy_near((u8)(x - 1), (u8)(y - 1), (u8)(x1 + 1), (u8)(y1 + 1)))
        return 0;
    return !tf_door_near((i8)(x - 4), (i8)(y - 4), (i8)(x1 + 4), (i8)(y1 + 4));
}

// Shapes in tiles: a band either way, and from Shadow Keep a 4x4 pool.
static const u8 shape_w[3] = { 4, 2, 4 };
static const u8 shape_h[3] = { 2, 4, 4 };

static void place(u8 want, u8 seed, u8 pools) {
    u8 cols = (u8)((magma_w - 8) >> 1);   // even x from 4
    u8 rows = (u8)((magma_h - 8) >> 1);   // even y from 4
    u16 n, k, start;
    u8 step;
    if (magma_w < 14 || magma_h < 14) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    // A prime stride that does not divide n visits every candidate once.
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    for (k = 0; k < n && magma_count < want; ++k) {
        u16 c = (u16)((start + k * step) % n);
        u8 x = (u8)(4 + ((c % cols) << 1));
        u8 y = (u8)(4 + ((c / cols) << 1));
        u8 s = (u8)((seed + k) % (pools ? 3u : 2u));
        u8 w = shape_w[s], h = shape_h[s], i, j;
        if (!site_ok(x, y, w, h)) continue;
        MS->x[magma_count] = x;
        MS->y[magma_count] = y;
        MS->w[magma_count] = w;
        MS->h[magma_count] = h;
        MS->phase[magma_count] = MAGMA_CRUST;
        // Passes left in the phase. The first glow comes two seconds in and
        // each later swell's a second after the one before, so the room is
        // never all lava or all crust.
        MS->timer[magma_count] = (u8)(120 + magma_count * 60);
        for (j = 0; j < h; ++j)
            for (i = 0; i < w; ++i)
                tf_set_raw((u8)(x + i), (u8)(y + j), BGT_FLOOR2);
        magma_count++;
    }
}

static u8 magma_allowed(void) {
    u8 local;
    if (!trap_room_allowed()) return 0;
    local = run_state_dungeon_local();
    // The stage pocket (Rime chamber, Ember Crucible, Tone Path, ...) and
    // the Kite Kennel own the swells' scratch bytes and their own floors.
    return local != rime_cell && local != kite_cell;
}

static void magma_roll(u8 stage) {
    u8 r = trap_seed(TRAP_SALT_MAGMA_ROLL), want;
    // Ember Depths (stage index 2) is the magma dungeon: three rooms in five
    // roll for swells. Frost Vault never (the caller skips it, descent
    // included); Toxic Mire on (4..8) two in seven. The trap rules
    // (traps_allowed) then rule out about half.
    // trap_hash's low bits ignore the stage (the same cells would roll in
    // every dungeon), so each roll takes a modulo, which mixes them all.
    if (stage == 2) {
        if ((u8)(r % 5) >= 3) return;
        want = (u8)(1 + ((u8)(r % 5) & 1));
    } else {
        if ((u8)(r % 7) >= 2) return;
        want = (u8)(1 + (stage >= 6) + ((u8)(r % 5) & 1));
        if (want > MAGMA_MAX) want = MAGMA_MAX;
    }
    place(want, trap_seed(TRAP_SALT_MAGMA_PLACE), stage >= 5);
    if (!magma_count) return;
    MS->anim = 0;
    magma_upload();
}

// The floor hazards of one dungeon room: magma swells, else a spike wheel
// (trap_wheel.c, #1376). They share the scratch bytes, so never both.
void trap_magma_prepare(void) BANKED {
    u8 stage, theme, home;
    magma_count = 0;
    if (run_state.world_mode || procgen_current_room_is_boss
        || !run_state.bosses_beaten) return;
    if (!magma_allowed()) return;
    stage = run_state.bosses_beaten > 8 ? 8 : run_state.bosses_beaten;
    // The post-win descent cycles the nine themes again (room_stage): its
    // Frost Vault is bosses_beaten 12, which the clamp calls stage 8.
    theme = (u8)(run_state.bosses_beaten % 9);
    // Thorn blooms (#1383) belong to Verdant Hollow and Toxic Mire, so
    // they roll first there and last everywhere else.
    home = (u8)(theme == 1 || theme == 4);
    if (home) trap_thorn_prepare(theme);
    if (!magma_count && stage >= 2 && theme != 3) magma_roll(stage);
    if (!magma_count && stage >= 3) trap_wheel_prepare(stage);
    if (!magma_count && !home) trap_thorn_prepare(theme);
}

// ---- The beat ----------------------------------------------------------------

static const u8 phase_len[4] = {
    MAGMA_CRUST_PASSES, MAGMA_GLOW_PASSES,
    MAGMA_MOLTEN_PASSES, MAGMA_COOLING_PASSES,
};

static void paint(u8 k) {
    u8 x = MS->x[k], y = MS->y[k], w = MS->w[k], h = MS->h[k];
    u8 ph = MS->phase[k];
    u8 tile = ph == MAGMA_CRUST ? BGT_FLOOR2
        : ph == MAGMA_MOLTEN ? BGT_MAGMA_MOLTEN : BGT_MAGMA_GLOW;
    u8 attr = ph == MAGMA_CRUST ? BGPAL_FLOOR : BGA_MAGMA;
    u8 i, j;
    for (j = 0; j < h; ++j)
        for (i = 0; i < w; ++i)
            tf_set_raw((u8)(x + i), (u8)(y + j), tile);
    // The whole patch in one VBlank: at most 16 cells of tile and attribute.
    wait_vbl_done();
    for (j = 0; j < h; ++j)
        for (i = 0; i < w; ++i)
            tf_draw_cell((u8)(x + i), (u8)(y + j), tile, attr);
}

// One cell's tile and attribute into the BG map (call inside VBlank). Ends
// with VRAM bank 0 selected.
void tf_draw_cell(u8 x, u8 y, u8 tile, u8 attr) {
    u8 mx = ROOM_BG_MAP_X(x), my = ROOM_BG_MAP_Y(y);
    VBK_REG = 0;
    set_bkg_tiles(mx, my, 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(mx, my, 1, 1, &attr);
    VBK_REG = 0;
}

// A floor hazard's hit: dmg half-hearts, then i-frames and a stumble to
// safe floor. Returns 1 when it killed (no Phoenix Thread to spare).
u8 tf_hurt(u8 dmg, u8 iframes) {
    room_shake(1, 8);
    sfx_play(SFX_HURT);
    g_hitstop = 2;
    if (player.hp > dmg) {
        player.hp = (u8)(player.hp - dmg);
        player.iframes = iframes;
        room_stumble_off_hazard();
        hud_redraw_hp();
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        room_stumble_off_hazard();
        return 0;
    }
    return 1;
}

static u8 hero_only(i16 px, i16 py) {
    return (u8)((u8)(room_tile_at_px(px, py) & 0x7F) - BGT_MAGMA_GLOW)
        <= (u8)(BGT_MAGMA_MOLTEN - BGT_MAGMA_GLOW);
}

u8 trap_body_on_floor_hazard(i16 x, i16 y) BANKED {
    return hero_only(x + 2, y + 8) || hero_only(x + 13, y + 8)
        || hero_only(x + 2, y + 15) || hero_only(x + 13, y + 15);
}

u8 trap_monster_step_blocked(const void *body, i16 nx, i16 ny) BANKED {
    const entity_t *e = (const entity_t *)body;
    return TRAP_FLOOR_HAZARD_LIVE() && trap_body_on_floor_hazard(nx, ny)
        && !trap_body_on_floor_hazard((i16)FIX8_TO_INT(e->x),
                                      (i16)FIX8_TO_INT(e->y));
}

u8 trap_monster_floor_blocked(i16 x, i16 y) BANKED {
    return TRAP_FLOOR_HAZARD_LIVE() && trap_body_on_floor_hazard(x, y);
}

u8 trap_magma_tick(u8 feet_tile) BANKED {
    u8 k, painted = 0;
    // The Riftwild's fit maps can leave byte 667 set; swells never live
    // there (nor in a boss room, which never calls prepare's placement).
    if (run_state.world_mode || procgen_current_room_is_boss) {
        magma_count = 0;
        return 0;
    }
    if (magma_count == WHEEL_MARK) return trap_wheel_tick(feet_tile);
    if (magma_count == THORN_MARK) return trap_thorn_tick(feet_tile);
    for (k = 0; k < magma_count; ++k) {
        if (MS->timer[k] > 1) { MS->timer[k]--; continue; }
        // One repaint a pass keeps two swells changing together from
        // stalling the loop; the second waits a pass (its timer stays 1).
        if (painted) continue;
        if (MS->phase[k] == MAGMA_CRUST
            && tf_enemy_near(MS->x[k], MS->y[k],
                (u8)(MS->x[k] + MS->w[k] - 1), (u8)(MS->y[k] + MS->h[k] - 1))) {
            // A monster stands on the crust: wait half a second.
            MS->timer[k] = 30;
            continue;
        }
        MS->phase[k] = (u8)((MS->phase[k] + 1) & 3);
        MS->timer[k] = phase_len[MS->phase[k]];
        paint(k);
        painted = 1;
        if (MS->phase[k] == MAGMA_GLOW) sfx_play(SFX_TICK);
    }
    if (++MS->anim >= 24) MS->anim = 0;
    if (MS->anim == 0 || MS->anim == 12) magma_upload();
    if (feet_tile == BGT_MAGMA_MOLTEN && !player.iframes) return tf_hurt(2, 50);
    return 0;
}
