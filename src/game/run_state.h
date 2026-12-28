// Run-level state — persists for the duration of one run (death wipes it).
#ifndef QUINTRA_GAME_RUN_STATE_H
#define QUINTRA_GAME_RUN_STATE_H

#include <gb/gb.h>
#include "core/types.h"

// Directions (door entry/exit)
enum {
    DIR_N = 0,
    DIR_E,
    DIR_S,
    DIR_W,
    DIR_NONE = 0xFF,
};

#define ROOMS_PER_STAGE    6   // legacy pre-topology save/reference constant
#define DUNGEON_GRID_W     6
#define DUNGEON_GRID_H     5
#define MAX_DUNGEON_CELLS 30
#define BOSSES_TO_WIN      9   // 9 stages -> 9 large bosses to clear the run
#define MINIBOSS_EVERY     3   // rooms 3,9,15... (that aren't stage-boss rooms)

// World cadence: three dungeons make one region. The first room after each
// region is a safe procedural town. This gives the run a Zelda-I
// rhythm (dangerous free-roaming ruins separated by inhabited clearings)
// without abandoning deterministic room generation.
#define DUNGEONS_PER_REGION 3
#define RUN_ROOM_IS_TOWN(n) run_state_room_is_town(n)

// During a town, world_return_screen is safely reused as a local plaza index;
// regional persistence lives in appended dedicated bytes instead.
#define TOWN_ARRIVAL 0
#define TOWN_MARKET  1
#define TOWN_QUARTER 2

// Normal is the authored/release balance target. Easy is an intentionally
// generous playtest aid: it keeps every heart visible, strengthens the chosen
// champion, and caps damage without changing procgen, encounters, boss
// patterns, or route logic. Tune Easy only after Normal.
#define DIFFICULTY_NORMAL 0
#define DIFFICULTY_EASY   1
#define EASY_HP_MAX       16  // eight visible HUD hearts
#define EASY_ATK_BONUS     4
#define EASY_DEF_BONUS     2
#define EASY_IFRAME_MULTIPLIER 4 // coarse deep-test assist; Normal cadence is canonical

// Every post-boss Riftwild opens on screen zero and reaches the next dungeon
// through screen one.  Pinning the restorative landmark there makes it a
// readable, lore-like fixture between otherwise generated expeditions rather
// than a hidden roll the player can never reasonably plan around.
#define RIFTWELL_WORLD_SCREEN 1
// While in Riftwild, world_return_screen is a 0..35 cave/vault return anchor.
// The legacy high bit remains readable for old suspends; new runs keep
// one-use state in riftwild_flags so a town cannot erase a whole region.
#define RIFTWELL_USED_FLAG 0x80
#define RIFT_REGION_WELL_USED_BIT  0x01
#define RIFT_REGION_VAULT_USED_BIT 0x02
#define RIFT_REGION_GUARD_1_BIT    0x04
#define RIFT_REGION_GUARD_2_BIT    0x08
#define RIFT_REGION_GUARD_3_BIT    0x10
// Set when the champion actually enters the Riftwell field and meets the
// wayside trader. ASK may reveal that cell without this bit; the Compass
// must not show the gold coin until the visit itself.
#define RIFT_REGION_TRADER_FOUND_BIT 0x40
#define RIFT_REGION_READY_BIT      0x80
#define RIFTWILD_WAKING 0
#define RIFTWILD_HOLLOW 1
#define RIFT_SHADOW_HOLLOW_BIT 0x01
#define RIFT_SHADOW_RELIC_1_BIT 0x02
#define RIFT_SHADOW_RELIC_2_BIT 0x04
#define RIFT_SHADOW_RELIC_3_BIT 0x08
#define RIFT_SHADOW_RELIC_MASK  0x0E
// Hidden dens (riftwild_den.c). Bits 4..6 of riftwild_shadow record a claimed
// den reward; bits 4..6 of world_seen_xxhi record a found den. Both survive
// dungeon trips and reset with the region. world_screen 36 + den*4 + room
// means "inside a den"; world_return_screen low 6 bits hold its parent field.
#define RIFT_SHADOW_DEN_MASK    0x70
#define RIFT_DEN_SCREEN_BASE    36
#define RUN_IN_RIFT_DEN() (run_state.world_mode \
    && run_state.world_screen >= RIFT_DEN_SCREEN_BASE)
