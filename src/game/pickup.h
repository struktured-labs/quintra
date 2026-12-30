#ifndef QUINTRA_GAME_PICKUP_H
#define QUINTRA_GAME_PICKUP_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// #2011: every in-fight source shares two heart drops. Room entry sets
// the allowance and the boss fall lifts it before the victory spoils.
#define BOSS_HEART_LIMIT 2
#define HEARTS_UNLIMITED 0xFF
extern u8 boss_hearts_left;

// Pickup kinds (ai_data[0])
#define PICKUP_HEART_HALF 0
#define PICKUP_COIN_1     1
#define PICKUP_COIN_5     2
#define PICKUP_ITEM       3    // ai_data[1] = index into generated items[]
#define PICKUP_SHOP       4    // shop ware: ai_data[1]=ware kind, ai_data[2]=price
#define PICKUP_WEAPON     5    // ai_data[1] = weapon item index; A confirms A-weapon swap
#define PICKUP_MP         6    // +1 MP wisp (dropped by shattered crystals)
#define PICKUP_VILLAGER   7    // permanent town elder; touch for sanctuary blessing
#define PICKUP_MERCHANT   8    // permanent visual shopkeeper; non-collectible
#define PICKUP_SMITH      9    // permanent village forge keeper; non-collectible
#define PICKUP_APOTHECARY 10   // permanent village rune keeper; non-collectible
#define PICKUP_RIFT_SIGIL 11   // stage objective; unlocks its colossus threshold
#define PICKUP_CARTOGRAPHER 12 // village chartwright; reveals nearby route
#define PICKUP_SHOP_TAG     13 // inert gold sale marker, floats above a ware
#define PICKUP_SURGE        14 // temporary primary-weapon burst (about 15s)
#define PICKUP_WAYKEEPER    15 // permanent town north-gate resident
#define PICKUP_RIFTWELL     16 // one-use overworld restoration landmark
#define PICKUP_LOREKEEPER   17 // permanent town storyteller / lore fixture
#define PICKUP_BELLKEEPER    18 // permanent town arrival-square bellkeeper
#define PICKUP_FARFOLD_RELIC 19 // persistent optional dungeon-cache relic
#define PICKUP_BOON_CHOICE    20 // one of a mutually exclusive director pair
#define PICKUP_WAYFARER       21 // peaceful stage creature; A opens lore/advice
#define PICKUP_WAYGEAR         22 // permanent traversal implement; ai_data[1]=gear
#define PICKUP_COMPANION       23 // nonblocking Road Echo follower; ai_data[1]=role
#define PICKUP_WILDCARD        24 // optional pulsing fate orb: boon or run curse
#define PICKUP_HOLLOW_RELIC    25 // Worldglass-only counterpart cache; ai1=item id, ai2=claim bit
#define PICKUP_ANTIDOTE        26 // carried Pack tool that cures Poison (enemy drop)
#define PICKUP_POWERUP         27 // temporary power-up Capsule; ai_data[1]=POWERUP_*
#define PICKUP_ROULETTE        28 // cycling boon capsule; face in ai_data[1]/[2]
#define PICKUP_DROPPED         29 // relic with no items[] entry, dropped from the Pack; ai_data[1]=item id
// A dropped item is placed one tile ahead of the hero, clear of the body, so
// it is not taken straight back. (A per-frame "step off first" guard was
// tried and dropped: its cost in the pickup hot path shifted frame timing.)

// Room-owned secret-vault countdown. Marked loot bypasses its old individual
// u8 lifespan and is retired together by the visible twelve-second clock.
#define PICKUP_SECRET_TIMER_MARK 0x80
// Boss and mini-boss rewards stay until collected or the player leaves the room.
#define PICKUP_VISIT_PERSIST_MARK 0x40
// The Riftwild regional vault's heart container (#1276): taking it, not
// generating the vault, spends the region's heart (RUN_VAULT_HEART_*).
#define PICKUP_VAULT_HEART_MARK 0x20
// The region's first dungeon hidden-vault heart (#1276), the same way.
#define PICKUP_HIDDEN_HEART_MARK 0x10
// Duskwild's Iron Heart (#1535): taking it sets VILLAGE_DUSK_HEART.
#define PICKUP_DUSK_HEART_MARK 0x08

