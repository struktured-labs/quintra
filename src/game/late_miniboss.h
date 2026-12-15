// Late-game mini-boss framework: table-driven 32x32 Warden replacements.
// See late_miniboss.c for the tables; nothing here is per-boss code.
#ifndef QUINTRA_GAME_LATE_MINIBOSS_H
#define QUINTRA_GAME_LATE_MINIBOSS_H

#include "core/types.h"
#include "game/entity.h"

// A converted Warden stays an ENEMY_STONE_SENTINEL entity with the giant
// flag (ai_data[3]) clear, so the HUD boss bar, mini-boss music, contact
// damage, the Warden boon bits and the weapon-orb reward all run through
// the existing Sentinel path unchanged. Only the tag below differs.
//   ai_data[1] = phase timer (counts down)
//   ai_data[2] = LATE_MB_TAG | type index
//   ai_data[4] = phase (bits 0-1) | pattern index (bits 2+)
//   ai_data[5] = locked/aimed direction, 0..15 clockwise from north
//   ai_data[6] = max HP (HUD bar), ai_data[7] = hit flash (shared)
#define LATE_MB_TAG       0x10
#define LATE_MB_PHASE_REST   0   // cooldown: plain pursuit
#define LATE_MB_PHASE_WINDUP 1   // telegraph: stands still, shows the tell
#define LATE_MB_PHASE_ACTIVE 2   // the attack itself

// Pattern executors. A table row picks one and supplies every number.
#define LATE_MB_PAT_DASH 0   // charge along a cardinal lane toward the hero
#define LATE_MB_PAT_RING 1   // `shots` projectiles spread evenly over 360
#define LATE_MB_PAT_FAN  2   // `shots` projectiles fanned around the aim

// slot + 1 of the room's live late mini-boss, or 0. room_draw_overlays
// tests it so ordinary rooms pay one byte compare a frame.
extern u8 late_mb_live;

BANKREF_EXTERN(late_miniboss_convert)
// Room spawn: turn this stage's Warden Sentinel into its table type.
void late_miniboss_convert(void) BANKED;
// A stage OBJ identity upload (stage change, CONTINUE) runs after the room's
// Warden was converted and can land on the Warden's tiles: load them again.
void late_miniboss_art_refresh(void) BANKED;
// Per-frame AI, entered from boss_tick for tagged bodies.
void late_miniboss_tick(entity_t *e) BANKED;
// Outer ring of the 32x32 body plus the wind-up markers (appended OAM).
void late_miniboss_draw(void) BANKED;

#endif
