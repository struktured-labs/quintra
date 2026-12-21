#ifndef QUINTRA_DUSKHARROW_H
#define QUINTRA_DUSKHARROW_H
// Duskharrow, the Shadow Reaper (stage 6, skin 5): the boss bar v2 overhaul
// (#1582). Spec: docs/superpowers/specs/2026-12-19-duskharrow-overhaul.md
//
// The reaper keeps its body, poses, hunt and Soul Link (reaper_anim.c,
// enemy_boss_motion.c, boss_phase.c). This module adds what the room does
// around it:
//   acts      four, at 75 / 50 / 25% (boss_phase.c FOUR_ACTS); the link
//             from Act II; Normal adds DK_PHASE_HP at each act
//   Harvest   the Doom Strike (boss_doom.c): the room darkens, a lantern
//             path stays lit, the scythe sweeps the rest. Two hits taken
//             through the link during the omen share it back: no strike,
//             a tenth of its health, a stagger
//   wisps     two Soul Wisps on a tether at Acts II and IV; each heals the
//             reaper 1 HP a second until shot
//   pools     from Act III, shadow pools (boss_floor BF_VOID) open on the
//             hero's trail
//   Nightfall Act IV dims the room for good; lanterns light at its corners
//   wreck     the empty robe and the planted scythe, BG tiles where it fell
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define DUSK_SKIN 5

#define DK_HP 255                // Normal campaign: the reaper's health
#define DK_PHASE_HP 80           // Normal: health added at each act
#define DK_OMEN 180              // the Harvest's omen (Easy: x1.4)
#define DK_OPEN 60               // the recovery: every shot lands double
#define DK_CANCEL_HITS 2         // link hits in an omen that cancel it
#define DK_HARVEST_WARPS 3       // teleports into an act before a Harvest
#define DK_HARVEST_GAP 1200u     // ticks between two Harvests at least
#define DK_WISP_HP 6
#define DK_WISP_HP_EASY 4
#define DK_WISP_R 28             // the tether's radius (px)
#define DK_HEAL_TICKS 60         // a wisp heals 1 HP this often
#define DK_POOL_TICKS 150        // Act III; Act IV: DK_POOL_TICKS_IV
#define DK_POOL_TICKS_IV 100
#define DK_POOL_WARN 40
#define DK_POOL_LIVE 120
#define DK_POOLS 2               // shadow pools open at once at most
// The Harvest's arrival point (the reaper's top-left, px).
#define DK_STALK        40     // px: inside this the reaper stops closing
#define DK_VOLLEY_SLACK 150    // ticks added to every volley pause
#define DK_HX 104
#define DK_HY 20
// Bank-1 tile ids. The wreck reuses the live body's OBJ tiles (40..59);
// the lantern takes four ids nothing loads in the Shadow Keep arena.
#define DK_WRECK_TILE 40
#define DK_LANTERN_TILE 96

// The pose reaper_anim.c shows instead of its own pick (0xFF: none).
extern u8 dusk_pose;
// The Harvest's state, for tests and pilots: 0 none, 1 the arrival,
// 2 the omen, 3 the recovery.
extern u8 dk_mode;
extern u8 dk_layout;             // the lantern path in use (0..2)
extern u8 dk_open;               // recovery ticks left (shots land double)
extern u8 dk_wisp[2];            // the wisps' entity slots + 1 (0: none)
extern u8 dk_dead;               // the wreck is down in this room

// The fight's start (procgen, after its HP): state, HP on Normal.
void dusk_spawn(entity_t *e) BANKED;
// Every boss tick, after reaper_anim_tick. Returns 1 while the reaper
// holds (the Harvest): boss_phase_tick returns busy, so no motion, volley
// or signature runs.
u8 dusk_tick(entity_t *e) BANKED;
// The kill: the wreck where it fell; the room's light back.
void dusk_fall(u8 j) BANKED;
// End of every arena draw (golem_huge_stamp): the wreck, or the fight's
// darkness, lanterns, pools and omen again after the room redrew.
void dusk_stamp(void) BANKED;
// A shot's damage to entity j: doubled in the Harvest's recovery.
u8 dusk_dealt(u8 j, u8 dmg) BANKED;

#endif
