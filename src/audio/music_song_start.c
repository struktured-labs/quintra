#pragma bank 59   /* beside two songs; bank 48 (music_song.c) is full */

// Song mode's track index (#1528): which tracks play a converted take whole.
// Each song's header and rows come from retro_chip_music's GBC emitter
// (src/audio/songs/); this file only finds a track's song and starts it.
#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_data.h"
#include "audio/music_song.h"
#include "audio/sfx.h"
#include "audio/songs/song_index.h"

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
        music_song_expression_bank = song->expression_bank ? song->expression_bank : song->rows_bank;
        music_song_exprs = song->row_expr;
        music_song_arps = song->bar_arp;
        music_song_fxs = song->row_fx;
        music_load_wave(song->wave_shape);
        sfx_tick_env = SFX_TICK_BOSS;       // after the wave: every start loads one, which quiets it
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
