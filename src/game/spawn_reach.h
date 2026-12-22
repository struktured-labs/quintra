#ifndef QUINTRA_GAME_SPAWN_REACH_H
#define QUINTRA_GAME_SPAWN_REACH_H

#include "core/types.h"

// Temporarily marks the player's strictly-walkable tile component in bit 7.
void mark_spawn_reachable(void) BANKED;
// Ordinary enemy placement needs the live full-body pillar/block contract;
// otherwise a legal feet cell directly below a pillar can spawn a body whose
// upper half begins embedded and cannot take its first movement step.
void mark_enemy_spawn_reachable(void) BANKED;
void clear_spawn_reachable(void) BANKED;

// Spawn eid on the nearest 2x2 cell to (preferred_x, preferred_y) that is in
// the component mark_spawn_reachable() marked and clear of every live enemy;
// 0xFF when none. Consumes no RNG. Uses the queue's bytes 0..63 (below).
u8 spawn_reachable_enemy(u8 eid, u8 preferred_x, u8 preferred_y) BANKED;

// Move a pixel-space reward origin onto the nearest safe 16x16 footprint in
// that component. This is deliberately a cold, major-treasure path: ordinary
// enemy coins already originate from reachable enemies and must not pay for a
// whole-room flood in the middle of combat.
u8 snap_reward_to_reachable(i16 *px, i16 *py) BANKED;

// Cold wrapper used by the shared pickup constructor. Classification and
// pixel/fixed conversion live beside the flood rather than consuming the
// nearly-full pickup bank for a path used only by authored major treasure.
void snap_major_pickup_to_reachable(u8 kind, fix8_t *x, fix8_t *y) BANKED;

