#ifndef QUINTRA_GAME_KILN_H
#define QUINTRA_GAME_KILN_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

/* The Kiln King (#1480), stage 3's Colossus after the Kilnback pack (bank
   52). A 64x48 walking kiln drawn in BG tiles (VRAM bank 1, palettes 5 and
   6). See docs/superpowers/specs/2026-12-17-kiln-king-overhaul.md.

   Its anchor entity is the Colossus: the anchor sits on the firebox door,
   which is the only weak point, and is targetable only while the door is
   open. Shots that touch any other brick spark off. */
#define KILN_W 8                 /* tiles */
#define KILN_H 6
#define KILN_PAL_BODY 5
#define KILN_PAL_GLOW 6
#define KILN_EASY_HP_PCT 42      /* Easy keeps this share of the HP (30: 53 s, now 68) */

/* kiln_mode */
#define KM_IDLE      0
#define KM_STOKE     1           /* door glows (tell), then opens */
#define KM_BACKDRAFT 2           /* all chimneys choked: the door blows open */
#define KM_LURCH     3           /* leans (tell), then steps one tile */
#define KM_CHARGE    4           /* Act IV: tell, then a straight run */
#define KM_CRACKED   5           /* a charge hit the wall: split open */
#define KM_DOOM      6           /* Kiln Eruption's omen (kiln_bar.c, #1580) */

/* Chimney states (kiln_chim[k]) */
#define KC_COLD   0
#define KC_PUFF   1              /* the tell: about to smoke */
#define KC_SMOKE  2              /* smoking: rings; a shot here chokes it */
#define KC_CHOKED 3

extern u8 kiln_on;
extern u8 kiln_dead;             /* the wreck stands in this arena */
extern u8 kiln_tx, kiln_ty;      /* body top-left, BG tiles */
extern u8 kiln_mode;
extern u8 kiln_t;                /* timer within the mode */
extern u8 kiln_door;             /* 1 while the firebox is open */
extern u8 kiln_chim[3];
extern u8 kiln_chim_t[3];
extern u8 kiln_heat;             /* Act III palette ramp, 0..4 */

void kiln_start(entity_t *e) BANKED;     /* the pack has fused: stand up */
void kiln_tick(entity_t *e, u8 damage) BANKED;
void kiln_repaint(void) BANKED;          /* after the room renderer redrew */
void kiln_fall(void) BANKED;             /* defeated: leave the wreck */
void kiln_off(void) BANKED;              /* room left: forget (no VRAM) */
void kiln_reset(void) BANKED;            /* a new fight: no old wreck */
u8 kiln_shut(u8 j) BANKED;               /* j is the anchor and the door is shut */
u8 kiln_cell(u8 x, u8 y, u8 *tile, u8 *attr) BANKED;  /* body cell, if any */

#endif
