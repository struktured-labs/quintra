#pragma bank 26
// Pinned (#572): autobank used to drop this into bank 1's leftover space,
// and design-fold's room.c then left bank 1 under the 256-byte floor.
// Bank 26 rather than 35: bank 35 is full on main (#617), keep it free.
// Tear-free shadow OAM on lag frames (#512).
//
// On a lag frame, VBlank OAM DMA can land partway through room_draw's
// shadow-OAM build. The screen then shows half of one frame's sprites and
// half of the next: a 32x32 basilisk with two crowns, two poses, or a palette
// on one row only.
//
// Simply holding DMA off during the build stops the tear, but in a crowded
// room the build is most of the frame. VBlank then lands inside it on most
// frames and the sprites freeze. Letting every other DMA through (the #491
// attempt) tears on those frames instead.
//
// So while a build is in progress, VBlank shows the last finished build:
//  - If a VBlank has passed since that build finished, hardware OAM already
//    holds it, and that VBlank's DMA is just skipped.
//  - Otherwise (back-to-back overrun iterations), the finished build is
//    copied into a page in CGB WRAM bank 2, which the game never maps. That
//    VBlank's DMA reads it with SVBK set to 2 for the duration of the DMA.
//
// WRAM bank 0/1 has no room for a second 256-aligned page (the stack reserve
// sits on its floor), and the home bank has no room for a bigger VBlank
// handler. GBDK's DMA routine already lives in HRAM at 0xFF80, though, so
// oam_guard_install() points it at a slightly longer HRAM routine. That
// routine reads the build state from one HRAM byte. Outside a build it is
// GBDK's routine byte for byte.
#include <gb/gb.h>
#include <string.h>
#include "core/types.h"
#include "game/loop.h"
#include "game/oam_guard.h"

// HRAM above GBDK's 19-byte _HRAM area (0xFF80..0xFF92) is unused.
#define OG_STATE     (*(volatile u8 *)0xFF9E)  // 0 idle, 0xFF skip, 0xD0 bank-2 page
#define OG_END_EPOCH (*(volatile u8 *)0xFF9F)  // g_vbl_epoch when the last build ended
#define OG_ROUTINE   ((u8 *)0xFFA0)
#define OG_FRONT     ((u8 *)0xD000)            // in WRAM bank 2 only

// Reached from GBDK's VBlank handler through the jp at 0xFF80. It must run
// from HRAM: only HRAM is readable while OAM DMA runs.
static const u8 og_routine[] = {
    0xF0, 0x9E,        // ldh a,(OG_STATE)
    0xB7,              // or a
    0x28, 0x14,        // jr z,normal
    0x3C,              // inc a          ; 0xFF: skip this DMA
    0xC8,              // ret z
    0x3E, 0x02,        // ld a,#2
    0xE0, 0x70,        // ldh (SVBK),a   ; map WRAM bank 2 at 0xD000
    0x3E, 0xD0,        // ld a,#0xD0
    0xE0, 0x46,        // ldh (DMA),a
    0x3E, 0x28,        // ld a,#40
    0x3D,              // dec a          ; wait out the 160-cycle DMA
    0x20, 0xFD,        // jr nz,.-1
    0x3E, 0x01,        // ld a,#1
    0xE0, 0x70,        // ldh (SVBK),a   ; back to bank 1
    0xC9,              // ret
    // normal: GBDK's own routine, then its DMA tail at 0xFF84
    0xF0, 0x92,        // ldh a,(__shadow_OAM_base)
    0xB7,              // or a
    0xC8,              // ret z
    0xC3, 0x84, 0xFF,  // jp 0xFF84
};

static void og_install(void) {
    u8 *p = (u8 *)0xFF80;
    OG_STATE = 0;
    OG_END_EPOCH = (u8)(g_vbl_epoch - 1);
    memcpy(OG_ROUTINE, og_routine, sizeof(og_routine));
    __critical {
        p[1] = 0xA0;
        p[2] = 0xFF;
        p[0] = 0xC3;   // jp 0xFFA0
    }
}

// shadow_OAM (0xC000) -> 0xD000 in WRAM bank 2, 32 bytes per interrupt-off
// burst. Nothing may touch the stack or bank-1 data while SVBK is 2, so each
// burst is register-only with interrupts off.
static void og_copy_front(void) __naked {
    __asm
        ld  hl, #_shadow_OAM
        ld  de, #0xD000
        ld  b, #5
    1$:
        di
        ld  a, #2
        ldh (_SVBK_REG + 0), a
        ld  c, #8
    2$:
        ld  a, (hl+)
        ld  (de), a
        inc e
        ld  a, (hl+)
        ld  (de), a
        inc e
        ld  a, (hl+)
        ld  (de), a
        inc e
        ld  a, (hl+)
        ld  (de), a
        inc e
        dec c
        jr  nz, 2$
        ld  a, #1
        ldh (_SVBK_REG + 0), a
        ei
        dec b
        jr  nz, 1$
        ret
    __endasm;
}

void oam_guard_begin(void) BANKED {
    if (*(volatile u8 *)0xFF80 != 0xC3) og_install();
    if (g_vbl_epoch != OG_END_EPOCH) {
        // A VBlank since the last build finished: hardware OAM shows it.
        OG_STATE = 0xFF;
    } else {
        // Overrun: hardware OAM is older than the finished build.
        og_copy_front();
        OG_STATE = 0xD0;
    }
}

void oam_guard_end(void) BANKED {
    OG_STATE = 0;
    OG_END_EPOCH = g_vbl_epoch;
}
