#pragma bank 76
// Mini-boss volleys: the 16x16 Sentinel Wardens of stages 1-5 (and the
// Riftwild dens' Sentinels). Kept out of bank 2 so that bank keeps its
// emergency floor after the Hexa Dragmar dispatch; moved from bank 15, which
// sat at its own floor, for #2100.
//
// #2100: a Warden used to repeat one volley for the whole fight. Each now
// draws from three moves, weighted, and never the same one twice running:
//   its own volley (weight 2), a second one from another Warden (1), and
//   the Crushing Bolt (1; 2 from half HP), a heavier, telegraphed attack,
//   at most one in any three moves.
// The Crushing Bolt winds up for MB_HEAVY_TELL frames (the body blinks the
// whole time and roars), then throws three big red bolts at the hero, the
// middle one aimed. Each deals e->damage + 1 + stage / 2 before DEF (4 to 6
// on Normal, stages 1-5): one hit is a real dent, the hero's i-frames keep
// one volley to one hit, and one bolt a pattern keeps it from killing from
// full. Below half HP the
// cadence also quickens, as before.
//
// ai_data[4] holds the picker: bits 0-2 the next move, bits 3-5 the move just
// thrown (7 = none yet), bit 6 set once started, bit 7 while the bolt winds up.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/run_state.h"

#define MB_CROSS 0
#define MB_FAN3  1
#define MB_RING  2
#define MB_ROTOR 3
#define MB_FAN5  4
#define MB_HEAVY 5
#define MB_NONE  7
#define MB_STARTED 0x40
#define MB_WINDING 0x80
#define MB_HEAVY_TELL 30

// Each Warden's second move: another stage's, of a different shape.
static const u8 mb_second[5] = { MB_RING, MB_ROTOR, MB_FAN5, MB_FAN3, MB_CROSS };

static u8 aim_dir8(i16 cx, i16 cy) {
    i8 sx = ((i16)player.x > cx) ? 1 : ((i16)player.x < cx) ? -1 : 0;
    i8 sy = ((i16)player.y > cy) ? 1 : ((i16)player.y < cy) ? -1 : 0;
    u8 d;
    for (d = 0; d < 8; ++d)
        if (dir8_dx[d] == sx && dir8_dy[d] == sy) return d;
    return 0;
}

static u8 boss_shot(i16 cx, i16 cy, u8 d, i8 spd, u8 dmg) {
    return projectile_spawn_enemy_v(cx, cy, (i8)(dir8_dx[d] * spd), (i8)(dir8_dy[d] * spd), dmg);
}

// The next move: own 2, second 1, bolt 1 (2 from half HP), never `last`,
// and no bolt within two moves of the last one (`before` is the move ahead of
// `last`), so any three running hold at most one bolt and its dent.
static u8 pick(u8 own, u8 last, u8 before, u8 enraged) {
    u8 w[3], m[3], total = 0, r, i;
    m[0] = own;
    m[1] = mb_second[own];
    m[2] = MB_HEAVY;
    w[0] = 2;
    w[1] = 1;
    w[2] = (before == MB_HEAVY) ? 0 : enraged ? 2 : 1;
    for (i = 0; i < 3; ++i) {
        if (m[i] == last) w[i] = 0;
        total = (u8)(total + w[i]);
    }
    // Scaled from the byte's high bits: a remainder of 2 or 3 reads only the
    // low bits, which at a frozen hero's steady draw stride fell into a
    // 1-5-1-5 alternation.
    r = (u8)(((u16)rng_next_u8() * total) >> 8);
    for (i = 0; i < 2; ++i) {
        if (r < w[i]) return m[i];
        r = (u8)(r - w[i]);
    }
    return m[2];
}

void miniboss_volley_fire(entity_t *e) BANKED {
    u8 dmg = e->damage;
    u8 d, k, move, own = e->ai_data[2];
    u8 st = e->ai_data[4];
    u8 enraged = e->hp < (u8)(e->ai_data[6] >> 1);
    i16 cx = FIX8_TO_INT(e->x) + 8;
    i16 cy = FIX8_TO_INT(e->y) + 8;
    u8 cadence;
    if (own > MB_FAN5) own = MB_CROSS;
    if (!(st & MB_STARTED)) st = (u8)(MB_STARTED | (MB_NONE << 3) | own);
    move = (u8)(st & 7);
    if (move == MB_HEAVY && !(st & MB_WINDING)) {
        // The wind-up: a long blink and a roar; the bolts come next time.
        e->ai_data[4] = (u8)(st | MB_WINDING);
        e->ai_data[7] = MB_HEAVY_TELL;
        e->ai_data[1] = MB_HEAVY_TELL;
        sfx_play(SFX_ROAR);
        return;
    }
    switch (move) {
        case MB_FAN3:
            d = aim_dir8(cx, cy);
            boss_shot(cx, cy, d, 3, dmg);
            boss_shot(cx, cy, (u8)((d + 1) & 7), 3, dmg);
            boss_shot(cx, cy, (u8)((d + 7) & 7), 3, dmg);
            cadence = 46;
            break;
        case MB_RING:
            for (d = 0; d < 8; ++d) boss_shot(cx, cy, d, 2, dmg);
            cadence = 90;
            break;
        case MB_ROTOR:
            for (k = 0; k < 4; ++k)
                boss_shot(cx, cy, (u8)((e->ai_data[5] * 3 + k * 2) & 7), 2, dmg);
            cadence = 34;
            break;
        case MB_FAN5:
            d = aim_dir8(cx, cy);
            boss_shot(cx, cy, d, 2, dmg);
            boss_shot(cx, cy, (u8)((d + 1) & 7), 2, dmg);
            boss_shot(cx, cy, (u8)((d + 7) & 7), 2, dmg);
            boss_shot(cx, cy, (u8)((d + 2) & 7), 2, dmg);
            boss_shot(cx, cy, (u8)((d + 6) & 7), 2, dmg);
            cadence = 58;
            break;
        case MB_HEAVY: {
            u8 heavy = (u8)(dmg + 1 + (run_state.bosses_beaten >> 1));
            d = aim_dir8(cx, cy);
            for (k = 0; k < 3; ++k) {
                u8 s = boss_shot(cx, cy, (u8)((d + 7 + k) & 7), 2, heavy);
                if (s != 0xFF) {
                    entities[s].palette = 4;
                    entities[s].hitbox = (u8)0x88;
                    entities[s].state_timer = 110;
                }
            }
            cadence = 64;
            break;
        }
        case MB_CROSS:
        default:
            for (d = (u8)(e->ai_data[5] & 1); d < 8; d = (u8)(d + 2))
                boss_shot(cx, cy, d, 2, dmg);
            cadence = 70;
            break;
    }
    if (e->ai_data[2] != 8) e->ai_data[5]++;
    if (cadence > 34 && enraged)
        cadence = (u8)(cadence - 18);
    e->ai_data[1] = cadence;
    e->ai_data[4] = (u8)(MB_STARTED | (move << 3)
        | pick(own, move, (u8)((st >> 3) & 7), enraged));
}
