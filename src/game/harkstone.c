#pragma bank 49   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Harkstone (#1445): the stage-1 Crystal Colossus as a 48x48 BG-tile stone.
// Spec: docs/superpowers/specs/2026-12-16-harkstone-overhaul.md
//
// The core entity keeps the original well-jump timing (enemy_boss_motion.c
// case 0: a jump every 96 ticks, the tick at 18, the 34-tick volley lockout
// after landing). This file draws the stone around it on bank-1 BG tiles
// (ids 40.., the huge Golem's: the three never share an arena), streams a
// jump one row a tick (the old well dissolves top-down while the new one
// grows up out of the floor), keeps the core shut except in its windows,
// and leaves a wreck on the kill (#1443).
//
// Like the Golem's torso, the stone goes straight to VRAM and never into
// room_tilemap: procgen parity and tile behaviour are untouched, and the
// hero is kept out by the statue box (golem_huge.h), which follows the well.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/magic.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/fight_relief.h"
#include "game/golem_huge.h"
#include "game/harkstone.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "generated/enemies.h"
#include "generated/stages.h"

static const u8 anchor_x[HK_WELLS] = { 24, 96, 176 };
static const u8 anchor_y[HK_WELLS] = { 48, 32, 72 };
// The body's top-left tile: 8 px up and left of the anchor, so the 48x48
// stone is centred on the old 32x32 body and the core sits at its chest.
static const u8 well_tx[HK_WELLS] = { 2, 11, 21 };
static const u8 well_ty[HK_WELLS] = { 5, 3, 8 };

u8 hk_well = 0xFF;
u8 hk_window;
u8 hk_dead;
static u8 hk_from;         // the well a jump leaves (0xFF none)
static u8 hk_rows;         // rows of the new body drawn (0..HK_H)
static u8 hk_clock;        // palette beat
static u8 hk_lit;          // palette state loaded: bit 0 glow, bit 1 flash
static u8 hk_loaded;       // the body's tiles are in VRAM
// Milestone 2 (spec §4): where the next jump lands, and the hearing.
static u8 hk_dest;         // the well the next jump lands in (0xFF unchosen)
static u8 hk_cracked;      // its floor shows the landing cracks
static u8 hk_answer;       // the next landing answers a full meter (Echo)
u8 hk_noise;               // 0..HK_NOISE_MAX
static u8 hk_clanks;       // clanks toward the next noise step
static u8 hk_quiet;        // ticks since the last noise, toward a decay
static u8 hk_ears;         // ear picture loaded: 0 rest, 1 tilt
static u8 hk_fire_dir;     // dir8 of the hero's last shot
static u8 hk_last_cd, hk_last_dash, hk_last_cast;
static u8 hk_half;         // Easy: a noise waiting for its pair
static void draw_cracks(u8 w, u8 on);

// ------------------------------------------------------------ palettes

// Colour 0 is the arena floor's main shade, so the stone's open pixels read
// as floor (as the Golem's). Tile colours: 1 the cyan body, 2 the navy
// outline, 3 the cream highlight; the stage's boss ramp is navy, cyan,
// cream at 1, 2, 3.
static void load_palettes(u8 lit) {
    u16 body[4], glow[4];
    const u16 *pal = boss_stage_pal[HARK_SKIN];
    body[0] = glow[0] = boss_arena_floor_palette[2];
    if (lit & 2) {
        // The hit flash: the whole stone goes pale for a beat.
        body[1] = glow[1] = 0x7FFF;
        body[2] = glow[2] = pal[2];
        body[3] = glow[3] = 0x7FFF;
    } else {
        body[1] = glow[1] = pal[2];
        body[2] = glow[2] = pal[1];
        body[3] = glow[3] = pal[3];
        if (lit & 1) {
            // The core is open: the visor and the prism burn near white.
            glow[1] = 0x7FF4;
            glow[3] = 0x7FFF;
        }
    }
    palette_bg_load(5, body);
    palette_bg_load(6, glow);
    hk_lit = lit;
}

// ------------------------------------------------------------ the stone

