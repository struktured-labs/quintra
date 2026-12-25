#pragma bank 57   /* the render build only; bank 55 is full */
// #1431: the music-only render ROM's loop (make music-render). Nothing but
// the sequencer runs: no screen, no gameplay, no SFX driver, so a capture is
// the score alone. scripts/render_boss_music.py writes the theme to play into
// render_track (a stage index; bit 7 picks the stage theme over the boss
// one; 0x40 | k picks title, game over, victory, village, Riftwild, Hollow
// Riftwild or the Den, #1501, or Hexa Dragmar's theme, 0x40 | 7, #1529) and
// the hero's HP (the frantic layer reads it), then sets render_request.
// It lives here, banked, rather than in main.c: bank 0 has no room for it
// (#1670). In the gameplay build this file is empty.
#ifdef QUINTRA_MUSIC_RENDER
#include <gb/gb.h>

#include "audio/audio.h"
#include "audio/music.h"
#include "audio/music_render.h"
#include "game/player.h"

volatile u8 render_track;
volatile u8 render_request;

void music_render_main(void) BANKED {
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
#endif
