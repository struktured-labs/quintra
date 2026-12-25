#pragma bank 8
// Suspend-save in battery SRAM bank 0 (cart 0x1B = MBC5+RAM+BAT, 32KB).
// Layout: magic "QS" | version | 2 payload lengths | run_state bytes |
// player bytes | 8-bit checksum. RAM is enabled only around accesses —
// leaving it disabled write-protects the battery SRAM between saves.
//
// Home code: touched from title (banked) and room (banked); SRAM at
// 0xA000 is reachable regardless of the current ROM bank.

#include <gb/gb.h>

#include "core/types.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/sram.h"

#define SRAM_BASE     ((volatile u8 *)0xA000)
#define SAVE_VERSION  1
#define HDR_SIZE      5   // 'Q' 'S' version len_rs len_pl

void sram_settle_run(u8 saved_rs, u8 saved_pl) BANKED;   // sram_settle.c

static void sram_open(void)  {
    /* Pair with sram_write_open: keep VBlank off while cart RAM is unlocked. */
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(0);
}
static void sram_close(void) {
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

u8 sram_load_run(void) BANKED {
    u8 *rs = (u8 *)&run_state;
    u8 *pl = (u8 *)&player;
    u8 i, saved_rs, saved_pl;
    u16 off = HDR_SIZE;
    if (!sram_run_valid()) return 0;
    sram_open();
    saved_rs = SRAM_BASE[3];
    saved_pl = SRAM_BASE[4];
    for (i = 0; i < (u8)sizeof(run_state_t); ++i) rs[i] = 0;
    for (i = 0; i < saved_rs; ++i, ++off) rs[i] = SRAM_BASE[off];
    // Appended fields make suspend records forward-migratable without
    // shifting any historical player/debug offsets.
    for (i = 0; i < (u8)sizeof(player_state_t); ++i) pl[i] = 0;
    for (i = 0; i < saved_pl; ++i, ++off) pl[i] = SRAM_BASE[off];
    sram_close();
    // Checksum-valid garbage (#540): out-of-range records are refused and wiped.
    if (!sram_run_fields_ok()) return 0;
    sram_settle_run(saved_rs, saved_pl);
    return 1;
}
