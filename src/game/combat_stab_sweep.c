#pragma bank 41
// #1166: the shot sweep's quiet test for a plain Wolfkin stab (combat.c,
// combat_player_shots). Its own bank: banks 3 and 38, where the sweep and
// the cut list live, are full.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_projectile.h"
#include "game/combat_cut.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/projectile.h"
#include "render/large_boss.h"

extern u8 cut_n;

u8 combat_cut_union_quiet(u8 x0, u8 x1, u8 y0, u8 y1) BANKED {
    u8 k, *row = SCRATCH_CUT_LIST;
    for (k = 0; k < cut_n; ++k, row += CUT_ROW) {
        if (row[1] == CUT_BYTE) {
            // Each box inside misses the row exactly when the union does
            // not overlap it: SHOT_MISSES on the byte grid.
            if (x0 < row[3] && row[2] < x1 && y0 < row[5] && row[4] < y1)
                return 0;
            continue;
        }
        if (row[1] != CUT_ALWAYS || row[0] != large_boss_index
            || (hexa_boss_active && row[0] == hexa_core_entity))
            return 0;
        {
            // boss_box_overlap (combat.c): wide 40x24 at (x - 4, y + 4),
            // tall (ai_data[2] == 4) 24x40 at (x + 4, y - 4).
            const entity_t *b = &entities[row[0]];
            u8 tall = (u8)(b->ai_data[2] == 4);
            i16 bx = (i16)(b->x + (tall ? 4 : -4));
            i16 by = (i16)(b->y + (tall ? -4 : 4));
            if ((i16)x1 > bx && (i16)x0 < (i16)(bx + (tall ? 24 : 40))
                && (i16)y1 > by && (i16)y0 < (i16)(by + (tall ? 40 : 24)))
                return 0;
        }
    }
    return 1;
}

// #1166: a plain stab whose segments sit in consecutive slots (segment 0
// first, as wolfkin_sword_fire spawns them) is swept as one unit when it
// can act on nothing: if no listed body overlaps the union of the segment
// boxes, and the giant's box misses it, each segment's own scan would find
// no candidate, so none of them runs. Returns how many siblings follow the
// lead in that case (the sweep skips them too), else 0. The skipped scans
// would only have set the sweep's per-shot state, which this sets as the
// last one would have (combat.c does that).
u8 combat_stab_sweep_quiet(entity_t *shot) BANKED {
    u8 d7 = shot->ai_data[7], n, k, m = 0;
    u8 x0, x1, y0, y1, v;
    entity_t *s = shot;
    if (shot->state || (d7 & 0xF8) || shot->hitbox != 0x88) return 0;
    if ((u8)((u16)shot->x >> 8) | (u8)((u16)shot->y >> 8)) return 0;
    x0 = (u8)shot->x; y0 = (u8)shot->y;
    if (x0 > 240 || y0 > 240) return 0;
    x1 = x0; y1 = y0;
    n = (u8)((d7 & 1) ? 3 : 4);
    for (k = 1; k < n; ++k) {
        ++s;
        if (s == &entities[MAX_ENTITIES]) break;
        if ((s->flags & (EF_ACTIVE | EF_PLAYER_PROJ | EF_BOSS_PROJECTILE))
                != (EF_ACTIVE | EF_PLAYER_PROJ)
            || s->type != ENT_PROJECTILE
            || s->ai_data[6] != PROJ_AUX_WOLFKIN_FANG
            || s->ai_data[7] != d7 || s->state != k || s->hitbox != 0x88
            || !s->ai_data[2])
            break;
        if ((u8)((u16)s->x >> 8) | (u8)((u16)s->y >> 8)) return 0;
        v = (u8)s->x; if (v > 240) return 0;
        if (v < x0) x0 = v; else if (v > x1) x1 = v;
        v = (u8)s->y; if (v > 240) return 0;
        if (v < y0) y0 = v; else if (v > y1) y1 = v;
        m = k;
    }
    if (!m) return 0;
    if (!cut_list_ok) combat_cut_collect();
    if (!combat_cut_union_quiet(x0, (u8)(x1 + 8), y0, (u8)(y1 + 8))) return 0;
    return m;
}

