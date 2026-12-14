#pragma bank 32

#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/loop.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/conv_shape.h"
#include "game/room.h"
#include "game/status.h"
#include "game/will.h"
#include "render/tiles.h"
#include "content.h"

// Spirit Convergence takes the hero's B magic (#440).
// Spec: docs/superpowers/specs/2026-11-21-max-will-levels.md section 10.
//
// The shipped skeleton stays: eight PROJ_SPIKE lanes, the Colossus chord
// cap, the MP dump, 45 i-frames, the 180 f lock and the 18 s ascended pose
// (room.c). The lanes now wear the hero's attack-spell art and element
// palette, and carry the spell's element instead of the generic 50% Rift
// Inversion rider:
//   Wolfkin  fire       Moonfire flames, burn-mote trail, BURN on a hit
//   Sauran   lightning  bolts, STOP on a hit, one chain hop (half + SLOW)
//   Corvin   shadow     hex orbs, CONFUSION (MUTE on heavies) on a hit
//   Picsean  ice        icicles, STOP on a hit, ended lanes shatter
//   Vespine  poison     thorns, poison-mote trail, POISON on a hit
// Will level (will_b_tier, L1..L4) scales lane lifetime (reach, never
// speed) by 256/320/384/448 and damage by 256/294/333/371 (/256). L1 is
// bit-identical to the shipped p1 + ATK + 2 burst. Convergence spends MP
// only, never Will, and awards no cap-cast XP.
//
// Lives in bank 32: magic.c (bank 31) is full. Hit dispatch, the per-frame
// tick and the room drop are called from magic.c; the chain hop calls back
// into magic.c's shared hit carrier.

#define BANK1 0x08
#define LANES 8
#define SHARD_KIND 0x0F
// Shards per cast: 2 at L1, 4 at L2, 6 at L3, 8 at L4 (spec cap 8).
#define SHARD_CAP(l) ((u8)(2 + ((l) << 1)))

// Same element palettes / masks as magic.c's B spells (VRAM bank 1 tiles).
static const u8 conv_pal[5] = { 4 | BANK1, 5 | BANK1, 1 | BANK1,
                                1 | BANK1, 7 | BANK1 };
static const u8 conv_elem[5] = { 1, 4, 8, 2, 16 };
static const u16 reach_mul[4] = { 256, 320, 384, 448 };
static const u16 dmg_mul[4] = { 256, 294, 333, 371 };

// WRAM is at its stack floor (scripts/check_rom_layout.py): keep this
// state small. A dead lane's end is read from its freed slot (entity_kill
// leaves x/y); the frame beat is loop_frame_counter.
u8 magic_conv_tier;     // level of the last burst (0..3 = L1..L4)
u8 magic_conv_shards;   // ice shards spawned by the last burst
static u8 slot_of[LANES];
static u8 conv_dmg;
// Sauran's chain: CHAIN_ARMED until a lane strikes, then the struck body
// slot (hop pending), then CHAIN_DONE.
#define CHAIN_ARMED 0xFF
#define CHAIN_DONE  0xFE
static u8 conv_from;
// Lanes whose slot_of entry may still name a slot (#1166): the tick's lane
// loop ran every pass with all eight lanes free. It starts at LANES, not
// 0, because slot_of boots zeroed (slot 0) until the first tick clears it.
static u8 conv_lanes = LANES;
#define conv_lv magic_conv_tier
#define BEAT ((u8)loop_frame_counter)

static u8 hero_class(void) {
    return player.class_id < 5 ? player.class_id : 0;
}

static u8 scale(u8 v, const u16 *mul) {
    return conv_lv ? (u8)(((u16)v * mul[conv_lv] + 128) >> 8) : v;
}

// ICE points north, ICE_D north-east, ICE_H west; flips cover the rest
// (the same mapping as Blizzard in magic.c).
static void ice_tile(entity_t *e, u8 d) {
    e->sprite_tile = (d & 1) ? MAGIC_T_ICE_D : MAGIC_T_ICE;
    e->ai_data[4] = 0;
    if (d & 1) {
        if (d == 5 || d == 7) e->ai_data[4] |= PROJ_VIS_FLIP_X;
        if (d == 3 || d == 5) e->ai_data[4] |= PROJ_VIS_FLIP_Y;
    } else if (d == 4) e->ai_data[4] = PROJ_VIS_FLIP_Y;
    else if (d == 2 || d == 6) {
        e->sprite_tile = MAGIC_T_ICE_H;
        e->ai_data[4] = (d == 2) ? PROJ_VIS_FLIP_X : 0;
    }
}

