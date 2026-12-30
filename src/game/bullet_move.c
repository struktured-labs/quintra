#pragma bank 42   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit (#1766): every bullet's flight, once a pass.
#include <gb/gb.h>
#include <stddef.h>

#include "game/boss_projectile.h"
#include "game/bullet_kit.h"
#include "game/hexa_boss.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"

static u8 kt_i, kt_n, kt_w, kt_h;

// Every fourth frame of a bullet's life, and once more to kill it (timer 0).
// Called from kit_move (idx in A, e in DE), so not static.
void kit_event(u8 idx, entity_t *e) {
    u8 *p = (u8 *)e;
    u8 k = p[15], t = p[16], x = 3, y;
    if (k >= KIT_ORB) x = 7;
    y = (u8)(p[7] + x);
    x = (u8)(p[3] + x);
    if (!t) {
        entity_kill(idx);
        if (k == KIT_ORB || k == KIT_CARRIER)
            kit_ring(x, y, p[17], 4, 8, k == KIT_ORB ? KIT_SHARD : KIT_STAR);
        return;
    }
    // Arenas are bare floor; a dungeon room has walls and pillars.
    if (!procgen_current_room_is_boss
        && !room_tile_walkable(room_tile_at_px(x, y))) {
        entity_kill(idx);
        return;
    }
    if (k == KIT_CARRIER && (t & 31u) == 24u)
        kit_shot(x, y, kit_aim(x, y), KIT_NEEDLE);
    if (k == KIT_PEARL) kit_pearls = 8;
    if (t & 4u) return;
    if (k == KIT_BLADE) p[13] ^= (t & 8u) ? S_FLIPX : S_FLIPY;
    else if (k == KIT_PEARL) p[12] ^= 4;
    else if (k >= KIT_ORB) {
        if (t < 32u) p[13] ^= 7;      // about to burst
    } else if (k != KIT_NEEDLE && k != KIT_SHARD) p[12] ^= 1;
}

typedef char kit_layout[(offsetof(entity_t, x_frac) == 2 && offsetof(entity_t, x) == 3
    && offsetof(entity_t, x_pad) == 5 && offsetof(entity_t, y_frac) == 6
    && offsetof(entity_t, y) == 7 && offsetof(entity_t, y_pad) == 9
    && offsetof(entity_t, vx) == 10 && offsetof(entity_t, state_timer) == 16
    && offsetof(entity_t, ai_data) == 17 && sizeof(entity_t) == 28
    && EF_ACTIVE == 1 && EF_PLAYER_PROJ == 0x10 && EF_BOSS_PROJECTILE == 0x80
    && ENT_PROJECTILE == 1) ? 1 : -1];

// Move every kit bullet by its 8.8 velocity, kill it at the border, count its
// timer down and stamp it. About 130 cycles each.
static void kit_move(void) __naked {
    __asm
        ld  de, #_entities
        xor a, a
        ld  (_kt_i), a
        ld  (_kt_n), a
    24001$:
        ld  a, (de)             ; type
        dec a
        jr  nz, 24009$
        ld  hl, #1
        add hl, de
        ld  a, (hl)
        and a, #0x91            ; active, a boss shot, not the hero's
        cp  a, #0x81
        jr  nz, 24009$
        ld  hl, #23
        add hl, de
        ld  a, (hl)
        cp  a, #0xD1            ; KIT_MARKER
        jr  nz, 24009$
        ld  hl, #10
        add hl, de
        ld  a, (hl+)
        ld  b, a                ; b = vx
        ld  c, (hl)             ; c = vy
        ld  hl, #5
        add hl, de
        ld  a, (hl-)            ; x_pad: the fraction a frame
        dec hl
        dec hl
        add a, (hl)
        ld  (hl+), a
        ld  a, (hl)
        adc a, b
        ld  (hl), a
        sub a, #8
        ld  b, a
        ld  hl, #9
        add hl, de
        ld  a, (hl-)
        dec hl
        dec hl
        add a, (hl)
        ld  (hl+), a
        ld  a, (hl)
        adc a, c
        ld  (hl), a
        sub a, #8
        ld  hl, #_kt_h
        cp  a, (hl)
        jr  nc, 24008$
        ld  a, b
        ld  hl, #_kt_w
        cp  a, (hl)
        jr  nc, 24008$
        ld  hl, #_kt_n
        inc (hl)
        ld  hl, #24
        add hl, de
        ld  a, (_entity_anim_counter)
        ld  (hl), a             ; stamped: the update pass skips it
        ld  hl, #16
        add hl, de
        dec (hl)
        ld  a, (hl)
        and a, #3
        jr  nz, 24009$
        push de
        ld  a, (_kt_i)
        call _kit_event
        pop de
        jr  24009$
    24008$:
        push de
        ld  a, (_kt_i)
        call _entity_kill
        pop de
    24009$:
        ld  hl, #28
        add hl, de
        ld  d, h
        ld  e, l
        ld  hl, #_kt_i
        inc (hl)
        bit 5, (hl)
        jr  z, 24001$
        ret
    __endasm;
}

void kit_tick(void) BANKED {
    // A bullet lives while its corner is 8 px or more inside the border.
    kt_w = (u8)((u8)room_world_width - 20u);
    kt_h = (u8)((u8)room_world_height - 20u);
    kit_move();
    kit_live = kt_n;
    if (kit_pearls) kit_bat_tick();
}

u8 kit_room(void) BANKED {
    u8 cap = RUN_IS_EASY() ? KIT_CAP_EASY
        : hexa_boss_active ? KIT_CAP_HEXA : KIT_CAP;
    // The boss engine's own count of free slots and hostile shots.
    boss_projectile_batch(1);
    boss_projectile_batch(0);
    if (kit_cap_room && kit_cap_room < cap) cap = kit_cap_room;   // #1910
    return SCRATCH_BOSS_BATCH[0] > KIT_SPARE && SCRATCH_BOSS_BATCH[1] < cap;
}
