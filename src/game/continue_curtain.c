#pragma bank 33
// CONTINUE curtain (#511). Resuming a suspended run regenerates the room
// from its seed, and room_enter used to hold the LCD off for all of it:
// up to 1.6 s of white screen on real hardware, which reads as a crash.
//
// The generator (procgen through procgen_repair_enemy_spawns) writes VRAM
// only through GBDK's STAT-waiting copiers, which are safe with the LCD on.
// Its OBJ palette loads (hero OBJ 1/2, boss shots OBJ 3) are not: the last
// OCPD writes of palette_obj_load can miss HBlank. They are harmless only
// because title.c forces room_stage_seen = 0xFF, so room_enter reloads the
// stage and dynamic OBJ identity after curtain_down, LCD off. Keep that
// reload; test_continue_curtain checks every curtain-time OBJ slot is
// loaded again. So on CONTINUE that span runs with the LCD on behind a
// black screen: every BG attribute points at palette 0, slot 0 is black,
// and the window and sprites are off. The LCD goes off again for the
// environment palettes and the tilemap draw, as before.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "game/continue_curtain.h"
#include "game/loop.h"
#include "game/room.h"
#include "render/palette.h"

extern u8 audio_vbl_epoch;

static const u16 curtain_black[4] = { 0, 0, 0, 0 };

u8 room_continue_curtain_up(void) BANKED {
    u8 *p;
    u8 lcdc = LCDC_REG;
    if (room_continue_hold != ROOM_CONTINUE_HOLD_FRAMES) return 0;
    if (lcdc & (LCDCF_ON | LCDCF_BG9C00)) return 0;   // expect LCD off, 9800 map
    VBK_REG = 1;
    for (p = (u8 *)0x9800; p != (u8 *)0x9C00; ++p) *p = 0;
    VBK_REG = 0;
    palette_bg_load(0, curtain_black);
    LCDC_REG = (u8)((lcdc & (u8)~(LCDCF_WINON | LCDCF_OBJON)) | LCDCF_ON);
    return (u8)(lcdc | LCDCF_ON);    // nonzero: the curtain is up
}

void room_continue_curtain_down(u8 saved) BANKED {
    if (!saved) return;
    DISPLAY_OFF;
    LCDC_REG = (u8)(saved & (u8)~LCDCF_ON);
    // The curtain's VBlanks are load time, as when the LCD was off: the run
    // clock and the audio catch-up must not replay them.
    g_vbl_ticks = 0;
    audio_vbl_epoch = g_vbl_epoch;
}
