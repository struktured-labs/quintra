#ifndef QUINTRA_GAME_ENEMY_NEW_DRAW_H
#define QUINTRA_GAME_ENEMY_NEW_DRAW_H
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

/* Bomb state owned by enemy_new_ai.c (bank 25), drawn by enemy_new_draw.c. */
#define FUSE_BOMB_MAX 2
#define FUSE_RADIUS 18   /* Chebyshev reach, blast centre to hero centre: fireball r16 + half hurtbox */
#define BLAST_PAL    4   /* heart red: orange-red body, dark rim, yellow core */
extern u8  fb_live[FUSE_BOMB_MAX];
extern u8  fb_phase[FUSE_BOMB_MAX];
extern u8  fb_timer[FUSE_BOMB_MAX];
extern i16 fb_x[FUSE_BOMB_MAX], fb_y[FUSE_BOMB_MAX];
extern u8  nm_xo_hi;
/* nm_scan: new_monsters_draw's one enemy scan a pass (#1194). Valid for
   the rest of that draw pass, which changes no enemy slot. Kept to seven
   bytes: WRAM is at its stack floor. */
#define NM_SCAN_SPEC     0x01   /* any specialist (VEIL_MAGUS..NOX_BASILISK) */
#define NM_SCAN_BAS      0x02   /* a Basilisk, live or not */
#define NM_SCAN_BAS_LIVE 0x04   /* a Basilisk with hp */
#define NM_SCAN_HOLD     0x08   /* a live Vault Hand grabbing (PHASE 3) */
extern u8  nm_scan_flags;
extern u8  nm_scan_shadow;      /* last hunting Hand's slot (PHASE 0-1), or 0xFF */
/* What nm_extras_draw draws (a live Basilisk, a Fuse Hurler winding up):
   one bit a slot, drawn in slot order, and the OAM they need. */
extern u8  nm_draw_mask[MAX_ENTITIES / 8];
extern u8  nm_draw_need;
void nm_scan(void) BANKED;

BANKREF_EXTERN(nm_extras_draw)
void nm_extras_draw(void) BANKED;
void nm_extras_park(void) BANKED;

#endif
