#pragma bank 14
// Banked BG palette helpers. palette.c lives in home, which has no spare
// bytes, so only palette_bg_load (which must read the caller's bank) stays
// there.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "render/palette.h"

// Late passes in a row that put a floor blink off (loop_overrun_vblank_flush).
u8 palette_bg_late;

// Heal mid-frame BG palette writes (see palette_bg_load). Same contract as
// the OBJ commit: top of VBlank only, BCPS re-armed before every colour,
// start slot rotated between passes, only slots written with the LCD on.
void palette_bg_commit_vblank(void) BANKED {
    u8 i, ci, start, mask;

    if (LY_REG < 144u || LY_REG >= 150u)
        return;

    mask = palette_bg_dirty;
    start = palette_bg_pending_commit;
    start = (u8)(start % PALETTE_BG_HEAL_SLOTS);
    for (i = 0; i < PALETTE_BG_HEAL_SLOTS; ++i) {
        u8 slot = (u8)(start + i);
        const u8 *src;
        u8 idx;
        if (slot >= PALETTE_BG_HEAL_SLOTS) slot -= PALETTE_BG_HEAL_SLOTS;
        if (!(mask & (u8)(1u << slot))) continue;
        src = (const u8 *)palette_bg_shadow[slot];
        idx = (u8)(0x80 | (slot << 3));
        for (ci = 0; ci < 4; ++ci) {
            rBCPS = idx;
            rBCPD = *src++;
            rBCPD = *src++;
            idx += 2;
        }
    }
    if (palette_bg_pending_commit && --palette_bg_pending_commit == 0)
        palette_bg_dirty = 0;
    palette_bg_late = 0;
}

extern u8 leybeam_flush_pending;
void leybeam_vblank_flush(void) BANKED;

/* Called from loop_run only after a tick already crossed VBlank and a
   palette heal or Leybeam stamp is still pending. First pass lands in
   LY 144-149 (immediately if we are still in that window, otherwise one
   extra wait). Later OBJ passes and Leybeam stamps ride a future on-time
   frame so a busy effect (Tide Vortex) is not forced to 30 Hz; BG passes
   wait (see below). */
void loop_overrun_vblank_flush(void) BANKED {
    // A BG pass writes five slots and needs most of VBlank: one that began
    // at LY 148 ran into the next frame's display and left a slot half
    // healed, and a room that overran every frame never got a clean later
    // pass (#617 note-room slide). BG passes always start at LY 144-146,
    // waiting a frame if needed; that is at most PALETTE_BG_COMMIT_PASSES
    // slow frames after a lit-screen palette load.
    if (!palette_obj_pending_commit && palette_bg_pending_commit
        && !(LY_REG >= 144u && LY_REG < 147u)) {
        // One pass owed: a floor warning's blink (boss_pal_step), or a load's
        // last repair. Waiting here cost each of them most of a frame, so it
        // may miss two late passes (#1713 still holds: VBlank only). A warning
        // that starts, steps or ends never waits: PALETTE_BG_NOW.
        if (palette_bg_pending_commit == 1 && !leybeam_flush_pending
            && ++palette_bg_late <= PALETTE_BG_LATE_MAX)
            return;
        wait_vbl_done();
    } else if (!(LY_REG >= 144u && LY_REG < 150u)) {
        if (!(palette_bg_pending_commit == PALETTE_BG_COMMIT_PASSES
              || palette_obj_pending_commit == PALETTE_OBJ_COMMIT_PASSES
              || leybeam_flush_pending))
            return;
        wait_vbl_done();
    }
    if (palette_obj_pending_commit) palette_obj_commit_vblank();
    else if (palette_bg_pending_commit) palette_bg_commit_vblank();
    if (leybeam_flush_pending) leybeam_vblank_flush();
}
