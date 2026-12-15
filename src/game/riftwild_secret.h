// Riftwild field secrets: one small optional secret in each ordinary field
// that holds no other fixture (14 per region). Most need a tool or a hero
// verb; a few open by walking the right spot or a short sequence.
// See docs/superpowers/specs/2026-12-14-riftwild-field-secrets.md.
#ifndef QUINTRA_GAME_RIFTWILD_SECRET_H
#define QUINTRA_GAME_RIFTWILD_SECRET_H

#include <gb/gb.h>
#include "core/types.h"

#define RIFT_SECRET_COUNT 14
// Claim bits ride the free top of run_state.rift_caves (bits 18..31), so a
// new region (which clears rift_caves) brings fresh secrets.
#define RIFT_SECRET_SHIFT 18
#define RIFT_SECRET_BIT(i) ((u32)1u << (RIFT_SECRET_SHIFT + (i)))

// Secret kinds (the verb that opens it).
#define RS_STEP_A  0   // stand still on the flagstone inside a flower ring
#define RS_STEP_B  1   // stand still at the heart of four standing stones
#define RS_SEQ     2   // step on three pads in the order their flowers count
#define RS_CIRCLE  3   // walk a full lap around a lone stone
#define RS_BLAST   4   // cracked stone: Bombs, Morningstar, Rift Bomb, Glove/Sauran
#define RS_ISLAND  5   // pond island: Tide Raft / Picsean
#define RS_CHASM   6   // sinkhole island: Rift Hook / Corvin
#define RS_POCKET  7   // walled pocket: throw the Boomerang or Hookshot in
#define RS_CHIME   8   // three stones that answer the Echo Chime
#define RS_HOLLOW  9   // reeds in the Waking; a step-stone in the Hollow
#define RS_KIND_COUNT 10

// Nonzero while the current field's secret needs the per-frame tick
// (2: an Echo Chime was rung in the Pack, handled on the next field frame).
extern u8 riftwild_secret_armed;
// Current field and anchor (field << 2 | RS_AT_*), 0xFF when the field has
// no secret. Set by riftwild_secret_plan() for the set-piece pass and by
// the stamp. riftwild_secret_at reads the anchor, 0xFF when none.
extern u8 riftwild_secret_fa;
#define riftwild_secret_at \
    ((u8)(riftwild_secret_fa == 0xFF ? 0xFF : (riftwild_secret_fa & 3)))
// 7x7 footprint anchors (top-left tile) and their approach from the trail
// cross; riftwild_setpiece.c reserves the same rectangles.
#define RS_AT_SE 0   // (21, 19); approach x 9..10 y 10..22, y 21..22 x 9..20
#define RS_AT_SW 1   // (2, 19);  approach the trail x 9..10 y 10..25
#define RS_AT_E  2   // (21, 10); approach rows 8..9 x 11..27
#define RS_AT_NE 3   // (21, 1);  approach rows 8..9 x 11..27

// Index 0..13 of the field's secret in this region, 0xFF when none.
u8 riftwild_secret_index(u8 field) BANKED;
// Kind of secret i in this region.
u8 riftwild_secret_kind(u8 i) BANKED;
// Set riftwild_secret_at for the current field (before set pieces).
void riftwild_secret_plan(void) BANKED;
// Field terrain post-pass, right after riftwild_den_stamp_field().
void riftwild_secret_stamp_field(void) BANKED;
// Per-frame field check (walk, push, raft, hook, thrown tool).
void riftwild_secret_tick(void) BANKED;
// Heavy impact on a wild stone: tries the den/cave first.
u8 riftwild_secret_strike(u8 tx, u8 ty) BANKED;
// Rift Bomb burst at the hero's feet: den/cave first.
void riftwild_secret_burst(u8 tx, u8 ty) BANKED;
// Echo Chime rung in a field: den/cave first, then this field's secret.
void riftwild_secret_chime(void) BANKED;

#endif
