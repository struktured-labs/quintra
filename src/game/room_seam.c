#pragma bank 6

#include <gb/gb.h>

#include "audio/audio.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/loop.h"
#include "game/player.h"
#include "game/room.h"
#include "game/puzzle.h"
#include "game/riftwild_setpiece.h"
#include "game/sun_lattice.h"
#include "game/water_ride.h"
#include "game/run_state.h"
#include "render/tiles.h"

// The seam owns OAM positions only. The resident room renderer has already
// selected the champion's current pose, tiles, palette, and flip attributes.
static void seam_place_player(u8 sx, u8 sy) {
    move_sprite(0, sx, sy);
    move_sprite(1, (u8)(sx + 8), sy);
    move_sprite(2, sx, (u8)(sy + 8));
    move_sprite(3, (u8)(sx + 8), (u8)(sy + 8));
}

static void seam_vbl(void) {
    wait_vbl_done();
    audio_tick();
}

// Lines streamed back to back keep the music ticking once per VBlank that
// passed (#755); `seen` is the g_vbl_ticks value already ticked for.
static u8 seam_pace(u8 seen) {
    if (g_vbl_ticks == seen) return seen;
    audio_tick();
    return g_vbl_ticks;
}

// #755: the destination lines that are still offscreen when the visible
// slide ends stream in during play, nearest first, one per frame
// (room_seam_tail_tick from the room tick). Play resumes 12-15 frames
// sooner. The camera needs 4 frames (2 px each) to uncover a new line, so
// the stream always stays ahead of it. Each write redraws one logical line
// of the current field at the current origin, so it is idempotent: a full
// redraw in between (Pack, Compass) costs nothing.
//   bits 0-3  lines left (k); bit 4 rows (N/S); bit 5 forward (E/S)
// Forward seams defer logical 32-k (E 20..31, S 17..31). The arrival sign
// sits on row 1, x 6..13, and is drawn when the seam ends, so a backward
// seam streams the lines crossing it (and overscan 31) itself and defers
// the rest: N rows 13..2 (k+1), W columns 5..0 (k-1).
u8 room_seam_tail;
#define SEAM_TAIL_ROWS    0x10
#define SEAM_TAIL_FORWARD 0x20

void room_seam_tail_tick(void) BANKED {
    u8 k = (u8)(room_seam_tail & 0x0F);
    u8 logical = (room_seam_tail & SEAM_TAIL_FORWARD) ? (u8)(32 - k)
        : (room_seam_tail & SEAM_TAIL_ROWS) ? (u8)(k + 1) : (u8)(k - 1);
    if (!k) { room_seam_tail = 0; return; }
    if (room_seam_tail & SEAM_TAIL_ROWS)
        tiles_stream_wide_row(logical,
            (u8)((room_bg_origin_y + logical) & 31));
    else
        tiles_stream_wide_column(logical,
            (u8)((room_bg_origin_x + logical) & 31));
    room_seam_tail = --k ? (u8)((room_seam_tail & 0xF0) | k) : 0;
}

