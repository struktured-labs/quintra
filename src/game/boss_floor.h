#ifndef QUINTRA_BOSS_FLOOR_H
#define QUINTRA_BOSS_FLOOR_H
// Arena tile attacks (#1577, boss bar v2): the room itself changes under a
// Colossus fight, drawn with BG tiles, never sprites. Spec:
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md
//
// Up to BF_SLOTS live patches, each a rectangle of whole tiles with a kind:
//   BF_LAVA   cracked warning, then molten floor (amber):   2 dmg, stumble
//   BF_WATER  cracked warning, then deep icy water (blue):  slows, 1 dmg / 60
//   BF_VOID   cracked warning, then the floor falls away:   2 dmg, climb out
//   BF_COMET  cracked warning (the shadow), then impact 2 and rubble: 1 dmg
//   BF_WALL   wall-glow warning, then spikes out of a wall: 2 dmg
// A patch warns for `warn` ticks, then lives `live` ticks, then the floor
// comes back from room_floor_cell. Every hit is a position test on the
// hero's feet (x + 8, y + 12), so it works in the arena's east chamber,
// whose collision always reads floor. Nothing is written to room_tilemap.
//
// Tiles come from the dungeon set every boss room already has (BGT_FLOOR,
// BGT_FLOOR2, BGT_VOID, BGT_RUBBLE, BGT_SPIKES) recoloured by palette, so no
// art load is needed. While any patch is down the crack palette throbs, a
// flare every 16 ticks (#1737), and deep water churns; a boss with its own
// art can repaint over a patch.
// State: boss_overlay's FLOOR guest (BOV_FLOOR_*, 168..199), live only while
// boss_floor_live is set (WRAM, outside the block). Briar Crown and the
// serpent Colossus own the whole overlay and must not call this module.
#include <gb/gb.h>
#include "core/types.h"

#define BF_NONE  0
#define BF_LAVA  1
#define BF_WATER 2
#define BF_VOID  3
#define BF_COMET 4
#define BF_WALL  5

#define BF_SLOTS 4
#define BF_WARN_MIN 40           // the shortest warning any patch gets

extern u8 boss_floor_live;       // patches are live (guards the overlay)
extern u8 boss_floor_throb;      // 1: a boss with its own marks (dusk_voids.c)
                                 // wants the crack palette's throb
// The tables (boss_overlay aliases), exported for tests and pilots.
extern u8 bf_tx[BF_SLOTS], bf_ty[BF_SLOTS], bf_w[BF_SLOTS], bf_h[BF_SLOTS];
extern u8 bf_kind[BF_SLOTS], bf_warn[BF_SLOTS], bf_live[BF_SLOTS], bf_painted[BF_SLOTS];

// Forget every patch (no VRAM): a fight's spawn.
void boss_floor_reset(void) BANKED;
// A new patch; returns its slot or 0xFF when all are busy. warn is raised to
// BF_WARN_MIN (Easy: x1.5).
u8 boss_floor_add(u8 kind, u8 tx, u8 ty, u8 w, u8 h, u8 warn, u8 live) BANKED;
// Age the patches and hurt the hero standing in a live one. Returns 1 when
// it hurt them this tick.
u8 boss_floor_tick(void) BANKED;
// Floor back under every patch: an act change, a doom omen, the kill.
void boss_floor_clear_all(void) BANKED;
// Re-stamp every patch after the room renderer redrew the background.
void boss_floor_repaint(void) BANKED;
// 1 if a live (not warning) patch of `kind` (BF_NONE: any) covers tile x,y.
u8 boss_floor_at(u8 kind, u8 tx, u8 ty) BANKED;
// 1 if any patch, warning or live, touches column tx in rows ty..ty+h-1.
u8 boss_floor_in_column(u8 tx, u8 ty, u8 h) BANKED;

#endif