#define RUN_RIFTWILD_IS_HOLLOW() ((run_state.riftwild_shadow \
    & RIFT_SHADOW_HOLLOW_BIT) ? 1 : 0)
#define RUN_RIFTWELL_USED() ((run_state.riftwild_flags \
    & RIFT_REGION_WELL_USED_BIT) \
    || (run_state.world_return_screen & RIFTWELL_USED_FLAG))

typedef struct {
    u8 ahead;               // local cell of the rift ahead, WARP_NONE: no rift
    u8 back;                // and of the way back
    u8 hint[3];             // WARP_* kinds, for the witnesses in cell order
    u8 target;              // the dungeon the rift ahead leads to, 0-based
    u8 back_target;
    u8 clockwise_ahead;     // 1: what turns with the clock leads ahead
    u16 facts;              // what is true of the room ahead (warp_plan.h)
} warp_zone_t;
typedef struct {
    u8 solved;              // bit p: the pair of dungeons p is known
    u8 bb[2];               // each pair's dungeon with a rift, WARP_NONE: none
    warp_zone_t zone[2];
    u8 paid;                // Colossi beaten before a way back: no second relic
} warp_saved_t;
#define WARP_NONE 0xFF
#define WARP_USED_FIRST  0x04   // in solved: the way ahead of pair 0, of pair 1
#define WARP_USED_SECOND 0x08
#define WARP_USED_BACK   0x10   // the run's one way back
#define WARP_USED_AHEAD  (WARP_USED_FIRST | WARP_USED_SECOND)