static void lane_tile(entity_t *e, u8 k) {
    u8 c = hero_class();
    u8 ph = BEAT & 4;
    e->palette = conv_pal[c];
    e->ai_data[4] = 0;
    switch (c) {
        case 0: e->sprite_tile = ph ? MAGIC_T_FIRE_B : MAGIC_T_FIRE_A; break;
        case 1: e->sprite_tile = (BEAT & 2) ? MAGIC_T_FLASH : MAGIC_T_BOLT;
            break;
        case 2: e->sprite_tile = ph ? MAGIC_T_HEX_B : MAGIC_T_HEX_A; break;
        case 3: ice_tile(e, k); break;   // lane k flies in dir8 k
        default: e->sprite_tile = ph ? MAGIC_T_THORN_B : MAGIC_T_THORN_A; break;
    }
}

void magic_conv_drop(void) BANKED {
    u8 k;
    for (k = 0; k < LANES; ++k) slot_of[k] = 0xFF;
    conv_lanes = 0;
    conv_from = CHAIN_DONE;
}

// room.c's full-MP A+B: spawn the eight elemental lanes. raw is the shipped
// p1 + ATK + 2 damage.
void magic_convergence(u8 raw) BANKED {
    u8 k, c = hero_class();
    conv_lv = will_b_tier();
    conv_dmg = scale(raw, dmg_mul);
    conv_from = CHAIN_ARMED;
    magic_conv_shards = 0;
    magic_conv_giant = 0;
    g_shot_element = conv_elem[c];
    for (k = 0; k < LANES; ++k) {
        u8 s = conv_shape_spawn(k, conv_dmg);   // per-hero shape (#214)
        entity_t *e;
        slot_of[k] = s;
        conv_lanes = LANES;
        if (s == 0xFF) continue;
        e = &entities[s];
        e->ai_data[3] |= PROJ_FLAG_CONVERGENCE;
        e->state_timer = scale(e->state_timer, reach_mul);
        lane_tile(e, k);
    }
    // One-frame elemental flash at the dump (spec 10.2); no body recolor.
    fx_spawn(MAGIC_T_FLASH, conv_pal[c], (i16)player.x + 2,
        (i16)player.y + 2, 6);
}

static u8 lane_of(u8 i) {
    u8 k;
    for (k = 0; k < LANES; ++k) if (slot_of[k] == i) return k;
    return 0xFF;
}

// magic_hit_status: a tracked lane struck body j. Returns 0 for anything
// else carrying PROJ_FLAG_CONVERGENCE (Oath arts, Dungeon tools, shards),
// which keep the ordinary status roll.
u8 magic_conv_hit(u8 j, u8 i, u8 survives, u8 heavy) BANKED {
    u8 c = hero_class();
    entity_t *ej = &entities[j];
    if (lane_of(i) == 0xFF) return 0;
    // combat_shot_hit's Colossus test: shards and the chain share this
    // burst's budget so a point-blank shatter cannot bypass the chord cap.
    if (ej->ai_data[0] == ENEMY_STONE_SENTINEL && ej->ai_data[3])
        magic_conv_giant++;
    if (c == 1 && conv_from == CHAIN_ARMED) conv_from = j;
    if (!survives) return 1;
    switch (c) {
        case 0: status_enemy_apply(j, QSTATUS_BURN, 0); break;
        case 1: status_enemy_apply(j, QSTATUS_STOP, 8); break;
        case 2:
            status_enemy_apply(j, heavy ? QSTATUS_MUTE : QSTATUS_CONFUSION, 16);
            break;
        case 3: status_enemy_apply(j, QSTATUS_STOP, (u8)(12 + 2 * conv_lv));
            break;
        default: status_enemy_apply(j, QSTATUS_POISON, 0); break;
    }
    return 1;
}

static u8 lane_alive(u8 k) {
    entity_t *e = &entities[slot_of[k]];
    return (e->flags & (EF_ACTIVE | EF_PLAYER_PROJ))
            == (EF_ACTIVE | EF_PLAYER_PROJ)
        && e->type == ENT_PROJECTILE
        && (e->ai_data[3] & PROJ_FLAG_CONVERGENCE)
        && e->sprite_tile >= MAGIC_TILE;
}

static u8 is_floor(i16 x, i16 y) {
    u8 t;
    if (x < 8 || y < 8 || x > (i16)room_world_width - 8
        || y > (i16)room_world_height - 8) return 0;
    t = room_tile_at_px(x, y);
    return t <= BGT_FLOOR3 && t != BGT_WALL;
}

