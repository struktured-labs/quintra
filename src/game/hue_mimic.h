#ifndef QUINTRA_GAME_HUE_MIMIC_H
#define QUINTRA_GAME_HUE_MIMIC_H

/* Hue Mimic (ENEMY_HUE_MIMIC): an odd body whose colour clock picks a new
   colour every 60-120 frames. Hits land only while it wears the hero's
   starting colour (shell open, eye showing, chime). Spec:
   docs/superpowers/specs/2026-12-14-hue-mimic.md */

#include <gb/gb.h>
#include "game/entity.h"

#define HUE_OPEN_SLOT 1        /* OBJ palette 1: the hero's own slot */

extern u8 hue_slot;            /* the room's live mimic, 0xFF none */
extern u8 hue_colour;          /* OBJ palette it wears now (1 = open) */
extern u8 hue_timer;           /* frames left on this colour */
extern u8 hue_obj1_dirty;      /* OBJ 1 is holding the starting colour */

/* From odd_monster_update, before the movement tick. */
void hue_mimic_tick(entity_t *e, u8 period) BANKED;
/* From enemy_special_reject_hit: 1 = closed, the shot bounces (spark and
   sound done here; the caller retires the shot). */
u8 hue_mimic_reject(u8 shot_idx, u8 enemy_idx) BANKED;
/* From odd_monsters_post_spawn: reset, then maybe turn one body. */
void hue_mimic_room_enter(void) BANKED;
/* Per frame while hue_obj1_dirty: put the hero's colour back once the
   mimic is gone. */
void hue_mimic_watch(void) BANKED;

#endif
