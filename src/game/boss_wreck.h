#ifndef QUINTRA_BOSS_WRECK_H
#define QUINTRA_BOSS_WRECK_H
// Huge boss wrecks (#1443): after the kill, a huge Golem's statue or a huge
// Hydra's coil stays in its arena redrawn as a wreck (cracked, slumped,
// X-eyed), so it reads as destroyed. Art: scripts/gen_boss_wreck_art.py.
#include <gb/gb.h>
#include "core/types.h"
#include "game/golem_huge.h"

// The collapse in progress: boss_wreck_step is the next slump row (1..),
// 0 when none runs; boss_wreck_wait counts frames to that step. Set by
// large_boss_draw on the frame it finds the core gone, ticked by
// room_draw_overlays, cleared by a room draw of the dead boss's arena
// (golem_huge_stamp). WRAM is full (check_rom_layout's stack floor), so
// both live in the dead boss's own scratch: gh_glow and gh_fists_loaded
// (golem_huge.h), which only a living Golem or Hydra uses. Outside its
// arena the bytes are other rooms' trap state, so every reader also
// requires the boss dead (large_boss_index 255) and its statue flag up,
// and nothing writes them outside the arena.
#define boss_wreck_step gh_glow
#define boss_wreck_wait gh_fists_loaded

// room_draw_overlays, while boss_wreck_step: the live body sinks a row
// every BOSS_WRECK_STEP_FRAMES, then the wreck replaces it.
void boss_wreck_tick(void) BANKED;
// Draw the finished wreck in the dead boss's box (gh_box_*): its tiles into
// the live body's VRAM ids, its palette (BG 2), its cells. With clear_empty, the
// box's other cells are set back to the arena floor (the in-play collapse);
// without, they are left as drawn (a full room draw already laid the floor).
void boss_wreck_stamp(u8 clear_empty) BANKED;
// 1 while a finished or collapsing wreck stands in this arena: the dead
// Golem or Hydra's statue flag, in the arena it recorded, its core gone.
// The wreck then owns BG palette 2 (BGPAL_CRYSTAL).
u8 boss_wreck_up(void) BANKED;
// After a loader puts the stage's own palette 2 back (Blind, the Will MAX
// wash, a vortex flash, the pause dim), put the wreck's back over it, dimmed
// when `dim`. Does nothing unless boss_wreck_up().
void boss_wreck_reload_palette(u8 dim) BANKED;

#endif
