#ifndef QUINTRA_GAME_TOOL_FX_H
#define QUINTRA_GAME_TOOL_FX_H
// The B tools show their hero's element (#2059, finishing #2052).
//
// #2053 gave the tools the hero's body palette and a rider, but in play that
// read as no effect at all: the rider is one hit in five or six, and on the
// Boomerang and Hookshot it lands only when the tool's own Stop runs out.
// So every tool now shows the element while it is out, and a proc shows on
// the frame it is rolled:
//
//   trail  While a Morningstar, Boomerang, Hookshot or bomb bag is live, a
//          spark of the element every 4th frame, where the tool is, living
//          8 frames: the hero's own spell art (MAGIC_TILE, reloaded on every
//          room entry) in the spell's palette. At most TOOL_FX_SPARKS alive,
//          and none when the entity table is nearly full.
//            Wolfkin fire       flame   (MAGIC_T_FIRE_B)  OBJ 4, rising
//            Sauran lightning   spark   (MAGIC_T_FLASH)   OBJ 5
//            Corvin shadow      wisp    (MAGIC_T_WISP)    OBJ 1 (his violet)
//            Picsean ice        shard   (MAGIC_T_ICE_D)   OBJ 1 (her cyan)
//            Vespine poison     mote    (MAGIC_T_MOTE)    OBJ 7, rising
//          Solmar takes the element of the magic he carries, as the rider.
//          The trail stands down in a crowd: in a boss arena, while a
//          Colossus body is drawn,
//          after a build where the line cap hid anything, or with 10 or
//          fewer entity slots free (those OBJ and updates are the shots').
//   burst  When a rider procs: the impact star in the element's palette on
//          the target, that frame. When the status waits behind the tool's
//          Stop (Boomerang, Hookshot), its icon pops at once too, with the
//          status sound, instead of seconds later. The burst clears the
//          short gold impact stars on its rows (a max-Will tool sheds gold
//          ones there, and the line cap would show ours one frame in six).
//          When a bomb blast has
//          filled the entity table, the burst takes over the FX spark with
//          the least life left (only a gold star or a trail spark in a boss
//          arena), so it still shows.
//          (The icon stays best-effort: status_effect skips it when slots
//          run low, as it does for every status pop.)
//
// Every spark and burst is a plain 8x8 FX, which the OAM allocator tags
// OAM_CAP_LOW: on a full line it is hidden before any shot (#1038). No tile
// load, no palette write. Chances, the boss exclusion and traversal uses
// are unchanged.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define TOOL_FX_SPARKS 2u       // trail sparks alive at once
#define TOOL_FX_TAG    0xD2u    // ai_data[5] of a trail spark

// Tests read these: trail sparks and proc bursts spawned (wrapping).
extern u8 tool_fx_trails, tool_fx_bursts;

// Every frame a tool is live (boomerang, hookshot, secondary_heavy).
void tool_fx_trail(entity_t *e) BANKED;
// tool_rider: slot j's rider procs; queued = it waits behind a Stop.
void tool_fx_proc(u8 j, u8 kind, u8 queued) BANKED;

#endif
