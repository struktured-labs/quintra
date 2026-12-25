#pragma bank 36   /* pinned: banks 1-31 are full (CLAUDE.md) */

// Boss Rush: SELECT swaps the B tool in the fight (#1758). A rush is one arena,
// so the Compass it opens elsewhere has nothing to show there.
//
// The walk is the Pack aim page's own (secondary_cycle_step): the hero's power,
// then every B tool owned. Nothing else moves. A tool in flight carries its own
// kind, a live ward runs its own clock, the shared recharge keeps counting, and
// magic_input drops a held B charge once a tool is equipped.
//
// The cue is the HUD's B box: the new icon shows inverted for SWAP_FLASH ticks.
// With nothing to swap to, a red X covers the icon and the refusal sounds.
// Both only redraw the icon's own tile; no palette, no notice, no pause.
// A boss fight has little of its frame to spare, so the press itself draws
// nothing and each tick after it does one step.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/player.h"
#include "game/rush_swap.h"
#include "render/tiles.h"

void secondary_cycle_step(i8 dir) BANKED;   // inventory_aim.c
extern u8 hud_notice_ticks;

#define SWAP_FLASH  12
#define SWAP_REFUSE 24

u8 rush_swap_ticks;         // cue still owed or on the glass
static u8 swap_refused;
static u8 swap_step;

static const u8 cross[16] = {
    0x00,0x00, 0xC6,0xC6, 0x6C,0x6C, 0x38,0x38,
    0x38,0x38, 0x6C,0x6C, 0xC6,0xC6, 0x00,0x00
};

// Blank pixels turn gold (color 2) and drawn ones turn black.
static void invert_icon(void) {
    u8 buf[16];
    u8 i;
    VBK_REG = 1;
    get_bkg_data(HUD_B_ICON, 1, buf);
    for (i = 0; i < 16; i += 2) {
        buf[i + 1] = (u8)~(buf[i] | buf[i + 1]);
        buf[i] = 0;
    }
    set_bkg_data(HUD_B_ICON, 1, buf);
    VBK_REG = 0;
}

void rush_swap(void) BANKED {
    u8 was = player.active_item;
    secondary_cycle_step(1);
    swap_step = 0;
    swap_refused = player.active_item == was;
    if (swap_refused) {
        rush_swap_ticks = SWAP_REFUSE;
        sfx_play(SFX_REFUSE);
        return;
    }
    // Equipped, so the B ITEMS page need not announce it as new.
    if (ITEM_IS_KEY(player.active_item))
        player.waygear_equipped &= (u8)~KEY_ITEM_BIT(player.active_item);
    rush_swap_ticks = SWAP_FLASH;
    sfx_play_equip();
}

void rush_swap_tick(void) BANKED {
    // A notice covers the box: the cue waits for it.
    if (hud_notice_ticks) return;
    switch (swap_step) {
        case 0:
            // The true art, whatever an earlier cue left there.
            tiles_load_hud_b_icon(player.active_item);
            break;
        case 1:
            if (swap_refused) {
                VBK_REG = 1;
                set_bkg_data(HUD_B_ICON, 1, cross);
                VBK_REG = 0;
            } else invert_icon();
            break;
        default:
            if (--rush_swap_ticks == 0)
                tiles_load_hud_b_icon(player.active_item);
            return;
    }
    ++swap_step;
}
