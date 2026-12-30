#pragma bank 68   /* pinned: bank 60 (prism_toggle.c) is at its floor */
// A roaming guard can be standing in a Prism gate as it rises (#1838).
// prism_paint_gates collects every enemy whose 16px box overlaps a rising
// gate, then, once all coupled gates have their final shape, moves only the
// bodies that no longer fit, by the room spawns' own rule.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/prism_gate_catch.h"
#include "game/procgen_spawn.h"

static u32 caught;   // bit i: entity slot i overlaps a gate that rose

void prism_gate_catch(u8 x, u8 y) BANKED {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && (u8)(FIX8_TO_INT(e->x) - x + 15) < 31
            && (u8)(FIX8_TO_INT(e->y) - y + 15) < 31)
            caught |= (u32)1 << i;
    }
}

void prism_gate_settle(void) BANKED {
    u8 i;
    for (i = 0; caught; ++i, caught >>= 1)
        if (caught & 1) procgen_settle_spawn(i);
}
