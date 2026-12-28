#pragma bank 4
#include <gb/gb.h>

#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/enemy_ai.h"
#include "game/briar_crown.h"
#include "game/mire_roots.h"
#include "game/entity.h"
#include "game/boss_phase.h"
#include "game/golem_huge.h"
#include "game/miniboss_net.h"
#include "game/bogheart.h"
#include "game/player.h"
#include "game/room.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "render/reaper_anim.h"

// Giant bosses own a movement identity as well as a projectile identity.
// `vx` is a phase timer and `vy` a saved direction; these fields are unused
// by enemy bodies, so the state survives an emulator save without new WRAM.
static void boss_chase_tick(entity_t *e, u8 divider) {
    e->state_timer++;
    if (e->state_timer < divider) return;
    e->state_timer = 0;
    {
        i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
        i16 adx, ady;
        i8 sx = ((i16)player.x > ex) ? 1 : ((i16)player.x < ex) ? -1 : 0;
        i8 sy = ((i16)player.y > ey) ? 1 : ((i16)player.y < ey) ? -1 : 0;
        i8 side = (e->state & 1) ? 1 : -1;
        u8 moved;
        adx = (i16)player.x - ex; if (adx < 0) adx = (i16)-adx;
        ady = (i16)player.y - ey; if (ady < 0) ady = (i16)-ady;
        // Pursue the farther axis so a mid-slide does not step back into
        // the blocked column. If that axis is solid, keep one edge-follow
        // direction until it opens; back off when even the sides clip.
        if (adx >= ady) {
            moved = sx ? enemy_try_step(e, sx, 0) : 1;
            if (!moved) {
                if (!enemy_try_step(e, 0, side)) {
                    if (enemy_try_step(e, 0, (i8)-side)) e->state ^= 1;
                    else if (sx) { enemy_try_step(e, (i8)-sx, 0); e->state ^= 1; }
                    else e->state ^= 1;
                }
            }
        } else {
            moved = sy ? enemy_try_step(e, 0, sy) : 1;
            if (!moved) {
                if (!enemy_try_step(e, side, 0)) {
                    if (enemy_try_step(e, (i8)-side, 0)) e->state ^= 1;
                    else if (sy) { enemy_try_step(e, 0, (i8)-sy); e->state ^= 1; }
                    else e->state ^= 1;
                }
            }
        }
    }
}

// Use the same four-corner clearance as enemy_try_step.  A blink therefore
// cannot land inside scenery or directly on top of the champion.
static u8 boss_warp_near_player(entity_t *e) {
    u8 tries, start = (u8)(rng_next_u8() & 7);
    // Three radii give the teleport a reliable destination even in the
    // obstacle-dense boss arenas, while every option remains visibly close
    // enough to read as a flank rather than an unfair off-screen jump. The
    // Spider's closest flank begins just outside a short weapon's body-reset
    // band: it creates an attack decision after the warning, not an instant
    // forced retreat into its own web.
    for (tries = 0; tries < 24; ++tries) {
        u8 d = (u8)((start + tries) & 7);
        i16 dist = (i16)(44 + (tries >> 3) * 12);
        i16 nx = (i16)player.x + (i16)dir8_dx[d] * dist - 12;
        i16 ny = (i16)player.y + (i16)dir8_dy[d] * dist - 12;
        // Collision uses the giant's deliberately fair 13px body, but blink
        // placement must reserve its full 32px visual footprint. Using the
        // hitbox extent here could put a perfectly legal body at y=104 while
        // the lower half of the Spider rendered beyond the room edge.
        i16 ext = ((e->ai_data[3] & 1) != 0) ? 30 : 6;
        // #1582: a flank that is where the body already stands is no
        // teleport (Duskharrow stalks at 40 px, close to this ring).
        {
            i16 mx = nx - FIX8_TO_INT(e->x), my = ny - FIX8_TO_INT(e->y);
            if (mx < 0) mx = -mx;
            if (my < 0) my = -my;
            if (mx + my < 24) continue;
        }
        if (nx < 8 || ny < 8
            || nx + ext >= (i16)(room_world_width - 8)
            || ny + ext >= (i16)(room_world_height - 8)) continue;
        if (!room_tile_walkable(room_tile_at_px(nx + 1, ny + 1))
            || !room_tile_walkable(room_tile_at_px(nx + ext, ny + 1))
            || !room_tile_walkable(room_tile_at_px(nx + 1, ny + ext))
            || !room_tile_walkable(room_tile_at_px(nx + ext, ny + ext))) continue;
        fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(e->x) + 8, FIX8_TO_INT(e->y) + 8, 10);
        e->x = FIX8(nx); e->y = FIX8(ny); e->ai_data[7] = 10;
        entity_refresh_visibility_of(e);    // #1255: never a stale flag
        fx_spawn(SPR_FX_IMPACT, 2, nx + 8, ny + 8, 12);
        return 1;
    }
    return 0;
}

