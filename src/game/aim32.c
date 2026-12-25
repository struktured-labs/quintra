#pragma bank 53   /* pinned: finale_acts.c's bank 32 is full */
// One of 32 shot angles from a direction. The Kiln King's pack uses it
// (kiln_shot.c); the kit's bosses take kit_aim. Declared in finale_acts.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/finale_acts.h"

// tan() band edges for 11.25-degree steps, as minor*64/major.
u8 aim32(i16 dx, i16 dy) BANKED {
    u16 ax = (u16)(dx < 0 ? -dx : dx), ay = (u16)(dy < 0 ? -dy : dy);
    u16 major = ax > ay ? ax : ay, minor = ax > ay ? ay : ax, r;
    u8 k = 4, a;
    if (!major) return 16;
    r = (u16)((minor << 6) / major);
    if (r < 6) k = 0;
    else if (r < 19) k = 1;
    else if (r < 34) k = 2;
    else if (r < 53) k = 3;
    // Angle 0 is up and 8 is right (boss_projectile.c sine table).
    a = ax > ay ? (u8)(8 - k) : k;
    if (dy > 0) a = (u8)(16 - a);
    if (dx < 0) a = (u8)((32 - a) & 31);
    return a;
}
