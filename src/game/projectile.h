#ifndef QUINTRA_GAME_PROJECTILE_H
#define QUINTRA_GAME_PROJECTILE_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// Element bitmask applied to the next player shot(s).
extern u8 g_shot_element;
// Set by room.c around Wolfkin's A spawn: the short Fang Claw arc.
extern u8 g_fang_claw;

// ai_data[3] on player projectiles is spare runtime metadata. Spirit
// Convergence tags its eight-way chord so combat can preserve the burst
// against crowds without counting eight overlapping arcs as eight boss hits.
#define PROJ_FLAG_CONVERGENCE 0x01
#define PROJ_FLAG_RICOCHET    0x02
// Wolfkin's Howl uses a cast-wide Colossus hit budget while retaining all
// eight physical lanes against ordinary crowds.
#define PROJ_FLAG_HOWL        0x04
#define PROJ_FLAG_SPLASH      0x08 // Blast Seed: first body impact blooms once
#define PROJ_FLAG_FRACTAL     0x10 // Echo child: forks once after a short flight
#define PROJ_FLAG_WILL_WAVE   0x40 // Moonfang force wave: no enemy knockback
#define PROJ_FLAG_BEAM        0x20 // Rift Lens: wide two-sprite heavy projectile
#define PROJ_FLAG_PU_COPY     0x80 // Formation/Halo/Wingmate copy (boss volley cap)

// Cached visible/mechanical mutations granted by ordinary run relics. These
// make a pickup alter the champion's actual attack rather than only changing
// an opaque number on the Pack screen.
#define ATTACK_TRAIT_POWER 0x01
#define ATTACK_TRAIT_SWIFT 0x02
#define ATTACK_TRAIT_BLOOD 0x04
#define ATTACK_TRAIT_SPLASH 0x08
#define ATTACK_TRAIT_BEAM   0x10
// Picsean Tide Vortex damage carrier: inert to the shot sweep.
#define PROJ_AUX_VORTEX       0xF0
#define PROJ_AUX_WOLFKIN_FANG 0xF1
/* Travelling Wolfkin PROJ_SPIKE shots (Will wave, Howl, Moonfang
 * lanes) share the FANG aux so the two-body cleave still applies.
 * ai_data[7] bit 6 marks them as travel; parented Longblade segments
 * leave that bit clear and stash facing in the low bits instead.
 */
#define PROJ_FANG_TRAVEL 0x40
#define PROJ_IS_WOLFKIN_BLADE(e) \
    ((e)->ai_data[6] == PROJ_AUX_WOLFKIN_FANG && !((e)->ai_data[7] & PROJ_FANG_TRAVEL))
/* Below HOOKSHOT (0xF5) so beams use the ordinary shot path. */
#define PROJ_AUX_SWORD_BEAM    0xEE
#define PROJ_AUX_SWORD_PU      0xED
#define PROJ_AUX_SPLASH        0xF2
#define PROJ_AUX_BEAM_TRAIL    0xF3
#define PROJ_AUX_BOOMERANG     0xF4
#define PROJ_AUX_HOOKSHOT      0xF5
/* #1266: a hookshot's ai_data[4] while hookshot.c strikes its latched body
 * through combat_apply_player_shot_hit; never set outside that call. */
#define HOOK_STRIKE            0xA5
#define PROJ_AUX_MORNINGSTAR   0xF6
#define PROJ_AUX_FUSE_BOMB     0xF7
/* Lane-13 16x16 hostile shot (enemy_odd.c): own mover and draw. */
#define PROJ_AUX_ODD_SHOT      0xF8
// The one-per-stage Reaper owns this marker exclusively. On collision its
// clearly telegraphed scythe sets the champion to one heart, never zero.
#define PROJ_AUX_MORTAL_SCYTHE 0xE1
// #1279: the Hex Walker's energy wave (caster_ai.c): a hostile shot with
// the beam-head tile and a one-frame trail segment.
#define PROJ_AUX_HEX_WAVE      0xE2
// #1293: the hero's status badge, an FX that rides over the head (bank 3
// fx_update_local re-seats it each frame; status_effects.c owns it).
#define PROJ_AUX_STATUS_BADGE  0xE3

// Cached from the run inventory so ordinary fire never scans all eight slots.
// The cache is refreshed on purchase, new-run reset, and SRAM resume.
extern u8 g_player_ricochet;
extern u8 g_player_attack_traits;
void projectile_apply_attack_traits(entity_t *e) BANKED;
void projectile_sync_player_relics(void) BANKED;

// ai_data[4] is visual-only for player projectiles. Physical sword/spear
// tiles are authored pointing north-east; the renderer mirrors them around
// the actual aim so a thrust reads in the direction the player chose.
#define PROJ_VIS_FLIP_X 0x01
#define PROJ_VIS_FLIP_Y 0x02
// Player shots drawn with a hero shape when it is loaded (#508; the draw
// path reads only the flip bits, so these never reach OAM).
#define PROJ_VIS_HSHOT_STAR   0x04   // Feather Shuriken
#define PROJ_VIS_HSHOT_BUBBLE 0x08   // Bubble Bolt
// Hostile projectile fired under Confusion. It can bruise other monsters;
// hostile shots retain source enemy ID + 1 in ai_data[5] for status payloads.
#define PROJ_HOSTILE_CONFUSED 0x80

// Spawn a player projectile at player.x/y in (dx,dy) direction (8-dir deltas)
// with explicit damage + ProjectileKind (PROJ_* from generated enums.h) —
// kind shapes speed/range/pierce so each class weapon feels distinct.
u8   projectile_spawn_player(i8 dx, i8 dy, u8 damage, u8 kind) BANKED;
void projectile_tail_fan(u8 shot, u8 dir, u8 dmg) BANKED;

// Enemy-owned projectile from (px,py) toward direction (dx,dy), 2 px/tick.
u8   projectile_spawn_enemy(i16 px, i16 py, i8 dx, i8 dy, u8 damage) BANKED;

// Enemy projectile with an explicit px/tick velocity (vx,vy). Used by bosses
// to vary bullet speed within a single attack pattern.
u8   projectile_spawn_enemy_v(i16 px, i16 py, i8 vx, i8 vy, u8 damage) BANKED;

// Cold relic physics live outside the crowded projectile bank. Echo children
// fork for two bounded generations, Blast Seed creates one stationary area
// hit, and Rift Lens widens the cadence shot into a two-sprite beam.
void projectile_spawn_fractal_pair(i16 px, i16 py, u8 dir,
    u8 damage, u8 can_fork) BANKED;
void projectile_spawn_splash(i16 px, i16 py, u8 damage,
    u8 avoid_slot) BANKED;
void projectile_make_beam(u8 idx) BANKED;
void projectile_update_relic(entity_t *e) BANKED;
void projectile_update_boomerang(entity_t *e, u8 idx) BANKED;
u8 projectile_throw_boomerang(u8 dir) BANKED;
u8 projectile_throw_hookshot(u8 dir) BANKED;
void projectile_update_hookshot(entity_t *e, u8 idx) BANKED;
u8 hookshot_draw(entity_t *e, u8 oam, u8 x, u8 y) BANKED;
u8 morningstar_draw(entity_t *e, u8 oam, u8 x, u8 y) BANKED;
void secondary_cycle(void) BANKED;
void secondary_cycle_step(i8 dir) BANKED;
u8 secondary_heavy_fire(u8 dir,u8 moving) BANKED;
void secondary_heavy_update(entity_t *e,u8 idx) BANKED;

#endif