// Shop ware kinds
#define WARE_HEART   0   // +2 HP refill, 10 coins
#define WARE_ITEM    1   // random stat item, 25 coins
#define WARE_BIG     2   // Iron Heart (+2 max HP); unstocked since #1276
#define WARE_FORGE   3   // Power Stone (+1 ATK), village forge only
#define WARE_RUNE    4   // Mana Gem (+2 max MP), village apothecary only
#define WARE_SURGE   5   // 15-second weapon burst, dungeon premium stock
#define WARE_VAMP    6   // Vampiric Sigil (+1 ATK; heal every fifth kill)
#define WARE_CHART   7   // Cartographer's Chart (reveal active/next dungeon)
#define WARE_WEAPON  8   // seed-stable alternate A-weapon; town market trade
#define WARE_GLASS   9   // Glass Fang pact: -2 max HP, +2 ATK, +1 SPD
#define WARE_PHOENIX 10  // Phoenix Thread: consumed to revive once
#define WARE_ASCEND  11  // Spirit Draught: refill MP + temporary weapon Surge
#define WARE_ECHO    12  // Echo Prism: every fourth A attack forks
#define WARE_RICOCHET 13 // Ricochet Rune: primary attacks rebound once
#define WARE_THORN   14  // Thorn Crown: taking damage fires a counter-volley
#define WARE_DRUM    15  // War Drum: fifth kill readies B; MP feeds A+B/Oaths
#define WARE_FLASK   16  // Moon Flask: surplus heart drops become MP
#define WARE_BLAST   17  // Blast Seed: first impact blooms into an area hit
#define WARE_BOOMERANG 18 // reusable B fallback: returning stun-and-fetch tool
#define WARE_HOOKSHOT 19
#define WARE_MORNINGSTAR 20
#define WARE_BOMBS 21
#define WARE_ANTIDOTE 22 // carried Antidote: Pack TOOL that cures Poison
#define WARE_SECRET 23   // Veil / Riftwild cave shelf; ai_data[3] = SM_* code

// Stable content ids used by runtime hooks outside generated content tables.
#define ITEM_ID_IRON_HEART    20u
// items[] index of Iron Heart (id 20), for pickup_spawn_item(); pinned by
// scripts/test_starting_hearts.py.
#define ITEM_INDEX_IRON_HEART 10u
#define ITEM_ID_SPEED_RING    21u
#define ITEM_ID_POWER_STONE   22u
#define ITEM_ID_MANA_GEM      25u
#define ITEM_ID_WARD_CHARM    26u
#define ITEM_ID_SWIFT_FANG    27u
#define ITEM_ID_BLOOD_SIGIL   29u
#define ITEM_ID_GLASS_FANG    32u
#define ITEM_ID_PHOENIX_THREAD 33u
#define ITEM_ID_ECHO_PRISM     34u
#define ITEM_ID_RICOCHET_RUNE  35u
#define ITEM_ID_THORN_CROWN     36u
#define ITEM_ID_WAR_DRUM        37u
#define ITEM_ID_MOON_FLASK      38u
#define ITEM_ID_RIFT_BOMB       40u
#define ITEM_ID_ECHO_CHIME      41u
#define ITEM_ID_MIRROR_SHARD    42u
#define ITEM_ID_BLAST_SEED       43u
#define ITEM_ID_RIFT_LENS        44u
#define ITEM_ID_BOOMERANG         45u
#define ITEM_ID_HOOKSHOT          46u
#define ITEM_ID_MORNINGSTAR       47u
#define ITEM_ID_BOMBS             48u
// C-only consumable tool id (not in content items[]); stacks up to three.
#define ITEM_ID_ANTIDOTE          49u

// Spawn a pickup at the given world coordinates (e.g. enemy death drop)
u8   pickup_spawn(u8 kind, fix8_t x, fix8_t y) BANKED;

// Spawn a stat-boost item pickup (items[] table index)
u8   pickup_spawn_item(u8 item_index, fix8_t x, fix8_t y) BANKED;
// Resolve generated content to the same readable world silhouette used by
// shops, boss rewards, optional caches, and ordinary enemy drops.
u8   pickup_item_sprite(u8 item_index) BANKED;

// Guaranteed colossus reward: roll from the active champion's small, useful
// relic pool instead of allowing a first boss to pay only a luck-sidegrade.
u8   pickup_boss_relic_for_class(void) BANKED;
// A Colossus's persistent spoils around (x, y): two half hearts, two coins,
// the class relic and a heart container (#207), in that spawn order.
void pickup_boss_spoils(fix8_t x, fix8_t y) BANKED;
// The Crux room's prize at pixel (x, y): a tool charge, and a relic 16 px
// below it (treasure_guard.c).
void pickup_crux_rewards(u8 x, u8 y) BANKED;
// Seed-pure counterpart used by the optional Farfold Cache. `roll` selects
// one of the active champion's same three useful build branches.
u8   pickup_farfold_relic_for_class(u8 roll) BANKED;
// Random 10-orb roll with diminishing ATK/SPD/LCK weights. One RNG byte;
// at full weights this is exactly 10 + (r % 10).
u8   pickup_roll_stat_relic(void) BANKED;
u8   pickup_map_stat_relic(u8 r) BANKED;
// Director boon: one entry from the 5-item sustain/utility table (roll wraps).
u8   pickup_boon_relic(u8 roll) BANKED;
u8   pickup_relic_room(u8 item) BANKED;

