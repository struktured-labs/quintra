#pragma bank 57   /* lane 1's bank (bank-map.txt) */
// Briar Crown's snakelets as little Briar snakes (#2061). The head is still
// briar_fx.c's snakelet, a Rope in her skin: it slithers, lines up, winds up
// and darts, and only it bites. Behind it run MINI_SEGS thorn beads drawn as
// effects, as her food is: each one follows the one before it at a gap that
// does what her neck does (br_stretch). At rest the beads lie MINI_GAP_REST
// apart; the wind-up draws them in, the dart pulls them out thin, and after
// it they close up again. A bead is never a body: walking over it is free,
// as being walked over by hers is (#1857).
#include <gb/gb.h>
#include "core/types.h"
#include "game/briar_minis.h"
#include "game/briar_snake.h"
#include "game/entity.h"
#include "generated/enemies.h"

u8 mini_head[BR_SNAKELETS];                 // entity index, 0xFF none
u8 mini_seg[BR_SNAKELETS][MINI_SEGS];       // the beads' FX slots
u8 mini_gap[BR_SNAKELETS];

// The charger's modes (enemy_ai.c): wander, wind-up, dash, recover.
#define CHG_TELEGRAPH 1
#define CHG_CHARGE    2

// Thorn beads in the snakelet's colours: a round one, and the thin one a
// pulled-out neck shows.
static const u8 bead_tiles[32] = {
    0x18, 0x00, 0x3C, 0x00, 0x42, 0x3C, 0x62, 0x3C, 0x42, 0x3C, 0x24, 0x18, 0x18, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x3C, 0x00, 0x42, 0x3C, 0x42, 0x3C, 0x3C, 0x00, 0x00, 0x00, 0x00, 0x00
};

void briar_minis_load(void) BANKED {
    u8 k;
    VBK_REG = 1;
    set_sprite_data(SPR_BRIAR_BEAD, 2, bead_tiles);
    VBK_REG = 0;
    for (k = 0; k < BR_SNAKELETS; ++k) mini_head[k] = 0xFF;
}

static u8 is_head(u8 i) {
    const entity_t *m = &entities[i];
    return m->type == ENT_ENEMY && (m->flags & EF_ACTIVE)
        && m->sprite_tile == SPR_BRIAR_SNAKELET;
}

static u8 is_bead(u8 i) {
    const entity_t *f = &entities[i];
    return i < MAX_ENTITIES && f->type == ENT_FX && (f->flags & EF_ACTIVE)
        && (f->sprite_tile & 0xFE) == SPR_BRIAR_BEAD;
}

// One step of the chain: the bead keeps within `gap` of (px, py) on each axis.
static i16 follow(i16 v, i16 p, u8 gap) {
    if (v > p + gap) return p + gap;
    if (v < p - gap) return p - gap;
    return v;
}

static void mini_tick(u8 k) {
    u8 s, f, h = mini_head[k], gap = mini_gap[k], mode;
    i16 px, py;
    entity_t *e, *b;
    if (h >= MAX_ENTITIES || !is_head(h)) { mini_head[k] = 0xFF; return; }
    e = &entities[h];
    mode = e->ai_data[2];
    // Coiled for the wind-up, pulled out on the dash, closing up after.
    if (mode == CHG_TELEGRAPH) { if (gap > MINI_GAP_COIL) gap--; }
    else if (mode == CHG_CHARGE) { if (gap < MINI_GAP_MAX) gap++; }
    else if (gap > MINI_GAP_REST) gap--;
    else if (gap < MINI_GAP_REST) gap++;
    mini_gap[k] = gap;
    px = e->x;
    py = e->y;
    for (s = 0; s < MINI_SEGS; ++s) {
        f = mini_seg[k][s];
        if (!is_bead(f)) {
            // Laid where the one before is: the chain opens from there.
            f = fx_spawn(SPR_BRIAR_BEAD, 6 | 0x08, px, py, MINI_HOLD);
            mini_seg[k][s] = f;
            if (f == 0xFF) return;                 // no room: it shows shorter
        }
        b = &entities[f];
        b->x = follow(b->x, px, gap);
        b->y = follow(b->y, py, gap);
        b->state_timer = MINI_HOLD;                // it runs out by itself
        b->sprite_tile = gap > MINI_GAP_REST ? SPR_BRIAR_BEAD + 1 : SPR_BRIAR_BEAD;
        px = b->x;
        py = b->y;
    }
}

void briar_minis_tick(void) BANKED {
    u8 i, k, free_k;
    // Adopt a newly hatched head.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (!is_head(i)) continue;
        free_k = 0xFF;
        for (k = 0; k < BR_SNAKELETS; ++k) {
            if (mini_head[k] == i) break;
            if (mini_head[k] >= MAX_ENTITIES || !is_head(mini_head[k])) free_k = k;
        }
        if (k < BR_SNAKELETS || free_k == 0xFF) continue;
        mini_head[free_k] = i;
        mini_gap[free_k] = MINI_GAP_COIL;
        for (k = 0; k < MINI_SEGS; ++k) mini_seg[free_k][k] = 0xFF;
    }
    for (k = 0; k < BR_SNAKELETS; ++k)
        if (mini_head[k] < MAX_ENTITIES) mini_tick(k);
}
