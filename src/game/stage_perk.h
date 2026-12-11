#ifndef QUINTRA_GAME_STAGE_PERK_H
#define QUINTRA_GAME_STAGE_PERK_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/run_state.h"

// Farfold stage relics (#256, docs/superpowers/specs/2026-11-27-stage-perk-
// items.md, Option A). A stage's Farfold Cache pays a named relic with its
// own small mechanic instead of a stat orb. All nine relics ship, with
// tiers I (Seeker), II (Attuned) and III (Crowned: one Farfold Crown
// revive and a trophy bit).
//
// A relic travels as a PICKUP_FARFOLD_RELIC whose ai_data[1] / dialog topic
// is STAGE_PERK_TOPIC + stage, clear of every items[] index.
#define STAGE_PERK_TOPIC     0xA0u
#define STAGE_PERK_LIVE      9u     // every stage pays a relic
#define STAGE_PERK_PRISM     0u     // Crystal Caverns: room clear +2 MP
#define STAGE_PERK_BLOOM     1u     // Verdant Hollow: clear at half HP heals
#define STAGE_PERK_CINDER    2u     // Ember Depths: faster dash, longer guard
#define STAGE_PERK_STILL     3u     // Frost Vault: Will charges 25% faster
#define STAGE_PERK_MIRE      4u     // Toxic Mire: B tap spell recovers sooner
#define STAGE_PERK_GLOAM     5u     // Shadow Keep: Oath cooldown 96 -> 64
#define STAGE_PERK_SUN       6u     // Golden Temple: Surge/Capsules +25%
#define STAGE_PERK_TITHE     7u     // Bloodmoon: more half-heart drops
#define STAGE_PERK_RIFT      8u     // Void Sanctum: Oath Arts cost 0 MP
// Bit 9 of stage_perks: the Farfold Crown revive has been spent.
#define STAGE_PERK_CROWN_SPENT_HI 0x02u
// s is always a constant, so this folds to one byte test of the low or
// high half (bit 8, Rift Core, lives in the high byte).
#define STAGE_PERK_HAS(s) ((s) < 8u \
    ? ((u8)run_state.stage_perks & (u8)(1u << ((s) & 7u))) \
    : ((u8)(run_state.stage_perks >> 8) & (u8)(1u << ((s) & 7u))))
#define STAGE_PERK_IS_TOPIC(t) ((u8)(t) >= STAGE_PERK_TOPIC \
    && (u8)(t) < (u8)(STAGE_PERK_TOPIC + 9u))

// Dash numbers (room.c reads them on every dash start).
#define STAGE_PERK_DASH_CD() (STAGE_PERK_HAS(STAGE_PERK_CINDER) ? 20u : 30u)
#define STAGE_PERK_DASH_IFRAMES() \
    (STAGE_PERK_HAS(STAGE_PERK_CINDER) ? 20u : 14u)
// Gloam Thread: the Oath Art cooldown room.c sets after an Oath.
#define STAGE_PERK_OATH_CD() (STAGE_PERK_HAS(STAGE_PERK_GLOAM) ? 64u : 96u)
// Sun Censer: Surge Spark length (status.c) and Capsule length (powerup.c).
#define STAGE_PERK_SURGE_TICKS() (STAGE_PERK_HAS(STAGE_PERK_SUN) ? 150u : 120u)
#define STAGE_PERK_SUN_STRETCH(d) (STAGE_PERK_HAS(STAGE_PERK_SUN) \
    ? (u8)((d) + ((d) >> 2)) : (u8)(d))

// Dash start: sets room_dash_cd and the dash i-frame floor.
void stage_perk_dash_start(void) BANKED;
// Procgen: spawn this dungeon's cache orb (relic or class stat orb).
void stage_perk_spawn_cache(u8 roll) BANKED;
// Pickup: claim a relic topic. Returns 1 when the claim completed a tier.
u8   stage_perk_claim(u8 topic) BANKED;
// Room clear: +1 MP (+2 with Prism Shard); Bloom Seed heals at half HP.
void stage_perk_room_clear(void) BANKED;
// Tier I (Seeker): mark this dungeon's unclaimed cache on the Compass.
void stage_perk_compass(u8 cache_cell, u8 cache_done) BANKED;
// Reward card title and body for a relic topic.
void stage_perk_write_name(u8 topic) BANKED;
void stage_perk_dialog(u8 topic) BANKED;
// The raised-arm tableau icon for a relic topic.
u8   stage_perk_sprite(u8 topic) BANKED;
// Pack Status page row 17: owned relics and tier.
void stage_perk_pack_rows(void) BANKED;
// Tier II (Attuned, 6 relics): 1 when the hero's own B ward is upgraded
// (magic.c cast_ward). The spec aimed tier II and Mire Gland at the class
// B signatures, but B casts hero spells since #481 and those are dead code.
u8   stage_perk_attuned(void) BANKED;
// Tier III (Crowned, 9 relics): the Farfold Crown. Once a run, a lethal hit
// leaves the hero at half HP with 120 i-frames. Asked after Phoenix Thread
// and Last Light, so neither is wasted. Returns 1 if it revived.
u8   stage_perk_crown_revive(void) BANKED;
// 1 when all nine relics are owned (sram_meta_record's trophy bit).
u8   stage_perk_crowned(void) BANKED;

#endif
