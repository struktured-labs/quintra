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
// #1346: the Aether Lattice (Phase Switch) row carries them too. That room
// uses room_row_phrase itself, so its decoys borrow slot 4 of the rune
// arrays instead: a Phase Switch room sets room_rune_count = 4 and only
// plates 0-3 exist. Two packed cells (same packing as above) and one meta
// byte: bits 0-1 the armed mask, bits 2-3 / 4-5 each decoy's status as an
// index into Confusion, Slow, Blind, Seal. At most two decoys. Read them
// only in a Phase Switch room (slot 4 is a real plate in a 5-note court).
#define LGLITCH_MAX     2
#define LGLITCH_CELL(i) ((i) ? room_rune_y[4] : room_rune_x[4])
#define LGLITCH_META    (room_rune_pitch[4])
#define LGLITCH_LIVE    ((u8)(LGLITCH_META & 3))
#define GLITCH_ACTIVE() (room_puzzle_kind == PUZZLE_RUNE_SEQUENCE && GLITCH_LIVE)

u8 glitch_chance(u8 bosses_beaten) BANKED;
// The status decoy i inflicts (QSTATUS_CONFUSION about 70%).
u8 glitch_kind(u8 i) BANKED;
// After prepare_sequence: seeds the decoys from two folded seed bytes.
void glitch_prepare(u8 bosses_beaten, u8 mix_a, u8 mix_b) BANKED;
// From rune_row_prepare (bank 22; bank 6 has no room): seeds an unsolved
// row's decoys from the row's own folded seed byte, or clears them.
void glitch_lattice_prepare(u8 bosses_beaten, u8 mix, u8 solved) BANKED;
// Every frame while GLITCH_ACTIVE() in a Rune court, and from rune_row_tick
// while LGLITCH_LIVE in a Phase Switch room: stutter art, feet contact.
void glitch_tick(u8 tx, u8 ty) BANKED;

#endif