// Picsean: a lane that ends (wall, last pierce, or range) breaks into two
// side shards where it ended (ex, ey: read from its freed slot before any
// shard of this tick could take that slot). Shards are one-hit, half-damage ice bullets, never spawn off
// the floor, and stop once this burst has touched a Colossus (its chord
// cap). Built in place: projectile_spawn_player would flash a muzzle and
// play the fire sound at the hero for each one.
static void shatter(u8 k, u8 ex, u8 ey) {
    u8 n;
    for (n = 2; n <= 6; n += 4) {
        u8 d = (u8)((k + n) & 7);
        u8 s;
        entity_t *e;
        // One 4 px lane step back from where it died (a wall kill lands
        // on the wall), then 4 px out to the side.
        i16 x = (i16)((i16)ex + 3 + (dir8_dx[d] - dir8_dx[k]) * 4);
        i16 y = (i16)((i16)ey + 3 + (dir8_dy[d] - dir8_dy[k]) * 4);
        if (magic_conv_shards >= SHARD_CAP(conv_lv) || magic_conv_giant
            || !is_floor(x, y)) return;
        s = entity_spawn(ENT_PROJECTILE);
        if (s == 0xFF) return;
        e = &entities[s];
        e->flags |= EF_PLAYER_PROJ;
        e->x = (ppos_t)(x - 3);
        e->y = (ppos_t)(y - 3);
        e->vx = (i8)(dir8_dx[d] * 3);
        e->vy = (i8)(dir8_dy[d] * 3);
        e->state_timer = (u8)(8 + (conv_lv << 2));
        e->hp = 1;
        e->hitbox = 0x77;
        e->damage = (u8)((conv_dmg + 1) >> 1);
        e->palette = conv_pal[3];
        memset(e->ai_data, 0, sizeof(e->ai_data));
        e->ai_data[1] = 2;                      // ice
        e->ai_data[3] = PROJ_FLAG_CONVERGENCE;
        // A spell tag with no spell kind keeps the ice art (no bullet
        // shimmer) and an empty rehit lockout.
        e->ai_data[5] = 0xFF;
        e->ai_data[7] = MAGIC_SHOT_TAG | SHARD_KIND;
        ice_tile(e, d);
        magic_conv_shards++;
    }
}

void magic_conv_tick(void) BANKED {
    u8 k, c;
    u8 ended = 0, live = 0;
    u8 ex[LANES], ey[LANES];   // u8: room_world_width/height are u8
    // No lane names a slot and no chain hop is pending: nothing below runs.
    if (!conv_lanes && conv_from >= CHAIN_DONE) return;
    c = hero_class();
    // Pass 1: find ended lanes before a shard can reuse a freed slot. A
    // lane whose slot a body or shot already took ends without shards.
    for (k = 0; k < LANES; ++k) {
        u8 s = slot_of[k];
        if (s == 0xFF) continue;
        if (!lane_alive(k)) {
            slot_of[k] = 0xFF;
            // Freed, or already reused by the impact FX that a wall or
            // body hit drops at the same spot: both still mark the end.
            if (entities[s].type == ENT_NONE || entities[s].type == ENT_FX) {
                ex[k] = (u8)entities[s].x;
                ey[k] = (u8)entities[s].y;
                ended |= (u8)(1u << k);
            }
            continue;
        }
        lane_tile(&entities[s], k);
        live++;
    }
    conv_lanes = live;          // every other lane is 0xFF now
    if (c == 3 && ended) {
        for (k = 0; k < LANES; ++k)
            if (ended & (u8)(1u << k)) shatter(k, ex[k], ey[k]);
    }
    if (conv_from < CHAIN_DONE) {
        entity_t *b = &entities[conv_from];
        magic_conv_chain(conv_from, (i16)(b->x + (b->hitbox >> 5)),
            (i16)(b->y + ((b->hitbox & 0x0F) >> 1)), conv_dmg, conv_lv);
        conv_from = CHAIN_DONE;
    }
    if (!live) return;
    // Fire and poison: purely visual lane motes (0 damage, no AABB), one
    // cel per beat, so at most four extra cels are live at L4 (spec 10.4).
    if (c == 0 || c == 4) {
        u8 every = conv_lv ? 1 : 3;
        k = (u8)((BEAT >> (conv_lv ? 1 : 2)) & 7);
        if (!(BEAT & every) && slot_of[k] != 0xFF) {
            entity_t *e = &entities[slot_of[k]];
            fx_spawn(c ? MAGIC_T_MOTE : MAGIC_T_FIRE_B, conv_pal[c],
                e->x, e->y, (u8)(conv_lv >= 3 ? 8 : conv_lv ? 6 : 4));
        }
    }
}
