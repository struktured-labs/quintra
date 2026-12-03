#pragma bank 33
// Hexa Dragmar offer on the Void Lord results page (#327). Bank 3, where
// victory.c lives, sits at its emergency floor, so the gate and the sealed
// hint live here.

#include <gbdk/console.h>

#include "core/types.h"
#include "game/companion.h"
#include "game/run_state.h"
#include "game/victory.h"
#include "render/text.h"

// Any Stage Reaper hunt won this run counts, not only the Void Sanctum one.
// The per-dungeon bit still counts so a suspend written before the run-long
// bit existed keeps its Void Sanctum kill.
static u8 reaper_fell(void) {
    return ((run_state.rift_sigils & RUN_REAPER_FELL_SIGIL)
        || (run_state.dungeon_puzzles & RUN_REAPER_CLEARED_BIT)) ? 1 : 0;
}

u8 victory_dragmar_ready(void) BANKED {
    return (run_state.bosses_beaten == BOSSES_TO_WIN
        && reaper_fell()
        && !(run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
        && companion_discovered()) ? 1 : 0;
}

// A canonical clear that misses the gate used to show only A=DESCEND, with
// nothing to say a sixth colossus exists. Name what is missing in the
// player's words: the hunt card says REAPER, the title help says SECRETS
// HIDE ECHOES.
void victory_dragmar_hint(void) BANKED {
    u8 need_reaper, need_echo;
    if (run_state.bosses_beaten != BOSSES_TO_WIN
        || (run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)) return;
    need_reaper = reaper_fell() ? 0 : 1;
    need_echo = companion_discovered() ? 0 : 1;
    if (!need_reaper && !need_echo) return;
    gotoxy(2, 13); text_write("DRAGMAR SLEEPS");
    gotoxy(2, 14); text_write("NEED ");
    if (need_reaper) text_write("REAPER");
    if (need_reaper && need_echo) text_write("+");
    if (need_echo) text_write("ECHO");
}