static u8 boss_aim_dir8(const entity_t *e) {
    i16 cx = FIX8_TO_INT(e->x) + 12, cy = FIX8_TO_INT(e->y) + 12;
    i8 sx = ((i16)player.x > cx) ? 1 : ((i16)player.x < cx) ? -1 : 0;
    i8 sy = ((i16)player.y > cy) ? 1 : ((i16)player.y < cy) ? -1 : 0;
    u8 d;
    for (d = 0; d < 8; ++d)
        if (dir8_dx[d] == sx && dir8_dy[d] == sy) return d;
    return 0;
}

static void boss_bounce_tick(entity_t *e, u8 divider) {
    u8 d;
    i8 dx, dy;
    u8 moved_x, moved_y;
    if (!(e->state & 1)) e->state = (u8)(e->state + 1);
    if (++e->state_timer < divider) return;
    e->state_timer = 0; d = (u8)(e->state & 7);
    dx = dir8_dx[d]; dy = dir8_dy[d];
    moved_x = enemy_try_step(e, dx, 0);
    moved_y = enemy_try_step(e, 0, dy);
    // Reflect only the blocked component: a clean pinball line that slides
    // around arena pillars rather than stuttering in front of them.
    if (!moved_x) d = (u8)((8 - d) & 7);
    if (!moved_y) d = (u8)((4 - d) & 7);
    e->state = d;
}

