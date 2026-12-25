#pragma bank 44
// #1301: scrolling multi-screen boss arenas (see boss_arena.h).

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_arena.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/room.h"
#include "render/large_boss.h"
#include "content.h"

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

// ARENA_HEXA, one phase per hexa_phase: the hero followed while the limbs
// cycle (0, 1), then the core pulled half into frame for the convergence
// (2). The sanctum is one screen today (160x128), where every phase holds
// the camera at 0; a larger sanctum (#1300) scrolls by these rules.
static const arena_phase_t hexa_phases[3] = {
    { 0, 255, 0, 255, 0, 0, 2 },
    { 0, 255, 0, 255, 0, 0, 2 },
    { 0, 255, 0, 255, 0, 1, 2 },
};

static const arena_def_t arenas[ARENA_COUNT] = {
    { 3, generic_phases },
    { 3, hexa_phases },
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

// ---------------------------------------------------------------------------
// Step 2: world-space part bodies.

typedef struct {
    i16 ox, oy;       // the part's top-left, world px from the anchor
    u8 cols, rows;    // 8x8 cells; the part's box is cols*8 x rows*8
    u8 tile;          // first cell's OBJ tile (bank 1); cells run row-major
    u8 flags;         // PART_HURT, PART_TOUCH
} arena_part_t;

typedef struct {
    u8 parts;
    const arena_part_t *part;
} arena_body_t;

// ARENA_BODY_TEST: a struck and touching core, an arm a full screen east
// (out of view while the core is in it), and a touch-only tail below.
static const arena_part_t test_parts[3] = {
    {   0,  0, 2, 2, 128, PART_HURT | PART_TOUCH },
    { 160,  0, 2, 2, 132, PART_HURT },
    {   0, 40, 4, 1, 136, PART_TOUCH },
};

static const arena_body_t bodies[ARENA_BODY_COUNT] = {
    { 3, test_parts },
    { 0, 0 },          // ARENA_BODY_FREE: its consumer owns the parts
};

static u8 body_anchor_ok(void) {
    entity_t *e;
    if (ARENA_BODY_SLOT >= MAX_ENTITIES) return 0;
    e = &entities[ARENA_BODY_SLOT];
    return (e->flags & EF_ACTIVE) && e->type == ENT_ENEMY
        && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1);
}

void boss_arena_body_begin(u8 slot, u8 body_id) BANKED {
    if (body_id >= ARENA_BODY_COUNT) return;
    ARENA_BODY_SLOT = slot;
    if (!body_anchor_ok()) return;
    ARENA_CUE(0)[2] = ARENA_CUE(1)[2] = 0;
    ARENA_BODY = (u8)(body_id + 1);
    ARENA_PART_LIVE = 0xFF;
    ARENA_HIT_PART = 0xFF;
    entities[slot].flags |= EF_ON_SCREEN;
    if (body_id == ARENA_BODY_FREE) return;
    large_boss_index = slot;
    large_boss_oam_base = 255;     // no 6x4 grid for the line cap to charge
}

void boss_arena_body_end(void) BANKED {
    // A free body never took the large-boss identity.
    if (ARENA_BODY != (u8)(ARENA_BODY_FREE + 1)) large_boss_index = 255;
    ARENA_BODY = 0;
}

static const arena_body_t *live_body(void) {
    if (!ARENA_BODY || ARENA_BODY > ARENA_BODY_COUNT) return 0;
    return &bodies[ARENA_BODY - 1];
}

u8 boss_arena_body_draw(u8 oam) BANKED {
    const arena_body_t *b = live_body();
    entity_t *e;
    u8 p, r, c, pal;
    if (!b || !body_anchor_ok()) {
        boss_arena_body_end();
        return oam;
    }
    e = &entities[ARENA_BODY_SLOT];
    // A room render resets the large-boss identity to its rescan marker
    // (large_boss_reset); the body keeps its own slot and restores it.
    large_boss_index = ARENA_BODY_SLOT;
    large_boss_oam_base = 255;
    pal = (u8)(e->palette | 8);
    if (e->ai_data[7]) {
        --e->ai_data[7];
        if ((e->ai_data[7] & 1) && !boss_flash_t) pal = 8;
    }
    for (p = 0; p < b->parts; ++p) {
        const arena_part_t *pt = &b->part[p];
        i16 sx0, sy;
        u8 tile = pt->tile;
        if (!(ARENA_PART_LIVE & (u8)(1 << p))) continue;
        sx0 = (i16)e->x + pt->ox - (i16)room_camera_x + 8;
        sy = (i16)e->y + pt->oy - (i16)room_camera_y + 16;
        for (r = 0; r < pt->rows; ++r, sy += 8) {
            i16 sx = sx0;
            // OAM y 9..151: on the playfield, never over the HUD window.
            if (sy <= 8 || sy >= 152) { tile += pt->cols; continue; }
            for (c = 0; c < pt->cols; ++c, sx += 8, ++tile) {
                if (sx <= 0 || sx >= 168) continue;
                if (oam >= entity_oam_cap) return oam;
                shadow_OAM[oam].y = (u8)sy;
                shadow_OAM[oam].x = (u8)sx;
                shadow_OAM[oam].tile = tile;
                shadow_OAM[oam].prop = pal;
                ++oam;
            }
        }
    }
    return boss_arena_cue_draw(oam, entity_oam_cap);
}

