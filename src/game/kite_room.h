#ifndef QUINTRA_GAME_KITE_ROOM_H
#define QUINTRA_GAME_KITE_ROOM_H
#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

// The Kite Kennel (#995): one optional tool-beast pocket in Frost Vault,
// re-scoped from #154 (M3 Kite Kennel). The Ember Crucible (#331) meets a
// Cinder Kite only as an enemy. Here a penned Kite is a tool: release it,
// let it ride a channel and wait at a cairn, and steer it to the one thing
// only its breath can break, the crystal lock on the vault.
//
//   Lever L (gold floor plate) opens the kennel bars and, linked, raises
//                              cairn B further down the channel. Stepping
//                              it again shuts the bars and drops B.
//   Plate S (gold floor plate) drops cairn A, and raises it again.
// The Kite rides the channel down only, half a pixel a frame, and waits above
// any raised cairn. At the channel's foot it breathes on the crystal lock
// beside it until the lock breaks, opening the vault.
// Every solve takes three presses, e.g. S, L (the Kite waits at B), L, or
// L (it waits at A), L, S. The plates link so that the gate the Kite needs
// open (the kennel) raises a cairn it must wait at: it cannot fly the
// whole channel in one release.
//
// It rides the Rime chamber's hooks as rime_live == 6, in its own cell
// (kite_cell: the Frost Vault candidate after the Frost Ford's). No new
// solved bit and no tracked loot: the vault's goal plate reveals the
// dungeon map as a Cartographer's Chart does (#283). That is idempotent, so
// the pocket cannot be farmed by leaving and re-entering.
// The Kite is a puzzle actor, not an entity: weapons pass through it and it
// cannot be hurt. Only its breath breaks the lock. Existing art only: the
// Cinder Kite OBJ tile (copied into the Jagger's unused bank-1 slot), the
// dungeon portcullis, pillar, chasm, crystal and switch tiles.
// Every hero can solve it: both plates are stepped (a player shot also
// presses them). Refusals: a press that would raise a cairn or the bars
// onto the Kite plays the refuse SFX. The reset plate and Pack RESET ROOM
// restore the entry state from anywhere.

#define KITE_STAGE 3            // bosses_beaten: Frost Vault (stage 4)
#define KITE_X0 18              // world tile of the pocket's top-left wall
#define KITE_Y0 11
#define KITE_W 12
#define KITE_H 20

// Local cells (add KITE_X0 / KITE_Y0 for world tiles).
#define KITE_L_X 1              // 2x2 lever plate (kennel)
#define KITE_L_Y 2
#define KITE_S_X 1              // 2x2 cairn plate (cairn A)
#define KITE_S_Y 9
#define KITE_RESET_X 4          // 2x2 entrance reset plate (BG switch)
#define KITE_RESET_Y 1
#define KITE_CH_X 8             // channel columns 8..9
#define KITE_BARS_Y 3           // kennel bars rows 3..4
#define KITE_A_Y 6              // cairn A rows 6..7
#define KITE_B_Y 10             // cairn B rows 10..11
#define KITE_FOOT_Y 14          // channel foot rows 14..15
#define KITE_LOCK_X 6           // crystal lock (6..7, 14..15)
#define KITE_GOAL_X 4           // two BGT_SWITCH goal tiles (4,17) (5,17)
#define KITE_GOAL_Y 17
#define KITE_ENTRY_Y 6          // west-wall entrance rows 6..7
#define KITE_BREATH 90          // frames of breath that break the lock

// Entity-centre pixel box no ordinary enemy may enter (enemy_try_step).
#define KITE_KEEP_X0 ((KITE_X0 - 1) * 8)
#define KITE_KEEP_Y0 (KITE_Y0 * 8)

extern u8 kite_cell;            // Frost Vault local cell, 0xFF none
// WRAM is at its stack floor, so the room-scoped state borrows the flood
// queue's never-queued tail (SCRATCH_KITE, spawn_reach.h). kite_prepare
// rebuilds all of it on every entry; only kite_cell owns a byte.
#define kite_open     (SCRATCH_KITE[0])   // kennel bars open (B raised)
#define kite_a        (SCRATCH_KITE[1])   // cairn A raised
#define kite_lock     (SCRATCH_KITE[2])   // 1 crystal lock intact
#define kite_ky       (SCRATCH_KITE[3])   // Kite world y px (8x8 top)
#define kite_breath   (SCRATCH_KITE[4])   // breath frames on the lock
#define kite_resets   (SCRATCH_KITE[5])   // telemetry: resets this visit
#define kite_refusals (SCRATCH_KITE[6])   // telemetry: refused presses
#define KITE_SCRATCH_BYTES 12             // 7..11 are kite_room.c's own

void kite_pick_cell(u8 ford) BANKED;
u8 kite_prepare(void) BANKED;
void kite_tick(void) BANKED;
void kite_reset(void) BANKED;

#endif
