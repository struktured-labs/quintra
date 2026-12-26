#pragma bank 58   /* pinned with its cells (hexa_open_art.c) */
// Hexa Dragmar's open head (#1818). See hexa_open.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/hexa_boss.h"
#include "game/hexa_heads.h"
#include "game/room.h"
#include "game/spawn_reach.h"
#include "render/hexa_bg.h"
#include "render/hexa_open.h"
#include "render/hexa_open_art.h"

#define IDLE 2                   // offsets of a cell's three pictures
#define UP 4
#define LOW 6
#define BUDGET 20                // cells a tick, as hexa_bg.c's

u8 hexa_open_ready;
static u8 head;                  // the one shown, or HEXA_NO_HEAD
static u8 at;                    // the next cell to write
static u8 pic;                   // the picture being written, 0 not begun
static u8 jolt_t;

static void put(u8 x, u8 y, u8 tile, u8 attr) {
    u8 *p = (u8 *)(0x9800u + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    VBK_REG = 0;
    set_vram_byte(p, tile);
    VBK_REG = 1;
    set_vram_byte(p, attr);
    VBK_REG = 0;
}

// Writes cells at..end of the head in one picture, `n` at most. 1: all done.
static u8 cells(u8 n) {
    u8 end = hexa_open_ofs[head + 1];
    const u8 *c = &hexa_open_cells[(u16)at << 3];
    for (; n && at < end; --n, ++at, c += 8) put(c[0], c[1], c[pic], c[pic + 1]);
    return at == end;
}

// The heart's cells: the body's palette (they are stone) or their own.
static void heart(u8 own) {
    u8 k;
    const u8 *c = hexa_open_heart;
    VBK_REG = 1;
    for (k = 0; k < HEXA_OPEN_HEART; ++k, c += 3)
        set_vram_byte((u8 *)(0x9800u + ((u16)ROOM_BG_MAP_Y(c[1]) << 5) + ROOM_BG_MAP_X(c[0])),
                      own ? c[2] : (u8)((c[2] & 0xF8u) | 5));
    VBK_REG = 0;
}

void hexa_open_reset(void) BANKED {
    head = HEXA_NO_HEAD;
    hexa_open_ready = jolt_t = 0;
}

void hexa_open_show(u8 h) BANKED {
    head = h;
    pic = 0;
    hexa_open_ready = jolt_t = 0;
}

void hexa_open_hide(void) BANKED {
    if (head == HEXA_NO_HEAD) return;
    if (pic) {
        pic = IDLE;
        at = hexa_open_ofs[head];
        (void)cells(255);
        hexa_bg_set_phase(hexa_phase, 0);
        heart(1);
    }
    hexa_open_reset();
}

void hexa_open_shatter(void) BANKED {
    u8 k;
    const u8 *c = hexa_open_heart;
    for (k = 0; k < HEXA_OPEN_HEART; ++k, c += 3)
        put(c[0], c[1], HEXA_OPEN_FLOOR_ID, HEXA_OPEN_FLOOR_ATTR);
}

void hexa_open_jolt(void) BANKED { jolt_t = HEXA_JOLT_TICKS; }

void hexa_open_repaint(void) BANKED {
    // Every cell is idle again: begin over.
    if (head != HEXA_NO_HEAD) pic = 0;
}

void hexa_open_tick(void) BANKED {
    u8 want;
    if (head == HEXA_NO_HEAD) return;
    if (!pic) {
        // Its last strike pose, and a floor mark or coil, come off first.
        if (HEXA_BG_POSE_HAVE(head) || HEXA_BG_POSE_LIMB == head) return;
        want = hexa_bg_coil_state();
        if (want != HEXA_COIL_OFF && want != HEXA_COIL_CALM) return;
        heart(0);
        hexa_bg_heart_lit(1);
        pic = LOW;
        at = hexa_open_ofs[head];
        return;
    }
    if (at < hexa_open_ofs[head + 1]) {
        if (cells(BUDGET)) hexa_open_ready = 1;
        return;
    }
    if (jolt_t) --jolt_t;
    want = jolt_t ? UP : LOW;
    if (want == pic) return;
    pic = want;
    at = hexa_open_ofs[head];
    (void)cells(BUDGET);
}
