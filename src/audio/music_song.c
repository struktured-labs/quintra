#pragma bank 48   // beside music_fx.c, which plays the rows (#1528)

// Song mode's track index (#1528): which tracks play a converted take whole.
// Each song's header and rows come from retro_chip_music's GBC emitter
// (src/audio/songs/); this file only finds a track's song and starts it.
#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_data.h"
#include "audio/music_fx.h"
#include "audio/music_score.h"
#include "audio/music_song.h"
#include "audio/songs/song_index.h"
#include "game/player.h"

void music_song_begin(u8 id) BANKED {
    music_song_ptr = music_song_rows;
    music_song_row = 0;
    // The first frame plays row 0; half a frame of phase puts every later row
    // on its nearest frame instead of the frame after.
    music_song_acc = music_song_row_q12 - 0x0800;
    music_song_gain = SONG_GAIN_FULL;
    music_song_style = 0;
    music_song_expr_reset();
    music_layers = LAYER_SONG | LAYER_FRANTIC_OK;
    music_track_id = id;
    music_section_fx = 0;
    music_motif = 0;
    music_frame_div = 0;
    music_row = 0;
    music_form_step = 0;
    music_pattern_row = 0;
    music_active_bass = T_REST;
    music_playing = 1;
}

// One frame of a song: the next row when its time is due. LOW HP plays the
// same song an eighth faster (the form's tempo step) and nothing else.
void music_song_frame(void) BANKED {
    u16 step = music_song_row_q12;
    u16 bar;
    u8 four[4];
    music_song_expr_frame();
    if (music_layers & MUSIC_LAYER_FRANTIC) step -= step >> 3;
    music_song_acc += 0x1000;
    if (music_song_acc < step) return;
    music_song_acc -= step;
    bar = music_song_row >> music_song_bar_shift;
    if ((bar << music_song_bar_shift) == music_song_row) {
        if (music_song_gains) {
            music_song_read4(music_song_gains + (bar & ~3u), four);
            music_song_gain = four[bar & 3];
        }
        if (music_song_styles) {
            music_song_read4(music_song_styles + (bar & ~3u), four);
            music_song_style = four[bar & 3];
        }
    }
    music_song_read4(music_song_ptr, music_song_cur);
    // Telemetry for the row being played: its row in the bar, and the bar.
    music_pattern_row = (u8)(music_song_row - (bar << music_song_bar_shift));
    music_form_step = (u8)bar;
    if ((music_song_row & 0x07) == 0) {
        music_layers &= (u8)~MUSIC_LAYER_FRANTIC;
        if ((music_layers & LAYER_FRANTIC_OK)
            && player.hp && player.hp <= MUSIC_FRANTIC_HP)
            music_layers |= MUSIC_LAYER_FRANTIC;
    }
    music_row++;
    music_song_ptr += SONG_LANES;
    if (++music_song_row >= music_song_count) {
        music_song_row = music_song_loop;
        music_song_ptr = music_song_rows + (music_song_loop << 2);
    }
    music_song_play_row(music_song_cur[0], music_song_cur[1],
        music_song_cur[2], music_song_cur[3]);
}

u8 music_song_select(u8 track_id) BANKED {
    u8 i, k;
    const music_song_t *song;
    for (i = 0; i < SONG_INDEX_COUNT; i++) {
        if (song_index_track[i] != track_id) continue;
        song = song_index_header[i];
        music_song_rows = song->rows;
        music_song_bank = song->rows_bank;
        music_song_count = song->row_count;
        music_song_loop = song->loop_row;
        music_song_row_q12 = song->row_frames_q12;
        music_song_voice[SONG_LEAD_DUTY] = song->lead_duty;
        music_song_voice[SONG_LEAD_ENV] = song->lead_envelope;
        music_song_voice[SONG_COUNTER_DUTY] = song->counter_duty;
        music_song_voice[SONG_COUNTER_ENV] = song->counter_envelope;
        music_song_voice[SONG_WAVE_LEVEL] = song->wave_level;
        music_song_gains = song->bar_gain;
        music_song_bar_shift = song->bar_shift;
        music_song_styles = song->bar_style;
        music_load_wave(song->wave_shape);
        // #1557: keep the wave as loaded; the player scales it per bar.
        NR30_REG = 0x00;
        for (k = 0; k < 16; ++k)
            song_wave_now[k] = song_wave_base[k] = *((volatile u8 *)(0xFF30 + k));
        NR30_REG = 0x80;
        song_wave_gain = SONG_GAIN_FULL;
        music_song_begin(track_id);
        return 1;
    }
    return 0;
}

#ifdef QUINTRA_MUSIC_RENDER
// Keep the render-only selection switch out of the home bank.
void render_select_track(u8 track) BANKED {
    music_stage_number = track & 0x3F;
    if ((track & 0xC0) == 0x40) {
        // #1501: the other tracks, by 0x40 | k.
        switch (track & 0x3F) {
            case 0: music_play_title(); break;
            case 1: music_play_gameover(); break;
            case 2: music_play_victory(); break;
            case 3: music_play_village(); break;
            case 4: music_play_riftwild(); break;
            case 5: music_play_hollow_riftwild(); break;
            case 7: music_play_hexa(); break;
            default: music_play_riftwild_den(); break;
        }
    } else if (track & 0x80) music_play_stage();
    else music_play_boss();
}
#endif
