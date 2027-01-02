#pragma bank 43

// Pickup, puzzle-step and menu voices (#1296). The coin's B5 -> E6 chirp is
// for money only; every other collectible, a puzzle pedestal and the menus
// each get a short voice of their own. Same conventions as reward_sfx.c
// (bank 2 had no room left): CH1 plus at most a CH4 click, short channel
// claims, a melody-locked fanfare is never cut, nothing touches CH2/CH3, and
// every peak stays below a shot's volume 12 so none of them buries the music.
// Freq is the NRx3/NRx4 period: f = 131072 / (2048 - x).

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "content.h"
#include "game/pickup.h"
#include "game/player.h"

static void cue_ch1(u8 claim, u8 nr10, u8 nr11, u8 nr12, u16 freq) {
    sfx_claim_channels(claim, 0);
    NR10_REG = nr10;
    NR11_REG = nr11;
    NR12_REG = nr12;
    NR13_REG = (u8)(freq & 0xFF);
    NR14_REG = (u8)(0x80 | (freq >> 8));
}

static void cue_ch4(u8 claim, u8 nr43, u8 nr42) {
    sfx_claim_channels(0, claim);
    NR42_REG = nr42;
    NR43_REG = nr43;
    NR44_REG = 0x80;
}

void sfx_play_step(u8 step) BANKED {
    // The note is player input, so it answers even under a melody lock, as
    // a music tile does. The sparkle is the ding: the highest, shortest
    // noise, quieter than the note.
    sfx_play_rune(step);
    cue_ch4(6, 0x00, 0x61);
}

void sfx_play_cue(u8 kind) BANKED {
    // Discovery, clear and Sigil figures keep the bus, as reward voices do.
    if (sfx_melody_locked()) return;
    sfx_will_active = 0;
    switch (kind) {
        case SFX_CUE_HEART_UP:
            // Iron Heart, a heart container: a full-duty C5 that sweeps up
            // fast into a bright ring. Bigger than the plain heart's soft
            // twinkle and nothing like the coin's two flat notes.
            cue_ch1(16, 0x15, 0x80, 0xB4, 1797);
            break;
        case SFX_CUE_KEY:
            // A key tool: a thin 12.5%-duty C7 ting over a tiny metal click.
            cue_ch1(10, 0x00, 0x00, 0xA2, 1984);
            cue_ch4(6, 0x02, 0x61);
            break;
        case SFX_CUE_SECRET:
            // A secret relic: a quarter-duty A5 that drifts slowly upward.
            cue_ch1(14, 0x47, 0x40, 0x93, 1899);
            break;
        case SFX_CUE_STEP:
            // A puzzle step: one quiet dry tick on the noise channel.
            cue_ch4(5, 0x01, 0x51);
            break;
        case SFX_CUE_CONFIRM:
            // Menu confirm: an E5 blip with a quick upward sweep.
            cue_ch1(8, 0x14, 0x80, 0x91, 1849);
            break;
        case SFX_CUE_CANCEL:
            // Menu cancel/back: the same E5, swept down.
            cue_ch1(8, 0x1C, 0x80, 0x81, 1849);
            break;
        default:
            // SFX_CUE_CURSOR: a soft, very short A5 tick.
            cue_ch1(4, 0x00, 0x40, 0x51, 1899);
            break;
    }
}

// An item pickup's voice: a heart container and a key tool are told apart
// from the forged ping every other permanent item keeps. items[] lives in
// bank 0, so this lookup costs pickup.c's crowded bank 5 nothing.
void sfx_play_item(u8 item_index) BANKED {
    u8 id;
    if (item_index >= N_ITEMS) {
        sfx_play_reward(SFX_REWARD_RELIC);
        return;
    }
    id = (u8)items[item_index].id;
    if (id == ITEM_ID_IRON_HEART) sfx_play_cue(SFX_CUE_HEART_UP);
    else if (ITEM_IS_KEY(id)) sfx_play_cue(SFX_CUE_KEY);
    else sfx_play_reward(SFX_REWARD_RELIC);
}
