#pragma bank 6   /* pinned: see bullet_kit.h for the kit's banks */
// A batted pearl's flight home (#1766, bullet_bat.c): one pass of it.
#include <gb/gb.h>

#include "game/bullet_kit.h"

// At most 3 px from `at` to `to`. Arenas are under 256 px (kit_ready), so
// the high bytes stay 0.
static u8 toward(u8 at, u8 to) {
    if (at < to) { at += 3u; return at < to ? at : to; }
    to += 3u;
    return at < to ? (u8)(to - 3u) : (u8)(at - 3u);
}

void kit_bat_fly(u8 i) BANKED {
    u8 *p = (u8 *)&entities[i];
    const u8 *t = (const u8 *)&entities[p[17]];
    p[24] = entity_anim_counter;            // entity_update.c skips it
    // With its mark gone (kit_bat) the return is too.
    if (t[0] != ENT_ENEMY || !--p[16]) { entity_kill(i); return; }
    p[3] = toward(p[3], t[3]);
    p[7] = toward(p[7], t[7]);
    p[12] = p[16] & 4u;                     // its two pictures: tiles 0 and 4
}