// WRAM is full: _DATA ends ~280 bytes under the stack top, and 13 more
// bytes were enough to corrupt max-Will carriers and the victory screen
// (scripts/check_rom_layout.py now enforces a stack reserve). The BFS queue
// is 680 bytes that only mark_spawn_reachable touches, inside one call, so
// screens that never build a room borrow its head instead of owning WRAM:
//   bytes   0..63   intro.c fade buffer (in_cur)
//   bytes   0..63   also spawn_reachable_enemy's enemy origins, inside one
//                   call after the flood (#1192)
//   bytes   0..23   also a huge boss wreck's box row, tiles and attrs
//                   (boss_wreck.c, #1443): written and read inside one
//                   stamp or slump call, which never floods
//   bytes   0..63   also class select's BG palette cache (bg_pal_cache,
//                   palette.h, #1499 item 4): class select fills all eight
//                   palettes before it arms the commit, and only its own
//                   VBlank step (palette_vblank.c) reads them
//   bytes  64..183  class select palette rows (cs_row_names, cs_row_stats)
//   bytes  64..127  also the intro's palette set (intro_pal, intro_data.h,
//                   #1499 item 4), which the Compass slideshow (map_slides.c)
//                   borrows in turn: intro_enter clears it and map_view's
//                   enter resets the slideshow, and neither screen runs
//                   class select or a flood
//   bytes 184..194  dungeon Compass view and scroll state (map_frame.h)
//   byte   195      class select selected-name length (#282 freed its byte)
//   bytes 196..261  Game Over palettes, shards and animation state (#189);
//                   the design-fold death card uses 196..198 (#572)
//   bytes 196..215  also class select's Solmar row colours (#1302): the
//                   two screens never overlap and each rebuilds on entry
//   bytes 262..264  PACK SLOTS cursor and A-hold drop state (#301)
//   byte   265      victory screen pulse (#256)
//   bytes 266..274  animated ending frame counter and scene state (#326)
//   bytes 275..277  boss volley batch counts (#527): live only between
//                   boss_projectile_batch(1) and (0) inside one volley tick,
//                   which spawns shots only and never floods
//   bytes 278..280  Compass view shift and frame row (map_frame.h, #572)
//   byte   281      title pulse phase (#773): reset on title entry and
//                   clamped to 0..89 every frame, so a clobber (attract
//                   builds rooms) costs at most one frame of pulse brightness
//   bytes 282..362  Mire Heart escape-pocket search, seen[9][9] (#818):
//                   zeroed per start and live only inside one escape_ok()
//                   call from the boss's root tick, which never floods
//   bytes 364..667  Riftwild set-piece fit maps (#755): two 31x4-byte
//                   row bitmaps, probe masks and asm arguments, built and
//                   read only inside riftwild_setpiece_apply(), a room build
//                   that runs before the flood
//   bytes 364..587  also the stage vignette's metadata and palettes
//                   (vignette.c, #1018): loaded by vignette_enter and live
//                   only on SCREEN_VIGNETTE, which plays over a room already
//                   built (or before the new run's first room_enter) and
//                   never ticks the room, so none of the flood, the fit maps
//                   or the cut list can run while it is live
//   bytes 364..555  also the melee cut list, 32 rows of 6 (combat_cut.c,
//                   #925): built and read only inside one shot sweep
//                   (combat_player_shots), which never builds a room, and
//                   dropped before every hit, whose reward snap may flood
//   bytes 608..613  also the boss arena's threat cues (boss_arena.h, #1301):
//                   set only in a boss room (never a Kennel) and cleared on
//                   every room build; the Kennel rebuilds them on entry
//   bytes 608..619  the Kite Kennel's room state (kite_room.h, #995): the
//                   flood never queues past byte 607 and the fit maps run
//                   only in Riftwild builds, which never host a Kennel;
//                   kite_prepare rebuilds all 12 bytes on every entry, so a
//                   reward snap inside the Kennel leaves them intact
//   bytes 614..625  also Boss Rush escalation's rally, ward and floor-closer
//                   state (rush_escalate.h): a Rush fight is always a boss
//                   arena, where the threat cues end at 613, the arena
//                   camera starts at 642, and the Kite, Tide, Tone, magma
//                   and sentry pockets (all non-boss rooms) never run. The
//                   fight's first tick clears all 12, and every read outside
//                   rush_escalate.c sits behind rush_active
//   bytes 620..641  the Tone Path pocket's state (tone_room.h, #1013):
//                   rebuilt by tone_prepare on every entry to its room, and
//                   below byte 608 the flood holds every cell it can queue;
//                   the Riftwild fit maps above never build a dungeon room
//   bytes 627..640  Glare Sentries' state (trap_sentry.h, #1377): written
//                   only when trap_prepare_room places a sentry and read
//                   only while trap_sentry_count (its own WRAM byte, zeroed
//                   on every room build) is set. A sentry room is never a
//                   puzzle room (traps_allowed), so the Tide (608..630) and
//                   Tone Path (620..641) pockets that share these bytes are
//                   never live with it; the Riftwild fit maps run inside
//                   procgen, before placement, and never in a dungeon room
//   bytes 642..645  the scrolling boss arena's camera state (boss_arena.h,
//                   #1301): set by boss_arena_begin in a boss room and
//                   cleared on every boss-room entry; a Riftwild room (the
//                   fit maps' only user) is never a boss room
//   bytes 614..640  the boss Doom Strike's state (boss_doom.h, #1577): live
//                   only in a boss room, where none of the other 608..641
//                   borrowers (Kennel, Tone Path, sentries, magma) runs and
//                   the flood never queues past byte 607; each Colossus fight
//                   that uses it calls boss_doom_reset when it spawns
//   bytes 646..666  the huge Golem's / Hydra's parts, statue flag and box,
//                   clock and tile-load flag
//                   (golem_huge.h, hydra_huge.h, #1306): written when the
//                   stage-6 or stage-7 Colossus spawns and read only while it lives;
//                   above byte 607 the flood never queues, and the Riftwild
//                   fit maps never build a Colossus arena
//   bytes 668..671  the boss arena's part body (boss_arena.h, #1301): past
//                   the fit maps and short of the flood pointers, so no
//                   other borrower writes them; cleared on every room build
//   bytes 642..666  also room traps' pit and wall-spike state
//                   (trap_hazards.h): rebuilt by trap_prepare_room on every
//                   dungeon room entry except a boss room, which never has
//                   traps, and the room frame reads it only outside boss
//                   rooms, so it never meets the arena or the Colossus; the
//                   Riftwild fit maps run only inside procgen, before
//                   trap_prepare_room
//   bytes 608..626  also the magma swells' state (trap_magma.h, #1374):
//                   written only when trap_magma_prepare places a swell,
//                   which it never does in a boss room, the Kite Kennel or a
//                   stage pocket (rime_cell: the Rime chamber, the Ember
//                   Crucible, the Tone Path ...), the other users of 608..641
//   byte   641      also the drift lanes' whole state (trap_drift.h, #1381):
//                   the Tone Path's last field (`inside`, 0 or 1) is the
//                   same byte, so drift's live mark is bit 7, and
//                   trap_drift_prepare clears it on every room build except
//                   while the Tone Path is live (rime_live 7), whose own
//                   preparation has just run; the Riftwild fit maps write it
//                   only inside procgen, and the drift tick drops it there
//   byte   667      the magma swell count (trap_magma.h): zeroed on every
//                   dungeon room build; past the traps (642..666) and short
//                   of the arena's part body (668), so only the Riftwild fit
//                   maps (inside procgen) ever write it, and the swell tick
//                   drops it in the Riftwild
//   bytes 364..518  also the trap placers' floor map (trap_hazards.h,
//                   #1499): trap_floor_bits 364..487, trap_floor_row_built
//                   488..518. A cache rebuilt from the tiles on every use,
//                   live only inside stage_event_prepare_room, a room build
//                   step that runs after procgen (so after the fit maps) and
//                   reaches no flood, reward snap, shot sweep, Law Lock
//                   generator or vignette; writes outside it are gated by
//                   trap_floor_bits_live (WRAM), which it leaves at 0
//   bytes 672..679  the flood's own read/write pointers and current cell
//                   (spawn_reach.c): the queue holds at most 19 x 16 cells,
//                   608 bytes, so its tail is free during a flood
//   bytes   0..59   also the Law Lock generator's search scratch
//   bytes 282..581   (law_lock_gen.c, #1499): written before it is read
//                   inside one call of ll_generate or ll_route_first, which
//                   reach no function outside law_lock_gen.c. They run only
//                   on SCREEN_ROOM and SCREEN_MAP, never inside the flood,
//                   a reward snap, the fit maps, a shot sweep, the Mire
//                   escape search or a boss volley, and so they skip the
//                   bytes those two screens keep between frames: the Compass
//                   (184..194, 278..280), the pack (262..264), the title
//                   pulse (281) and everything from 608. They also skip
//                   class select's rows (64..261), which the VBlank job
//                   reads. scripts/check_queue_leases.py checks each claim
//                   at link time. ll_alt shares LL_SCRATCH_PATH and
//                   ll_depth the first 30 bytes of LL_SCRATCH_DIST, each
//                   with a user it never overlaps in time (law_lock_gen.c).
// A screen borrower must be rebuilt on its screen's entry and must not be read
// while a room is being built or a reward snapped (the flood's only
// callers); the Compass opens over a paused room and runs neither.
extern u16 reach_queue[];
// The Law Lock generator's leases (law_lock_gen.c, #1499), 30 or 60 bytes
// each (LL_CELLS cells, or two Law states a cell).
#define LL_SCRATCH_DIST    0     // 60
#define LL_SCRATCH_FROM  282     // 60
#define LL_SCRATCH_QUEUE 342     // 60
#define LL_SCRATCH_BLOCK 402     // 60
#define LL_SCRATCH_PAR   462     // 30
#define LL_SCRATCH_PATH  492     // 30
#define LL_SCRATCH_CAND  522     // 30
#define LL_SCRATCH_COMP  552     // 30, ends at byte 581
#define SCRATCH_INTRO_CUR   (reach_queue)
#define SCRATCH_CS_ROWS     ((u8 *)(reach_queue + 32))
typedef u16 scratch_pal4_t[4];
#define SCRATCH_CS_BG_PAL   ((scratch_pal4_t *)reach_queue)  // bytes 0..63
#define SCRATCH_INTRO_PAL   (reach_queue + 32)           // bytes 64..127
#define SCRATCH_INTRO_PAL_BYTES 64
#define SCRATCH_MAP_VIEW    ((u8 *)(reach_queue + 92))
#define SCRATCH_CS_NAME_LEN (((u8 *)reach_queue)[195])
#define SCRATCH_GAMEOVER    ((u8 *)reach_queue + 196)
#define SCRATCH_CS_SOLMAR   ((u8 *)reach_queue + 196)   // = &reach_queue[98]
#define SCRATCH_PACK_SLOTS  ((u8 *)reach_queue + 262)
#define SCRATCH_VICTORY     ((u8 *)reach_queue + 265)
#define SCRATCH_ENDING      ((u8 *)reach_queue + 266)
#define SCRATCH_BOSS_BATCH  ((u8 *)reach_queue + 275)
#define SCRATCH_MAP_SHIFT   ((u8 *)reach_queue + 278)
#define SCRATCH_TITLE_PULSE ((u8 *)reach_queue + 281)
#define SCRATCH_MIRE_ESCAPE ((u8 *)reach_queue + 282)
#define SCRATCH_FIT_MAPS    ((u8 *)reach_queue + 364)
#define SCRATCH_CUT_LIST    ((u8 *)reach_queue + 364)
#define SCRATCH_KITE        ((u8 *)reach_queue + 608)
#define SCRATCH_DOOM        ((u8 *)reach_queue + 614)
#define SCRATCH_GOLEM       ((u8 *)reach_queue + 646)
#define SCRATCH_VIGNETTE    ((u8 *)reach_queue + 364)
#define SCRATCH_RUSH_ESC    ((u8 *)reach_queue + 614)
#define SCRATCH_WRECK_ROWS  ((u8 *)reach_queue)
// SCRATCH_TRAP_FLOOR: trap_hazards.h's TRAP_FLOOR_BITS_OFS / _BUILT_OFS.

#endif
