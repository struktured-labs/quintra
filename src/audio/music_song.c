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
#ifdef SONG_HEXA_CODA_BANK
#include "audio/songs/hexa_coda.inc"
#endif

static u8 expression_bank;
// The four-row expression group being played. Its FX bits and its four
// expression bytes are read once a group, not once a row, which saves two far
// reads on three rows in four.
static u16 expr_group;       // 0xFFFF: none read yet
static u8 expr_group_fx;
static u8 expr_group_rows[4];

void music_song_begin(u8 id) BANKED {
    music_song_ptr = music_song_rows;
    music_song_row = 0;
    // The first frame plays row 0; half a frame of phase puts every later row
    // on its nearest frame instead of the frame after.
    music_song_acc = music_song_row_q12 - 0x0800;
    music_song_gain = SONG_GAIN_FULL;
    music_song_style = 0;
    music_song_expr = 0xEE;
    music_song_arp = 0;
    music_song_fx = 0;
    expr_group = 0xFFFFu;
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
// A row's place in its bar, by mask (#1669): rows a bar = 1 << bar_shift.
static const u8 song_bar_mask[8] = { 0, 1, 3, 7, 15, 31, 63, 127 };
// The current bar, refreshed at each bar start and at the loop wrap, so a
// row pays a u16 shift by a variable amount only there.
static u8 song_bar;

void music_song_frame(void) BANKED {
    u16 step = music_song_row_q12;
    u16 bar;
    u8 four[4];
    u8 in_bar;
    u8 rows_bank = music_song_bank;
    music_song_expr_frame();
    if (music_layers & MUSIC_LAYER_FRANTIC) step -= step >> 3;
    music_song_acc += 0x1000;
    if (music_song_acc < step) return;
    music_song_acc -= step;
    in_bar = (u8)((u8)music_song_row & song_bar_mask[music_song_bar_shift & 7]);
    if (!in_bar) {
        bar = music_song_row >> music_song_bar_shift;
        song_bar = (u8)bar;
        if (music_song_gains) {
            music_song_read4(music_song_gains + (bar & ~3u), four);
            music_song_gain = four[bar & 3];
        }
        if (music_song_styles) {
            music_song_read4(music_song_styles + (bar & ~3u), four);
            music_song_style = four[bar & 3];
        }
        if (music_song_arps) {
            music_song_bank = expression_bank;
            music_song_read4(music_song_arps + (bar & ~3u), four);
            music_song_arp = four[bar & 3];
            music_song_bank = rows_bank;
        }
    }
#ifdef SONG_HEXA_CODA_BANK
    // The coda lives in bank 63. The tempo table stays with this sequencer.
    if (music_track_id == MUSIC_HEXA && music_song_rows == song_hexa_dragmar_rows
            && music_song_row >= HEXA_CODA_ROW) {
        const u8 *tail = hexa_coda + ((music_song_row - HEXA_CODA_ROW) << 2);
        music_song_bank = SONG_HEXA_CODA_BANK;
        music_song_read4(tail, music_song_cur);
    } else
#endif
    {
        music_song_read4(music_song_ptr, music_song_cur);
        music_song_ptr += SONG_LANES;
    }
    music_song_bank = expression_bank;
    if (music_song_fxs) {
        // Each four-row group has a dictionary index and four two-bit effects.
        u8 slot = (u8)music_song_row & 3u;
        u16 group = music_song_row >> 2;
        if (group != expr_group) {
            expr_group = group;
            music_song_read4(music_song_fxs + (group << 1), four);
            expr_group_fx = four[1];
            if (music_song_exprs)
                music_song_read4(music_song_exprs + ((u16)four[0] << 2), expr_group_rows);
        }
        music_song_fx = (u8)((expr_group_fx >> (slot << 1)) & 3u);
        if (music_song_exprs) music_song_expr = expr_group_rows[slot];
    }
    music_song_bank = rows_bank;
    // Telemetry for the row being played: its row in the bar, and the bar.
    music_pattern_row = in_bar;
    music_form_step = song_bar;
    if ((music_song_row & 0x07) == 0) {
        music_layers &= (u8)~MUSIC_LAYER_FRANTIC;
        if ((music_layers & LAYER_FRANTIC_OK)
            && player.hp && player.hp <= MUSIC_FRANTIC_HP)
            music_layers |= MUSIC_LAYER_FRANTIC;
    }
    music_row++;
    if (++music_song_row >= music_song_count) {
        music_song_row = music_song_loop;
        music_song_ptr = music_song_rows + (music_song_loop << 2);
        song_bar = (u8)(music_song_loop >> music_song_bar_shift);
    }
#ifdef SONG_HEXA_CODA_BANK
    // The accumulator carries the fractional frame across tempo changes.
    // Update the *next* interval here, including the wrap to row zero.
    if (music_track_id == MUSIC_HEXA && music_song_rows == song_hexa_dragmar_rows
            && (music_song_row == 2u || (music_song_row & 7u) == 1u)) {
        music_song_row_q12 = (music_song_row == 1u)
            ? HEXA_PICKUP_Q12 : hexa_tempo[music_song_row >> 3];
    }
#endif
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
        expression_bank = song->expression_bank ? song->expression_bank : song->rows_bank;
        music_song_exprs = song->row_expr;
        music_song_arps = song->bar_arp;
        music_song_fxs = song->row_fx;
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
