#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
//
// #443: a dungeon remembers opened hidden secrets in four dungeon_phase bits.
// The bit used to come straight from the room seed ((seed >> 24) & 3), so two
// secret rooms in one dungeon shared a bit about a quarter of the time, and
// solving one re-authored the other as already open -- an unearned mouth into
// an empty vault (and a free Road Echo discovery). Now the dungeon's
// candidate cells are walked in order and each takes its seeded slot or the
// next free one, so every secret room owns a distinct bit; past four, a
// later cell declines its secret. The walk counts every cell whose roll asks
// for a secret (the same seed rule as puzzle_prepare_room), even ones another
// rule later excludes, so a real secret room's slot never depends on state.

#include <gb/gb.h>

#include "core/types.h"
#include "game/puzzle.h"
#include "game/run_state.h"

#define GOLDEN 0x9E3779B9UL

u8 hidden_secret_slot(u8 local, u32 seed) BANKED {
    u8 start = run_state_stage_start(run_state.bosses_beaten);
    u8 size = run_state_dungeon_size();
    u8 used = 0, c, k, slot;
    u32 mix = 0, s;
    // procgen_room_seed() for room counter start + c, built incrementally.
    for (k = 0; k < start; ++k) mix += GOLDEN;
    for (c = 0; c < size; ++c, mix += GOLDEN) {
        s = (c == local) ? seed
            : (run_state.run_seed ^ ((u32)run_state.biome_id << 16) ^ mix);
        if (HIDDEN_SECRET_RESERVED_CELL(c)) continue;
        if (((u8)(s >> 16) & 31) > 2) continue;
        slot = (u8)(s >> 24) & 3;
        for (k = 0; k < 4 && (used & (u8)(1u << slot)); ++k)
            slot = (u8)((slot + 1) & 3);
        if (used & (u8)(1u << slot)) {
            if (c == local) return 0xFF;
            continue;
        }
        used |= (u8)(1u << slot);
        if (c == local) return slot;
    }
    return 0xFF;
}
