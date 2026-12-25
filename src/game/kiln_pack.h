#ifndef QUINTRA_GAME_KILN_PACK_H
#define QUINTRA_GAME_KILN_PACK_H
// The Kilnback pack's drills (#1752, #1753), Act I of the Kiln King.
// kiln_pack.c (bank 15) plans the wall and the pincer, kiln_shot.c fires;
// enemy_cinder.c (bank 9) owns the fight: turns, chain, walking, hit cap.
// Spec: docs/superpowers/specs/2026-12-24-kilnback-drills.md
#include <gb/gb.h>
#include "core/types.h"

// cinder_pattern 0..3 are the loose formations; each is followed by a drill.
#define KP_WALL 4      // a line sweeps across the hero, one gap in it
#define KP_PINCER 5    // two files snap shut along the hero's row
#define KP_CHAIN 6     // one Kilnback after another dives down his column

#ifndef KP_HITS
#define KP_HITS 5      // the least hits that fell one Kilnback
#endif
#ifndef KP_HITS_EASY
#define KP_HITS_EASY 3   // and in Boss Rush, where the pack's bands are thinner
#endif
#define KP_TELL 14     // frames a Kilnback rattles before its aimed shot
#define KP_NEAR 32     // no shot from closer than this (px, both axes)

// Bit i: Kilnback i winds up (it rattles and glows). Drawn by cinder_draw.
extern u8 kp_tell;

// Where each Kilnback of a drill is bound (cinder_pack_x space).
extern u8 kp_gx[5], kp_gy[5];
#define KP_TOP 16
#define KP_BOTTOM 112
#define KP_LEFT 8
#define KP_RIGHT 200

extern u8 kp_flip, kp_x;
// The pincer's marks around a hero at (px, py) (kiln_shot.c).
void kiln_pincer_form(u8 px, u8 py) BANKED;
// One frame of KP_WALL or KP_PINCER: sets kp_tell and the marks.
void kiln_pack_drill(void) BANKED;
// Kilnback i's aimed shot (#1752).
void kiln_pack_shoot(u8 i, u8 damage) BANKED;
// The HP a hit of dmg takes from entity j while the pack is up.
u8 kiln_pack_dealt(u8 j, u8 dmg) BANKED;

#endif
