#pragma bank 36
// Moved from bank 6 (#263), then to bank 36 with the fractal bloom (slice 2).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/enemy_def.h"
#include "game/entity.h"
#include "game/fold_bloom.h"
#include "game/fold_depth.h"
#include "game/fold_laser.h"
#include "game/player.h"
#include "content.h"

// The Folding Star is deliberately isolated from the generic AI dispatcher:
// it has its own two-phase damage contract and four-echo movement language.
// Keeping it with the other specialist movement modules frees the crowded
// bank-2 dispatcher for shared behavior and makes the timing lesson easier
// to evolve without entangling unrelated enemies.
void fold_star_update(entity_t *e, const enemy_def_t *def) BANKED {
    // state 0 = contracted and vulnerable; state 1 = expanded/untouchable.
    // ai_data[1] is the phase clock, ai_data[2] selects the odd 7/13/9 beat,
    // ai_data[3] rotates the diagonal sequence.
    static const u8 beat[3] = { 7, 13, 9 };
    u8 k;
    // #263: fix this star's tendril depth once, after procgen's elite and
    // alpha tags. Depth 2 and 3 bloom fractal tendrils (fold_bloom.c).
    if (!(e->ai_data[5] & FOLD_DEPTH_SET)) fold_star_assign_depth(e);
    if (e->ai_data[1] == 0) {
        // enemy_update passes no definition: copying all sixteen bytes every
        // frame only fed these two timers, so load it on the flip alone.
        enemy_def_t def_buf;
        if (!def) { enemy_load_def(ENEMY_FOLD_STAR, &def_buf); def = &def_buf; }
        if (e->state == 0) {
            // One map effect at a time (#263): while another star fires,
            // this beat uses the plain echoes.
            u8 bloom = fold_laser_room_busy(e) ? 0 : fold_bloom_begin(e);
            e->state = 1;
            e->ai_data[1] = bloom ? bloom : def->ai_p0;
            e->palette = 0x00; // pale and diffuse while expanded
        } else {
            if (e->ai_data[5] & FOLD_BLOOMING) fold_bloom_end(e);
            e->state = 0;
            {
                // A contraction with a laser runs longer (spec §3.9).
                u8 laser = fold_laser_plan(e);
                e->ai_data[1] = laser ? laser : def->ai_p1;
            }
            e->palette = 0x05; // bright core announces damage window
            sfx_play(SFX_WEAK);
        }
    }
    e->ai_data[1]--;

    if (e->state == 0) {
        // The laser's tell, beam and fade hold the core on its cell.
        if ((e->ai_data[5] & FOLD_LASER_PLAN) && fold_laser_tick(e, e->ai_data[1]))
            return;
        // Contract toward the player: a slow, readable diagonal hunt.
        if ((e->ai_data[1] & 3) == 0) {
            i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
            i8 dx = (player.x > ex) ? 1 : -1;
            i8 dy = (player.y > ey) ? 1 : -1;
            enemy_try_step(e, dx, dy);
        }
        return;
    }
    if (e->ai_data[5] & FOLD_BLOOMING) {
        // Fractal form: the core holds still on its cell while the arms
        // are out, and the BG tendrils replace the echo sprites.
        fold_bloom_tick(e);
        return;
    }

    // Expanded: shed four short-lived replicas on diagonal rays. They are FX,
    // not extra hostiles, so room-clear accounting and the 32-entity budget
    // remain stable. The core itself steps through the same diagonal sequence.
    // SDCC lowers u8 '%' to a ~600-cycle runtime divide. Two of them per
    // expanded star per frame made a packed stage-3 room drop below 20 fps.
    // ai_data[1] <= open_ticks and every beat >= 7, so a short subtraction
    // walk gives the identical remainder for a few dozen cycles.
    k = e->ai_data[2];
    while (k >= 3) k -= 3;
    {
        u8 b = beat[k], r = e->ai_data[1];
        while (r >= b) r -= b;
        if (r) return;
    }
    // Echoes are visual only. A packed room of stars used to fill all 32
    // entity slots with them (every later spawn then scanned a full table
    // and every echo cost a draw), so a beat sheds only while ten slots
    // remain: four for the echoes and six for shots, pickups and FX that
    // matter. A lone star or a small group looks exactly as before.
    if (entity_free_slots() >= 10) {
        i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
        u8 d = (u8)(6 + ((e->ai_data[3] & 3) << 1));
        fx_spawn(e->sprite_tile, 0x05, x - d, y - d, 16);
        fx_spawn(e->sprite_tile, 0x05, x + d, y - d, 16);
        fx_spawn(e->sprite_tile, 0x05, x - d, y + d, 16);
        fx_spawn(e->sprite_tile, 0x05, x + d, y + d, 16);
    }
    {
        e->ai_data[2] = (u8)(k == 2 ? 0 : k + 1);
        e->ai_data[3]++;
        enemy_try_step(e, dir8_dx[(u8)((e->ai_data[3] * 2 + 1) & 7)],
                          dir8_dy[(u8)((e->ai_data[3] * 2 + 1) & 7)]);
    }
}
