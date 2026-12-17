#ifndef QUINTRA_GAME_CHURN_ROOM_H
#define QUINTRA_GAME_CHURN_ROOM_H

#include <gb/gb.h>
#include "core/types.h"

// The Turret Churn (#997): one small optional pocket in Shadow Keep, the
// turret-churn idea of the old Ember Conduit draft (#164) on its own. A
// turret in the wing's north wall keeps firing bolts; a bolt that lands on
// the gold switch below it flips the nook's side door, then a lockout holds
// the turret before it fires again. The prize plate sits behind that door.
//   - Time it: walk through while the door stands open.
//   - Freeze it: the hall's Rime pedestal gives one Pipes charge, and a
//     freeze holds the turret's cadence, so the door keeps its state.
//     The pickup shows PIPES then OPTION: the freeze is one way, never
//     the only one (#1265, scripts/test_puzzle_tool_cues.py).
//   - Silence it: shoot the turret's muzzle from its own firing lane. Four
//     hits destroy it and the door opens for good.
// Nothing can softlock: a shut never lands on the hero, a hero shut in the
// nook waits for the next bolt, and the reset plate or Pack RESET ROOM
// restores the entry state from anywhere. All state is WRAM rebuilt on
// entry; the only persistent bit is the per-dungeon Rime solved bit,
// which no other Shadow Keep puzzle uses. Existing art only.

#define CHURN_STAGE 5           // bosses_beaten: Shadow Keep (stage 6)
#define CHURN_X0 16             // world tile of the pocket's top-left wall
#define CHURN_Y0 15
#define CHURN_W 14
#define CHURN_H 14

// Local cells (add CHURN_X0 / CHURN_Y0 for world tiles).
#define CHURN_TUR_X     9       // turret slit (9,0) (10,0) in the north wall
#define CHURN_SW_X      9       // gold switch (9..10, 3..4) under the turret
#define CHURN_SW_Y      3
#define CHURN_DOOR_X    5       // churned side door (5,3) (5,4)
#define CHURN_DOOR_Y    3
#define CHURN_GOAL_X    2       // prize plate (2,2) (3,2) in the nook
#define CHURN_GOAL_Y    2
#define CHURN_PLATE_X   2       // 2x2 reset plate ('R', a BG switch)
#define CHURN_PLATE_Y   7
#define CHURN_PED_X     11      // 2x2 Rime Pipes pedestal (OBJ on floor)
#define CHURN_PED_Y     8
#define CHURN_ENTRY_Y   10      // west-wall entrance rows 10..11

#define CHURN_TURRET_HP 4
#define CHURN_HIT_CD 12         // frames one attack keeps it from more hits

extern u8 churn_door;           // 1 side door open
extern u8 churn_hp;             // turret hits left, 0 destroyed
extern u8 churn_tt;             // frames to the next telegraph
extern u8 churn_tell;           // telegraph frames left before the shot
extern u8 churn_head;           // 1 the next bolt flies south, 0 west
extern u8 churn_lock;           // lockout after a flip (holds the timer)
extern u8 churn_pend;           // a flip waits for the hero to leave the door
extern u8 churn_shot;           // entity slot of the live bolt, 0xFF none
extern u8 churn_flips;          // telemetry: door flips this visit

u8 churn_prepare(void) BANKED;
void churn_tick(void) BANKED;
void churn_reset(void) BANKED;
// The layout cell under a local tile; '#' outside the pocket.
char churn_cell(u8 lx, u8 ly) BANKED;

#endif
