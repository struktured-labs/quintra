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
//   bytes  64..127  the intro's palette set (intro_pal, intro_data.h,
//                   #1499 item 4), which the Compass slideshow (map_slides.c)
//                   borrows in turn: intro_enter clears it and map_view's
//                   enter resets the slideshow, and neither screen runs
//                   class select or a flood
//   bytes 184..194  dungeon Compass view and scroll state (map_frame.h)
//   bytes 196..261  Game Over palettes, shards and animation state (#189);
//                   the design-fold death card uses 196..198 (#572)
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
//   bytes 620..641  the Tone Path pocket's state (tone_room.h, #1013):
//                   rebuilt by tone_prepare on every entry to its room, and
//                   below byte 608 the flood holds every cell it can queue;
//                   the Riftwild fit maps above never build a dungeon room
//   bytes 627..640  the stone guardians' state (trap_sentry.h, #1377): written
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
//   bytes 646..666  in Hexa Dragmar's sanctum, the painter's state
//                   (render/hexa_bg.c, #1586): set by hexa_bg_prepare on
//                   entry; no Golem, Hydra or trap is ever in that room
//                   (Solmar's duel, duel.c, clears the cues, the camera and
//                   the part body as it builds its one-screen room, as
//                   Hexa's entry does; it never uses them.)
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
//   bytes 364..600  also the line cap's counts, one a top line (oam_cap_exact.c,
//                   #1883): written and read inside one oam_cap_end, the
//                   end of an OAM build, which none of the others is in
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
//                   on SCREEN_ROOM and SCREEN_MAP, and on SCREEN_RUN_INIT
//                   behind the Rift Index's gear page, never inside the flood,
//                   a reward snap, the fit maps, a shot sweep, the Mire
//                   escape search or a boss volley, and so they skip the
//                   bytes those two screens keep between frames: the Compass
//                   (184..194, 278..280), the pack (262..264), the title
//                   pulse (281) and everything from 608. scripts/check_queue_leases.py checks each claim
//                   at link time. ll_alt shares LL_SCRATCH_PATH and
//                   ll_depth the first 30 bytes of LL_SCRATCH_DIST, each
//                   with a user it never overlaps in time (law_lock_gen.c).
//   bytes 522..581  also the rift plan's rooms (warp_plan.c, #1926): 30 words,
//                   inside one call of warp_plan_ensure or warp_plan_gate. They
//                   lie on the Law Lock search's CAND and COMP, which has
//                   returned by then; the plan calls Law Lock again only after
//                   the last read, or before it writes them anew. It runs where
//                   the search itself may, so whoever is clear of that is clear
//                   of this.
//
// The same, for scripts/check_wram_owners.py, which holds every reference in the
// build against it: bytes, when they are live, the owner, its modules. Rows of
// one "when" never overlap. CALL is inside one call; DUNGEON, KITE, TIDE, TONE,
// WHEEL and THORN are kinds of room, ARENA every Colossus's, HEXA the sanctum's.
// To borrow: add a row, and the text above says why nobody else is live.
//@   0..607 FLOOD     the spawn flood         game/spawn_reach
//@ 672..679 FLOOD     its pointers            game/spawn_reach
//@   0..63  INTRO     fade colours            game/intro
//@  64..127 INTRO     the palette set         game/intro render/intro_busts render/intro_chosen render/intro_cliff render/intro_shrine render/intro_title render/intro_valley
//@  64..127 COMPASS   the slideshow           game/map_slides
//@   0..23  CALL.wreck a wreck's box row      game/boss_wreck
//@   0..176 CALL.roots Bogheart's web, being laid game/bog_roots
//@   0..63  CLASS     class select's colours  game/class_select game/class_select_dress render/palette_vblank
//@   0..59  CALL.law  the Law Lock search     game/law_lock_gen
//@ 282..581 CALL.law  the Law Lock search     game/law_lock_gen
//@ 522..581 CALL.warp the rift plan's rooms   game/warp_plan
//@ 184..194 COMPASS   view and scroll         game/map_view game/map_frame
//@ 278..280 COMPASS   shift and frame row     game/map_view game/map_frame game/map_marks
//@ 196..261 GAMEOVER  colours, shards         game/gameover
//@ 262..264 PACK      SLOTS cursor            game/inventory_slots
//@ 265..265 VICTORY   the pulse               game/victory
//@ 265..265 SPLASH    its frame counter       game/splash
//@ 266..274 ENDING    counters, scene         game/ending game/credits
//@ 275..277 CALL.volley a boss volley's batch game/boss_projectile game/bullet_move
//@ 281..281 TITLE     the pulse               game/title
//@ 282..362 CALL.mire the escape search       game/mire_roots
//@ 364..667 CALL.fit  the Riftwild fit maps   game/riftwild_setpiece
//@ 364..587 VIGNETTE  metadata, colours       game/vignette
//@ 364..555 CALL.cut  the melee cut list      game/combat_cut game/combat
//@ 364..600 CALL.oam  counts a line, a list   game/oam_cap_exact
//@ 364..518 CALL.floor the traps' floor map   game/trap_hazards game/trap_holes
//@ 608..613 ARENA     the threat cues         game/boss_arena game/enemy_hexa game/enemy_new_draw game/procgen render/hexa_draw game/duel
//@ 614..640 ARENA     the Doom Strike         game/boss_doom game/briar_bar game/briar_fx game/enemy_hexa game/hexa_doom game/hexa_doom_hit game/hexa_heads game/hydra_bar game/hydra_huge game/hydra_volley game/picsean_vortex game/rush_escalate game/unnamer_bar game/unnamer_sky
//@ 642..645 ARENA     the camera              game/boss_arena game/enemy_hexa game/procgen game/room game/duel
//@ 646..666 ARENA     the statue, its parts   game/golem_huge game/golem_fists game/golem_fuse game/golem_bears game/golem_poise game/sun_golem game/hydra_huge game/hydra_bar game/hydra_volley game/hydra_heads game/miniboss_net game/bogheart game/boss_flash game/boss_phase game/boss_touch game/boss_wreck game/bullet_home game/enemy_ai game/enemy_boss_motion game/enemy_boss_volley game/frost_wyrm game/harkstone game/picsean_vortex game/room game/room_collision game/room_step game/will_corvin render/large_boss render/tiles_area
//@ 646..666 HEXA      the painter             render/hexa_bg render/hexa_open game/enemy_hexa
//@ 668..671 ARENA     the part body           game/boss_arena game/bogheart game/boss_flash game/boss_phase game/bullet_home game/combat game/combat_shot_hit game/enemy_boss_motion game/enemy_boss_volley game/enemy_hexa game/entity_visibility_far game/frost_wyrm game/harkstone game/procgen game/will_maxfx render/large_boss game/duel
//@ 608..619 KITE      the Kennel              game/kite_room
//@ 608..631 TIDE      the tide                game/tide_room
//@ 620..641 TONE      the Tone Path           game/tone_room
//@ 608..626 DUNGEON   magma swells            game/trap_magma game/trap_drift
//@ 608..626 WHEEL     the spike wheel         game/trap_wheel
//@ 608..626 THORN     the thorns              game/trap_thorn
//@ 627..640 DUNGEON   the guardians           game/trap_sentry game/trap_drift game/trap_hazards
//@ 641..641 DUNGEON   drift lanes             game/trap_drift game/trap_hazards game/room
//@ 642..666 DUNGEON   pits, wall spikes       game/trap_hazards game/trap_holes game/trap_drift game/trap_fall game/trap_fault game/trap_magma game/trap_pendulum game/trap_pivot game/trap_sink game/room
//@ 667..667 DUNGEON   the swell count         game/trap_magma game/trap_drift game/trap_hazards game/trap_sink game/trap_thorn game/trap_wheel game/room game/enemy_ai
//
// More room: boss_overlay (boss_overlay.h) is 574 bytes for one Colossus fight at
// a time. What is never live in the same arena may share it; check_boss_overlay.py
// prints who has what, and asks for the reason when two guests overlap.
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
typedef u16 scratch_pal4_t[4];
#define SCRATCH_CS_BG_PAL   ((scratch_pal4_t *)reach_queue)  // bytes 0..63
#define SCRATCH_INTRO_PAL   (reach_queue + 32)           // bytes 64..127
#define SCRATCH_INTRO_PAL_BYTES 64
#define SCRATCH_MAP_VIEW    ((u8 *)(reach_queue + 92))
#define SCRATCH_GAMEOVER    ((u8 *)reach_queue + 196)
#define SCRATCH_PACK_SLOTS  ((u8 *)reach_queue + 262)
#define SCRATCH_VICTORY     ((u8 *)reach_queue + 265)
#define SCRATCH_ENDING      ((u8 *)reach_queue + 266)
#define SCRATCH_BOSS_BATCH  ((u8 *)reach_queue + 275)
#define SCRATCH_MAP_SHIFT   ((u8 *)reach_queue + 278)
#define SCRATCH_TITLE_PULSE ((u8 *)reach_queue + 281)
#define SCRATCH_MIRE_ESCAPE ((u8 *)reach_queue + 282)
// Bogheart's root web being laid (bog_roots.c, #1905): bytes 0..176, written
// before they are read inside one call of bog_roots_cast.
#define SCRATCH_ROOTS       ((u8 *)reach_queue)
#define SCRATCH_FIT_MAPS    ((u8 *)reach_queue + 364)
#define SCRATCH_CUT_LIST    ((u8 *)reach_queue + 364)
#define SCRATCH_KITE        ((u8 *)reach_queue + 608)
#define SCRATCH_DOOM        ((u8 *)reach_queue + 614)
#define SCRATCH_GOLEM       ((u8 *)reach_queue + 646)
#define SCRATCH_VIGNETTE    ((u8 *)reach_queue + 364)
#define SCRATCH_WRECK_ROWS  ((u8 *)reach_queue)
// SCRATCH_TRAP_FLOOR: trap_hazards.h's TRAP_FLOOR_BITS_OFS / _BUILT_OFS.

#endif
