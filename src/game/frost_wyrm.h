#ifndef QUINTRA_FROST_WYRM_H
#define QUINTRA_FROST_WYRM_H
// The Frost Wyrm (#1505): the stage-4 Colossus as an 80x48 BG-tile wyrm.
// Spec: docs/superpowers/specs/2026-12-17-frost-wyrm-overhaul.md
//
// The core entity (ENEMY_STONE_SENTINEL, skin 3) owns HP, the bar and the
// acts; it is pinned to the wyrm's head (or, in the whiteout, its eyes).
// The body is drawn around it on bank-1 BG tiles, straight to VRAM like
// Harkstone's stone, and is a wall to the hero through the statue box
// (golem_huge.h). The as-built fight moves the whole body: it slides between
// three posts on the north wall and lunges south to bite.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/golem_huge.h"
#include "game/procgen.h"
#include "game/boss_arena.h"

#define WYRM_SKIN 3

// 1 while this boss room's huge body is the wyrm's (golem_huge_stamp raised
// it); a part body (#1301) on the stage-4 anchor keeps its own rules.
#define WYRM_LIVE() (procgen_current_room_is_boss && gh_statue == GH_STATUE_UP \
    && gh_statue_skin == WYRM_SKIN && !ARENA_BODY)

#define WYRM_W 10                // body tiles
#define WYRM_H 6
#define WYRM_REST_TY 1           // the body's top row at rest
// The deepest lunge: rows 9..14, row 15 (the south door's) stays free. At 6
// (rows 12..15 free) standing low was a sanctuary: every bite missed, so the
// head opened on schedule and the arena pilot won 149 of 150 fights in under
// a minute. Now the dodge is at the tell: out of the 32px jaws (the coils
// still chill for 2) or out of the whole 80px column (no damage). The fangs
// reach the hero's whole sprite, so the south wall is no refuge either.
#define WYRM_BITE_TY 9
// The fangs' cost on Normal, two hearts: boss_touch.c (#1756, #1828).
#define WYRM_HP 255
// Phase HP: each new act the vault refreezes the wyrm and it regains this
// much (Normal only; the act is latched, so it never goes back an act).
// The 255 cap is a u8's; this is how its fight reaches 3-8 minutes.
// #1823: 192, a full bar at every act and the most it can do. At 80 the average
// tier won 55 of 80 fights in a median 2.8 minutes.
#define WY_PHASE_HP 192
#define WYRM_EASY_HP_PCT 80u      // 30 was a fight of 24 s; now 69, every act seen

// wyrm_shot's answers, as harkstone_shot's: 0 a miss, 1 a hit on the open
// head, WYRM_SHOT_ARMOUR the coil (or a shut head, a throat choke, an eye)
// caught it (combat spends it through hydra_huge_coil_hit).
#define WYRM_SHOT_ARMOUR 2

// Modes (wy_mode; tests read it).
#define WM_IDLE    0
#define WM_SWAY    1             // the lean, then the slide to wy_goal
#define WM_REAR    2             // the bite's tell
#define WM_BITE    3             // the lunge south
#define WM_STUCK   4             // fangs in the ice: the head is open
#define WM_RETRACT 5
#define WM_INHALE  6             // the throat is open (Act II on)
#define WM_CHOKE   7             // a throat shot: the head is open
#define WM_BREATH  8             // the cone's flash, then the cone
#define WM_SINK    9             // Act III: the body goes under the ice
#define WM_GLIDE   10            // only the eyes show
#define WM_CRACK   11            // the surfacing bite's crack line
#define WM_RECOVER 13            // pull the jaws clear of the south wall
#define WM_SLAM    14            // a limb driven down: that side freezes (#1904)
#define WM_DOOM    12            // Absolute Zero (#1581): the Doom Strike omen

