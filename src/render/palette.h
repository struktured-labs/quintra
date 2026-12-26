// CGB palette helpers — load 4-color palettes into the 8 BG and 8 OBJ slots.
#ifndef QUINTRA_RENDER_PALETTE_H
#define QUINTRA_RENDER_PALETTE_H

#include <gb/gb.h>
#include "core/types.h"

// Pack 5-bit r/g/b channels into BGR555 word (CGB native).
// Every operand is widened to u16 before it is combined. With plain int
// literals SDCC 4.5.1 folds a value that fits one byte (blue 0 and green
// 4..7, so 0x80..0xFF) as a signed char and sign-extends it: BGR555(2,5,0)
// was emitted as 0xFFA2, a bright cyan instead of a dark green (#304).
#define BGR555(r,g,b)  ((u16)((((u16)(b) & 0x1FU) << 10) \
    | (((u16)(g) & 0x1FU) << 5) | ((u16)(r) & 0x1FU)))

// Boss arenas share one quiet neutral floor ramp so biome-coloured bodies
// stay readable. Fixed-bank palette data keeps it callable from room code.
extern const u16 boss_arena_floor_palette[4];

// Load 4-color palette into BG palette slot 0..7. Never call either loader
// with interrupts held: slots 5..7 and OBJ leave them on (#1713).
void palette_bg_load(u8 slot, const u16 *colors);

// Load 4-color palette into OBJ palette slot 0..7
void palette_obj_load(u8 slot, const u16 *colors);
// Last colours palette_obj_load put in OBJ 1 (the hero). Read this instead
// of OCPD: the web player's WasmBoy does not read palette RAM back (#424).
extern u16 palette_obj_shadow[8][4];
#define palette_obj1_shadow (palette_obj_shadow[1])

// Cached OBJ palettes. Title fills this, sets palette_obj_pending_commit
// to PALETTE_OBJ_COMMIT_PASSES, and loop_run writes the cache during
// VBlank after wait_vbl_done(). Re-arming OCPS per color avoids index
// desync if a write is dropped.
#define PALETTE_OBJ_COMMIT_PASSES 16
void palette_obj_commit_vblank(void) BANKED;
// Five champion palettes plus black slots 0, 6 and 7. Lives with the
// VBlank commit so title.c (bank 12) does not hold the copy loop.
void palette_obj_cache_title(void) BANKED;
extern u16 obj_pal_cache[8][4];
extern volatile u8 palette_obj_pending_commit;

// Cached BG palettes. Class select fills this (and obj_pal_cache) and
// class_select_vblank_step() commits both in four-palette half-bursts,
// PALETTE_OBJ_COMMIT_PASSES rotating passes each, one half per frame.
// It lives in the spawn flood's queue bytes 0..63 (spawn_reach.h, #1499).
#include "game/spawn_reach.h"
#define bg_pal_cache SCRATCH_CS_BG_PAL

// Shadow of the last colours requested for every BG slot. palette_bg_load
// arms palette_bg_dirty/palette_bg_pending_commit when a room slot (0..4)
// is written with the LCD on, and
// loop_run re-writes the dirty slots at the top of VBlank for
// PALETTE_BG_COMMIT_PASSES waited frames (re-arming BCPS per colour), so a
// mid-frame write dropped in mode 3 cannot leave a room mis-coloured.
#define PALETTE_BG_COMMIT_PASSES 4
#define PALETTE_BG_HEAL_SLOTS 5
extern u16 palette_bg_shadow[8][4];
// LCD-on blanking (#1029, render/lcd_veil.h). While palette_veil is set,
// palette_bg_load only updates the shadow above; palette_obj_load still
// writes (sprites are off) and marks the slot in palette_obj_veil_dirty.
extern u8 palette_veil;
extern u8 palette_obj_veil_dirty;
// #1188: while set, palette_bg_load leaves a lit room slot (0..4) to the
// VBlank heal instead of writing palette RAM now, so a whole-room recolour
// lands on one frame boundary instead of below the line the beam was on.
// Set around the call and cleared after it; nothing leaves it set.
extern u8 palette_bg_defer;
// #1300 step 4: BG slots (bit n = slot n) that palette_bg_load leaves alone.
// Hexa Dragmar's sanctum owns slots 0..6 while its room screen runs: its art
// takes the room palettes and the HUD's Will/MP lanes (5, 6), and the stage
// and HUD reloads would recolour the beast. The sanctum loads its own with
// the lock lifted; room_exit releases it on every way out of the room.
extern u8 palette_bg_lock;
extern volatile u8 palette_bg_dirty;
extern volatile u8 palette_bg_pending_commit;
void palette_bg_commit_vblank(void) BANKED;

// A loop pass that overran waits for the next VBlank to pay an owed BG pass,
// except that a single pass (a floor warning's blink) may be put off this
// many late passes in a row. PALETTE_BG_NOW: the colours loaded this tick may
// not (a warning's start, step or end).
#define PALETTE_BG_LATE_MAX 2
extern u8 palette_bg_late;
#define PALETTE_BG_NOW() (palette_bg_late = PALETTE_BG_LATE_MAX)


// Set every visible background cell to one known CGB palette. Text screens
// must call this after font setup so dungeon attributes cannot leak through.
void palette_bg_fill_attrs(u8 slot) BANKED;

#endif