static u8 part_box(const arena_part_t *pt, const entity_t *e,
                   i16 ax, i16 ay, u8 aw, u8 ah) {
    i16 x = (i16)e->x + pt->ox, y = (i16)e->y + pt->oy;
    if ((i16)(ax + aw) <= x || ax >= (i16)(x + (pt->cols << 3))) return 0;
    if ((i16)(ay + ah) <= y || ay >= (i16)(y + (pt->rows << 3))) return 0;
    return 1;
}

u8 boss_arena_shot_part(const entity_t *shot) BANKED {
    const arena_body_t *b = live_body();
    const entity_t *e;
    u8 p;
    ARENA_HIT_PART = 0xFF;
    if (!b || ARENA_BODY_SLOT >= MAX_ENTITIES) return 0;
    e = &entities[ARENA_BODY_SLOT];
    for (p = 0; p < b->parts; ++p) {
        const arena_part_t *pt = &b->part[p];
        if (!(pt->flags & PART_HURT) || !(ARENA_PART_LIVE & (u8)(1 << p))) continue;
        if (part_box(pt, e, shot->x, shot->y,
                     (u8)(shot->hitbox >> 4), (u8)(shot->hitbox & 15))) {
            ARENA_HIT_PART = p;
            return 1;
        }
    }
    return 0;
}

u8 boss_arena_touches_player(void) BANKED {
    const arena_body_t *b = live_body();
    const entity_t *e;
    u8 p;
    if (!b || ARENA_BODY_SLOT >= MAX_ENTITIES) return 0;
    e = &entities[ARENA_BODY_SLOT];
    for (p = 0; p < b->parts; ++p) {
        const arena_part_t *pt = &b->part[p];
        if (!(pt->flags & PART_TOUCH) || !(ARENA_PART_LIVE & (u8)(1 << p))) continue;
        // The hero's 6x6 contact box, as hexa_touches_player uses.
        if (part_box(pt, e, (i16)player.x + 5, (i16)player.y + 9, 6, 6)) return 1;
    }
    return 0;
}

// ---------------------------------------------------------------------------
// Step 3: off-screen threat cues.

// A bold arrow (fill colour 1, outline colour 3), right and down; flips give
// left and up.
static const u8 cue_art[32] = {
    0x18,0x18, 0x1C,0x14, 0xFE,0xE2, 0xFF,0x81,
    0xFF,0x81, 0xFE,0xE2, 0x1C,0x14, 0x18,0x18,
    0x3C,0x3C, 0x3C,0x24, 0x3C,0x24, 0xFF,0xC3,
    0xFF,0x81, 0x7E,0x42, 0x3C,0x24, 0x18,0x18,
};

void boss_arena_cue_tiles_load(void) BANKED {
    VBK_REG = 1;
    set_sprite_data(ARENA_CUE_TILE, 1, cue_art);        // right, bank 1
    VBK_REG = 0;
    set_sprite_data(ARENA_CUE_TILE, 1, cue_art + 16);   // down, bank 0
}

static u8 in_view(u8 wx, u8 wy) {
    return wx >= room_camera_x && wx < (u16)room_camera_x + ROOM_VIEW_W_PX
        && wy >= room_camera_y && wy < (u16)room_camera_y + ROOM_VIEW_H_PX;
}

u8 boss_arena_cue(u8 wx, u8 wy, u8 frames, u8 flags) BANKED {
    u8 n, *c, free_slot = 0xFF;
    if (!ARENA_BODY || !frames || in_view(wx, wy)) return 0;
    for (n = 0; n < ARENA_CUES; ++n) {
        c = ARENA_CUE(n);
        if (c[2] && c[0] == wx && c[1] == wy) { free_slot = n; break; }
        if (!c[2] && free_slot == 0xFF) free_slot = n;
    }
    if (free_slot == 0xFF) return 0;
    c = ARENA_CUE(free_slot);
    c[0] = wx; c[1] = wy; c[2] = frames;
    if (flags & CUE_RUMBLE) room_shake(1, 8);
    return 1;
}

u8 boss_arena_cue_draw(u8 oam, u8 limit) BANKED {
    u8 n;
    for (n = 0; n < ARENA_CUES; ++n) {
        u8 *c = ARENA_CUE(n);
        i16 px, py;
        // OBJ palette 4 (heart red, as the boss bar); bank 1 holds the right
        // arrow, bank 0 the down arrow.
        u8 prop = 0x04 | 0x08;
        if (!c[2]) continue;
        if (in_view(c[0], c[1])) { c[2] = 0; continue; }   // it arrived
        --c[2];
        px = (i16)c[0] - room_camera_x;
        py = (i16)c[1] - room_camera_y;
        if (px < 0 || px >= ROOM_VIEW_W_PX) {
            if (px < 0) prop |= S_FLIPX;              // the right arrow, mirrored
        } else {
            prop = 0x04;                               // the down arrow
            if (py < 0) prop |= S_FLIPY;
        }
        if (px < 0) px = 0;
        else if (px > ROOM_VIEW_W_PX - 8) px = ROOM_VIEW_W_PX - 8;
        if (py < 0) py = 0;
        else if (py > ROOM_VIEW_H_PX - 8) py = ROOM_VIEW_H_PX - 8;
        if (!(entity_anim_counter & 4)) continue;     // blink
        if (oam >= limit) break;
        shadow_OAM[oam].y = (u8)(py + 16);
        shadow_OAM[oam].x = (u8)(px + 8);
        shadow_OAM[oam].tile = ARENA_CUE_TILE;
        shadow_OAM[oam].prop = prop;
        ++oam;
    }
    return oam;
}
