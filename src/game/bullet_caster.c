#pragma bank 59   /* pinned: see bullet_kit.h for the kit's banks */
// Who throws the room volley (#1766, bullet_volley.c).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "content.h"
#include "game/bullet_kit.h"
#include "game/player.h"
#include "game/status.h"
#include "render/tiles.h"

#define NEAR 40u                 // never a body this close (px, |x| + |y|)
#define WANT (EF_ACTIVE | EF_ON_SCREEN | EF_ROOM_BODY)

static u8 last;

static u8 off(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

// One of the room's own monsters, on screen, not on top of the hero, and
// neither stopped nor muted: a player who freezes a sparking monster in time
// has stopped its volley.
u8 kit_casts(u8 i) BANKED {
    entity_t *e = &entities[i];
    if (e->type != ENT_ENEMY || (e->flags & WANT) != WANT
        || ENEMY_IS_IMMORTAL_BUBBLE(e)
        || enemy_status_kind[i] == QSTATUS_STOP
        || enemy_status_kind[i] == QSTATUS_MUTE) return 0;
    if ((u8)((off((u8)e->x, (u8)player.x) >> 1) + (off((u8)e->y, (u8)player.y) >> 1))
        < NEAR / 2u) return 0;
    return kit_own(i);
}

// The next one in turn: a spark over its head and a tick warn that it is
// about to throw. Returns 1 + its slot, 0 if nobody can.
u8 kit_pick(void) BANKED {
    u8 n = MAX_ENTITIES;
    do {
        last = (u8)((last + 1u) & 31u);
        if (kit_casts(last)) {
            fx_spawn(SPR_FX_IMPACT, 5, (i16)entities[last].x, (i16)entities[last].y - 10, 28);
            sfx_play(SFX_TICK);
            return (u8)(last + 1u);
        }
    } while (--n);
    return 0;
}
