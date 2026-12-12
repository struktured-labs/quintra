#ifndef QUINTRA_GAME_TONE_ROOM_H
#define QUINTRA_GAME_TONE_ROOM_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

// The Tone Path (#1013): Golden Temple's optional pocket, a port of the
// hidden-path tone-block puzzle (#177) onto the shared pocket hooks.
// A 2x2 crate (BGT_BLOCK quad) and a visible gold socket sit in a court.
// Each shove direction is a fixed pitch of the rune scale (W C5 tonic,
// S D5, N E5, E G5). The legal route is a six-note phrase from a ROM bank,
// picked by the run seed and cell, and it always cadences West onto the
// socket. Any other shove is a miss: a sour F5-E5 double note, and the
// crate snaps back to its start. The socket plays the phrase when the hero
// walks up to it, and Echo Chime plays it on demand; after 3 misses the
// next cell flashes, after 6 the rest of the route shimmers once. Seating
// the crate opens the vault gate, and the vault's plate restores HP and MP
// once per room build. No solved bit: all state is WRAM rebuilt on entry,
// and the reset plate, Pack RESET ROOM and walking out restore it.
// Existing art only.

#define TONE_STAGE 6            // bosses_beaten: Golden Temple
#define TONE_X0 16              // world tile of the pocket's top-left wall
#define TONE_Y0 12
#define TONE_W 14
#define TONE_H 18

// Local cells (add TONE_X0 / TONE_Y0 for world tiles).
#define TONE_SOCKET_X   4       // gold 2x2 socket (4..5, 6..7)
#define TONE_SOCKET_Y   6
#define TONE_GATE_X     8       // vault gate (8, 13..14)
#define TONE_GATE_Y     13
#define TONE_GOAL_X     10      // vault plate (10..11, 14..15)
#define TONE_GOAL_Y     14
#define TONE_PLATE_X    1       // reset plate (1..2, 15..16)
#define TONE_PLATE_Y    15
#define TONE_ENTRY_Y    13      // west-wall entrance rows 13..14
#define TONE_LEN        6       // notes in a phrase
#define TONE_BANK       8       // phrases in the bank

#define TONE_WX(lx) ((u8)(TONE_X0 + (lx)))
#define TONE_WY(ly) ((u8)(TONE_Y0 + (ly)))
// The renderer's attribute for a pocket tile (puzzle.h): the socket is
// floor in the gold door palette, like Push Seal's. 0xFF elsewhere.
#define TONE_SOCKET_ATTR(x, y, tile) \
    (((tile) == BGT_FLOOR \
        && (u8)((x) - TONE_WX(TONE_SOCKET_X)) < 2 \
        && (u8)((y) - TONE_WY(TONE_SOCKET_Y)) < 2) ? BGPAL_DOOR : 0xFF)

// WRAM is full, so the pocket's state borrows the spawn flood's free tail
// (spawn_reach.h, bytes 620..641; the Kite Kennel holds 608..619). All of
// it is rebuilt by tone_prepare on every entry, and the flood never writes
// past byte 607. Field order is the ABI scripts/test_tone_room.py reads.
typedef struct {
    u8 phrase;          // bank index of this build's phrase
    u8 progress;        // correct shoves so far, TONE_LEN solved
    u8 cx, cy;          // crate origin (local)
    u8 sx, sy;          // crate start origin (local)
    u8 misses;          // misses this visit (capped at 8)
    u8 paid;            // the vault paid this room build
    u8 teasers;         // telemetry: teasers started
    u8 flashes;         // telemetry: hint flashes shown
    u8 push_dir;        // direction being pressed into the crate, 0xFF none
    u8 push_t;          // frames it has been held
    u8 on_plate;        // the hero stood on the reset plate last frame
    u8 near;            // the hero stood by the socket last frame
    u8 teaser_cd;       // frames before the socket may sing again
    u8 teaser_step;     // next teaser note, 0xFF idle
    u8 teaser_t;        // frames to that note
    u8 flash_t;         // frames the hint flash stays up
    u8 flash_x, flash_y;
    u8 lecture;         // next route step the shimmer shows, 0 none
    u8 inside;          // the hero was inside the pocket last frame
} tone_state_t;
#define TONE_SCRATCH_OFS 620
#define TONE_S ((tone_state_t *)((u8 *)reach_queue + TONE_SCRATCH_OFS))
#define tone_phrase   (TONE_S->phrase)
#define tone_progress (TONE_S->progress)
#define tone_cx       (TONE_S->cx)
#define tone_cy       (TONE_S->cy)
#define tone_sx       (TONE_S->sx)
#define tone_sy       (TONE_S->sy)
#define tone_misses   (TONE_S->misses)
#define tone_paid     (TONE_S->paid)
#define tone_teasers  (TONE_S->teasers)
#define tone_flashes  (TONE_S->flashes)

u8 tone_prepare(void) BANKED;
void tone_tick(void) BANKED;
void tone_reset(void) BANKED;
// Echo Chime in this room: play the phrase now. 1 if it did.
u8 tone_chime(void) BANKED;
// Direction byte (0 N, 1 E, 2 S, 3 W) of a bank phrase's step.
u8 tone_step_dir(u8 phrase, u8 step) BANKED;

#endif
