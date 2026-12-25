#pragma bank 13   /* pinned: see bullet_kit.h for the kit's banks */
// A boss's curtain on its beat (#1766): each row is one act of one fight. The
// boss sets where it comes from (ct_x, ct_y) and which way (ct_a). An odd beat
// unfurls the ring; an even one is the row's other move.
#include <gb/gb.h>
#include <string.h>

#include "game/bullet_kit.h"
#include "game/run_state.h"

#define FAN 254u                 // five bolts at ct_a
#define ORB 255u                 // a spore that splits, at ct_a

u8 ct_x, ct_y, ct_a;
u8 ct_ring;                      // bullets the ring still owes
u8 ct_style;

// The ring's bullets and style, then FAN, ORB or a stream (left, period, t, angle,
// turn, arms, style). A stream ends inside its beat: Harkstone jumps 96 ticks
// after a landing, and its curtain comes at HK_CURTAIN.
static const u8 curtain[][9] = {
    // Harkstone. Fewer in a ring once the pylons, the Lance and the Choir
    // share the frame.
    { 13, KIT_SHARD, FAN },
    {  9, KIT_BLADE | KIT_PETAL, 7, 7, 12, 0, 3, 2, KIT_DIAMOND | KIT_WEAVE },
    {  9, KIT_BLADE | KIT_PETAL, 5, 9, 12, 0, 3, 2, KIT_DIAMOND | KIT_WEAVE },
    {  9, KIT_BLADE | KIT_PETAL, 9, 5, 12, 0, 5, 2, KIT_BOLT },
    // Bogheart.
    {  9, KIT_DIAMOND, FAN },
    {  9, KIT_BLADE | KIT_PETAL, ORB },
    {  9, KIT_DIAMOND | KIT_PETAL, 6, 8, 4, 0, 3, 2, KIT_STAR | KIT_WEAVE },
    {  9, KIT_BLADE | KIT_PETAL, 5, 5, 4, 0, 5, 2, KIT_BOLT },
};

void kit_curtain(u8 row, u8 beat) BANKED {
    const u8 *p = curtain[row];
    kit_damage = 1;
    if (beat & 1u) {
        ct_style = p[1];
        ct_ring = RUN_IS_EASY() ? 5 : p[0];
        return;
    }
    if (p[2] == FAN) { kit_ring(ct_x, ct_y, ct_a, 3, 5, KIT_BOLT); return; }
    if (p[2] == ORB) { kit_shot(ct_x, ct_y, ct_a, KIT_ORB); return; }
    memcpy(&kit_stream, p + 2, sizeof(kit_stream));
    kit_stream.angle = (u8)(ct_a + 8u);
}
