#pragma bank 3
// Projectile suffix dispatcher. The always-mapped prefix scans ordinary
// rooms; once it finds a shot or visual effect, the rest of that same scan
// moves here so both hot updates are direct same-bank calls.

#include <gb/gb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"
#include "game/player.h"

// Internal bank-3 entry point from projectile.c. It deliberately is not part
// of the cross-bank public API.
void projectile_update_one(entity_t *e, u8 idx);
void entity_update_nonprojectile(u8 idx);

static void fx_update_local(entity_t *e, u8 idx) {
    if (!e->state_timer) { entity_kill(idx); return; }
    e->state_timer--;
    if (e->ai_data[6] == PROJ_AUX_BEAM_TRAIL) {
        e->x += e->vx; e->y += e->vy;
    } else if (e->ai_data[6] == PROJ_AUX_STATUS_BADGE) {
        // #1293: over the hero's head, bobbing a pixel every 16 frames.
        e->x = FIX8((i16)player.x + 4);
        e->y = FIX8((i16)player.y - 10 + ((entity_anim_counter >> 4) & 1));
    }
}

// #1166: a spiral boss shot with no split left moves only at age 1 and at
// multiples of 4 (bp_fast in boss_projectile.c). On its other ticks bp_fast
// only stamps the frame, counts the timer down and ages the shot, so do
// that here without the far call. bp_fast's order holds: a spent timer
// (it kills) and the moving ticks go to boss_projectile_update; a shot
// already stamped this frame is left alone either way. A = 1 when handled.
typedef char spiral_off_layout[(offsetof(entity_t, state_timer) == 16
    && offsetof(entity_t, ai_data) == 17 && BOSS_SHOT_SPIRAL == 3) ? 1 : -1];

static u8 spiral_off_tick(entity_t *e) __naked {
    (void)e;
    __asm
        ld  hl, #18
        add hl, de
        ld  a, (hl+)            ; ai_data[1]: pattern
        cp  a, #3
        jr  nz, 31090$
        ld  a, (hl)             ; ai_data[2]: splits left
        or  a, a
        jr  nz, 31090$
        ld  hl, #16
        add hl, de
        ld  a, (hl)             ; state_timer
        or  a, a
        jr  z, 31090$
        ld  hl, #24
        add hl, de
        ld  a, (_entity_anim_counter)
        cp  a, (hl)             ; ai_data[7]: already ticked this frame
        jr  z, 31091$
        ld  b, a
        ld  hl, #20
        add hl, de
        ld  a, (hl)
        inc a
        ld  c, a                ; c = age + 1
        and a, #3
        jr  z, 31090$           ; a multiple of 4: it moves
        ld  a, c
        dec a
        jr  z, 31090$           ; age 1: onto its pads
        ld  (hl), c             ; ai_data[3] = age
        ld  hl, #24
        add hl, de
        ld  (hl), b             ; ai_data[7] = entity_anim_counter
        ld  hl, #16
        add hl, de
        dec (hl)                ; state_timer--
    31091$:
        ld  a, #1
        ret
    31090$:
        xor a, a
        ret
    __endasm;
}

void entity_update_from(u8 start) BANKED {
    u8 i;
    entity_t *e=&entities[start];
    if (kit_live | kit_pearls) kit_tick();     // #1766: the bullet kit moves in one pass
    for (i = start; i < MAX_ENTITIES; ++i,++e) {
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_PROJECTILE) {
            // A boss shot goes straight to its update (#1166): through
            // projectile_update_one it paid that big function's frame
            // setup for its first test, the same EF_BOSS_PROJECTILE one.
            if (e->flags & EF_BOSS_PROJECTILE) {
                if (!spiral_off_tick(e)) boss_projectile_update(e, i);
            }
            else projectile_update_one(e, i);
        }
        else if (e->type == ENT_FX)
            fx_update_local(e, i);
        else
            entity_update_nonprojectile(i);
    }
}