// Spawn a weapon orb (generated weapon item index). Permanent, never magnetizes;
// overlap it and press A to swap the A-weapon, dropping the old one in place.
u8   pickup_spawn_weapon(u8 weapon_index, fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_farfold_relic(u8 item_index, fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_waygear(u8 gear, fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_choice(u8 item_index, fix8_t x, fix8_t y) BANKED;
void pickup_spawn_boon_pair(u8 roll) BANKED;
void pickup_settle_pending_boon(void) BANKED;

// Content-driven weapon-orb selection. These avoid assuming weapon entries
// occupy a contiguous prefix of items[] as the roster grows.
u8   pickup_weapon_count(void) BANKED;
u8   pickup_weapon_from_roll(u8 roll) BANKED;
u8   pickup_next_weapon(u8 current) BANKED;
void pickup_configure_shop_ware(u8 entity_index, u8 ware) BANKED;
u8   pickup_dungeon_featured_ware(u8 shelf) BANKED;
u8   pickup_dungeon_ware_price(u8 ware) BANKED;

// Spawn a +1 MP wisp (shattered-crystal drop)
u8   pickup_spawn_mp(fix8_t x, fix8_t y) BANKED;
void pickup_spawn_surge(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_wildcard(fix8_t x, fix8_t y) BANKED;
void pickup_resolve_wildcard(void) BANKED;

// Spawn a permanent town elder who restores HP/MP once per room visit.
u8   pickup_spawn_villager(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_merchant(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_smith(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_apothecary(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_cartographer(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_waykeeper(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_lorekeeper(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_bellkeeper(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_wayfarer(u8 stage, fix8_t x, fix8_t y) BANKED;
// Wayfarer topics: 0..8 stages, 9..15 Riftwild and vault speakers, 16 the
// Mire Ferry's guide (#996). Keep WAYFARER_TOPICS one past the last.
#define WAYFARER_FERRY_GUIDE 16
#define WAYFARER_TOPICS 17
// Set by pickup_spawn_wayfarer; wayfarer_claim_window clears it.
extern u8 wayfarer_in_room;
u8   pickup_spawn_riftwell(fix8_t x, fix8_t y) BANKED;
u8   pickup_spawn_shop_tag(fix8_t x, fix8_t y) BANKED;

// RNG-driven drop on enemy death, including a rare optional Wildcard.
void pickup_roll_drop(fix8_t x, fix8_t y) BANKED;
// Keep a live pickup for the rest of this room visit. 0xFF is a no-op.
void pickup_mark_persistent(u8 idx) BANKED;
// Pack drop (#300). pickup_pack_drop takes one copy of `id` out of the Pack,
// removes what it granted, and queues it; the room places queued drops in
// front of the hero when the Pack closes. Returns 0 if nothing was dropped.
u8   pickup_pack_drop(u8 id) BANKED;
void pickup_drop_apply_pending(void) BANKED;
void pickup_regrant(u8 id) BANKED;
void pickup_glass_fang_pact(u8 on) BANKED;

// Per-frame update (dispatch in entity_update_all)
void pickup_update(entity_t *e, u8 idx) BANKED;

// Player touch check + apply effect; returns 1 if anything was picked up
u8   pickup_check_player_collision(void) BANKED;
// Active pickup slots >= from, ascending, 0xFF-terminated (#926).
extern u8 pickup_scan_slots[];
void pickup_scan_from(u8 from) BANKED;
u8   pickup_nearby_shop_offer(u8 *ware_out, u8 *price_out) BANKED;
u8   pickup_nearby_speaker(u8 *kind_out, u8 *topic_out) BANKED;
void pickup_echo_primary(u8 primary, u8 dir, u8 damage) BANKED;
u8   pickup_try_phoenix_revive(void) BANKED;
// Record a bought shelf. Implemented in shop.c (bank 7).
void shop_note_bought(u8 x) BANKED;
// Name why a ware the champion can afford still stays on the counter.
void shop_refuse_explain(u8 ware) BANKED;
// Iron Heart at the max-HP cap mends 2 HP if hurt (bank 17, pickup_notice.c).
u8   pickup_iron_heart_overflow(u8 idx) BANKED;   // entity index

#endif