typedef struct {
    u8  biome_id;            // current biome
    u8  room_counter;        // number of rooms entered this run
    u32 run_seed;            // run-level seed (combined w/ room_counter for per-room RNG)
    u8  entered_from;        // DIR_* — which door the player just came through
    u16 run_timer;           // active-play seconds since the run started
    u8  rooms_cleared;       // count of rooms where all enemies were defeated
    u8  victory;             // 1 only when BOSSES_TO_WIN bosses are down (final win)
    u8  bosses_beaten;       // bosses defeated so far this run
    u8  pending_unseal;      // set by combat on boss kill; room unseals doors
    u8  secret_pending;      // 0 normal, 1 entering cache, 2 inside cache
    u16 score;               // points scored from kills
    u8  enemies_killed;      // run total, low byte (legacy ABI position)
    u8  world_mode;          // 1 while traversing the generated Riftwild
    u8  world_screen;        // current field, row-major 0..35
    u8  world_return_screen; // cave/vault staircase return anchor
    u8  dungeon_seen;        // bit 0..7: rooms revealed in current dungeon
    u16 world_seen;          // bit 0..15: legacy low Riftwild exploration
    u16 rift_sigils;         // bit 0..8: stage sigil claimed this run
    // Route knowledge purchased or earned in a town applies when the hero
    // next enters a dungeon, not to the town's own compass.
    u8  next_dungeon_reveal; // bit 0..7: cells to reveal on next entry
    u8  difficulty;          // DIFFICULTY_*; persisted with suspended run
    u8  dungeon_puzzles;     // bit 0..7: solved procedural puzzle rooms
    u8  dungeon_phase;       // route/cache/hidden-secret state; see masks below
    u8  dungeon_seen_hi;     // bit 0..7: visited dungeon cells 8..15
    u8  next_dungeon_reveal_hi; // queued chart knowledge for cells 8..15
    u8  dungeon_seen_xhi;    // bit 0..7: visited dungeon cells 16..23
    u8  next_dungeon_reveal_xhi; // queued chart knowledge for cells 16..23
    u8  dungeon_seen_xxhi;   // bit 0..5: visited dungeon cells 24..29
    u8  next_dungeon_reveal_xxhi; // queued chart knowledge for cells 24..29
    u8  enemies_killed_hi;   // high byte; long/dense runs exceed 255 hostiles
    // Seeded dungeon-wide two-state rule. Low bits choose its material
    // grammar; bit 7 is the current WAX/WANE state; bit 6 marks initialized.
    // Appended so every historical run-state offset remains stable.
    u8  dungeon_law;
    // Generated before any room in the stage. These cells turn the maze into
    // a seed-stable mission graph instead of pinning lore roles to 1/2/3/7.
    // mission_order bit 0 chooses whether the Warden or Sigil branch is
    // required first; every other dependency remains readable campaign lore.
    u8  mission_ready;
    u8  mission_order;
    u8  mission_trial_cell;
    u8  mission_sigil_cell;
    u8  mission_warden_cell;
    u8  mission_waystone_cell;
    u8  mission_deep_warden_cell;
    u8  mission_deep_switch_cell;
    u8  mission_deep_gate_cell;
    // One persistent Riftwild serves a complete three-dungeon region.
    // Geography/seen cells and these landmark flags survive dungeon trips;
    // the region id changes only after the third and sixth Colossi.
    u8  riftwild_region;
    u8  riftwild_flags;
    // Appended exploration bits grow the regional graph to 36 scrolling
    // fields without shifting any historical suspend/debug offsets.
    u8  world_seen_hi;       // cells 16..23
    u8  world_seen_xhi;      // cells 24..31
    u8  world_seen_xxhi;     // cells 32..35; bits 4..6 found dens; bit 7 Warden named
    // Low six bits: active seconds until ASK recovers. High bits persist the
    // optional cache discovery/reveal without shifting the suspend ABI. The
    // companion role is derived once from the run seed and stays stable.
    u8  companion_cooldown;
    // One return-route surprise per completed objective leg. Each bit records
    // that the matching progress phase already spent its echo ambush.
    u8  return_echo_flags;
    // Compass knowledge is not proof of travel. Keep a second four-byte map
    // for rooms the champion actually entered so Cartographer/ASK reveals
    // cannot spring a "return" encounter on a first visit.
    u8  dungeon_visited;
    u8  dungeon_visited_hi;
    u8  dungeon_visited_xhi;
    u8  dungeon_visited_xxhi;
    // Waking/Hollow counterpart state. Bit zero is the currently manifested
    // reality; bits 1..3 persist the three Hollow-only relic claims for this
    // three-dungeon region. Appended to preserve the complete historical ABI.
    u8  riftwild_shadow;
    // Low 4 bits: this stage's dungeon merchant slots already bought.
    // High 4 bits: this village market's four shelves. Cleared when the
    // next dungeon begins. Appended so older suspends load.
    u8  shop_bought;
    // Village screens that are not the market. Bit 0 arrival chart,
    // bit 1 forge, bit 2 vamp, bit 3 rune. Same lifetime as the market bits.
    u8  shop_civic;
    // Stage-transition vignettes already shown this run (bit = VIG_* id).
    // Appended so older suspends load with every vignette unseen.
    u16 vignette_seen;
    // Secret merchants (2026-11-16-secret-merchants.md). Appended in this
    // order with no padding (gbz80 is byte-aligned): the Veil stall bits of
    // this stage, run-long Veil/Wild charms, and this region's three caves.
    u8  secret_shop;
    u16 veil_charms;
    u32 rift_caves;
    // Power shrines claimed this run. Bit 0 = this stage's dungeon shrine
    // (cleared at the next dungeon start). Bits 1..3 = Riftwild regions 0..2.
    // Bit 7 = RUN_REAPER_RUN_BIT (a Stage Reaper fell this run; #327).
    // Bits 4..5 = the regional secret rock B (#1278): RIFT_ROCK_B_*_BIT.
    // Appended so older suspends load as unclaimed (0).
    u8  powerup_shrines;
    // Local-cell bits 0..31: bomb-only walls opened this dungeon (#173).
    // Cleared at the next dungeon start. Older suspends load as 0.
    u32 bomb_walls_open;
    // Ordinary-room clear cooldown. visit_seq ticks on every generated
    // room entry; a stamped room stays empty until 4 other rooms have
    // been visited. 6-slot ring, append-only (older suspends load as 0).
    // Appended after bomb_walls_open so main #181 saves (size 74) stay valid.
    u8  room_visit_seq;
    u8  room_clear_tag[6];
    u8  room_clear_id[6];
    u8  room_clear_seq[6];
    // Cartographer's Chart (#283). Bit 0: this dungeon's map was revealed
    // by a Chart, so the Compass can say so. dungeon_seen alone cannot tell
    // a Chart from rooms the hero walked. Set when a full queued Chart is
    // consumed at the dungeon door or one is bought inside; cleared when
    // the dungeon ends. Appended so older suspends (size 93) load as 0.
    // Bits 1..7: the visit record (#1819), RUN_VISIT_* below. Set or clear
    // bit 0 alone while a room is live.
    u8  chart_flags;
    // Hidden-secret vaults (#443). Bits 0..3: this dungeon's vault slot was
    // actually looted (a hoard piece picked up). Opening a mouth, or entering
    // and leaving empty-handed, keeps the hoard for later. Bit 6: the hero is
    // inside a hidden-secret vault whose slot is bits 4..5, so a Continue
    // inside it regenerates the right hoard state. Cleared with dungeon_phase.
    // Appended so older suspends (size 94) load; sram.c migrates them.
    u8  secret_vault_looted;
    // Farfold stage relics (#256, spec 2026-11-27-stage-perk-items.md).
    // Bit s: stage s's cache relic is owned this run. Bits 9..15 spare.
    // Appended so older suspends (size 95) load with no relics.
    // Bits 10..15 are the Riftwild hidden mini dungeons, regional:
    // RIFT_HIDDEN_*_BIT below, cleared with the region. 10..12 the fairy
    // ring (#1274), 13..15 secret rock A (#1278).
    u16 stage_perks;
    // Duskwild (#1535): the Worldglass turns a village into its dark
    // counterpart. Bit 0 = active on this visit (cleared whenever a village
    // is entered or left), bit 1 = room 63's Iron Heart taken, bit 2 =
    // room 136's Hollow relic taken (both kept for the run). Appended so
    // older suspends (size 97) load with none of them.
    u8  village_dusk;
    // Warp Zones (#1926): the run's rifts, kept so that Continue has nothing
    // to work out. Appended: older suspends (size 98) load with none known.
    warp_saved_t warp;
} run_state_t;

