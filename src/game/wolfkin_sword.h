#ifndef QUINTRA_GAME_WOLFKIN_SWORD_H
#define QUINTRA_GAME_WOLFKIN_SWORD_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// Claw Sword tiles: RESERVED bank-1 OBJ window 144..159. Nothing else may
// write bank-1 OBJ 144..159 (scripts/test_wolfkin_longsword.py checks it
// after Pack, room changes, bombs, spells and Will MAX). It used to sit at
// 160..175, which is also the spell art window (MAGIC_TILE): every room
// entry or Pack resume overwrote the blade with spell glyphs. Bank 0 owns
// other art at the same indices, so every sword sprite sets the VRAM-bank bit.
#define SPR_SWORD_BASE 144
#define SPR_SWORD_TILES 16
#define SPR_SWORD_PROP  0x0A /* OBJ pal 2 (steel) | VRAM bank 1 */
#define SPR_CLAW_H        (SPR_SWORD_BASE + 0)  /* E: pommel, guard, blade, fang tip */
#define SPR_CLAW_V        (SPR_SWORD_BASE + 4)  /* N: hand .. tip */
#define SPR_CLAW_DIAG     (SPR_SWORD_BASE + 8)  /* NE: hilt, blade, tip (6 px steps) */
#define SPR_CLAW_SMEAR_A  (SPR_SWORD_BASE + 11) /* spin trail, NNE half-heading */
#define SPR_CLAW_SMEAR_B  (SPR_SWORD_BASE + 12) /* spin trail, ENE half-heading */
#define SPR_CLAW_BLANK    (SPR_SWORD_BASE + 13)
#define SPR_CLAW_POP      (SPR_SWORD_BASE + 14) /* the form's hit pop (#210 s4) */
#define SPR_SWORD_BEAM_TILE (SPR_SWORD_BASE + 15)

// Beam / power-up aux tags stay below PROJ_AUX_HOOKSHOT (0xF5) so they
// do not enter the hookshot/morningstar update and draw path.
#ifndef PROJ_AUX_SWORD_BEAM
#define PROJ_AUX_SWORD_BEAM 0xEE
#define PROJ_AUX_SWORD_PU   0xED
#endif

/* ai_data[7]: bits 0-2 dir, 0x80 spin, 0x40 PROJ_FANG_TRAVEL, 0x20 MAX. */
#define SWORD_MAX_BLADE 0x20

void wolfkin_sword_load(void) BANKED;
/* One full-Will MAX blade segment (spin!=0 loops the whirlwind, else a
 * dive stab). Returns its slot or 0xFF. */
u8   wolfkin_sword_spawn_max(u8 dir, u8 spin, u8 seg, u8 dmg) BANKED;
void wolfkin_sword_tiles_load(void) BANKED;
/* Let the dive blade cut each body again on its return leg. */
void wolfkin_sword_latch_reset(void) BANKED;
// Fire a slash (slash!=0) or stab in dir 0..7. Returns the first segment
// slot, or 0xFF if none spawned. Also fires the full-heart beam and
// projection power-up beams.
u8   wolfkin_sword_fire(u8 dir, u8 slash, u8 damage) BANKED;
void wolfkin_sword_try_fire(u8 keys, u8 atk, u8 weapon_dmg,
    u8 weapon_rate, u8 muted) BANKED;
void wolfkin_sword_update(entity_t *e) BANKED;
#define WOLFKIN_STAB_SEGS 4   /* cardinal stab: pommel .. fang tip */
#define WOLFKIN_DIAG_SEGS 3   /* diagonal stab: hilt, blade, tip */
// #1166: a stab segment's frame (wolfkin_stab.c, bank 43);
// wolfkin_sword_update hands every stab segment to it.
void wolfkin_stab_update(entity_t *e, u8 idx) BANKED;   // idx: e's slot, 0xFF if unknown
// #1166: one collider for the long stab. wolfkin_sword_fire records the
// blade's segment slots (spawn order) and its key, the segments'
// ai_data[7]. Each pass the first live segment in slot order updates the
// whole blade and leaves the live segments, in slot order, in
// wolfkin_stab_live; combat tests them as one blade
// (combat_player_shots). wolfkin_stab_n = 0: no stab blade.
extern u8 wolfkin_stab_slot[WOLFKIN_STAB_SEGS], wolfkin_stab_n, wolfkin_stab_key;
extern u8 wolfkin_stab_live[WOLFKIN_STAB_SEGS], wolfkin_stab_live_n;
// The pass (entity_update_pass) that built the live list, and the box
// (x0, y0, x1, y1: right and bottom exclusive) covering its segments.
extern u8 wolfkin_stab_pass;
extern i16 wolfkin_stab_box[4];
// Tile touches for the whole live blade, in slot order (bank 26).
void sword_touch_stab(void) BANKED;
u8   wolfkin_sword_already_hit(u8 enemy_idx) BANKED;
void wolfkin_sword_mark_hit(u8 enemy_idx) BANKED;
u8   wolfkin_sword_live(const entity_t *e) BANKED;
u8   wolfkin_beam_spawn(i16 x, i16 y, u8 dir, u8 dmg, u8 ttl, u8 aux) BANKED;

void sword_touch_tiles(entity_t *e, u8 dir) BANKED;
// Vanes this swing has already turned; cleared when a swing starts.
extern u8 sword_vane_n;

#endif
