#ifndef QUINTRA_BOSS_OVERLAY_H
#define QUINTRA_BOSS_OVERLAY_H
// Per-fight boss state overlay (#1499 part 3).
//
// The Colossus fights keep tables only while their own fight runs, and an
// arena holds one Colossus (procgen picks it by stage, ai_data[2]). So their
// tables share one WRAM block, boss_overlay, instead of each owning its own:
//
//   SERPENT  the serpent Colossus and Briar Crown (skin 1): the body cells,
//            the draw's next/changed maps, Briar's live/touch/rose/pollen
//            maps and the tail trail. The host: it spans the whole block.
//   MIRE     the Mire Sovereign's root cells (skin 4).
//   CINDER   the Cinder pack's / Kiln King's fire tables (skin 2).
//   HARK     Harkstone's saved room colours while the room is dark (skin 0).
//   FLOOR    the arena tile attacks' patches (boss_floor.c, #1577), for any
//            Colossus but the host's two (never the serpent or Briar Crown).
//   SUN      the Sun Golem's Judgment, grid, meteors, idols and walk
//            (sun_golem.c, #1583), guarded by sg_live.
//   ROOTS    Bogheart's root web (bog_roots.c, #1905, skin 4), guarded by
//            br_stage.
//   BROOD    Hexa Dragmar's hatchlings, health seen and hurt face, one byte
//            an entity (hexa_brood_art.c): written at each summon, read only
//            for a live brood.
//
// Two puzzle rooms lodge here as well: no arena is ever a puzzle room.
//   PRISM    the Prism Toggle's class map, which also holds the Sun Lattice's
//            three scratch bitmaps (sun_lattice.h; check_puzzle_overlay.py).
//   LATTICE  the Sun Lattice's beams.
// Both are rebuilt by their prepare on every entry to their room, and read only
// behind room_puzzle_kind. The host writes only while its arena is built or
// serpent_tail_active is up, and room_apply_world_arena, which starts every
// room build before the puzzles prepare, takes that down.
//
// The guests sit at separate offsets, so they overlap only the host, with one
// exception the gate names (SHARES): ROOTS spans the bytes of PRISM, LATTICE,
// BROOD and DUEL. Bogheart's web lives in his own arena, never a puzzle room or
// Hexa's sanctum. bog_spawn writes all of it before anything reads it, and a dead
// heart's arena is redrawn without it (bog_stamp), so a hero may walk from
// his wreck into a Prism room and back.
// The names stay the ones the fight code and the PyBoy tests already use:
// boss_overlay.c defines each as an assembler alias into the block, and the
// owner modules declare them extern (their old definitions are gone).
//
// Rules (scripts/check_boss_overlay.py enforces 1-3 at link time):
//  1. Only an owner's modules reference its names (the list in the gate).
//  2. Nothing outside the owners references boss_overlay itself.
//  3. Each name's address is boss_overlay + its offset below, and the
//     guests do not overlap each other.
//  4. An owner reads its bytes only while its fight is live in this arena:
//     serpent_tail_active, mire's cell_count/mire_root_active,
//     cinder_pack_active and Harkstone's HK_LIVE() && hk_dark, all kept
//     OUTSIDE the block; each rewrites its tables when its fight starts.
//     room_apply_world_arena forgets a stale Mire cast (mire_roots_forget)
//     on every arena build, as some room changes skip mire_roots_clear.
//  5. Nothing read after a kill lives here: the boss-is-dead flags, Briar's
//     wreck_cells and the statue record (SCRATCH_GOLEM) stay outside, and
//     none of these tables is in the suspend save (CONTINUE rebuilds the room).
// scripts/test_boss_overlay.py checks 4 and 5 on each fight.

// SERPENT, the host.
#define BOV_SERPENT_CELLS     0     // serpent_body_cells[68]
#define BOV_SERPENT_NEXT     68     // serpent_body_next[68] (draw scratch)
#define BOV_SERPENT_CHANGED 136     // serpent_body_changed[68] (draw scratch)
#define BOV_SERPENT_LIVE    204     // serpent_body_live[68]
#define BOV_SERPENT_TOUCH   272     // serpent_body_touch[68]
#define BOV_SERPENT_ROSE    340     // serpent_body_rose[68]
#define BOV_SERPENT_POLLEN  408     // serpent_body_pollen[68]
#define BOV_SERPENT_TAIL_X  476     // serpent_tail_x[49]
#define BOV_SERPENT_TAIL_Y  525     // serpent_tail_y[49]
#define BOV_SIZE            574