// Stream one complete 31x31 destination through the hardware map ring while
// its shared edge crosses the LCD. Unlike the compact Zelda room slide, the
// champion remains visible and the LCD never blanks: consecutive wide graph
// nodes therefore read as one continuous district even though each node keeps
// independent procgen, enemies, objectives, and Compass identity.
void room_stream_wide_seam(u8 dir) BANKED {
    u8 step;
    u8 steps = (dir == DIR_E || dir == DIR_W) ? 20 : 17;
    u8 remainder = (dir == DIR_E || dir == DIR_W) ? 16 : 10;
    u8 error = 0;
    i16 sprite_pos;
    i8 sprite_sign;
    u8 fixed_pos;
    u8 start_scroll;
    u8 target_x = room_bg_origin_x;
    u8 target_y = room_bg_origin_y;
    u8 seen;

    if (dir == DIR_E) {
        target_x = (u8)((room_bg_origin_x + 31) & 31);
        sprite_pos = 152; sprite_sign = -1; fixed_pos = 76;
        start_scroll = (u8)((room_bg_origin_x << 3) + 88);
    } else if (dir == DIR_W) {
        target_x = (u8)((room_bg_origin_x + 1) & 31);
        sprite_pos = 8; sprite_sign = 1; fixed_pos = 76;
        start_scroll = (u8)(room_bg_origin_x << 3);
    } else if (dir == DIR_S) {
        target_y = (u8)((room_bg_origin_y + 31) & 31);
        sprite_pos = 136; sprite_sign = -1; fixed_pos = 80;
        start_scroll = (u8)((room_bg_origin_y << 3) + 112);
    } else {
        target_y = (u8)((room_bg_origin_y + 1) & 31);
        sprite_pos = 16; sprite_sign = 1; fixed_pos = 80;
        start_scroll = (u8)(room_bg_origin_y << 3);
    }

    // A tail still streaming from the previous seam would paint this one's
    // lines at the old origin; this seam writes every line itself.
    room_seam_tail = 0;
    // The raft would otherwise hang at its old screen spot during the slide.
    water_ride_hide();
    seen = g_vbl_ticks;
    for (step = 0; step < steps; ++step) {
        u8 logical = (dir == DIR_E || dir == DIR_S) ? step : (u8)(30 - step);
        u8 shift;
        // Riftwild: metatile scan before line 0, ground palette mid-slide.
        riftwild_seam_step(step, dir);
        if (dir == DIR_E || dir == DIR_W)
            tiles_stream_wide_column(logical,
                (u8)((target_x + logical) & 31));
        else
            tiles_stream_wide_row(logical,
                (u8)((target_y + logical) & 31));
        sprite_pos += (i16)sprite_sign * 6;
        error = (u8)(error + remainder);
        if (error >= steps) {
            error = (u8)(error - steps);
            sprite_pos += sprite_sign;
        }
        // The camera follows the stream at the line cost, not one line a
        // VBlank (#755): once a VBlank has ticked it takes in every line
        // streamed so far (each is past the screen edge when written), so
        // a line under two-thirds of a frame slides 1.5+ lines a frame.
        // The last line waits for VBlank so the slide ends exact.
        if ((u8)(step + 1) == steps) {
            seam_vbl();
            seen = g_vbl_ticks;
        } else if (g_vbl_ticks == seen) continue;
        else seen = seam_pace(seen);
        shift = (u8)((step + 1) << 3);
        if (dir == DIR_E) SCX_REG = (u8)(start_scroll + shift);
        else if (dir == DIR_W) SCX_REG = (u8)(start_scroll - shift);
        else if (dir == DIR_S) SCY_REG = (u8)(start_scroll + shift);
        else SCY_REG = (u8)(start_scroll - shift);
        if (dir == DIR_E || dir == DIR_W)
            seam_place_player((u8)sprite_pos, fixed_pos);
        else
            seam_place_player(fixed_pos, (u8)sprite_pos);
    }

    // Finish the destination's offscreen half. A sun lattice paints its
    // fixtures over the streamed pillars once, below, so that room keeps the
    // old synchronous tail; every other seam hands it to room_seam_tail_tick
    // after the origin is published (#755).
    if (room_puzzle_kind == PUZZLE_SUN_LATTICE) {
        if (dir == DIR_E) {
            for (step = 20; step < 32; ++step) {
                seam_vbl();
                tiles_stream_wide_column(step, (u8)((target_x + step) & 31));
            }
        } else if (dir == DIR_W) {
            for (step = 0; step < 11; ++step) {
                seam_vbl();
                tiles_stream_wide_column(step, (u8)((target_x + step) & 31));
            }
            seam_vbl();
            tiles_stream_wide_column(31, (u8)((target_x + 31) & 31));
        } else if (dir == DIR_S) {
            for (step = 17; step < 32; ++step) {
                seam_vbl();
                tiles_stream_wide_row(step, (u8)((target_y + step) & 31));
            }
        } else {
            for (step = 0; step < 14; ++step) {
                seam_vbl();
                tiles_stream_wide_row(step, (u8)((target_y + step) & 31));
            }
            seam_vbl();
            tiles_stream_wide_row(31, (u8)((target_y + 31) & 31));
        }
    } else if (dir == DIR_E) {
        room_seam_tail = (u8)(SEAM_TAIL_FORWARD | 12);
    } else if (dir == DIR_W) {
        // Offscreen lines: back to back, music still ticks each VBlank.
        for (step = 6; step < 11; ++step) {
            seen = seam_pace(seen);
            tiles_stream_wide_column(step, (u8)((target_x + step) & 31));
        }
        seen = seam_pace(seen);
        tiles_stream_wide_column(31, (u8)((target_x + 31) & 31));
        room_seam_tail = 6;
    } else if (dir == DIR_S) {
        room_seam_tail = (u8)(SEAM_TAIL_FORWARD | SEAM_TAIL_ROWS | 15);
    } else {
        for (step = 0; step < 2; ++step) {
            seen = seam_pace(seen);
            tiles_stream_wide_row(step, (u8)((target_y + step) & 31));
        }
        seen = seam_pace(seen);
        tiles_stream_wide_row(31, (u8)((target_y + 31) & 31));
        room_seam_tail = (u8)(SEAM_TAIL_ROWS | 12);
    }
    // Publish the rotated origin once every visible line is resident; the
    // deferred tail streams relative to it (#755).
    room_bg_origin_x = target_x;
    room_bg_origin_y = target_y;
    SCX_REG = (u8)((room_bg_origin_x << 3) + room_camera_x);
    SCY_REG = (u8)((room_bg_origin_y << 3) + room_camera_y);
    seam_place_player(
        (u8)((i16)player.x - room_camera_x + 8),
        (u8)((i16)player.y - room_camera_y + 16));
    // The destination atlas has just rotated into place. Restore its
    // display-only geographic sign here in the roomy streaming bank instead
    // of burdening the resident combat loop. No deferred tail line crosses
    // it (see room_seam_tail).
    room_present_arrival_labels();
    // Streamed lines carry the lattice fixtures as plain pillars.
    if (room_puzzle_kind == PUZZLE_SUN_LATTICE) sun_lattice_paint_all();
}
