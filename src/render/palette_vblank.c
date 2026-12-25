#pragma bank 4
// Banked so the VBlank OBJ-palette commit cannot push home/GSINIT
// past 0x4000 (a silent white-screen boot failure).

#include <gb/gb.h>
#include <gb/cgb.h>
#include <string.h>

#include "core/types.h"
#include "game/class_select.h"
#include "render/class_palettes.h"
#include "render/palette.h"

u16 obj_pal_cache[8][4];
volatile u8 palette_obj_pending_commit;

// Called only after loop_run actually waited for VBlank (not on frames
// that already crossed LY=144 during draw). Write each color once per
// pass and repeat across PALETTE_OBJ_COMMIT_PASSES frames.
//
// Re-arm OCPS before every color so a dropped OCPD cannot desync the
// auto-increment index. The start slot rotates each pass: identical
// bursts starting at the same LY drop the same mid-burst colors on the
// MiSTer Gameboy core (retries of one fixed order cannot fill those
// holes). Rotation places every slot at every burst offset so a
// deterministic drop window cannot keep zeroing the same champion.
// No mid-burst LY early-out: aborting left palettes half-written and
// broke the PyBoy title tests.
void palette_obj_commit_vblank(void) BANKED {
    u8 i, ci, start;

    /* Start-of-VBlank only. Skip (and retry later) if this call is late. */
    if (LY_REG < 144u || LY_REG >= 150u)
        return;

    start = (u8)((PALETTE_OBJ_COMMIT_PASSES - palette_obj_pending_commit) & 7);
    for (i = 0; i < 8; ++i) {
        u8 slot = (u8)((start + i) & 7);
        for (ci = 0; ci < 4; ++ci) {
            u8 lo = (u8)(obj_pal_cache[slot][ci] & 0xFF);
            u8 hi = (u8)(obj_pal_cache[slot][ci] >> 8);
            rOCPS = (u8)(0x80 | (slot << 3) | (ci << 1));
            rOCPD = lo;
            rOCPD = hi;
        }
    }
    if (palette_obj_pending_commit)
        palette_obj_pending_commit--;
}


void palette_obj_cache_title(void) BANKED {
    u8 spirit, i;
    for (spirit = 0; spirit < 5; ++spirit)
        class_palette_cache_obj((u8)(spirit + 1), spirit);
    // Slots 0, 6 and 7 stay black. The bytes are zero, so this does not
    // read title.c's bank.
    for (i = 0; i < 4; ++i) {
        obj_pal_cache[0][i] = 0;
        obj_pal_cache[6][i] = 0;
        obj_pal_cache[7][i] = 0;
    }
}

// Four consecutive palettes from base, re-arming the index before every
// color so a dropped data write cannot desync auto-increment.
static void cs_burst_bg(u8 base) {
    u8 n = 4;
    do {
        u8 slot = (u8)(base & 7);
        const u8 *src = (const u8 *)bg_pal_cache[slot];
        u8 idx = (u8)(0x80 | (slot << 3));
        u8 ci = 4;
        do {
            rBCPS = idx;
            rBCPD = *src++;
            rBCPD = *src++;
            idx += 2;
        } while (--ci);
        base++;
    } while (--n);
}

static void cs_burst_obj(u8 base) {
    u8 n = 4;
    do {
        u8 slot = (u8)(base & 7);
        const u8 *src = (const u8 *)obj_pal_cache[slot];
        u8 idx = (u8)(0x80 | (slot << 3));
        u8 ci = 4;
        do {
            rOCPS = idx;
            rOCPD = *src++;
            rOCPD = *src++;
            idx += 2;
        } while (--ci);
        base++;
    } while (--n);
}

// One palette half-burst per frame, from the top of class_select_tick
// (right after loop_run's input_poll), while LY is at the top of VBlank.
// Step k (0..PASSES*4-1) uses bit 0 for the half, bit 1 for
// BG or OBJ, and k>>2 as the pass, rotating the start slot like the
// title's commit so the MiSTer core's dropped-write window cannot pin one
// slot. Nothing here touches the frame counter or delays the input sample,
// and the tick skips it on A/B frames.
void class_select_vblank_step(void) BANKED {
    /* Top of VBlank only (the enter frame polls mid-screen). */
    if (LY_REG < 144u || LY_REG >= 150u)
        return;
    if (class_select_pal_steps) {
        u8 k;
        class_select_pal_steps--;
        k = (u8)(PALETTE_OBJ_COMMIT_PASSES * 4 - 1 - class_select_pal_steps);
        if (k & 2) cs_burst_obj((u8)((k >> 2) + ((k & 1) << 2)));
        else       cs_burst_bg((u8)((k >> 2) + ((k & 1) << 2)));
    }
    class_select_vbl_work = class_select_pal_steps;
}