// The room's own colour for a tile the stone covered: room_render.c's
// render_attr for the tiles a Colossus arena holds (its bank is full). A
// boss arena has no puzzle, law-lock or door under a well.
static u8 floor_attr(u8 t) {
    switch (t) {
        case BGT_WALL: case BGT_PILLAR: case BGT_BLOCK: case BGT_BLOCK_TR:
        case BGT_BLOCK_BL: case BGT_BLOCK_BR:
            return BGPAL_WALL;
        case BGT_WALL_CRACK: case BGT_SPIKES:
            return BGPAL_CRACK;
        case BGT_CRYSTAL:
            return BGPAL_CRYSTAL;
        default:
            return BGPAL_FLOOR;
    }
}

// Put the room's own tiles back under row y of a well the stone left.
// Columns past the compact map are the wide arena's open floor there: its
// inlays sit on rows 1, 2, 14 and 15, and no well reaches them.
static void restore_row(u8 x0, u8 y) {
    u8 x, tile[HK_W], attr[HK_W];
    for (x = 0; x < HK_W; ++x) {
        u8 wx = (u8)(x0 + x);
        u8 t = wx < ROOM_W ? room_tilemap[y][wx] : BGT_FLOOR;
        tile[x] = t;
        attr[x] = floor_attr(t);
    }
    VBK_REG = 0; set_bkg_tiles(x0, y, HK_W, 1, tile);
    VBK_REG = 1; set_bkg_tiles(x0, y, HK_W, 1, attr);
    VBK_REG = 0;
}

static void upload_tiles(u8 wreck) {
    u8 t = wreck ? hk_wreck_count : hk_body_count;
    const u8 *src = wreck ? hk_wreck_tiles : hk_body_tiles;
    // Ids in order: 40..54, 9..20, 55..63 (gen_harkstone_art.py).
    VBK_REG = 1;
    set_bkg_data(40, t < 15 ? t : 15, src);
    if (t > 15) {
        src += 15 * 16;
        t -= 15;
        set_bkg_data(9, t < 12 ? t : 12, src);
        if (t > 12) set_bkg_data(55, (u8)(t - 12), src + 12 * 16);
    }
    VBK_REG = 0;
}

// Draw row r of the stone (or the wreck) at well w. Open cells (id 0) keep
// the floor already there.
static void draw_row(u8 w, u8 r, u8 wreck) {
    const u8 *map = (wreck ? hk_wreck_map : hk_body_map) + r * HK_W;
    const u8 *attr = (wreck ? hk_wreck_attr : hk_body_attr) + r * HK_W;
    u8 x, tx = well_tx[w], ty = (u8)(well_ty[w] + r);
    for (x = 0; x < HK_W; ++x) {
        u8 t = map[x];
        if (!t) continue;
        set_bkg_tiles((u8)(tx + x), ty, 1, 1, &t);
        VBK_REG = 1;
        set_bkg_tiles((u8)(tx + x), ty, 1, 1, &attr[x]);
        VBK_REG = 0;
    }
}

static void set_box(u8 w) {
    gh_box_x = well_tx[w];
    gh_box_y = well_ty[w];
    gh_box_w = HK_W;
    gh_box_h = HK_H;
}

void harkstone_spawn(entity_t *core) BANKED {
    (void)core;
    hk_well = 0xFF;
    hk_from = 0xFF;
    hk_rows = 0;
    hk_window = 0;
    hk_dead = 0;
    hk_clock = 0;
    hk_lit = 0;
    hk_loaded = 0;
    hk_dest = 0xFF;
    hk_cracked = 0;
    hk_answer = 0;
    hk_noise = 0;
    hk_clanks = 0;
    hk_quiet = 0;
    hk_ears = 0;
    hk_fire_dir = 0;
    hk_half = 0;
    hk_last_cd = hk_last_dash = 0;
    hk_last_cast = magic_casts;
}

// The live core, else 0: a room draw resets large_boss_index to its rescan
// marker, so the stamp finds the core itself (as golem_huge_find).
static entity_t *find_core(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
            && e->ai_data[2] == HARK_SKIN)
            return e;
    return 0;
}

