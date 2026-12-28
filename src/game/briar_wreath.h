#ifndef QUINTRA_GAME_BRIAR_WREATH_H
#define QUINTRA_GAME_BRIAR_WREATH_H
// The Thorn Wreath (#1968): what Briar Crown does while her mouth is open.
// Thorns stand round her head in eight places, WR_GAP of them empty side by
// side (the pocket), harmless; then they fly straight out. The next pocket is a
// quarter turn on. From Act II aimed blades stand and fly between two wreaths.
// It ends the moment she shuts. Spec: docs/superpowers/specs/
// 2026-12-28-briar-mouth.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define WR_STAND  30             // ticks a thorn or blade stands: 21 to see, 9 to step
#define WR_SLOTS   8             // most standing at once
// Her own bullets, dark-rimmed so they show on both hedges. OBJ VRAM bank 1.
#define WR_T_PETAL 40            // 40, 41: kit_event flips bit 0
#define WR_T_THORN 42            // up, right, up-right
#define WR_T_BLADE 45
#define WR_TAG  0xB2             // ai_data[5] of her flying bullets

enum { WR_OFF = 0, WR_REST, WR_THORNS, WR_BLADES, WR_PETALS };
extern u8 wr_phase, wr_t, wr_flew;
extern u8 wr_gap;                // the pocket's first empty place, 0 north, clockwise
extern u8 wr_clear;              // tests: places (bit g) a hero can stand at
extern u8 wr_count;              // wreaths this opening

void briar_wreath_load(void) BANKED;
// Every crown tick while br_bloom, or while a wreath lives.
void briar_wreath_tick(entity_t *e) BANKED;
// Shut, dead or a new arena: everything of hers goes at once.
void briar_wreath_off(void) BANKED;
// 1 in the states where she opens her wreath instead of her volley.
#define WR_STATE(e) ((e)->state == 0 || (e)->state == 2 || (e)->state == 5)

#endif
