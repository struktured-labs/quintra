// Hexa Dragmar — hidden colossus after Void Lord.
// New gameplay lives in an autobank. Callers must see BANKED prototypes.
#ifndef QUINTRA_GAME_HEXA_BOSS_H
#define QUINTRA_GAME_HEXA_BOSS_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define HEXA_STAGE 9
/* VRAM bank 1, 40 tiles (88..127). Bank 1 tiles 40..87 are the animated
   Spider/Mire/Hydra poses, and 208..213 are reserved for vertical shot glyphs. */
#define HEXA_LIMB_TILE 88

#define HEXA_LIMB_IDLE 0
#define HEXA_LIMB_TELEGRAPH 1
#define HEXA_LIMB_ACTIVE 2
#define HEXA_LIMB_RECOVERY 3
#define HEXA_LIMB_BROKEN 4

extern u8 hexa_boss_active;
extern u8 hexa_core_entity;
extern u8 hexa_spotlight_limb;
extern u8 hexa_spotlight_timer;
extern u8 hexa_phase;
extern u8 hexa_limb_state[5];
extern u8 hexa_limb_timer[5];
extern u8 hexa_mark_x;
extern u8 hexa_mark_y;
// Test-visible cue counters. CH2/CH3 stay with the music: nothing in
// enemy_hexa.c writes their registers (test_hexa_dragmar checks the source),
// so they own no WRAM.
extern u8 hexa_audio_ch1_claims;
extern u8 hexa_audio_ch4_claims;

void hexa_sanctum_enter(void) BANKED;
void hexa_boss_clear(void) BANKED;
void hexa_refresh_attrs(void) BANKED;
void hexa_boss_tick(entity_t *e) BANKED;
u8 hexa_boss_draw(u8 oam) BANKED;
u8 hexa_shot_overlap(const entity_t *shot) BANKED;
u8 hexa_filter_damage(u8 dmg) BANKED;
u8 hexa_touches_player(void) BANKED;

#endif
