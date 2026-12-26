#ifndef QUINTRA_GAME_ENEMY_AI_H
#define QUINTRA_GAME_ENEMY_AI_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "content.h"

// Spawn an enemy by content enemy_id_t at given tile coords.
u8   enemy_spawn(u8 enemy_content_id, u8 tile_x, u8 tile_y) BANKED;

// Per-frame update (called by entity_update_all dispatch)
void enemy_update(entity_t *e, u8 idx) BANKED;
// Cold constructor for the slow three-way field cast used by fragile Normal
// specialists. Their existing roomy behavior banks filter the call.
void weak_pattern_tick(entity_t *e, u8 idx) BANKED;
// Blue Crawlers are no longer contact-only filler. Stable per-body variants
// cast a dart, a slow fan, or a two-beat eight-direction viral pulse; pack
// alphas always own the radial version so their threat matches their tint.
void blue_crawler_pattern_tick(entity_t *e, u8 idx) BANKED;
void enemy_pattern_emit(entity_t *e, u8 direction, u8 palette) BANKED;
u8 enemy_return_variant(entity_t *e) BANKED;

// Move an enemy 1px by (dx,dy) if the target tile is walkable + in bounds.
// Returns 1 if it moved. Exposed for knockback in combat.
u8 enemy_try_step(entity_t *e, i8 dx, i8 dy) BANKED;

// Per-stage giant-boss locomotion lives in a separate ROM bank from the
// shared roster AI, keeping the frequently edited encounter layer within the
// 16 KiB cartridge-bank budget.
void boss_motion_tick(entity_t *e) BANKED;
void boss_volley_tick(entity_t *e) BANKED;
// Mini-boss patterns moved out of bank 2 so the Hexa dispatch still
// leaves the 256-byte emergency floor.
void miniboss_volley_fire(entity_t *e) BANKED;
void miniboss_anim_tick(entity_t *e) BANKED;
// Bank-9 tightening-spiral movement for Verdant's Snake-like Colossus cycle.
void serpent_feed_tick(entity_t *e) BANKED;
void serpent_motion_tick(entity_t *e) BANKED;

// Every giant owns one warned, screen-shaping half-health signature. Returns
// nonzero while the signature freezes the ordinary movement/volley driver.
u8 colossus_signature_tick(entity_t *e) BANKED;

// Verdant's body is a real route history rendered behind its mobile head.
// Twenty overlapping 8x8 segments leave four OAM entries for bullets after
// the broad 4x3 head and player; Coil Tempest's storm shares the remainder.
#define SERPENT_TAIL_POINTS 49
#define SERPENT_TAIL_MAX (SERPENT_TAIL_POINTS - 1)
extern u8 serpent_body_dirty;
void serpent_body_reset(void) BANKED;
void serpent_body_draw(void) BANKED;
extern u8 serpent_tail_x[SERPENT_TAIL_POINTS];
extern u8 serpent_tail_y[SERPENT_TAIL_POINTS];
extern u8 serpent_tail_count;
extern u8 serpent_tail_visible;
extern u8 serpent_tail_active;
extern u8 serpent_head_index;
void serpent_tail_reset(u8 head_x, u8 head_y) BANKED;
void serpent_tail_update(entity_t *e) BANKED;
void serpent_tail_contact(void) BANKED;
void serpent_draw(void) BANKED;
// Plated tail: the drawn coil cells (bit per 8x8 BG cell, 4 bytes per row)
// stop player shots and deflect melee while the shield is up. Only the hood
// takes damage. The plates go slack (grey palette) while the serpent unwinds
// after a storm charge, which is the open window.
extern u8 serpent_body_cells[68];
extern u8 serpent_tail_flash;
extern u8 serpent_tail_pal_mode;
u8 serpent_tail_blocks(entity_t *shot) BANKED;
void serpent_tail_shield_tick(entity_t *e) BANKED;

// Ember Depths' two-act stage boss is rendered and simulated as a real pack,
// not as the shared 32x32 Colossus body. Five low Kilnbacks execute formation
// attacks, collapse into Cinder Rex, and briefly split again when enraged.
#define CINDER_KILNBACKS 5
#define CINDER_HAZARDS 8
extern u8 cinder_pack_active;
extern u8 cinder_boss_index;
extern u8 cinder_damage_open;
// The vent is open and the attack over: Easy opens it from 80, in mid-charge.
#define CINDER_PACK_RESTS() (cinder_damage_open && cinder_timer >= 120)
extern u8 cinder_phase;       // 0 pack, 1 metamorphosis, 2 Rex, 3 fire pack
extern u8 cinder_pattern;     // live formation/attack identity
extern u8 cinder_pack_alive;
extern u8 cinder_timer;
extern u8 cinder_pack_x[CINDER_KILNBACKS];
extern u8 cinder_pack_y[CINDER_KILNBACKS];
// Armor rejects this fight (body shots, closed windows, late husks).
extern u8 cinder_armor_sparks;
extern u8 cinder_clink_count;
void cinder_pack_reset(void) BANKED;
void cinder_boss_tick(entity_t *e) BANKED;
void cinder_draw(void) BANKED;
void cinder_pack_retire(void) BANKED;

// Bank-6 split/reform behavior for marked Rift Ooze crawler fragments.
void ooze_fragment_update(entity_t *e, u8 idx) BANKED;
// #1059 (ooze_split.c): move a fresh split fragment to the nearest legal
// tile, 0 if none; and whether a fragment's current pose is legal.
u8 ooze_fragment_settle(u8 slot) BANKED;
u8 ooze_fragment_pose_ok(u8 slot) BANKED;

// Bank-6 formation behavior. Returns 1 only if another live Hornet makes
// this a swarm; callers retain the original solo chaser otherwise.
u8 hornet_swarm_tick(entity_t *e, u8 idx) BANKED;

// Bank-6 Keese-like flutter cadence and diagonal corner-safe motion.
void flutterbat_update(entity_t *e) BANKED;

// Bank-6 Folding Star bloom/contract timing and diagonal echo motion.
void fold_star_update(entity_t *e, const enemy_def_t *def) BANKED;

// Bank-5 positional caster used by typed AI_SPINNER content entries.
void spinner_update(entity_t *e, const enemy_def_t *def) BANKED;

// Bank-6 one-wave reinforcement caller. Its long tell remains interruptible:
// killing the caller before resolution prevents every escort spawn.
void rift_cantor_update(entity_t *e, const enemy_def_t *def) BANKED;
// Bank-2 reachable-space movement for the spent caller. Keeping this beside
// enemy_try_step avoids spending scarce summoner-bank bytes on four trampolines.
void enemy_cantor_evade(entity_t *e) BANKED;

// Bank-5 middle-scale specialists. Facet Ram is a cardinal patrol with a
// slight tracking bias, rear-only vulnerability, and a heavy backward shot.
// The separate Reaper stalks the fixed deep encounter in every dungeon.
void facet_ram_update(entity_t *e) BANKED;
void stage_reaper_update(entity_t *e) BANKED;
// Turn a reachability-safe spawned Reaper into this dungeon's named hunt.
void stage_reaper_configure_encounter(u8 entity_index, u8 stage) BANKED;
// Resolves the three authored no-damage contacts (rear-armored Ram,
// ready Counter Guard, expanded Fold Star) outside combat's large stack.
void enemy_special_reject_hit(u8 shot_idx, u8 enemy_idx) BANKED;
void stage_reaper_mortal_hit(u8 projectile_idx) BANKED;

#endif
