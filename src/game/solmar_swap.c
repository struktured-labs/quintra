#pragma bank 18
// Solmar's mid-run swap (#1767). The Pack's KIT page (solmar_kit.c) calls it.

#include <gb/gb.h>

#include "content.h"
#include "core/types.h"
#include "game/player.h"
#include "game/room.h"
#include "game/solmar.h"
#include "game/trap_hazards.h"
#include "game/waygear.h"
#include "render/tiles.h"

BANKREF(solmar_swap)

u8 solmar_swap_from;     // attack hero of the room still on screen, +1

// Bit i: body corner i may stand where it is (as the current attack hero).
static u8 footing(void) {
    u8 i, t, ok = 0;
    for (i = 0; i < 4; ++i) {
        t = room_tile_at_px((i16)player.x + ((i & 1) ? 13 : 2),
                            (i16)player.y + ((i & 2) ? 15 : 8));
        ok <<= 1;
        if (t == BGT_PIT ? TRAP_HERO_CROSSES_PITS()
                : (room_tile_walkable(t) || WAYGEAR_TILE_PASSABLE(t)))
            ok |= 1;
    }
    return ok;
}

static u8 step(u8 hero, u8 back) {
    if (back) return hero ? (u8)(hero - 1) : 4;
    return hero >= 4 ? 0 : (u8)(hero + 1);
}

u8 solmar_swap(u8 back) BANKED {
    u8 was = player.class_id;
    u8 to = was, ok;
    // Skip a hero who could not stand here: Corvin over a pit, Picsean in
    // water, and so on.
    ok = footing();
    do {
        to = step(to, back);
        player.class_id = to;
    } while (ok & (u8)~footing());
    if (to == was) return 0;
    if (!solmar_swap_from) solmar_swap_from = (u8)(was + 1);
    // A found weapon stays in hand too.
    if (player.starter_weapon == (u8)classes[was].starter_weapon)
        player.starter_weapon = (u8)classes[to].starter_weapon;
    if (!was) solmar_trait(0);
    if (!to) solmar_trait(1);
    return 1;
}
