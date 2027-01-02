#pragma bank 26   /* moved off bank 21: the merged #1731 cues overflowed it by 594 bytes */
// Briar Crown's sparks, sounds, animated tiles, food and snakelets (#1726).
// See briar_snake.h.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_phase.h"
#include "game/briar_crown.h"
#include "game/briar_minis.h"
#include "game/briar_snake.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/puzzle_spawner.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"
#include "generated/enemies.h"
#include "game/briar_fx_gen.h"

#define EASY RUN_IS_EASY()

// ------------------------------------------------------------ sounds

typedef struct { u8 sweep, duty, env, lo, hi, nenv, noise, c1, c4; } voice_t;
#define NOTE(f) (u8)((f) & 0xFF), (u8)(0x80 | ((f) >> 8))
// env 0: that channel stays with the music. Hits 1 and 2 on a bud climb (G5,
// B5) and the pop's chime (SFX_WEAK, C7) tops them. Armour (serpent_shield.c)
// stays the thin high ting: nothing here sounds like it.
static const voice_t voices[] = {
    { 0x00, 0x80, 0xC2, NOTE(1881u), 0x91, 0x42, 10, 5 },    // BUD1
    { 0x00, 0x80, 0xD2, NOTE(1915u), 0xB1, 0x33, 10, 6 },    // BUD2
    { 0x00, 0x00, 0x00, NOTE(0u),    0xF2, 0x41,  0, 14 },   // POP
    { 0x16, 0x40, 0xC2, NOTE(1700u), 0xB3, 0x35, 14, 14 },   // IGNITE
    { 0x1B, 0x00, 0xF3, NOTE(1750u), 0xF4, 0x54, 18, 22 },   // SNAG
    { 0x15, 0x00, 0x92, NOTE(1850u), 0x00, 0x00, 10, 0 },    // ARMED
    { 0x1A, 0x80, 0xD2, NOTE(1650u), 0x61, 0x62, 12, 6 },    // GULP
    { 0x00, 0x00, 0x00, NOTE(0u),    0xA1, 0x2C,  0, 7 },    // HARD
    { 0x00, 0x00, 0x00, NOTE(0u),    0x72, 0x65,  0, 9 },    // SOFT
    { 0x14, 0x40, 0xA2, NOTE(1500u), 0x83, 0x37, 12, 12 },   // BURST
    { 0x00, 0x00, 0x00, NOTE(0u),    0x61, 0x63,  0, 5 },    // BUMP
    { 0x3C, 0x80, 0xD3, NOTE(1780u), 0x73, 0x55, 26, 16 },   // WINDED: a sigh, down
};

void briar_sound(u8 id) BANKED {
    const voice_t *v = &voices[id];
    if (sfx_melody_locked()) return;
    sfx_will_active = 0;
    if (v->env) {
        NR10_REG = v->sweep;
        NR11_REG = v->duty;
        NR12_REG = v->env;
        NR13_REG = v->lo;
        NR14_REG = v->hi;
    }
    if (v->nenv) {
        NR42_REG = v->nenv;
        NR43_REG = v->noise;
        NR44_REG = 0x80;
    }
    sfx_claim_channels(v->c1, v->c4);
}

void briar_crackle(u8 seg) BANKED {
    if (sfx_melody_locked()) return;
    NR42_REG = 0x71;
    NR43_REG = seg > 24 ? 0x53 : seg > 12 ? 0x43 : seg > 5 ? 0x33 : 0x23;
    NR44_REG = 0x80;
    sfx_claim_channels(0, 5);
}

// ------------------------------------------------------------ sparks

void briar_sparks(u8 x, u8 y, u8 n, u8 tile, u8 pal) BANKED {
    u8 k, f, d;
    for (k = 0; k < n; ++k) {
        d = n == 4 ? (u8)((k << 1) + 1) : k;       // diagonals first
        f = fx_spawn(tile, pal, (i16)x - 4, (i16)y - 4, (u8)(8 + (n >> 1)));
        if (f == 0xFF) return;
        entities[f].vx = dir8_dx[d];
        entities[f].vy = dir8_dy[d];
        entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;    // the FX that moves
    }
}

void briar_open_fx(entity_t *e) BANKED {
    e->ai_data[7] = 16;
    briar_sparks((u8)(e->x + 16), (u8)(e->y + 12), 8, SPR_SHIELD_AURA, BR_FX_PAL);
}

// ------------------------------------------------------------ tiles, food

void briar_fx_load(void) BANKED {
    VBK_REG = 1;
    set_sprite_data(SPR_BRIAR_FOOD, 2, fx_food_tiles);
    VBK_REG = 0;
    briar_minis_load();                            // #2061: their beads
}

static u8 food_fx;