#define VILLAGE_DUSK_ACTIVE  ((u8)0x01u)
#define VILLAGE_DUSK_HEART   ((u8)0x02u)
#define VILLAGE_DUSK_RELIC   ((u8)0x04u)
#define RUN_TOWN_DUSKWILD()  (run_state.village_dusk & VILLAGE_DUSK_ACTIVE)

#define RIFT_HIDDEN_RING_OPEN_BIT  ((u16)1u << 10)
#define RIFT_HIDDEN_RING_CLAIM_BIT ((u16)1u << 11)
#define RIFT_HIDDEN_RING_GIVEN_BIT ((u16)1u << 12)   // coins + heal laid out
#define RIFT_HIDDEN_ROCK_A_OPEN_BIT  ((u16)1u << 13)
#define RIFT_HIDDEN_ROCK_A_CLAIM_BIT ((u16)1u << 14)
#define RIFT_HIDDEN_ROCK_A_GIVEN_BIT ((u16)1u << 15)
#define RIFT_HIDDEN_MASK           ((u16)0xFC00u)
// #1276: secret heart containers, one bit each a region in the spare high
// bits of rift_sigils (bits 0..8 are the stage sigils; stage_perks' high
// byte belongs to the Crown and #1274's mini dungeons). Kept for the run.
// Bits 10..12: the Riftwild regional vault's heart (region = riftwild_region).
// Bits 13..15: the first dungeon hidden vault's heart (region = the
// dungeon's three-stage group). Set when the hero takes the heart, so
// leaving the vault or a Continue inside it never loses the region's heart.
#define RUN_REGION_CLAMP(r)    ((u8)((r) > 2u ? 2u : (r)))
#define RUN_HEART_BITS_HI()    ((u8)(run_state.rift_sigils >> 8))
#define RUN_VAULT_HEART_HI(r)  ((u8)(0x04u << RUN_REGION_CLAMP(r)))
#define RUN_VAULT_HEART_TAKEN() ((u8)(RUN_HEART_BITS_HI() \
    & RUN_VAULT_HEART_HI(run_state.riftwild_region)))
#define RUN_DUNGEON_REGION()   ((u8)(run_state.bosses_beaten >= 6u ? 2u \
    : run_state.bosses_beaten >= 3u ? 1u : 0u))
