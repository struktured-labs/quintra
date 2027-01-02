#pragma bank 65   /* pinned: banks 1-63 are full or nearly so (#1899) */
// Trap mini-boss movement (#2096). The hunt's Stage Reaper and the return
// variants (enemy_patterns.c) used to move by one or two fixed directions,
// with no fallback and no check that they were getting anywhere: stage 2's
// variant only ever strafed, stage 3's stalked on x alone, and a hedge
// stopped either for good. boss_close_in gives all of them the same step,
// boss_unstick_tick the same way out when even that finds none.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_unstick.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "content.h"

// One body at a time: the room's hunt target or its one return elite.
static entity_t *who;        // the body below, 0 none
static u8 room_of;           // magic_room_serial it is for
static i16 anchor_x, anchor_y;   // where it last was 8 px away from
static u8 still;             // stalk ticks since
static i16 best;             // its nearest to the hero since (x + y)
static u8 prog;              // stalk ticks, out of reach, not 8 px nearer
static u8 warn;              // ticks of the blink's warning left, 0 none
static i8 side;              // the wall slide's side, 1 or -1
static u8 slide;             // px of slide left
static i16 warn_x, warn_y;   // the blink's landing, while warn
u8 boss_unstick_blinks;      // blinks so far (tests read it)

static i16 iabs(i16 v) { return v < 0 ? -v : v; }

static i16 gap(i16 x, i16 y) {
    return iabs(x - (i16)player.x) + iabs(y - (i16)player.y);
}

static void own(entity_t *e) {
    if (who == e && room_of == magic_room_serial) return;
    who = e;
    room_of = magic_room_serial;
    anchor_x = FIX8_TO_INT(e->x);
    anchor_y = FIX8_TO_INT(e->y);
    best = gap(anchor_x, anchor_y);
    still = prog = warn = slide = 0;
    side = 1;
}

u8 boss_close_in(entity_t *e, u8 keep) BANKED {
    i16 dx = (i16)player.x - FIX8_TO_INT(e->x);
    i16 dy = (i16)player.y - FIX8_TO_INT(e->y);
    i16 ax = iabs(dx), ay = iabs(dy);
    i8 sx = dx > 0 ? 1 : dx < 0 ? -1 : 0;
    i8 sy = dy > 0 ? 1 : dy < 0 ? -1 : 0;
    u8 xmain = ax >= ay;
    if (ax + ay <= (i16)keep) return 0;
    own(e);
    // The main axis first, always: the moment the wall ends it goes.
    if (xmain ? enemy_try_step(e, sx, 0) : enemy_try_step(e, 0, sy)) {
        slide = 0;
        return 1;
    }
    // Sliding: stay on that side, or the other axis would walk it straight
    // back into the corner it just left.
    if (!slide && (xmain ? (sy && enemy_try_step(e, 0, sy))
                         : (sx && enemy_try_step(e, sx, 0))))
        return 1;
    // Far enough to round a hedge from its middle; when even that runs
    // out (a long wall) the other axis gets its turn again.
    if (xmain ? enemy_try_step(e, 0, side) : enemy_try_step(e, side, 0)) {
        if (!slide) slide = 64;
        else slide--;
        return 1;
    }
    side = (i8)-side;
    slide = 0;
    return 0;
}

// 8 px nearer on each axis, stopping on the hero's own value.
static i16 toward(i16 v, i16 to) {
    if (v + 8 < to) return v + 8;
    if (v - 8 > to) return v - 8;
    return to;
}

// The body's pose at (x, y) is legal, and so is every pose on a staircase
// of 8-px steps from there to the hero, so a blink never lands it behind a
// wall between them. (The hero's own spot is legal for the body: it takes
// the hero's collision rule.)
static u8 lands(entity_t *e, i16 x, i16 y) {
    i16 ox = e->x, oy = e->y;
    i16 hx = (i16)player.x, hy = (i16)player.y;
    u8 ok;
    do {
        e->x = FIX8(x); e->y = FIX8(y);
        ok = enemy_try_step(e, 0, 0);
        x = toward(x, hx);
        y = toward(y, hy);
    } while (ok && (x != hx || y != hy));
    e->x = ox; e->y = oy;
    return ok;
}

