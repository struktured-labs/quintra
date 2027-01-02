#ifndef QUINTRA_BOSS_DOOM_H
#define QUINTRA_BOSS_DOOM_H
// The Doom Strike (#1577, boss bar v2): every Colossus has one telegraphed
// attack that leaves the hero on one heart, or kills a hero already on one
// heart. Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
//
// One look and one rule for every boss, so the player learns it once:
//   OMEN     boss_doom_begin: shots clear, the HUD shows DOOM, the floor
//            palette turns amber in three steps (a tick on each), and the
//            safe cells the boss gave breathe in a calm cyan. The boss pauses
//            its other attacks while boss_doom_live().
//   STRIKE   the last omen frame: white flash, shake; a hero whose feet are
//            outside every safe cell is struck (boss_doom_tick returns
//            DOOM_STRUCK or DOOM_SPARED once).
//   RECOVER  DOOM_RECOVER_TICKS: the boss is meant to stand open.
//
// The hit: hp > 2 -> 2 (one heart); hp <= 2 -> 0, and room.c's death check
// gives Phoenix Thread / Last Light / the Farfold Crown their chance. It
// skips the Colossus soak. A dodge-dash in flight avoids it; a held ward
// turns it into an ordinary 2 and breaks; Easy never kills (hp <= 2 stays).
//
// State is reach_queue bytes 614..640 (SCRATCH_DOOM, spawn_reach.h): boss
// rooms only, cleared on every boss-room build.
#include <gb/gb.h>
#include "core/types.h"

#define DOOM_IDLE    0
#define DOOM_OMEN    1
#define DOOM_RECOVER 2
// boss_doom_tick's one-frame answers on the strike frame.
#define DOOM_STRUCK  3
#define DOOM_SPARED  4

#define DOOM_SAFE_MAX 3
#define DOOM_SAFE_SIDE 7          // a safe rectangle's largest side (tiles)
#define DOOM_CANCEL_TICKS 8       // a cancelled omen's cells come back
#define DOOM_OMEN_TICKS 150       // Easy: x1.4 (210)
#define DOOM_RECOVER_TICKS 60
#define DOOM_FLASH_FRAMES 6       // real frames: see boss_doom_flash
#define DOOM_FLASH_ON (SCRATCH_DOOM[17])

// Forget any doom (no VRAM): a boss-room build, a fight's spawn.
void boss_doom_reset(void) BANKED;
// Add a safe rectangle (tiles) before boss_doom_begin. At most 3.
void boss_doom_safe(u8 tx, u8 ty, u8 w, u8 h) BANKED;
// Start the omen (DOOM_OMEN_TICKS; Easy longer). Paints the safe cells.
void boss_doom_begin(void) BANKED;
// The same with a longer omen of `ticks` (Easy: x1.4, at most 255).
void boss_doom_begin_len(u8 ticks) BANKED;
// Call every boss tick. Returns DOOM_IDLE / DOOM_OMEN / DOOM_RECOVER, or
// DOOM_STRUCK / DOOM_SPARED on the strike frame (then DOOM_RECOVER).
u8 boss_doom_tick(void) BANKED;
// The strike's hit on a hero in the open (boss_doom_hurt.c).
void boss_doom_hurt(void) BANKED;
// Every room draw in a boss room while DOOM_FLASH_ON: takes the strike's white
// off the floor on time, whatever is holding the boss.
void boss_doom_flash(void) BANKED;
// The gimmick answer or an act change: no strike; the floor colours come
// back now, the safe cells over the next DOOM_CANCEL_TICKS ticks (keep
// calling boss_doom_tick). Safe to call when idle.
void boss_doom_cancel(void) BANKED;
// The kill: everything back at once (no tick follows).
void boss_doom_cancel_now(void) BANKED;
// After the room renderer redrew the background (Pack close, resume).
void boss_doom_repaint(void) BANKED;
// One step of an animated BG room slot (0..4), #1737. The colours land in the
// next VBlank, as palette_bg_defer's do, but one repair pass carries them and
// not four: a pass that starts too late does not count itself done, so one is
// enough, and four a step kept the top of every VBlank from a fight's tile
// writes (Harkstone's ripple came a frame late).
void boss_pal_step(u8 slot, const u16 *c) BANKED;
// 1 while the omen runs (the boss holds its other attacks).
u8 boss_doom_live(void) BANKED;
// Omen ticks left (0 when not in the omen): tests and pose timing.
u8 boss_doom_left(void) BANKED;
// 1 if the hero's feet are on a safe cell now (tests, pilots).
u8 boss_doom_hero_safe(void) BANKED;
// The safe cell under the hero's feet, if any: its tx, ty, w, h replace the
// caller's (left as they were when the hero is in the open).
void boss_doom_hero_cell(u8 *tx, u8 *ty, u8 *w, u8 *h) BANKED;

#endif
