#ifndef QUINTRA_GAME_ENEMY_ODD_H
#define QUINTRA_GAME_ENEMY_ODD_H

/* Lane-13 "odd" bodies: 16x16 monsters driven by the composable
   AI_BEHAVIOR (movement x attack), plus their 16x16 hostile shots.
   docs/superpowers/specs/2026-12-07-odd-monsters.md */

#include <gb/gb.h>
#include "game/entity.h"
#include "content.h"

/* Hostile shots carry PROJ_AUX_ODD_SHOT (projectile.h). It is >=
   PROJ_AUX_HOOKSHOT, so every plain-sprite fast path hands the shot to
   boss_projectile_draw. */
#include "game/projectile.h"
#define ODD_SHOT_ORB     0
#define ODD_SHOT_GLAIVE  1
#define ODD_SHOT_BOULDER 2
#define ODD_SHOT_LANCE   3
#define ODD_SHOT_MINE    4
#define ODD_BIG_SHOT_MAX 2       /* live 16x16 shots per room (mines aside) */
#define ODD_MINE_MAX     3       /* live rune mines per room */
#define ODD_BODY_BANK   0x08     /* OBJ attribute: tiles are in VRAM bank 1 */
#define ODD_FX_SHADOW   0xD5     /* ai_data[0] tag on a shadow / mound FX */
#define ODD_FX_DOT      0xD6     /* ai_data[0] tag on a Lance aim-line dot */
/* ai_data[3] bit on an odd body: buried (EF_ON_SCREEN held clear). */
#define ODD_F_HIDE      0x40

/* ai_kind == AI_BEHAVIOR; dispatched from new_monster_update (bank 25). */
void odd_monster_update(entity_t *e, const enemy_def_t *def) BANKED;
/* Hostile shot tagged PROJ_AUX_ODD_SHOT; called from the bank-16 mover. */
void odd_shot_update(entity_t *e, u8 idx) BANKED;
u8   odd_shot_draw(entity_t *e, u8 oam, u8 x, u8 y) BANKED;
/* After room population: per-room caps (over-cap bodies change species). */
void odd_monsters_post_spawn(void) BANKED;

#endif
