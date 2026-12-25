// Quintra — top-down GBC roguelike.
// Phase 3 boot: init engine subsystems, hand control to the screen FSM
// starting at TITLE.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "core/rng.h"
#include "input/input.h"
#include "audio/audio.h"
#include "game/attract.h"
#include "game/loop.h"
#include "game/screen.h"
#include "content.h"
#ifdef QUINTRA_MUSIC_RENDER
#include "audio/music_render.h"
#endif

// Sanity refs — keeps SDCC from dead-stripping the generated tables
// and lets a memory inspector confirm the content reached the ROM.
const u8 quintra_n_classes = N_CLASSES;
const u8 quintra_n_items   = N_ITEMS;
const u8 quintra_n_enemies = N_ENEMIES;
const u8 quintra_n_biomes  = N_BIOMES;
const u8 quintra_n_rooms   = N_ROOM_TEMPLATES;

#ifdef QUINTRA_MUSIC_RENDER
// #1431: the music-only render ROM (make music-render). Its loop is banked
// in audio/music_render.c: bank 0 has no room for it (#1670).
void main(void) {
    music_render_main();
}
#else
void main(void) {
    DISPLAY_OFF;

    // Quintra is CGB-only, so use the hardware's 8.38 MHz double-speed mode.
    // Dense rooms otherwise finish only every second VBlank (~30 Hz), even
    // though movement, cooldowns, telegraphs, and music are authored at 60 Hz.
    cpu_fast();

    // Engine subsystems
    input_init();
    audio_init();
    rng_seed(0xC0DEBABEUL);

    // The lore intro plays once per power-on, then hands to the title.
    // CUTSCENES OFF (and a muted test harness) boot straight to the title.
#ifdef QUINTRA_SHIFT_FRAMES
    // scripts/shifted_suite.sh: the same game, about this many frames later.
    delay(QUINTRA_SHIFT_FRAMES * 17u);
#endif
    loop_init(intro_boot_screen());
    loop_run();
    // unreachable
}
#endif