void boss_motion_tick(entity_t *e) BANKED {
    // Mini-bosses retain the simpler pursuit behavior; giant stages receive
    // the more theatrical movement language below.
    if (!(e->ai_data[3] & 1)) { miniboss_chase(e); return; }
    // #1306: the huge Golem's core is a statue; its fists move from
    // boss_tick (enemy_ai.c), which runs them through signatures too.
    if (e->ai_data[2] == GOLEM_SKIN || e->ai_data[2] == HYDRA_SKIN) return;
    // #1575: Bogheart is rooted; it beats (bogheart.c) and never walks.
    if (e->ai_data[2] == BOG_SKIN && BOG_LIVE()) return;
    if (boss_phase_motion(e)) return;

    switch (e->ai_data[2]) {
        case 0: { // Crystal Dragon: warned jumps among three distant wells
            static const u8 anchor_x[3] = { 24, 96, 176 };
            static const u8 anchor_y[3] = { 48, 32, 72 };
            if (e->vx == 0) { e->vx = 96; e->state = 1; }
            if (e->vx == 18) {
                e->ai_data[7] = 12;
                sfx_play(SFX_TICK);
            }
            if (--e->vx == 0) {
                u8 next = (u8)((e->state + 1) % 3);
                fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(e->x) + 12,
                    FIX8_TO_INT(e->y) + 12, 12);
                e->state = next;
                e->x = FIX8(anchor_x[next]);
                e->y = FIX8(anchor_y[next]);
                entity_refresh_visibility_of(e);    // #1255
                e->ai_data[7] = 6;
                // Leave a reliable half-second punish window even when a
                // banked update straddles an emulator/video frame boundary.
                e->ai_data[1] = 34;
                fx_spawn(SPR_FX_IMPACT, 2, anchor_x[next] + 12,
                    anchor_y[next] + 12, 14);
                e->vx = 96;
                boss_voice(0, BOSS_VOICE_ATTACK);
            }
            return;
        }

        case 1: // Briar Crown (#1467): feed, constrict, lunge, unwind
            briar_motion(e);
            return;

        case 2: // Cinder Maw: wind-up, hard lunge, recover
            if (e->vx == 0) { e->state = 0; e->vx = 34; }
            if (e->state == 0) {
                if (e->vx == 10) { e->ai_data[7] = 10; sfx_play(SFX_TICK); }
                if (--e->vx == 0) {
                    e->vy = (i8)boss_aim_dir8(e);
                    e->state = 1; e->vx = 15; boss_voice(2, BOSS_VOICE_ATTACK);
                }
            } else if (e->state == 1) {
                i8 dx = dir8_dx[(u8)e->vy & 7], dy = dir8_dy[(u8)e->vy & 7];
                u8 moved = enemy_try_step(e, dx, 0);
                if (enemy_try_step(e, 0, dy)) moved = 1;
                if (moved) { enemy_try_step(e, dx, 0); enemy_try_step(e, 0, dy); }
                if (!moved || --e->vx == 0) { e->state = 2; e->vx = 22; }
            } else if (--e->vx == 0) { e->state = 0; e->vx = 30; }
            return;

        case 3: // Frost Spider: warning flash followed by fair blink-step
            if (e->vx == 0) { e->vx = 92; e->state = 0; }
            if (e->vx == 16) { e->state = 1; e->ai_data[7] = 12; sfx_play(SFX_TICK); }
            if (--e->vx == 0) {
                boss_warp_near_player(e);
                // The warning only reads as a real opening if the web cannot
                // resolve on the very frame the Spider reappears. Preserve
                // its blink cadence and four-lane pattern, but grant a short
                // re-engagement beat for close weapons after every flank.
                e->ai_data[1] = 18;
                e->state = 0; e->vx = 92; boss_voice(3, BOSS_VOICE_ATTACK);
            }
            return;

        case 4: // Mire: pulse outward, then contract into a crushing advance.
            // A live root cast anchors the heart. The phase-clock path also
            // returns before this case; phase 0 reaches it directly.
            if (mire_root_active) return;
            if (e->vx == 0) { e->vx = 48; e->state = 0; }
            if ((e->vx & 7) == 0)
                fx_spawn(SPR_FX_IMPACT, 0x05, FIX8_TO_INT(e->x) + 10,
                    FIX8_TO_INT(e->y) + 10, 8);
            if ((e->vx & 3) == 0) {
                i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
                i8 sx = ((i16)player.x > ex) ? 1 : ((i16)player.x < ex) ? -1 : 0;
                i8 sy = ((i16)player.y > ey) ? 1 : ((i16)player.y < ey) ? -1 : 0;
                if (e->state) { sx = -sx; sy = -sy; }
                if (sx) enemy_try_step(e, sx, 0);
                if (sy) enemy_try_step(e, 0, sy);
            }
            if (--e->vx == 0) { e->state ^= 1; e->vx = 48; sfx_play(SFX_TICK); }
            return;

        case 5: // Reaper: hunt, telegraph, then re-enter at a new flank
            // render/reaper_anim.c draws the tell and the arrival off this
            // same countdown; the two share REAPER_WARP_TICKS.
            if (e->vx == 0) e->vx = REAPER_WARP_TICKS;
            if (e->vx == 14) { e->ai_data[7] = 10; sfx_play(SFX_TICK); }
            if (--e->vx == 0) { boss_warp_near_player(e); e->vx = REAPER_WARP_TICKS; boss_voice(5, BOSS_VOICE_ATTACK); }
            else boss_chase_tick(e, 5);
            return;

        case 7: // Hydra: a broad slower weave, distinct from the Serpent
            // Keep its three staggered projectile streams threatening, but
            // move only every fifth beat.  This gives the later boss a
            // recognizably different lane rhythm from Verdant's fast Serpent
            // instead of two differently coloured pinballs.
            // Act IV (last quarter) quickens the weave.
            boss_bounce_tick(e, boss_act >= 3 ? 3 : 5);
            return;

        case 8: { // Void Lord: weak point jumps between the colossal body's anchors
            static const u8 anchor_x[4] = { 40, 104, 160, 104 };
            static const u8 anchor_y[4] = { 32, 32, 64, 40 };
            u8 next = (u8)((e->state + 1) & 3);
            // Hold each exposed point long enough to read and punish. Without
            // this divider the core jumped every game update and its paired
            // warp FX exhausted the fixed entity pool, hiding Collapse cues.
            if (++e->state_timer < 36) return;
            e->state_timer = 0;
            fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(e->x) + 12,
                FIX8_TO_INT(e->y) + 12, 10);
            e->state = next;
            e->x = FIX8(anchor_x[next]);
            e->y = FIX8(anchor_y[next]);
            boss_touch_landed(e);           // #1828
            // #1255: the jump recomputes the on-screen flag on this tick.
            // A flag left from the old anchor kept the core undrawn and
            // unhittable until the camera next changed sector.
            entity_refresh_visibility_of(e);
            // Draw hides on the odd value after each decrement. Twelve
            // ticks hide 6 frames (6/36 of the hold). Four ticks hide 2.
            e->ai_data[7] = 4;
            fx_spawn(SPR_FX_IMPACT, 2, anchor_x[next] + 12,
                anchor_y[next] + 12, 12);
            boss_voice(8, BOSS_VOICE_ATTACK);
            return;
        }
        default: boss_chase_tick(e, 3); return;
    }
}