// The food: one sprite, bobbing between two frames. Its slot is ours only
// while it still shows our tile.
static void food_tick(u8 beat) {
    entity_t *f = &entities[food_fx];
    if (food_fx >= MAX_ENTITIES || f->type != ENT_FX || !(f->flags & EF_ACTIVE)
        || (f->sprite_tile & 0xFE) != SPR_BRIAR_FOOD) {
        if (!br_food_x) return;
        food_fx = fx_spawn(SPR_BRIAR_FOOD, 6 | 0x08, (i16)br_food_x - 4, (i16)br_food_y - 4, 4);
        return;
    }
    if (!br_food_x) return;                        // it runs out by itself
    f->x = br_food_x - 4;
    f->y = (i16)br_food_y - 4;
    f->state_timer = 4;                            // refreshed every other tick
    f->sprite_tile = (u8)(SPR_BRIAR_FOOD + beat);
}

// Ripe buds share tile id 53, a cracked one 15 or 16: rewrite the tile, not
// the map, so a pulse costs 16 bytes and no redraw.
static void bud_pulse(u8 beat) {
    u8 k, h, done = 0;
    for (k = 0; k < BR_BUDS; ++k) {
        if (br_bud_phase[k] != BR_BUD_RIPE) continue;
        h = br_bud_hits[k];                 // 0..2: the third hit pops it
        if (!(done & (1 << h))) {
            done |= (u8)(1 << h);
            VBK_REG = 1;
            set_bkg_data(h ? (u8)(BR_T_CRACK + h - 1) : (u8)(BR_T_BUD + 1), 1,
                fx_ripe_tiles + (u8)((u8)((h << 1) + beat) << 4));
            VBK_REG = 0;
        }
        // A glint rises off it now and then, over the hedge.
        if (!(entity_anim_counter & 0x30) && beat) {
            u8 f = fx_spawn(SPR_FX_IMPACT, BR_FX_PAL, (i16)(br_bud_x[k] << 3),
                (i16)(br_bud_y[k] << 3) - 4, 10);
            if (f != 0xFF) {
                entities[f].vy = -1;
                entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;
            }
        }
    }
}

// ------------------------------------------------------------ snakelets

static u8 brood_t;

void briar_snakelets_clear(void) BANKED {
    u8 i;
    entity_t *m = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++m)
        if (m->type == ENT_ENEMY && (m->flags & EF_ACTIVE)
            && m->sprite_tile == SPR_BRIAR_SNAKELET) {
            fx_spawn(SPR_FX_IMPACT, BR_FX_PAL, m->x, m->y, 8);
            entity_kill(i);
        }
}

// Snakelets hatch from the live tail all fight long, a cap at a time, away
// from the hero. ENEMY_ROPE's slither and lined-up dart, in Briar's skin
// (sprite 79, so a Boss Rush rally's own Ropes are never counted or cleared).
static void brood_tick(u8 beat) {
    u8 i, n = 0, lim, x, y, idx;
    entity_t *m;
    i16 dx, dy;
    for (i = 0, m = entities; i < MAX_ENTITIES; ++i, ++m)
        if (m->type == ENT_ENEMY && (m->flags & EF_ACTIVE)
            && m->sprite_tile == SPR_BRIAR_SNAKELET) n++;
    if (n) set_sprite_data(SPR_BRIAR_SNAKELET, 1, fx_snakelet_tiles + (beat ? 16 : 0));
    if (SCRATCH_DOOM[0]) return;                   // nothing hatches in an omen
    if (brood_t) { brood_t--; return; }
    if (n >= (EASY ? BR_SNAKELETS - 1 : BR_SNAKELETS)) return;
    lim = serpent_tail_visible;
    if (br_wither <= lim) lim = (u8)(br_wither - 1);
    // From the tip: the oldest hedge lays them.
    for (i = lim; i > 3 && i <= SERPENT_TAIL_MAX; i -= 3) {
        x = serpent_tail_x[i];
        y = serpent_tail_y[i];
        dx = (i16)x - (player.x + 8);
        dy = (i16)y - (player.y + 12);
        if (dx > -40 && dx < 40 && dy > -40 && dy < 40) continue;
        if (x < 16 || x > (u8)(room_world_width - 24) || y < 16
            || y > (u8)(room_world_height - 24)) continue;
        idx = enemy_spawn(ENEMY_ROPE, (u8)(x >> 3), (u8)(y >> 3));
        if (idx == 0xFF) return;
        m = &entities[idx];
        m->sprite_tile = SPR_BRIAR_SNAKELET;
        m->palette = 6;
        m->hp = 1;                                 // any hit: they press, never wall
        m->damage = BR_HIT;
        m->x_frac = SUMMON_COIN_TAG;               // a coin at most, no hearts
        briar_minis_adopt(idx);                    // #2061: its beads
        set_sprite_data(SPR_BRIAR_SNAKELET, 1, fx_snakelet_tiles);
        briar_sparks(x, y, 4, SPR_FX_IMPACT, BR_FX_PAL);
        brood_t = EASY ? 30 : 20;                  // in 8-tick beats
        return;
    }
}

void briar_fx_tick(entity_t *e) BANKED {
    u8 beat = (entity_anim_counter & 8) ? 1 : 0;
    (void)e;
    food_tick(beat);
    briar_minis_tick();                            // #2061
    if ((entity_anim_counter & 7) == 0) bud_pulse(beat);
    else if ((entity_anim_counter & 7) == 4)
        brood_tick((entity_anim_counter & 16) ? 1 : 0);
}
