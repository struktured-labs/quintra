#ifndef QUINTRA_GAME_GLITCH_TILES_H
#define QUINTRA_GAME_GLITCH_TILES_H

#include <gb/gb.h>
#include "core/types.h"

// #1299: corrupted decoy note plates in Rune Sequence courts (glitch_tiles.c).
#define GLITCH_MAX 3

// WRAM is at its stack floor, so the decoys borrow the Aether Lattice's
// phrase buffer: it is written only by rune_row_prepare in a Phase Switch
// room, and a Rune Sequence court (the only decoy host) never reads it.
// Cells are packed (y - 3) * 16 + (x - 2) over the 16x12 interior, 0xFF
// when empty. GLITCH_LIVE is the armed mask and GLITCH_SEED picks each
// decoy's status. Read them only in a Rune Sequence room.
#include "game/puzzle.h"
#define GLITCH_CELL(i)  (room_row_phrase[(i)])
#define GLITCH_LIVE     (room_row_phrase[3])
#define GLITCH_SEED     (room_row_phrase[4])
#define GLITCH_X(c)     ((u8)(2 + ((c) & 15)))
#define GLITCH_Y(c)     ((u8)(3 + ((c) >> 4)))
#define GLITCH_ACTIVE() (room_puzzle_kind == PUZZLE_RUNE_SEQUENCE && GLITCH_LIVE)

u8 glitch_chance(u8 bosses_beaten) BANKED;
// The status decoy i inflicts (QSTATUS_CONFUSION about 70%).
u8 glitch_kind(u8 i) BANKED;
// After prepare_sequence: seeds the decoys from two folded seed bytes.
void glitch_prepare(u8 bosses_beaten, u8 mix_a, u8 mix_b) BANKED;
// Every frame while GLITCH_ACTIVE(): stutter art, feet contact.
void glitch_tick(u8 tx, u8 ty) BANKED;

#endif
