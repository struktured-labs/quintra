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
// Bank 0, so every renderer can call it: entity_draw_core.h (both the room
// and world passes) and the SM83 run scan (entity_draw_run.c), which calls
// it with the slot in A. Callers test player_status_kind first, so it costs
// nothing unless the hero is Blind.
u8 blind_slot_hidden(u8 slot);

#endif
