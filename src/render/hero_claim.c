#pragma bank 66   /* roomy; banks 1-63 are full or nearly so */
// The pose that holds a prize over the head (#1924): the hero's own front view
// as it stands in VRAM, gear and all, with both arms up. It used to be a set of
// authored pictures, one body under five heads, which no later art reached.
#include <gb/gb.h>

#include "core/types.h"
#include "game/hero_dir.h"
#include "game/player.h"
#include "render/hero_claim.h"
#include "render/tiles.h"

BANKREF(hero_claim_load)

#define ARM_TOP   3u         // the raised hand's row
#define ARM_ROWS  7u
#define HANG_TOP  8u         // rows of the lowered arms, taken away
#define HANG_END  13u

// The left arm in columns 0..2: low plane, high plane (1 skin, 2 outline).
static const u8 arm[ARM_ROWS][2] = {
    { 0x00, 0xC0 }, { 0x40, 0xA0 }, { 0x40, 0xA0 }, { 0x40, 0xA0 },
    { 0x40, 0xA0 }, { 0x40, 0xA0 }, { 0x20, 0x40 },
};

static u8 mirrored(u8 b) {
    u8 r = 0, i;
    for (i = 0; i < 8; ++i) { r = (u8)((r << 1) | (b & 1)); b >>= 1; }
    return r;
}

void hero_claim_load(void) BANKED {
    u8 px[16];                       // a tile at a time: rooms are short of stack
    u8 slot = player.class_id < 5 ? player.class_id : 0;
    // The front view: rank 1 for the heroes whose own view is a profile.
    u8 front = !PLAYER_IS_SOLMAR && ((1u << slot) & HERO_PROFILE_MASK) ? 1u : 0u;
    u8 from = (u8)(SPR_CLASS_BASE + hero_dir_slot(slot, front) * SPR_CLASS_STRIDE);
    u8 to = (u8)(SPR_CLASS_BASE + slot * SPR_CLASS_STRIDE);
    u8 t, r, y, lo, hi, a, b, m;
    u8 *p;
    VBK_REG = 0;
    for (t = 0; t < 4; ++t) {
        get_sprite_data((u8)(from + t), 1, px);
        p = px;
        for (r = 0; r < 8; ++r, p += 2) {
            y = (t & 2u) ? (u8)(r + 8u) : r;
            if (y < ARM_TOP || y >= HANG_END) continue;
            // The right side is worked on mirrored: both arms are one table.
            lo = p[0];
            hi = p[1];
            if (t & 1u) { lo = mirrored(lo); hi = mirrored(hi); }
            if (y >= HANG_TOP) {
                lo &= 0x1Fu;
                hi &= 0x1Fu;
                if ((lo | hi) & 0x10u) { lo &= 0xEFu; hi |= 0x10u; }   // the flank's outline
            }
            if (y < ARM_TOP + ARM_ROWS) {
                a = arm[(u8)(y - ARM_TOP)][0];
                b = arm[(u8)(y - ARM_TOP)][1];
                m = a | b;
                if (lo & 0x20u) m &= 0xDFu;      // the face stays in front of the arm
                lo = (u8)((lo & (u8)~m) | (a & m));
                hi = (u8)((hi & (u8)~m) | (b & m));
            }
            if (t & 1u) { lo = mirrored(lo); hi = mirrored(hi); }
            p[0] = lo;
            p[1] = hi;
        }
        set_sprite_data((u8)(to + t), 1, px);
    }
}