// golem_huge_stamp, at the end of every arena draw (room entry, a Pack
// close): the whole stone, or the wreck, at once.
void harkstone_stamp(void) BANKED {
    u8 r, w;
    entity_t *core;
    if (hk_dead) {
        if (hk_well >= HK_WELLS) return;
        upload_tiles(1);
        load_palettes(0);
        for (r = 0; r < HK_H; ++r) draw_row(hk_well, r, 1);
        return;
    }
    if (!(core = find_core())) return;
    w = core->state;
    if (w >= HK_WELLS) w = 1;
    upload_tiles(0);
    hk_loaded = 1;
    load_palettes(hk_window ? 1 : 0);
    // A redraw mid-jump finishes it: the old well is the room's again.
    hk_from = 0xFF;
    hk_well = w;
    hk_rows = HK_H;
    for (r = 0; r < HK_H; ++r) draw_row(w, r, 0);
    set_box(w);
    if (hk_cracked && hk_dest < HK_WELLS) draw_cracks(hk_dest, 1);
    hk_ears = 0xFF;                     // reload the ear picture next tick
}

// ------------------------------------------------------------ the hero

static void hurt(u8 damage) {
    if (player.iframes || player.shield_timer) return;
    if (RUN_IS_EASY()) damage = 1;
    damage = fight_colossus_soak(damage);   // #661: Normal stages 1-3
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = 50;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

// The stone landed on the hero: put them beside it, nearest side first, and
// deal a body hit. The statue box already blocks every spot inside.
static void crush(u8 w) {
    i16 bx = (i16)well_tx[w] * 8, by = (i16)well_ty[w] * 8;
    i16 px = player.x, py = player.y;
    i16 cand_x[4], cand_y[4];
    u8 order[4], i, k;
    i16 dl, dr, du, dd;
    if (px + 13 < bx + 4 || px + 2 >= bx + HK_BODY_PX - 4
        || py + 15 < by + 4 || py + 1 >= by + HK_BODY_PX - 2) return;
    cand_x[0] = bx - 17;              cand_y[0] = py;   // west
    cand_x[1] = bx + HK_BODY_PX + 1;  cand_y[1] = py;   // east
    cand_x[2] = px;  cand_y[2] = by - 17;               // north
    cand_x[3] = px;  cand_y[3] = by + HK_BODY_PX + 1;   // south
    dl = px - cand_x[0];
    dr = cand_x[1] - px;
    du = py - cand_y[2];
    dd = cand_y[3] - py;
    // Nearest first: a fixed order by distance (four values, no sort).
    order[0] = dl <= dr ? 0 : 1;
    order[1] = dl <= dr ? 1 : 0;
    order[2] = du <= dd ? 2 : 3;
    order[3] = du <= dd ? 3 : 2;
    if ((du <= dd ? du : dd) < (dl <= dr ? dl : dr)) {
        k = order[0]; order[0] = order[2]; order[2] = k;
        k = order[1]; order[1] = order[3]; order[3] = k;
    }
    for (i = 0; i < 4; ++i) {
        k = order[i];
        if (room_player_position_clear(cand_x[k], cand_y[k])) {
            player.x = cand_x[k];
            player.y = cand_y[k];
            break;
        }
    }
    hurt(2);
    room_shake(2, 10);
}

// ------------------------------------------------------------ the landing

// The cracks: the floor cells the stone's bottom row will cover, as the
// room's own cracked-floor tile on the amber crack palette. The rising
// stone draws that row first, over them.
static void draw_cracks(u8 w, u8 on) {
    const u8 *map = hk_body_map + (HK_H - 1) * HK_W;
    u8 x, tx = well_tx[w], ty = (u8)(well_ty[w] + HK_H - 1);
    u8 t = BGT_FLOOR2, a = BGPAL_CRACK;
    if (!on) { restore_row(tx, ty); return; }
    for (x = 0; x < HK_W; ++x) {
        if (!map[x]) continue;
        set_bkg_tiles((u8)(tx + x), ty, 1, 1, &t);
        VBK_REG = 1;
        set_bkg_tiles((u8)(tx + x), ty, 1, 1, &a);
        VBK_REG = 0;
    }
}

// The well nearest the hero other than w (the answer hunts the sound).
static u8 nearest_well(u8 w) {
    u8 k, best = 0xFF;
    u16 d, best_d = 0xFFFF;
    for (k = 0; k < HK_WELLS; ++k) {
        i16 dx, dy;
        if (k == w) continue;
        dx = player.x - (i16)(anchor_x[k] + 16);
        dy = player.y - (i16)(anchor_y[k] + 16);
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        d = (u16)(dx + dy);
        if (d < best_d) { best_d = d; best = k; }
    }
    return best;
}

// ------------------------------------------------------------ the hearing

static void ears(u8 tilt) {
    if (tilt == hk_ears) return;
    VBK_REG = 1;
    set_bkg_data(HK_EAR_ID, 1, tilt ? hk_ear_tilt : hk_ear_rest);
    VBK_REG = 0;
    hk_ears = tilt;
}

void harkstone_noise(void) BANKED {
    hk_quiet = 0;
    if (hk_noise >= HK_NOISE_MAX || hk_dead) return;
    // Easy hears at half rate: every other noise is a step (spec §9).
    if (RUN_IS_EASY() && !(hk_half ^= 1)) return;
    ++hk_noise;
    sfx_play(SFX_TICK);
}

// The Echo: a fan back down the hero's last firing line.
static void echo(entity_t *core) {
    u8 d = (u8)((hk_fire_dir + 4) & 7), k, slot;
    u8 damage = core->damage > 3 ? 3 : core->damage;
    i16 cx = core->x + 12, cy = core->y + 12;
    if (!damage) damage = 1;
    boss_projectile_batch(1);
    for (k = 0; k < 3; ++k) {
        u8 dk = (u8)((d + k + 7) & 7);
        slot = boss_projectile_spawn(cx, cy, (u8)(dk << 2), BOSS_SHOT_ARC, 0, damage);
        if (slot != 0xFF) entities[slot].state = k == 1 ? 3 : 2;
    }
    boss_projectile_batch(0);
    room_shake(1, 8);
}

// Noise from the hero this tick: a dash, a spell, and the firing line.
static void listen(void) {
    u8 cd = player.fire_cooldown, dash = room_dash_timer, cast = magic_casts;
    if (cd > hk_last_cd) {
        // A shot left: remember its line (facing S, E, N, W).
        static const u8 face_dir[4] = { 4, 2, 0, 6 };
        hk_fire_dir = face_dir[player.facing & 3];
    }
    if (dash > hk_last_dash) harkstone_noise();
    if (cast != hk_last_cast) harkstone_noise();
    hk_last_cd = cd;
    hk_last_dash = dash;
    hk_last_cast = cast;
    if (hk_noise && ++hk_quiet >= HK_NOISE_DECAY) {
        hk_quiet = 0;
        --hk_noise;
    }
    // Ears: rest when quiet, leaning in while it hears, ringing when full.
    ears(hk_noise >= HK_NOISE_MAX ? ((hk_clock >> 2) & 1) : hk_noise ? 1 : 0);
}

// ------------------------------------------------------------ the fight

void harkstone_tick(entity_t *core, u8 busy) BANKED {
    u8 w = core->state, lit;
    (void)busy;
    if (!HK_LIVE()) return;             // a skin-0 giant outside its arena
    if (w >= HK_WELLS) w = 1;
    // Hits, spells and bombs knock bodies back; the core goes straight back
    // to its well (the volley and the Lance start from it).
    core->x = anchor_x[w];
    core->y = anchor_y[w];
    // Shots strike the stone wherever it is in view: the sector refresh
    // judges the core alone, which can sit off screen beside visible art.
    {
        i16 bx = (i16)well_tx[w] * 8 - (i16)room_camera_x;
        if (bx + HK_BODY_PX > 0 && bx < 160) core->flags |= EF_ON_SCREEN;
    }
    // Stage art lands after the room draw on a stage change (room.c), so
    // the tiles go up on the first tick.
    if (!hk_loaded) {
        upload_tiles(0);
        hk_loaded = 1;
    }
    if (hk_well == 0xFF) {
        // First tick: the stone rises at its first well.
        hk_from = 0xFF;
        hk_well = w;
        hk_rows = 0;
        set_box(w);
    } else if (w != hk_well) {
        // The core jumped (enemy_boss_motion.c, which steps the wells in
        // turn): it lands where the cracks said. Then stream the move and
        // open the core: the punish window, as long as the volley lockout,
        // or the long one when it heard nothing coming.
        if (hk_dest < HK_WELLS && hk_dest != hk_well && w != hk_dest) {
            w = hk_dest;
            core->state = w;
            core->x = anchor_x[w];
            core->y = anchor_y[w];
        }
        hk_dest = 0xFF;
        hk_cracked = 0;
        hk_from = hk_well;
        hk_well = w;
        hk_rows = 0;
        set_box(w);
        hk_window = hk_noise ? HK_PUNISH_TICKS : HK_QUIET_TICKS;
        crush(w);
        if (hk_answer) {
            echo(core);
            hk_answer = 0;
            hk_noise = 0;
            hk_clanks = 0;
        }
    } else if (core->vx == HK_CRACK_TICKS && hk_dest == 0xFF) {
        // The next landing: the next well in turn, or, at a full meter,
        // the well nearest the hero. Its floor cracks now.
        hk_answer = hk_noise >= HK_NOISE_MAX;
        hk_dest = hk_answer ? nearest_well(w) : (u8)(w == HK_WELLS - 1 ? 0 : w + 1);
        draw_cracks(hk_dest, 1);
        hk_cracked = 1;
    }
    listen();
    // One row a tick each way: the old well dissolves top-down while the
    // new stone grows bottom-up.
    if (hk_rows < HK_H) {
        if (hk_from < HK_WELLS)
            restore_row(well_tx[hk_from], (u8)(well_ty[hk_from] + hk_rows));
        draw_row(w, (u8)(HK_H - 1 - hk_rows), 0);
        if (++hk_rows == HK_H) hk_from = 0xFF;
    }
    if (hk_window) --hk_window;
    // Palettes: the hit flash on odd counts (the boss draw counts it down),
    // the glow while the core is open. Arena fades and the HUD's own MP and
    // Will colours (BG 5 and 6) write these slots, so they are re-asserted
    // every 8 ticks, as the Golem's.
    lit = hk_window ? 1 : 0;
    if (core->ai_data[7] & 1) lit = 2;
    if (lit != hk_lit || !(++hk_clock & 7)) load_palettes(lit);
}

// ------------------------------------------------------------ combat

// The stone's box, in world px: only the rows drawn so far (a growing stone
// cannot be struck, or strike, above its top).
static u8 box_hit(i16 x0, i16 y0, i16 x1, i16 y1) {
    i16 bx, by;
    if (hk_well >= HK_WELLS || hk_dead) return 0;
    bx = (i16)well_tx[hk_well] * 8;
    by = (i16)well_ty[hk_well] * 8 + (i16)(HK_H - hk_rows) * 8;
    return x1 > bx + 2 && x0 < bx + HK_BODY_PX - 2
        && y1 > by && y0 < (i16)well_ty[hk_well] * 8 + HK_BODY_PX;
}

u8 harkstone_shot(const entity_t *shot) BANKED {
    if (!box_hit(shot->x, shot->y, shot->x + (shot->hitbox >> 4),
                 shot->y + (shot->hitbox & 15))) return 0;
    if (hk_window) return 1;
    if (++hk_clanks >= HK_CLANKS_PER_NOISE) {
        hk_clanks = 0;
        harkstone_noise();
    }
    return HK_SHOT_ARMOUR;
}

u8 harkstone_contact(void) BANKED {
    // The stone is a wall (the statue box); a landing's crush is dealt in
    // harkstone_tick.
    return 0;
}

u8 harkstone_draw(u8 oam) BANKED {
    entity_t *e = &entities[large_boss_index];
    large_boss_oam_base = 255;
    // The hit flash / volley tell counts down in the boss draw (enemy_ai.c
    // re-arms the tell only at 0); the stone shows it through its palette.
    if (e->ai_data[7]) --e->ai_data[7];
    return oam;
}

void harkstone_fall(void) BANKED {
    u8 r, w = hk_well;
    if (w >= HK_WELLS || !HK_LIVE()) return;
    if (hk_cracked && hk_dest < HK_WELLS) draw_cracks(hk_dest, 0);
    hk_cracked = 0;
    hk_dead = 1;
    hk_window = 0;
    hk_noise = 0;
    // Clear the living stone (and a half-done jump), then stand the wreck:
    // its tiles go over the same ids, so the old map must be gone first.
    for (r = 0; r < HK_H; ++r) {
        restore_row(well_tx[w], (u8)(well_ty[w] + r));
        if (hk_from < HK_WELLS)
            restore_row(well_tx[hk_from], (u8)(well_ty[hk_from] + r));
    }
    hk_from = 0xFF;
    upload_tiles(1);
    load_palettes(0);
    for (r = 0; r < HK_H; ++r) draw_row(w, r, 1);
}