// Eight spots 48 px from the hero (then 32, then 64), starting with the one
// on the body's side of them.
static u8 pick(entity_t *e) {
    static const u8 rings[3] = { 48, 32, 64 };
    i16 dx = FIX8_TO_INT(e->x) - (i16)player.x;
    i16 dy = FIX8_TO_INT(e->y) - (i16)player.y;
    u8 d0, r, k;
    // dir8: 0 north, then clockwise.
    if (iabs(dx) > (iabs(dy) << 1)) d0 = dx > 0 ? 2 : 6;
    else if (iabs(dy) > (iabs(dx) << 1)) d0 = dy > 0 ? 4 : 0;
    else if (dx > 0) d0 = dy > 0 ? 3 : 1;
    else d0 = dy > 0 ? 5 : 7;
    for (r = 0; r < 3; ++r) {
        for (k = 0; k < 8; ++k) {
            u8 d = (u8)((d0 + ((k & 1) ? (8 - ((k + 1) >> 1)) : (k >> 1))) & 7);
            i16 x = (i16)player.x + (i16)dir8_dx[d] * rings[r];
            i16 y = (i16)player.y + (i16)dir8_dy[d] * rings[r];
            // Not where it already stands.
            if (iabs(x - FIX8_TO_INT(e->x)) + iabs(y - FIX8_TO_INT(e->y)) < 24)
                continue;
            if (lands(e, x, y)) {
                warn_x = x; warn_y = y;
                return 1;
            }
        }
    }
    return 0;
}

static u8 watched(entity_t *e) {
    if (!(e->flags & EF_ELITE)) return 0;
    if (room_encounter_kind == ENCOUNTER_HUNT)
        return room_encounter_target < MAX_ENTITIES
            && e == &entities[room_encounter_target];
    // A return elite only when the return variants move it; variant 0 keeps
    // its own walker, which turns at walls.
    return room_return_echo_kind == 4 && run_state.bosses_beaten % 3;
}

static void blink(entity_t *e, i16 x, i16 y) {
    // The hero may have walked onto the spot meanwhile: try again soon.
    if (gap(warn_x, warn_y) < 24 || !lands(e, warn_x, warn_y)) {
        still = UNSTICK_TICKS / 2;
        return;
    }
    fx_spawn(SPR_FX_IMPACT, 4, x + 4, y + 4, 10);
    e->x = FIX8(warn_x);
    e->y = FIX8(warn_y);
    anchor_x = warn_x; anchor_y = warn_y;
    best = gap(warn_x, warn_y);
    still = prog = slide = 0;
    // A beat before its next tell, so the blink is never an ambush.
    if (e->ai_data[2] == 0 && e->ai_data[3] < 30) e->ai_data[3] = 30;
    boss_unstick_blinks++;
    sfx_play(SFX_PORTAL);
}

void boss_unstick_tick(entity_t *e) BANKED {
    i16 x, y, d, reach;
    u8 moved;
    if (!watched(e)) return;
    own(e);
    x = FIX8_TO_INT(e->x);
    y = FIX8_TO_INT(e->y);
    if (warn) {
        if (!--warn) blink(e, x, y);
        return;
    }
    d = gap(x, y);
    // Pinned: not 8 px from where it was. Reaching the hero is not pinned.
    moved = iabs(x - anchor_x) >= 8 || iabs(y - anchor_y) >= 8;
    if (moved || d < 24) {
        anchor_x = x; anchor_y = y;
        still = 0;
    }
    // Pacing: moving, but never nearer (a cup that opens away from the
    // hero). Variant 1 circles at 56 px (enemy_patterns.c), so near that it
    // has arrived; the chasers have arrived only on the hero.
    reach = run_state.bosses_beaten % 3 == 1 ? 58 : 24;
    if (d + 8 <= best || d <= reach) {
        best = d;
        prog = 0;
    }
    // The stalk is phase 0 of both movers (ai_data[2]); the Reaper's title
    // card truce (ai_data[5]) holds it still on purpose as well.
    if (e->ai_data[2] || (e->ai_data[0] == ENEMY_STAGE_REAPER && e->ai_data[5]))
        return;
    if (!moved && d >= 24 && still < 255) still++;
    if (d > reach && prog < 255) prog++;
    if (still < UNSTICK_TICKS && prog < UNSTICK_PROGRESS) return;
    if (!pick(e)) {
        // Nowhere to go yet: look again in a while.
        if (still >= UNSTICK_TICKS) still = UNSTICK_TICKS / 2;
        if (prog >= UNSTICK_PROGRESS) prog = UNSTICK_PROGRESS / 2;
        return;
    }
    warn = UNSTICK_WARN;
    fx_spawn(SPR_FX_IMPACT, 4, warn_x + 4, warn_y + 4, UNSTICK_WARN);
    sfx_play(SFX_TICK);
}