// MIRE: 0..95.
#define BOV_MIRE_TX           0     // mire_cell_tx[24]
#define BOV_MIRE_TY          24     // mire_cell_ty[24]
#define BOV_MIRE_KIND        48     // mire_cell_kind[24]
#define BOV_MIRE_STEP        72     // mire_cell_step[24]
// CINDER: 96..143.
#define BOV_CINDER_TX        96     // cinder_fire_tx[8]
#define BOV_CINDER_TY       104     // cinder_fire_ty[8]
#define BOV_CINDER_SIZE     112     // cinder_fire_size[8]
#define BOV_CINDER_DELAY    120     // cinder_fire_delay[8]
#define BOV_CINDER_TTL      128     // cinder_fire_ttl[8]
#define BOV_CINDER_PAINTED  136     // cinder_fire_painted[8]
// HARK: 144..167.
#define BOV_HARK_BRIGHT     144     // hk_bright[3][4] (u16)
// FLOOR: 168..199 (boss_floor_live, outside the block, guards it).
#define BOV_FLOOR_TX        168     // bf_tx[4]
#define BOV_FLOOR_TY        172     // bf_ty[4]
#define BOV_FLOOR_W         176     // bf_w[4]
#define BOV_FLOOR_H         180     // bf_h[4]
#define BOV_FLOOR_KIND      184     // bf_kind[4]
#define BOV_FLOOR_WARN      188     // bf_warn[4]
#define BOV_FLOOR_LIVE      192     // bf_live[4]
#define BOV_FLOOR_PAINTED   196     // bf_painted[4]
// SUN: 200..271 (sg_live, outside the block, guards it). Fists 2 and 3 and
// their fusion (golem_fuse.h, #1742) are its tail.
#define BOV_SUN             200     // sun_state[72]
#define BOV_SUN_BYTES        72
// ROOTS: 272..572: Bogheart's (#1905), over the three below. His root web's two tables, read only
// while br_stage, outside the block, is set; then the bytes his own fight keeps
// from bog_spawn to its end, for work RAM is full.
#define BOV_ROOTS_X         272     // web_x[128]
#define BOV_ROOTS_YK        400     // web_yk[128]
#define BOV_ROOTS_PAL       528     // br_pal[4] (u16)
#define BOV_ROOTS_STAY      536     // br_stay
#define BOV_ROOTS_PX        537     // bog_web_px
#define BOV_ROOTS_PY        538     // bog_web_py
#define BOV_ROOTS_FLOOD     539     // bog_flood_left
#define BOV_ROOTS_RUN       540     // bog_floor_run
#define BOV_ROOTS_DUE       541     // bog_roots_due
#define BOV_ROOTS_CRACK     542     // bog_crack_pal[4] (u16)
#define BOV_ROOTS_PULSE     550     // bog_pulse[4]
#define BOV_ROOTS_BLT       554     // bog_bl_t[4]
#define BOV_ROOTS_SPX       558     // bog_sp_x[3]
#define BOV_ROOTS_SPY       561     // bog_sp_y[3]
#define BOV_ROOTS_SPT       564     // bog_sp_t[3]
#define BOV_ROOTS_HURTS     567     // bog_hurts[6]
// PRISM: 272..403.
#define BOV_PRISM_CLASS     272     // prism_class[11][12]
// LATTICE: 404..489.
#define BOV_LATTICE_H       404     // sl_beam_h[43]
#define BOV_LATTICE_V       447     // sl_beam_v[43]
// BROOD: 490..553.
#define BOV_BROOD_HP        490     // brood_hp_seen[32]
#define BOV_BROOD_HURT      522     // brood_hurt_left[32]
// DUEL: 554..568, Solmar's bubbles (duel.c, #1915), while duel_on. 569..573 are
// free.
#define BOV_DUEL_BUB_X      554     // duel_bub_x[3]
#define BOV_DUEL_BUB_Y      557     // duel_bub_y[3]
#define BOV_DUEL_BUB_T      560     // duel_bub_t[3]
#define BOV_DUEL_BUB_DX     563     // duel_bub_dx[3]
#define BOV_DUEL_BUB_DY     566     // duel_bub_dy[3]

// HYDRA: 272..300: the Blood Hydra's heads and fury (hydra_heads.c, #1909),
// from hydra_heads_spawn to his end. On the bytes of ROOTS and PRISM: never
// live together (the gate's SHARES).
#define BOV_HY_FURY_T       272
#define BOV_HY_ATT          274
#define BOV_HY_T            275
#define BOV_HY_WANTS        276
#define BOV_HY_REEL         277
#define BOV_HY_FURY         278
#define BOV_HY_ANSWER       279
#define BOV_HY_GUARD        280
#define BOV_HY_TOOK         281
#define BOV_HY_STREAK       282
#define BOV_HY_HP           283
#define BOV_HY_HERO         284
#define BOV_HY_ORB_I        285
#define BOV_HY_ORB_X        286
#define BOV_HY_ORB_Y        287
#define BOV_HY_ORB_A        288
#define BOV_HY_ORB_T        289
#define BOV_HY_RING_T       290
#define BOV_HY_LEFT         291
#define BOV_HY_MORE         292
#define BOV_HY_ANG          293
#define BOV_HY_AGAIN        294
#define BOV_HY_WAVE         295
#define BOV_HY_WAVE_A       296
#define BOV_HY_NEXT         297
#define BOV_HY_REST         298     // hy_rest[3]

#endif
