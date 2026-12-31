#ifndef QUINTRA_GAME_TOOL_RIDER_H
#define QUINTRA_GAME_TOOL_RIDER_H
// The B tools take their hero's element and colours (#2052).
//
// Morningstar, Boomerang, Hookshot and Bombs are drawn in OBJ palette 1, the
// hero's body palette (class_palette_load_hero: Solmar's own when he plays),
// and a hit may carry one rider: the status the hero's own magic applies for
// its element (status_try_player_shot), with the same durations, at half the
// magic's chance, so the tool never outdoes the spell it replaces. The rider
// is the tool's one elemental effect: tools take no weakness bonus.
//
//   Wolfkin  fire       Burn                                   16%
//   Sauran   lightning  Stop                                   12%
//   Corvin   shadow     Blind, Confusion, Mute, Inversion in turn  19%
//   Picsean  ice        Slow                                   16%
//   Vespine  poison     Poison (Curse one time in five)        20%
//   Solmar   the element of the magic he carries (PLAYER_MAGIC_CLASS)
//
// Where it rolls: a Morningstar hit, once per enemy per swing; the Bombs'
// centre splash, once per enemy a blast; a Boomerang stun, once per enemy a
// throw; the Hookshot's latch. The last two stop their target, and an enemy
// holds one status, so their rider waits in the Stop's aux byte and lands
// as the Stop runs out (status_tick): it never cuts the tool's Stop short.
// Never on a Colossus, a mini-boss (Stone Sentinel, Reaper) or a Bellwarden.
// Traversal and puzzle uses are untouched.
#include <gb/gb.h>
#include "core/types.h"

#define TOOL_HERO_PROP     1u     // OBJ 1, VRAM bank 0 (Boomerang, Hookshot)
#define TOOL_HERO_PROP_B1  9u     // OBJ 1, VRAM bank 1 (Morningstar, Bombs)
// The Bombs' centre splash, as its avoid slot (no entity has slot 0xFE).
#define TOOL_BOMB_CENTRE   0xFEu
// A Stop's aux: bit 7 set = a rider of kind (aux & 0x7F) lands as it ends.
#define TOOL_RIDER_PENDING 0x80u

// Tests read these: rolls made, riders applied or queued, the last kind.
extern u8 tool_rider_rolls, tool_rider_procs, tool_rider_last;

// From magic_hit_status, on every surviving non-spell hit: 1 if a tool's
// rider was applied (the hit's generic status roll is then skipped).
u8 tool_rider_hit(u8 j, u8 i) BANKED;
// A new Morningstar swing / Boomerang throw: every enemy may roll again.
void tool_rider_swing(void) BANKED;
void tool_rider_throw(void) BANKED;
// The Hookshot's latch: Stop for ticks, then maybe the rider.
void tool_stun(u8 j, u8 ticks) BANKED;
// The Boomerang's contact (combat_shot_hit): its stun, then maybe the rider.
u8 tool_boomerang_hit(u8 j) BANKED;
// status_tick: a Stop with a queued rider ran out on slot j.
void tool_rider_land(u8 j, u8 kind) BANKED;

#endif