#define RUN_HIDDEN_HEART_HI(r) ((u8)(0x20u << RUN_REGION_CLAMP(r)))
#define RUN_HIDDEN_HEART_TAKEN() ((u8)(RUN_HEART_BITS_HI() \
    & RUN_HIDDEN_HEART_HI(RUN_DUNGEON_REGION())))
// Secret rock B (#1278) in powerup_shrines: opened, claimed (the vault rule:
// set as the reward appears, so its coins and heal double as the given bit).
#define RIFT_ROCK_B_OPEN_BIT  ((u8)0x10u)
#define RIFT_ROCK_B_CLAIM_BIT ((u8)0x20u)
#define RIFT_ROCK_B_MASK      ((u8)0x30u)

#define RUN_VAULT_LOOTED_MASK  0x0Fu
#define RUN_VAULT_SLOT_SHIFT   4
#define RUN_VAULT_ACTIVE_BIT   0x40u
#define RUN_VAULT_SLOT_BIT(v)  ((u8)(1u << (((v) >> RUN_VAULT_SLOT_SHIFT) & 3)))

#define RUN_CHART_ACTIVE_BIT 0x01u
// The visit record (#1819, room_visit.c), in chart_flags: what the room's
// build saw as the hero walked in. The build itself marks the cell visited
// and spends return surprises, so without this a CONTINUE took a first visit
// for a return leg. All zero, as in every older suspend, means "not known".
#define RUN_VISIT_RESUME_BIT  0x02u   // set by sram_load_run, spent by the build
#define RUN_VISIT_KNOWN_BIT   0x04u
#define RUN_VISIT_FRESH_BIT   0x08u   // the hero's first visit
#define RUN_VISIT_ECHO_MASK   0x70u   // room_return_echo_kind, 0..5
#define RUN_VISIT_ECHO_SHIFT  4
#define RUN_VISIT_CLEARED_BIT 0x80u   // the pack fell on this visit
#define RUN_VISIT_RESUMING()  (run_state.chart_flags & RUN_VISIT_RESUME_BIT)

#define ROOM_RESPAWN_COOLDOWN 4
#define ROOM_RESPAWN_SLOTS    6

extern u8 room_respawn_bypass;
// #1087: bodies felled in the current room while some still stand.
extern u8 room_respawn_kills;
#define ROOM_RESPAWN_FULL 0xFFu

u8   run_state_room_on_cooldown(void) BANKED;
void run_state_note_room_visit(void) BANKED;
void room_visit_open(void) BANKED;    // before a room is built
void room_visit_close(void) BANKED;   // after
// 1 in a mission puzzle room, from the dungeon's plan. For use while a room
// is built: room_puzzle_kind is then still the previous room's (#1819).
u8   room_is_puzzle_cell(void) BANKED;
void run_state_record_room_clear(void) BANKED;
void run_state_record_room_kills(u8 n) BANKED;
void run_state_mark_room_bodies(void) BANKED;
void run_state_despawn_cooled_enemies(u8 n) BANKED;

#define DUNGEON_LAW_KIND_MASK 0x03
#define DUNGEON_LAW_READY_BIT 0x40
#define DUNGEON_LAW_STATE_BIT 0x80
#define MISSION_GRAPH_READY    0xA5

#define RUN_IS_EASY() (run_state.difficulty == DIFFICULTY_EASY)

#define RUN_STAGE_SIGIL_BIT(stage) ((u16)(1u << ((stage) % BOSSES_TO_WIN)))
#define RUN_TRIAL_BIT       ((u8)(1u << 0))
#define RUN_REAPER_CLEARED_BIT ((u8)(1u << 2))
// Run-long twin of RUN_REAPER_CLEARED_BIT, kept in powerup_shrines bit 7.
// dungeon_puzzles is wiped at every dungeon start, but the Hexa Dragmar
// unlock asks whether this run cleared a Stage Reaper (spec 2026-11-09 §0.2).
#define RUN_REAPER_RUN_BIT ((u8)(1u << 7))
// Bit 7 is RUN_WAYSTONE_BIT. Hexa uses the free bit 4.
#define RUN_HEXA_SANCTUM_BIT ((u8)(1u << 4))
#define RUN_REAPER_HUNT_BIT    ((u8)(1u << 7))
#define RUN_WARDEN_BOON_BIT ((u8)(1u << 3))
#define RUN_DEEP_GATE_BIT    ((u8)(1u << 6))
#define RUN_WAYSTONE_BIT     ((u8)(1u << 7))
#define RUN_PHASE_OPEN_BIT   ((u8)(1u << 0))
#define RUN_FARFOLD_CACHE_BIT ((u8)(1u << 1))
#define RUN_DEEP_PHASE_OPEN_BIT ((u8)(1u << 2))
#define RUN_HIDDEN_SECRET_BIT(slot) ((u8)(1u << (3 + ((slot) & 3))))
#define RUN_HIDDEN_SECRET_MASK ((u8)0x78)
#define RUN_DEEP_WARDEN_BIT  ((u8)(1u << 7))

