#ifndef QUINTRA_GAME_KEYHALL_ROOM_H
#define QUINTRA_GAME_KEYHALL_ROOM_H
#include <gb/gb.h>
#include "core/types.h"

// Keywright Hall: one optional key floor pocket in Void Sanctum (stage 9),
// the deep-puzzles PR's second flagship. It rides the Rime chamber's hooks
// as rime_live == 9 and reuses its per-dungeon solved bit, which is free
// in Void Sanctum.
//
// The pocket is an 8x9 grid of 2x2 cells: a hub and three wings, each wing
// a small machine that pays out the key to the next one.
//
//   Bell Gallery  (open from the start) Step on the hub's bell plate, or
//                 shoot it, to hear a phrase: the four note plates flash
//                 in a seeded order. Walk (or shoot) them in that order
//                 and the Heart key appears. A wrong note, or a hit to
//                 the hero, starts the phrase again. A spout fires down
//                 the gallery's top row every few seconds, and its bolt
//                 rings the plates it crosses, as any monster's shot does.
//   Prism Court   (Heart door) A kill-all seal on the first entry, then
//                 two orbs that swap the hall's amber and azure barriers,
//                 the court's and the hub's alike. The Star key's stand is
//                 walled in amber. Orbs answer a step or a player shot, so
//                 one can be struck from the hub through the open door.
//   Sun Gallery   (Star door) The sun window in the hub's east wall shines
//                 west. Push the mirror crate into its row and it turns the
//                 beam south, through the hub's azure barrier (it must be
//                 down: amber raised), the open Star door and onto the
//                 obelisk. A monster standing in the beam blocks it. A
//                 steady second of light sets the Moon key on its stand.
//   Vault         (Moon door, back in the Prism Court) The goal.
//
// You can hold one key of each shape. A door takes its key. The Heart and
// the Moon each have a second door to a small cache, so spending a key is
// a choice; the bell phrase or the beam earns that key again.
//
// Monsters are a hindrance here, never a sacrifice: the room's own bodies
// stay in the room, the seal sends two more, and the spouts keep firing.
// Every state is WRAM, rebuilt on entry; Pack RESET ROOM restores the
// entry state. scripts/test_keyhall_room.py parses the layout and proves
// every phrase order solvable.

#define KEYHALL_STAGE 8         // bosses_beaten: Void Sanctum (stage 9)
#define KEYHALL_X0 13           // world tile of the pocket's west wall
#define KEYHALL_Y0 11           // world tile of its north wall
#define KEYHALL_CW 8            // cells across
#define KEYHALL_CH 9            // cells down
#define KEYHALL_CELLS (KEYHALL_CW * KEYHALL_CH)

#define KEYHALL_TX(cx) ((u8)(KEYHALL_X0 + 1 + ((cx) << 1)))
#define KEYHALL_TY(cy) ((u8)(KEYHALL_Y0 + 1 + ((cy) << 1)))

// Key shapes (bits of held / peds).
#define KH_HEART 1
#define KH_STAR  2
#define KH_MOON  4
// Doors (bits of opened), by layout char: 'H' 'S' 'h' 'm' 'M'.
#define KH_DOOR_H  1
#define KH_DOOR_S  2
#define KH_DOOR_HC 4            // Heart cache
#define KH_DOOR_MC 8            // Moon cache
#define KH_DOOR_M  16
// flags
#define KF_HEARD    1           // the phrase was played this visit
#define KF_SEALED   2           // the court's seal holds
#define KF_SEAL_RUN 4           // the seal has fired this visit
#define KF_LIT      8           // the obelisk is lit
#define KF_PAID_H   16          // Heart cache paid
#define KF_PAID_M   32          // Moon cache paid

// Cells of note (must match the layout in keyhall_room.c).
#define KH_W_CX 4               // sun window
#define KH_W_CY 2
#define KH_O_CX 1               // obelisk
#define KH_O_CY 7
#define KH_P_CX 6               // Heart stand
#define KH_P_CY 1
#define KH_S_CX 5               // Star stand
#define KH_S_CY 6
#define KH_K_CX 0               // Moon stand
#define KH_K_CY 8
#define KH_ORB0_CX 6
#define KH_ORB0_CY 4
#define KH_ORB1_CX 7
#define KH_ORB1_CY 7
#define KH_H_CX 4               // doors
#define KH_H_CY 4
#define KH_S_DOOR_CX 1
#define KH_S_DOOR_CY 5
#define KH_HC_CX 3
#define KH_HC_CY 5
#define KH_MC_CX 2
#define KH_MC_CY 8
#define KH_M_CX 6
#define KH_M_CY 8

typedef struct {
    u8 col;             // raised colour: 0 amber, 1 azure
    u8 want;            // colour asked for while the hero stood on a barrier
    u8 ccx, ccy;        // mirror crate cell
    u8 held;            // keys in hand
    u8 opened;          // doors open
    u8 peds;            // keys on their stands
    u8 order;           // phrase: 2 bits per step, first step low
    u8 prog;            // notes rung in order so far
    u8 flags;
    u8 play_i;          // phrase playback: step + 1, 0 idle
    u8 play_t;          // frames to the next playback step
    u8 lit_t;           // frames the obelisk has been lit
    u8 beam_end;        // cell where the beam stops now
    u8 seal[2];         // entity slots of the seal pair, 0xFF none
    u8 dirty[9];        // cells still to repaint (bit per cell)
    u8 push_dir, push_t;
    u8 cool;
    u8 foot;            // cell under the hero's feet last frame, 0xFF none
    u8 fire_t, fire_n;
    u8 last_hp;
    u8 inside;          // the hero is inside the pocket
    u8 resets, refusals, moves;  // telemetry
} keyhall_state_t;
extern keyhall_state_t keyhall;

// Inside the pocket, the tiles the hall draws in its own colours. Read by
// ferry_attr_at (rime_live 9) so a live repaint and a BG reload agree:
// the sun window is a gold crystal and the obelisk a crystal that is dark
// until the beam lights it gold; the amber barriers (raised pillar,
// lowered rubble) and the beam are amber; a lowered azure barrier is
// crystal coloured. 0xFF: the ordinary palette (a raised azure barrier is
// an ordinary crystal).
#define KH_IN(x, y) ((u8)((u8)(x) - KEYHALL_X0) < (u8)(2 + 2 * KEYHALL_CW) \
    && (u8)((u8)(y) - KEYHALL_Y0) < (u8)(2 + 2 * KEYHALL_CH))
#define KH_ON(x, y, cx, cy) ((u8)((u8)(x) - KEYHALL_TX(cx)) < 2 \
    && (u8)((u8)(y) - KEYHALL_TY(cy)) < 2)
#define KEYHALL_ATTR_AT(x, y, tile) (!KH_IN(x, y) ? 0xFF \
    : (tile) == BGT_CRYSTAL ? (KH_ON(x, y, KH_W_CX, KH_W_CY) ? BGPAL_CRACK \
        : KH_ON(x, y, KH_O_CX, KH_O_CY) \
            ? ((keyhall.flags & KF_LIT) ? BGPAL_CRACK : BGPAL_WALL) \
        : 0xFF) \
    : ((tile) == BGT_PILLAR || (tile) == BGT_RUBBLE || (tile) == BGT_PATH) \
        ? BGPAL_CRACK \
    : (tile) == BGT_FLOOR3 ? BGPAL_CRYSTAL : 0xFF)

u8 keyhall_prepare(void) BANKED;
void keyhall_tick(void) BANKED;
void keyhall_reset(void) BANKED;

#endif
