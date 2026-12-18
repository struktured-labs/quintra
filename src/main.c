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
#include "audio/music.h"
#include "game/player.h"
#endif

// Sanity refs — keeps SDCC from dead-stripping the generated tables
// and lets a memory inspector confirm the content reached the ROM.
const u8 quintra_n_classes = N_CLASSES;
const u8 quintra_n_items   = N_ITEMS;
const u8 quintra_n_enemies = N_ENEMIES;
const u8 quintra_n_biomes  = N_BIOMES;
const u8 quintra_n_rooms   = N_ROOM_TEMPLATES;

#ifdef QUINTRA_MUSIC_RENDER
// #1431: the music-only render ROM (make music-render). Nothing but the
// sequencer runs: no screen, no gameplay, no SFX driver, so a capture is the
// score alone. scripts/render_boss_music.py writes the theme to play into
// render_track (a stage index; bit 7 picks the stage theme over the boss
// one; 0x40 | k picks title, game over, victory, village, Riftwild, Hollow
// Riftwild or the Den, #1501, or Hexa Dragmar's theme, 0x40 | 7, #1529) and
// the hero's HP (the frantic layer reads it), then sets render_request.
volatile u8 render_track;
volatile u8 render_request;

void main(void) {
    // The LCD stays on: GBDK's wait_vbl_done returns at once with it off,
    // which would run the sequencer unthrottled instead of once a frame.
    DISPLAY_ON;
    cpu_fast();
    audio_init();
    player.hp_max = 20;
    player.hp = 20;
    for (;;) {
        wait_vbl_done();
        if (render_request) {
            render_request = 0;
            music_stage_number = render_track & 0x3F;
            if ((render_track & 0xC0) == 0x40) {
                // #1501: the other tracks, by 0x40 | k.
                switch (render_track & 0x3F) {
                    case 0: music_play_title(); break;
                    case 1: music_play_gameover(); break;
                    case 2: music_play_victory(); break;
                    case 3: music_play_village(); break;
                    case 4: music_play_riftwild(); break;
                    case 5: music_play_hollow_riftwild(); break;
                    case 7: music_play_hexa(); break;
                    default: music_play_riftwild_den(); break;
                }
            } else if (render_track & 0x80) music_play_stage();
            else music_play_boss();
        }
        music_tick();
    }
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
    loop_init(intro_boot_screen());
    loop_run();
    // unreachable
}
#endif
