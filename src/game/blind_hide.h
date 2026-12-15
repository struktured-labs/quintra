#ifndef GAME_BLIND_HIDE_H
#define GAME_BLIND_HIDE_H
#include "core/types.h"

// #1294: while the hero is Blind about half the enemies on screen hide and
// wink back into view for 4-7 frames every 33-95 frames; a boss-class body
// (elite, alpha, rare, Stone Sentinel, Stage Reaper) stays drawn but drops
// out for 3 frames in 32. A Colossus drawn by its own renderer is untouched.
// Drawing only: AI, hitboxes and contact damage are untouched, and shots
// are never hidden. A hidden enemy is skipped like an asleep one, so the
// shared OAM allocator parks its cells and nothing can be stranded.
//
// The answer is a pure function of the slot, the seed rolled when Blind
// lands (player_status_aux) and entity_anim_counter: no state per enemy,
// and normal drawing returns on the first frame Blind ends.
//
// entity_draw_core.h (the room and world passes) calls blind_hide_begin
// before its slot loop and blind_hide_end after it, both only while the hero
// is Blind. Begin clears EF_ON_SCREEN on each hidden enemy and marks it in
// the top bit of oam_slot; end restores exactly those. So the C body and the
// SM83 run scan skip a hidden enemy as an asleep one, with no per-enemy test
// in the draw loop: when the hero is not Blind the cost is one compare per
// build (#1294; a per-enemy test moved lag frames, and with them the
// balance bot's routes). Collision never runs inside the pass, so contact
// damage and hitboxes are untouched. Both live in bank 43 (blind_hide.c),
// out of the always-mapped bank; they only run while the hero is Blind.
void blind_hide_begin(void) BANKED;
void blind_hide_end(void) BANKED;

#endif
