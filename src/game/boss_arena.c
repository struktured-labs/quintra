#pragma bank 42
// #1301: scrolling multi-screen boss arenas (see boss_arena.h).

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_arena.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/room.h"

typedef struct {
    u8 cam_x0, cam_x1;   // camera x bounds (clamped again to the world)
    u8 cam_y0, cam_y1;
    u8 lock;             // ARENA_LOCK_X / _Y: that axis holds its min bound
    u8 focus_shift;      // 0: hero only; n: hero + (focus - hero) >> n
    u8 step;             // the most px the camera moves a frame
} arena_phase_t;

typedef struct {
    u8 phases;
    const arena_phase_t *phase;
} arena_def_t;

// ARENA_GENERIC: 0 free follow, 1 a horizontal corridor (y held at 0),
// 2 the hero and the focus both framed (half way).
static const arena_phase_t generic_phases[3] = {
    { 0, 255, 0, 255, 0,            0, 2 },
    { 0, 255, 0, 255, ARENA_LOCK_Y, 0, 2 },
    { 0, 255, 0, 255, 0,            1, 2 },
};

static const arena_def_t arenas[ARENA_COUNT] = {
    { 3, generic_phases },
};

// The hero's top-left that puts it at the view centre (as the plain follow).
#define ANCHOR_X ((ROOM_VIEW_W_PX - 16) >> 1)
#define ANCHOR_Y ((ROOM_VIEW_H_PX - 16) >> 1)

void boss_arena_begin(u8 arena_id) BANKED {
    if (arena_id >= ARENA_COUNT) return;
    ARENA_ID = arena_id;
    ARENA_PHASE = 0;
    ARENA_FOCUS = ARENA_NO_FOCUS;
    ARENA_ON = 1;
}

void boss_arena_set_phase(u8 phase) BANKED {
    if (phase < arenas[ARENA_ID].phases) ARENA_PHASE = phase;
}

void boss_arena_set_focus(u8 slot) BANKED {
    ARENA_FOCUS = slot;
}

void boss_arena_end(void) BANKED {
    ARENA_ON = 0;
}

// The camera on one axis: the target clamped to [lo, hi] and to the world,
// approached by at most `step` px.
static u8 axis(u8 cur, i16 target, u8 lo, u8 hi, u8 world, u8 view, u8 step) {
    u8 max_cam = world > view ? (u8)(world - view) : 0;
    u8 t;
    if (hi > max_cam) hi = max_cam;
    if (lo > hi) lo = hi;
    if (target < (i16)lo) t = lo;
    else if (target > (i16)hi) t = hi;
    else t = (u8)target;
    if (cur < t) {
        cur = (u8)(t - cur > step ? cur + step : t);
    } else if (cur > t) {
        cur = (u8)(cur - t > step ? cur - step : t);
    }
    return cur;
}

void boss_arena_camera_tick(void) BANKED {
    const arena_def_t *a;
    const arena_phase_t *p;
    i16 hx = (i16)player.x, hy = (i16)player.y;
    i16 tx, ty;
    if (ARENA_ID >= ARENA_COUNT) { ARENA_ON = 0; return; }
    a = &arenas[ARENA_ID];
    p = &a->phase[ARENA_PHASE < a->phases ? ARENA_PHASE : 0];
    tx = hx;
    ty = hy;
    if (p->focus_shift && ARENA_FOCUS < MAX_ENTITIES
        && (entities[ARENA_FOCUS].flags & EF_ACTIVE)) {
        // Pull the centre toward the focus body's top-left (consumers point
        // the focus at the part the player should see).
        tx += ((i16)entities[ARENA_FOCUS].x - hx) >> p->focus_shift;
        ty += ((i16)entities[ARENA_FOCUS].y - hy) >> p->focus_shift;
    }
    tx -= ANCHOR_X;
    ty -= ANCHOR_Y;
    room_camera_x = (p->lock & ARENA_LOCK_X) ? axis(room_camera_x, p->cam_x0,
            p->cam_x0, p->cam_x0, room_world_width, ROOM_VIEW_W_PX, p->step)
        : axis(room_camera_x, tx, p->cam_x0, p->cam_x1,
            room_world_width, ROOM_VIEW_W_PX, p->step);
    room_camera_y = (p->lock & ARENA_LOCK_Y) ? axis(room_camera_y, p->cam_y0,
            p->cam_y0, p->cam_y0, room_world_height, ROOM_VIEW_H_PX, p->step)
        : axis(room_camera_y, ty, p->cam_y0, p->cam_y1,
            room_world_height, ROOM_VIEW_H_PX, p->step);
}