extern run_state_t run_state;

// Cold, once-per-run initialization lives outside scarce always-mapped ROM.
void run_state_init(u32 seed) BANKED;
// Explicit stage topology. Later dungeons grow without allowing village
// counters to steal rooms from the following stage.
u8   run_state_stage_start(u8 stage);
u8   run_state_boss_room(u8 stage);
u8   run_state_dungeon_size(void);
u8   run_state_dungeon_local(void);
u8   run_state_dungeon_cell(void);
// Seed-and-stage local cell where the current dungeon begins. The pick is
// deterministic, stays a fair walk from the boss, and spreads starts across
// corners, edges, and interior cells instead of always using the upper left.
u8   run_state_dungeon_entry_cell(void) BANKED;
void run_state_place_at_entry(void) BANKED;
void run_state_enter_from_world(void) BANKED;
void run_state_queue_next_dungeon_prefix(u8 count) BANKED;
// Return the local cell of the reciprocal 6x5 maze neighbour in `dir`, or
// 0xFF when that edge is absent. Seed-selected safe folds give each dungeon
// horizontal districts, meaningful branches/dead ends, and one fixed
// objective loop between cells 1 and 10. The fold table preserves the staged
// Sigil/Warden/Waystone route while making macro topology procgen-first.
u8   run_state_dungeon_cell_neighbor(u8 cell, u8 dir) BANKED;
u8   run_state_dungeon_cells_connected(u8 a, u8 b) BANKED;
// Return one generated optional dead-end room which owns this dungeon's
// Farfold Cache. The cache is never placed on a lore fixture or service room.
u8   run_state_dungeon_cache_cell(void) BANKED;
// Return the global room counter of the reciprocal 6x5 neighbour in `dir`,
// or 0xFF when that edge leaves the active stage footprint.
u8   run_state_dungeon_neighbor(u8 dir) BANKED;
u8   run_state_is_boss_room(void);
u8   run_state_was_cleared_boss(void);
u8   run_state_is_sanctuary(void);
u8   run_state_is_miniboss(void) BANKED;
u8   run_state_is_shop(void);
/* Local cell of this stage's dungeon merchant (size-3). 0xFF if none. */
u8   run_state_dungeon_shop_cell(void);
u8   run_state_room_is_town(u8 room_counter);
u8   run_state_dungeon_cell_seen(u8 cell);
u8   run_state_dungeon_cell_visited(u8 cell);
void run_state_reveal_dungeon_cell(u8 cell) BANKED;
void run_state_mark_visited(void) BANKED;
u8   run_state_world_cell_seen(u8 cell) BANKED;
void run_state_reveal_world_cell(u8 cell) BANKED;
void run_state_begin_world(void) BANKED;
void run_state_begin_dungeon(void) BANKED;
u8   run_state_riftwild_gate_screen(void) BANKED;
u8   run_state_riftwild_arrival_screen(void) BANKED;
u8   run_state_riftwild_gate_active(u8 screen) BANKED;
u8   run_state_riftwild_guard_active(u8 screen) BANKED;
u8   run_state_riftwild_guard_cleared(u8 screen) BANKED;
u8   run_state_riftwild_guard_gear(u8 screen) BANKED;
void run_state_riftwild_clear_guard(void) BANKED;
u8   run_state_riftwild_guard_screen(void) BANKED;
u8   run_state_riftwild_guard_down(void) BANKED;
void run_state_ensure_dungeon_law(void) BANKED;
u16  run_state_enemies_killed_total(void);
void run_state_record_enemy_kill(u8 slot) BANKED;

#endif