// Absolute Zero (#1581, boss bar v2): three ice pillars fall in front of
// the wyrm and the breath freezes every cell but the shelters behind them.
// Each shelter is WY_DOOM_W x WY_DOOM_H tiles at (WY_DOOM_TXn, WY_DOOM_TYn);
// the pillar is its top 2 rows. Placed so the slowest hero (0.8 px a frame)
// reaches one from anywhere in 72 px. Once in Acts II and IV (twice in IV),
// on the act's third cycle; a throat shot in the omen chokes it (cancel).
#define WY_DOOM_TX0 4
#define WY_DOOM_TY0 6
#define WY_DOOM_TX1 22
#define WY_DOOM_TY1 6
#define WY_DOOM_TX2 13
#define WY_DOOM_TY2 11
#define WY_DOOM_W   2
#define WY_DOOM_H   4
#define WY_DOOM_CYCLE 3          // the act's cycle that brings the doom
#define WY_DOOM_OPEN 90          // the head stands open after the strike

// The windows (ticks; Easy x1.5).
// From the south wall, with a 20-tick reaction, the first hit lands after
// 63 ticks (Wolfkin, bitten) to 97 (Corvin, bitten) or 101 (dodged): a
// shorter window shows a target the hero cannot reach (test_wyrm_counter).
#define WY_STUCK_TICKS  120
#define WY_BITTEN_TICKS 105
#define WY_RECOVER_TY    6    // leave four rows for the counterattack
#define WY_CLOSE_WARN    24
#define WY_CHOKE_TICKS  105
#define WY_DOOM_CHOKE   140   // Easy x1.5 must still fit in wy_open
#define WY_SURFACE_TICKS 96
#define WY_INHALE_TICKS  72
#define WY_REAR_TICKS    32   // a human reaction plus a 24px step clear of the jaws
#define WY_CRACK_TICKS   40
#define WY_ICICLE_TICKS  40
// Normal's ticks from one volley to the next in phase 2 (#1904; Easy and Acts I
// and II keep 120 and 60, and 90). Their 40 ticks of warning never change.
#define WY_ICE_EVERY_SUNK 100
#define WY_ICE_EVERY_4    52
#define WY_EYE_HITS      3

extern u8 wy_mode;           // WM_* above
extern u8 wy_open;           // ticks the head stays open (tests pin it)
extern u8 wy_dead;           // 1 after the kill: the wreck stands
extern u8 wy_tx, wy_ty;      // the body's top-left tile
extern u8 wy_sunk;           // 1 while the body is under the ice
extern u8 wy_set;            // 0 the standing set, 1 the cracked (Act IV)
extern u8 wy_eye_x, wy_eye_y;// the left eye's world px (whiteout)
extern u8 wy_eye_hits;
#define ICICLES 3
extern u8 wy_ic_x[ICICLES], wy_ic_y[ICICLES], wy_ic_t[ICICLES];  // icicle marks: centre px, ticks to fall
extern u8 wy_t;              // ticks in this mode
extern u8 wy_act;            // the act the wyrm has set up

// procgen, after HP: Easy's share, reset the fight.
void wyrm_spawn(entity_t *core) BANKED;
// procgen, after HP, for every Colossus: Harkstone's or the wyrm's spawn by
// skin (one call: procgen's bank 4 is full).
void colossus_body_spawn(entity_t *core) BANKED;
// golem_huge_stamp, in the wyrm's arena (live or just won).
void wyrm_stamp(void) BANKED;
// boss_phase_tick, every update (the stagger included: `busy`).
void wyrm_tick(entity_t *core, u8 busy) BANKED;
// large_boss.c: a player shot's answer, the eyes' OBJ. The hero's
// contact is boss_touch.c's; a lunge's bite is dealt in the tick.
u8 wyrm_shot(const entity_t *shot) BANKED;
u8 wyrm_draw(u8 oam) BANKED;
// combat_defeat_enemy, on the kill: the wyrm shatters into its wreck.
void wyrm_fall(void) BANKED;
// 1 if slot j is the wyrm's core and its head is shut: spells, the vortex,
// Will MAX and the hookshot clink off it like a shot.
u8 wyrm_shut(u8 j) BANKED;

// A row of icicle marks; one tick of them, 1 if one fell on the hero (wyrm_icicles.c).
void wyrm_icicles_drop(void) BANKED;
u8 wyrm_icicles_tick(void) BANKED;

// Acts I and II: the act's ice curtain for this cycle (wyrm_volley.c). Call it
// every tick t once the limbs have spread: its bullets come at 4..7 and 22..24.
void wyrm_volley(u8 t, u8 cycle) BANKED;

#endif
