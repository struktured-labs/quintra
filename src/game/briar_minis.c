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
#include "game/briar_crown.h"
#include "game/briar_minis.h"
#include "game/briar_snake.h"
#include "game/entity.h"
#include "generated/enemies.h"

u8 mini_head[BR_SNAKELETS];                 // entity index, 0xFF none
u8 mini_seg[BR_SNAKELETS][MINI_SEGS];       // the beads' FX slots
u8 mini_gap[BR_SNAKELETS];
// The same slots as pointers: SDCC multiplies for every entities[i].
static entity_t *mini_hp[BR_SNAKELETS];
static entity_t *mini_bp[BR_SNAKELETS][MINI_SEGS];

// The charger's modes (enemy_ai.c): wander, wind-up, dash, recover.
#define CHG_TELEGRAPH 1
#define CHG_CHARGE    2

// Her body segment scaled down, in the snakelet's colours (1 outline, 2
// scales): a ring of 6 px, and the thinner one a pulled-out neck shows.
static const u8 bead_tiles[32] = {
    0x00, 0x00, 0x3C, 0x00, 0x42, 0x3C, 0x5A, 0x24, 0x5A, 0x24, 0x42, 0x3C, 0x3C, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x3C, 0x00, 0x42, 0x3C, 0x42, 0x3C, 0x3C, 0x00, 0x00, 0x00, 0x00, 0x00
};

void briar_minis_load(void) BANKED {
    u8 k;
    VBK_REG = 1;
    set_sprite_data(SPR_BRIAR_BEAD, 2, bead_tiles);
    VBK_REG = 0;
    for (k = 0; k < BR_SNAKELETS; ++k) mini_head[k] = 0xFF;
}

// Its slot is a snake's head while it still wears the snakelet's tile.
static u8 is_head(const entity_t *m) {
    return m->type == ENT_ENEMY && (m->flags & EF_ACTIVE)
        && m->sprite_tile == SPR_BRIAR_SNAKELET;
}

void briar_minis_adopt(u8 idx) BANKED {
    u8 k, s;
    for (k = 0; k < BR_SNAKELETS; ++k) {
        s = mini_head[k];
        // A live snake keeps its slot; one whose slot this hatch reuses does not.
        if (s != idx && s < MAX_ENTITIES && is_head(&entities[s])) continue;
        mini_head[k] = idx;
        mini_hp[k] = &entities[idx];
        mini_gap[k] = MINI_GAP_COIL;
        for (s = 0; s < MINI_SEGS; ++s) {
            mini_seg[k][s] = 0xFF;
            mini_bp[k][s] = 0;
        }
        return;
    }
}

// One link of the chain, in room pixels (a room is at most 255 wide): the
// bead keeps within `gap` of p.
#define FOLLOW(v, p, gap) do {                                       \
        if ((v) > (u8)((p) + (gap))) (v) = (u8)((p) + (gap));        \
        else if ((p) >= (gap) && (v) < (u8)((p) - (gap))) (v) = (u8)((p) - (gap)); \
    } while (0)

static void mini_tick(u8 k) {
    u8 s, f, gap = mini_gap[k], mode, px, py, bx, by, tile;
    entity_t *e = mini_hp[k], *b, **bp = mini_bp[k];
    if (!is_head(e)) { mini_head[k] = 0xFF; return; }
    mode = e->ai_data[2];
    // Coiled for the wind-up, pulled out on the dash, closing up after.
    if (mode == CHG_TELEGRAPH) { if (gap > MINI_GAP_COIL) gap--; }
    else if (mode == CHG_CHARGE) { if (gap < MINI_GAP_MAX) gap++; }
    else if (gap > MINI_GAP_REST) gap--;
    else if (gap < MINI_GAP_REST) gap++;
    mini_gap[k] = gap;
    tile = gap > MINI_GAP_REST ? SPR_BRIAR_BEAD + 1 : SPR_BRIAR_BEAD;
    px = (u8)e->x;
    py = (u8)e->y;
    for (s = 0; s < MINI_SEGS; ++s, ++bp) {
        b = *bp;
        if (!b || b->type != ENT_FX || !(b->flags & EF_ACTIVE)
            || (b->sprite_tile & 0xFE) != SPR_BRIAR_BEAD) {
            // Laid where the one before is: the chain opens from there.
            f = fx_spawn(SPR_BRIAR_BEAD, 6 | 0x08, px, py, MINI_HOLD);
            mini_seg[k][s] = f;
            if (f == 0xFF) { *bp = 0; return; }    // no room: it shows shorter
            *bp = b = &entities[f];
        }
        bx = (u8)b->x;
        by = (u8)b->y;
        FOLLOW(bx, px, gap);
        FOLLOW(by, py, gap);
        b->x = bx;
        b->y = by;
        b->state_timer = MINI_HOLD;                // it runs out by itself
        b->sprite_tile = tile;
        px = bx;
        py = by;
    }
}

void briar_minis_tick(void) BANKED {
    u8 k;
    // While her mouth is open they coil in and let their beads lapse: the
    // wreath owns those lines and slots (#1968's frame budget), and they
    // open out again, from the coil, once she shuts.
    if (br_bloom) {
        for (k = 0; k < BR_SNAKELETS; ++k) mini_gap[k] = MINI_GAP_COIL;
        return;
    }
    for (k = 0; k < BR_SNAKELETS; ++k)
        if (mini_head[k] < MAX_ENTITIES) mini_tick(k);
}
