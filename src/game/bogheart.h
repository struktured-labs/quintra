#ifndef QUINTRA_BOGHEART_H
#define QUINTRA_BOGHEART_H
// Bogheart (#1575): the stage-5 Colossus as an 80x56 BG-tile swamp heart.
// Spec: docs/superpowers/specs/2026-12-18-bogheart-overhaul.md
//
// The core entity (ENEMY_STONE_SENTINEL, skin 4) owns HP, the bar and the
// acts; it is pinned to the heart's valve. The body is drawn on bank-1 BG
// tiles, straight to VRAM like the Frost Wyrm's, and is a wall to the hero
// through the statue box (golem_huge.h). It never moves: it beats. Each beat
// sends a pulse down the floor veins to the sap bladders; a ripe bladder a
// shot bursts splits the bark, one left alone heals the heart, and with
// every bladder of the act burst the heart gasps (the core opens wide).
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/golem_huge.h"
#include "game/procgen.h"
#include "game/boss_arena.h"

#define BOG_SKIN 4

// 1 while this boss room's huge body is the heart's.
#define BOG_LIVE() (procgen_current_room_is_boss && gh_statue == GH_STATUE_UP \
    && gh_statue_skin == BOG_SKIN && !ARENA_BODY)

#define BOG_W 10                 // body tiles
#define BOG_H 7
#define BOG_TX 9                 // the body's top-left tile: centred, north
#define BOG_TY 2
#define BOG_HP 255
// Phase HP (the Wyrm's rule): each new act the heart regains this much
// (Normal only; the act is latched, so it never goes back an act).
// 120 with the bar-v2 retrofit (#1639; 85 before): Swallow's quiet omens
// and the leeches' kills eased the fight. Stage-5 arena, 8 seeds a hero:
// 85 -> average 10/40, 110 -> 5/40, 120 -> 2/40 (skilled 6/40, four heroes),
// 130 -> skilled 2/40. That pilot did not see spore marks; one that does wins
// 6/40 average and 33/40 skilled at 120 with the curtains on top (#1766).
// 90 since #1823, for length: with the finished pilot (16 seeds a hero, 20
// minutes allowed) 19 of 76 skilled wins ran past 8 minutes at 120, and 5 of
// 79 at 90. Spec section 16.
#define BOG_PHASE_HP 90
// A ripe bladder left alone drains back up its vein and heals this much
// (Normal only).
#define BOG_HEAL 4
#define BOG_ACT_HEAL 32          // the most the drains give back in one act
#define BOG_ROOT_EARLY 2         // a root's raw damage, Acts I-II (#1905)
#define BOG_ROOT_LATE 4          // and Acts III-IV
#define BOG_BURST_DMG 3      /* a burst splits the bark (#1575 balance) */
#define BOG_EASY_HP_PCT 65u       // 30 was 35 s; now 76
// Swallow, the heart's Doom Strike (#1639, boss bar v2): once in each of
// Acts II-IV, from the act's BOG_DOOM_BEAT-th beat, never within
// BOG_DOOM_GAP ticks (20 s) of the last. The root islands are safe; two
// veins burst during the omen drain the bog and cancel it.
#define BOG_DOOM_BEAT 3
#define BOG_DOOM_GAP 1200u
#define BOG_ISLES 3
#define BOG_ISLE_W 4
#define BOG_ISLE_H 4
// Bog water (#1639, boss_floor's BF_WATER): in Acts I-II a vein's run
// floods on every fourth beat, warned BOG_WATER_WARN ticks, live
// BOG_WATER_LIVE. It slows the hero and stings once a second.
#define BOG_WATER_WARN 40
#define BOG_WATER_LIVE 120
// Bog leeches (#1639): in Acts II-III a drained bladder's island raises a
// GloomLeech, two an act at most (more fed on-kill heals), never in a
// Swallow omen.
#define BOG_LEECHES 2
#define BOG_LEECH_HP 8
#define BOG_DESCENT_STAGE 9u    // boss_rush.c DESCENT_STAGE: the post-win descent

// bog_shot's answers, as wyrm_shot's: 0 a miss, 1 a hit on the open core,
// BOG_SHOT_ARMOUR the bark (or a bladder) caught it.
#define BOG_SHOT_ARMOUR 2

// The beat (bog_mode; tests read it).
#define BM_REST   0              // between beats
#define BM_SWELL  1              // the tell: the heart swells
#define BM_SLACK  2              // after the thump: the valve is open
#define BM_GASP   3              // every bladder burst: the core is wide open
#define BM_TEAR   4              // Act IV's start: the roots rip out

#define BOG_BLADDERS 4
#define BL_DEAD   0              // burst (or not grown this act)
#define BL_RIPE   3              // stages 1..2 swell; 3 glows and takes a hit
#define BOG_SPORES 3

extern u8 bog_mode;
extern u8 bog_t;                 // ticks in this mode
extern u8 bog_open;              // ticks the core stays open (tests pin it)
extern u8 bog_dead;              // 1 after the kill: the wreck stands
extern u8 bog_set;               // the uploaded art: 0 bark, 1 gasp, 2 raw, 3 wreck
extern u8 bog_bl[BOG_BLADDERS];  // each bladder's stage (BL_*)
extern u8 bog_bl_t[BOG_BLADDERS];// a ripe bladder's ticks left
extern u8 bog_bl_x[BOG_BLADDERS], bog_bl_y[BOG_BLADDERS]; // top-left tiles
extern u8 bog_sp_x[BOG_SPORES], bog_sp_y[BOG_SPORES], bog_sp_t[BOG_SPORES];
extern u8 bog_doom;              // 1 omen, 2 after it (recover / cancel), 0 none
extern u8 bog_doom_burst;        // veins burst in this omen
extern u8 bog_water_t;           // ticks until the flooded vein is drawn again (0 none)
extern u8 bog_roots_due;         // a root web (bog_roots.h) waits for a dry floor
extern const u8 bog_isle_x[BOG_ISLES], bog_isle_y[BOG_ISLES];

void bog_spawn(entity_t *core) BANKED;
// golem_huge_stamp, in the heart's arena (live or just won).
void bog_stamp(void) BANKED;
// boss_phase_tick, every update (the stagger included: `busy`).
void bog_tick(entity_t *core, u8 busy) BANKED;
u8 bog_shot(const entity_t *shot) BANKED;
u8 bog_draw(u8 oam) BANKED;
// combat_defeat_enemy, on the kill: the heart dries into its wreck.
void bog_fall(void) BANKED;
// 1 if slot j is the heart's core and it is covered.
u8 bog_shut(u8 j) BANKED;
// mire_roots: 1 if the tile is under the heart's body.
u8 bog_covers(u8 tx, u8 ty) BANKED;

#endif
