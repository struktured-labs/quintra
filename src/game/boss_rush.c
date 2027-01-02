#pragma bank 39
// Bank 39 (#572): main now pins the ending and fold-star files to bank 36. The loop maps BANK(rush_enter) for the screen hooks.
// BOSS RUSH — see boss_rush.h and /tmp/quintra-boss-rush-design.md.
//
// Every fight reuses the campaign arena: ROOM regenerates the boss room from
// (bosses_beaten, room_counter), and Hexa Dragmar reuses the hidden-sanctum
// bit path. Nothing here changes the main game's Dragmar gate.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>

#include "render/obj_band.h"
#include "audio/music.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_rush.h"
#include "generated/stages.h"
#include "game/class_select.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/loop.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/companion.h"
#include "game/duel.h"
#include "game/run_init.h"
#include "game/rush_build.h"
#include "game/rush_gift.h"
#include "game/solmar.h"
#include "game/sram.h"
#include "game/title.h"
#include "render/hud.h"
#include "render/lcd_veil.h"
#include "render/palette.h"
#include "render/text.h"

BANKREF(rush_enter)

u8 rush_state;

// Everything but the one per-frame byte (rush_state) lives in cart SRAM bank 3
// (unused by the campaign): WRAM has no room above the stack floor. Bank 3,
// not 2: main's Riftwild terrain chart (#291, riftwild_chart.c) owns bank 2
// from 0xA000, and the two blocks overwrote each other (#572).
// Each entry point copies the block into a stack frame (R) and writes it back
// on the way out.
#define RUSH_SRAM_BANK 3
typedef struct {
    u8  page;
    u8  k;               // fights finished (0..10)
    u8  cursor;
    u8  failed;
    u8  base_atk;
    u8  picked;          // the HERO row names a hero (tagged); 0 = RANDOM
    u8  offer[3];
    u16 fight_start;
    u16 split[RUSH_BOSSES];
    u32 rs;
    u32 seed;            // shown as the run's 8-hex-digit code
    u8  first;           // zero for a ranked run, else first arena in practice
    // The build screen's choices (#1727).
    u8  hero;            // 0..4 a class, RUSH_HERO_SOLMAR
    u8  dealt;           // the seed's own hero, on the page while RANDOM
    u8  heroes;          // heroes on offer: five, or six with Solmar
    u8  rolls;           // rerolls in place (tagged), stops at 255
    u16 had;             // unique gifts this rush has held (#1735), one bit
                         // per rush_specials[] entry; kept for the whole rush
    // The eleventh fight (#1915): 0 he never came, else RUSH_SOLMAR_*, and its
    // time. Appended: every offset above is the tests' too.
    u8  solmar;
    u16 solmar_split;
} rush_sav_t;
#define RUSH_SRAM ((rush_sav_t *)0xA000)
static rush_sav_t *R;

#define RUSH_REC ((rush_rec_t *)0xA100)

static u8 rec_sum(const rush_rec_t *r) {
    const u8 *p = (const u8 *)r;
    u8 i, s = 0x5Au;
    for (i = 0; i < (u8)(sizeof(rush_rec_t) - 1u); ++i) s = (u8)(s + p[i]);
    return s;
}

// Loads the record into *r; a blank or corrupt block comes back zeroed.
void rush_rec_load(rush_rec_t *r) BANKED {
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(RUSH_SRAM_BANK);
    *r = *RUSH_REC;
    DISABLE_RAM_MBC5;
    enable_interrupts();
    if (r->magic[0] != 'R' || r->magic[1] != 'B' || r->sum != rec_sum(r)) {
        u8 i;
        for (i = 0; i < (u8)sizeof(rush_rec_t); ++i) ((u8 *)r)[i] = 0;
        r->magic[0] = 'R';
        r->magic[1] = 'B';
    }
}

static void rec_store(rush_rec_t *r) {
    r->sum = rec_sum(r);
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(RUSH_SRAM_BANK);
    *RUSH_REC = *r;
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

static void rush_load(rush_sav_t *s) {
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(RUSH_SRAM_BANK);
    *s = *RUSH_SRAM;
    DISABLE_RAM_MBC5;
    enable_interrupts();
    R = s;
}

static void rush_store(void) {
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(RUSH_SRAM_BANK);
    *RUSH_SRAM = *R;
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

static const u16 rush_palette[4] = {
    BGR555( 2,  1,  6),
    BGR555( 8,  4, 16),
    BGR555(28, 22,  6),
    BGR555(31, 31, 31),
};

// Final picks from /tmp/quintra-lore-drafts.md (pending owner review).
static const char * const rush_boss_name[RUSH_BOSSES] = {
    "HARKSTONE", "BRIAR", "KILN KING", "RIMEWEAVER", "BOGHEART",
    "DUSKHARROW", "GOLEM", "HYDRA", "THE UNNAMER", "HEXA DRAGMAR",
};

// For a page with 11 cells for a name: the results' ladder (#1912) and the
// build screen's BOSS row.
static const char *short_name(u8 k) {
    return k == RUSH_BOSSES - 1u ? "DRAGMAR" : rush_boss_name[k];
}

// Index RUSH_HERO_SOLMAR is Solmar (#1302): the record's 3-bit hero field
// had room for a sixth, so old records (0..4) read as before.
static const char * const rush_class_name[6] = {
    "WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE", "SOLMAR",
};

// The run's hero for the pages and the record: Solmar, else the class.
static u8 rush_hero(void) {
    if (PLAYER_IS_SOLMAR) return RUSH_HERO_SOLMAR;
    return player.class_id < 5 ? player.class_id : 0;
}

// Draft names/effects for every id the rush can grant.
typedef struct { u8 id; const char *name; const char *what; } rush_card_t;
static const rush_card_t rush_cards[] = {
    { 20, "IRON HEART",  "MAX HP UP"   },
    { 21, "SPEED RING",  "SPD +1"      },
    { 22, "POWERSTONE",  "ATK +1"      },
    { 23, "TOUGH SKIN",  "DEF +1"      },
    { 24, "LUCKY COIN",  "LCK +2"      },
    { 25, "MANA GEM",    "MP +2"       },
    { 26, "WARD CHARM",  "DEF+1 LCK+1" },
    { 27, "SWIFT FANG",  "SPD+1 ATK+1" },
    { 28, "HUNTERS EYE", "LCK +3"      },
    { 29, "VAMP SIGIL",  "ATK+1 LEECH" },
    { 30, "RIFT FLAIL",  "A PIERCE 3"  },
    { 31, "ASTRAL SPEAR","A DMG 4"     },
    { 45, "BOOMERANG",   "B TOOL"      },
    { 46, "HOOKSHOT",    "B TOOL"      },
    { 47, "MORNINGSTAR", "B TOOL"      },
    { 48, "BOMB BAG",    "B TOOL"      },
    // Pack tools (A on the Pack's TOOL row) and two Worldglass relics that
    // work in a sealed arena. Not the Antidote: no rush boss poisons, burns
    // or bleeds. Not the Phoenix Thread: the rush is one life.
    { 40, "RIFT BOMB",   "BURST X2"    },
    { 41, "ECHO CHIME",  "HUSH SHOT X2"},
    { 42, "MIRROR SHARD","REFLECT ALL" },
    { 43, "BLAST SEED",  "A HIT BURSTS"},
    { 44, "RIFT LENS",   "3RD A BEAMS" },
};
#define RUSH_CARD_COUNT ((u8)(sizeof(rush_cards) / sizeof(rush_cards[0])))
#define RUSH_ID_FLAIL 30u
#define RUSH_ID_SPEAR 31u
#define RUSH_IDX_FLAIL 20u   // item table index of Rift Flail
#define RUSH_IDX_SPEAR 21u

static u8 rnext(void) {
    R->rs ^= R->rs << 13;
    R->rs ^= R->rs >> 17;
    R->rs ^= R->rs << 5;
    return (u8)(R->rs >> 8);
}

static u8 rmod(u8 n) {
    u8 r = rnext();
    while (r >= n) r = (u8)(r - n);
    return r;
}

static const rush_card_t *card_for(u8 id) {
    u8 i;
    for (i = 0; i < RUSH_CARD_COUNT; ++i)
        if (rush_cards[i].id == id) return &rush_cards[i];
    return &rush_cards[0];
}

// A Pack tool card is a charge, not a keepsake: it is never "owned".
#define RUSH_IS_TOOL(id) ((u8)((u8)(id) - 40u) < 3u)

// A "special" card: a weapon (stage 3+), an unowned key B tool, a Pack
// tool, or an unowned Worldglass relic.
#define RUSH_SPECIALS 11u
static const u8 rush_specials[RUSH_SPECIALS] = {
    RUSH_ID_FLAIL, RUSH_ID_SPEAR, 45, 46, 47, 48, 40, 41, 42, 43, 44 };

// The hero holds it right now.
static u8 holds_id(u8 id) {
    u8 k;
    if (id >= KEY_ITEM_FIRST && id < KEY_ITEM_FIRST + KEY_ITEM_COUNT)
        return PLAYER_HAS_KEY(id) ? 1 : 0;
    if (id == RUSH_ID_FLAIL) return player.starter_weapon == RUSH_IDX_FLAIL;
    if (id == RUSH_ID_SPEAR) return player.starter_weapon == RUSH_IDX_SPEAR;
    for (k = 0; k < INVENTORY_SLOTS; ++k)
        if (player.inventory[k] == id) return 1;
    return 0;
}

// A unique gift comes once a rush (#1735). What the hero holds is not enough
// to go by: taking one weapon puts the other down, and a relic can leave the
// Pack. So look on both sides of every grant (kit, practice gifts and cards
// alike), before every draft and as the gift page opens.
static void note_uniques(void) {
    u8 i;
    u16 bit = 1u;
    for (i = 0; i < RUSH_SPECIALS; ++i, bit <<= 1)
        if (!RUSH_IS_TOOL(rush_specials[i]) && holds_id(rush_specials[i]))
            R->had |= bit;
}

// 1 if this special may be offered: never a unique one already had, nor a
// Worldglass relic with no Pack slot to carry it (it would be lost, and come
// round again). Call note_uniques() first.
static u8 special_ok(u8 i) {
    u8 id = rush_specials[i];
    if (RUSH_IS_TOOL(id)) return 1;
    if (R->had & (u16)(1u << i)) return 0;
    return ITEM_IS_KEY(id) || i < 2u || holds_id(0xFFu);   // 0xFF: a free slot
}

static void grant(u8 id) {
    note_uniques();              // the weapon about to be put down
    if (id == RUSH_ID_FLAIL) player.starter_weapon = RUSH_IDX_FLAIL;
    else if (id == RUSH_ID_SPEAR) player.starter_weapon = RUSH_IDX_SPEAR;
    else {
        pickup_regrant(id);
        // Rift Bomb and Echo Chime come as two charges (one Pack slot each).
        if (id == 40u || id == 41u) pickup_regrant(id);
    }
    note_uniques();              // the gift: it may leave the Pack mid-fight
}

// Stat relic through the game's own build-aware weights (idx 10..19 = id+10).
static u8 roll_relic(void) {
    return (u8)(pickup_map_stat_relic(rnext()) + 10u);
}

static u8 roll_special(void) {
    u8 tries;
    note_uniques();
    for (tries = 0; tries < 8; ++tries) {
        u8 r = rmod(RUSH_SPECIALS);
        if (r < 2 && R->k < 3) continue;
        if (special_ok(r)) return rush_specials[r];
    }
    return roll_relic();
}

// Card 3 becomes the lowest relic id on neither other card.
static void spare_relic(void) {
    R->offer[2] = 20u;
    while (R->offer[2] == R->offer[0] || R->offer[2] == R->offer[1])
        R->offer[2]++;
}

static void roll_offers(void) {
    u8 tries = 0;
    R->offer[0] = roll_relic();
    do {
        R->offer[1] = roll_relic();
    } while (R->offer[1] == R->offer[0] && ++tries < 8);
    R->offer[2] = roll_special();
    // A collision falls back to the lowest relic id in neither other slot
    // (the old 20/22 swap could land on the other card).
    if (R->offer[2] == R->offer[0] || R->offer[2] == R->offer[1]) spare_relic();
    R->cursor = 0;
}

// The cards are drawn at the kill and shown about 3 s later, with the hero
// still gathering spoils. Look again as the page opens, with no RNG draw: a
// special that is owned by now, or has no slot left, gives way to a relic.
static void recheck_offers(void) {
    u8 i;
    note_uniques();
    for (i = 0; i < RUSH_SPECIALS; ++i)
        if (R->offer[2] == rush_specials[i] && !special_ok(i)) {
            spare_relic();
            return;
        }
}

// #757: rush tuning, reversible numbers only. A rush hero has no campaign
// gear before the first arena, so every kit starts on at least
// RUSH_HP_FLOOR half-hearts (Vespine's 6 was the first death in 15 of 20
// pilot rushes), and each fight keeps rush_colossus_hp_pct of the campaign
// Colossus HP. Motion, patterns and contact damage are the campaign's.
// Fight 3 keeps less: Cinder Rex was only hittable in short vent/head
// windows, and at 80% the pilot ran to the frame cap or died close. Its
// Kiln King (#1480) keeps that 60% of the new campaign share (158 -> 94).
// After #786 cut the campaign Mire Heart, fight 5 cleared 21/21 and the walls
// moved to fight 2 (Serpent, 12 of 39 died, mostly with it on 9-17 HP) and
// fight 6 (Reaper, 8 of 21): they keep 65% and 70%.
// #840: after that the wall was fight 7 (Sun Golem): 18 of 90 cleared on
// Normal (5 heroes x 3 skills x 6 seeds, --continue), every loss a death
// with a median 42% of its HP left. It keeps 45% (55% only reached 32 of
// 90): 42 of 90, level with fights 8 and 9. Fight 9 (The Unnamer), 28 of
// 90, keeps 70%: 43 of 90.
// The between-fight ATK floor counts from at least RUSH_ATK_BASE_MIN, so a
// 1-ATK Picsean kit is not a three-minute fight by fight 2.
// Fight 10 (index 9) is Hexa Dragmar at the campaign finale's 255 HP. No
// pilot attempt in #813 cleared it (0/35), and its share keeps it the
// hardest fight of the rush: RUSH_FINALE_HP_PCT of 255.
// Late-rush pass (owner playtests, Dec 13: Corvin cleared Rimeweaver,
// Bogheart, Golem, Hydra, The Unnamer and Hexa in 8-21 s each): the #840
// shares were set while fights 6 and 7 still hit at 50% and 100%; the
// campaign relief since (#943, #1079/#1080: 42% and 68%) also runs in the
// rush, so those fights got both cuts. Re-run on main 9b5b9cb (Dec 15),
// after the huge Golem and Hydra (#1306): the pilot (balance_rush
// --continue, 5 heroes x skilled/average x 4 seeds, Normal) killed the new
// Golem in 14 s at 45% and found the new Hydra already the hardest fight
// (16 of 40 at 80%). So Golem goes to 120% and Hydra keeps 80%.
// Fight 9 stays at 70%: its World Collapse already ends many rushes, and
// more HP is more Collapses (at 250% it cleared 0 of 40). Shares over 100
// are fine: the result fits a u8.
#define RUSH_HP_FLOOR 10u
#define RUSH_ATK_BASE_MIN 2u
#define RUSH_FINALE_HP_PCT 35u
static const u8 rush_colossus_hp_pct[10] = {
    70, 65, 60, 110, 110, 80, 120, 80, 70, RUSH_FINALE_HP_PCT };

// #840: each hero's share of that, fights 1-9 only (Hexa keeps the finale
// share for everyone). The pilot (balance_rush --heroes, --continue, three
// tiers, 6 seeds, Normal) cleared fights 1-9 at Wolfkin 70%, Sauran 69%,
// Corvin 62%, Vespine 56%, Picsean 46%; losses were deaths with ~30% of the
// boss left. With these shares: Corvin 70%, Picsean 72%, Vespine 67%.
// Order is class_id: Wolfkin, Sauran, Corvin, Picsean, Vespine. 100 =
// unchanged; scripts/test_rush_hero_hp.py reads this table.
#define RUSH_HERO_STAGES 9u
static const u8 rush_hero_hp_pct[5] = { 100, 100, 90, 82, 80 };

static u8 rush_hp(u8 stage, u8 hp) {
    if (stage >= 10u) return hp;
    hp = (u8)((u16)hp * rush_colossus_hp_pct[stage] / 100u);
    if (stage < RUSH_HERO_STAGES && player.class_id < 5u)
        hp = (u8)((u16)hp * rush_hero_hp_pct[player.class_id] / 100u);
    return hp ? hp : 1u;
}

u8 rush_colossus_hp(u8 stage, u8 hp) BANKED {
    return rush_hp(stage, hp);
}

// #1523: the post-win descent (bosses_beaten >= 9) opened every Colossus at
// its endless cap (150..255 HP); an average-tier hero with a stage-9 kit
// survived 10-90 s of a 22-27 minute fight. Descent Colossus d (0 = the
// first) now spawns with its silhouette's measured first-lap HP (content
// descent_boss_hp) plus 1/DESCENT_HP_RAMP_DIV of it per descent Colossus
// before it (4%, about +36% a lap), never above the endless cap that
// procgen.c already applied to hp.
#define DESCENT_STAGE        9u
#define DESCENT_HP_RAMP_DIV 25u

u8 colossus_spawn_hp(u8 stage, u8 hp) BANKED {
    u8 d, base;
    u16 ramped;
    if (rush_active) return rush_hp(stage, hp);
    if (stage < DESCENT_STAGE) {
        // The Easy campaign gives these three more than procgen's share (its
        // bank is full), so a player sees their acts; Easy's rush keeps it.
        if (RUN_IS_EASY()) {
            if (stage == 5) hp = (u8)((u16)hp * 56u / 40u);         // Duskharrow
            else if (stage == 6) hp = (u8)((u16)hp * 58u / 40u);    // the Sun Golem
            else if (stage == 8) hp = (u8)((u16)hp * 45u / 30u);    // The Unnamer
        }
        return hp;
    }
    d = (u8)(stage - DESCENT_STAGE);
    base = stage_boss_descent_hp[(u8)(stage % N_STAGES)];
    ramped = (u16)base + (u16)((u16)base * d / DESCENT_HP_RAMP_DIV);
    return ramped < hp ? (u8)ramped : hp;
}

// #1925: one kit in eight brings the Road Echo along (companion.c). Read off
// the seed itself and not drawn: a draw would shift every later gift, and a
// seed's rush would no longer be the one it was.
#define RUSH_ECHO_IN_64 8u
static u8 seed_brings_echo(void) {
    return ((u8)(R->seed >> 13) & 63u) < RUSH_ECHO_IN_64;
}

static void apply_kit(void) {
    u8 r = rnext();
    R->had = 0;      // a new kit is a new rush (#1735)
    // A weapon: class starter 60% / Rift Flail 25% / Astral Spear 15%.
    if (r >= 216u) player.starter_weapon = RUSH_IDX_SPEAR;
    else if (r >= 152u) player.starter_weapon = RUSH_IDX_FLAIL;
    // One key B tool.
    grant((u8)(KEY_ITEM_FIRST + rmod(KEY_ITEM_COUNT)));
    // Two build-aware stat relics.
    grant(roll_relic());
    grant(roll_relic());
    if (player.hp_max < RUSH_HP_FLOOR) player.hp_max = RUSH_HP_FLOOR;
    if (player.atk < RUSH_ATK_BASE_MIN) player.atk = RUSH_ATK_BASE_MIN;
    player.hp = player.hp_max;
    player.mp = player.mp_max;
    run_state.companion_cooldown = seed_brings_echo() ? COMPANION_DISCOVERED_BIT : 0;
}

static void new_seed(void) {
    // #758: the old seed was (counter << 8) ^ 0x5EED1A2B, so only bits 8-23
    // varied and every code read 5E????2B. An odd multiplier spreads the
    // counter over all 32 bits and is one-to-one, so there are still exactly
    // 65,536 rushes and content/src/rush_ref.rs can sweep every one of them.
    // DIV adds nothing: B is polled at a fixed point in the frame.
    R->rs = ((u32)loop_frame_counter * 0x9E3779B1UL) ^ 0x5EED1A2BUL;
    if (!R->rs) R->rs = 0x5EED1A2BUL;
    R->seed = R->rs;
}

static screen_id_t start_body(void) {
    sfx_play(SFX_CLEAR);
    music_stop();
    rush_state = RUSH_LIVE;
    new_seed();
    R->picked = 0;
    R->first = 0;
    class_select_easy_mode = 0;
    title_stage_warp = 0xFF;
    R->hero = R->dealt = rmod(5);
    R->rolls = 0;
    player_init_from_class(R->hero);
    return SCREEN_RUN_INIT;
}

static void run_init_body(void) {
    R->k = 0;
    rush_state = RUSH_LIVE;
    R->failed = 0;
    R->solmar = 0;
    R->page = RUSH_PAGE_REVEAL;
    R->base_atk = player.atk;
    run_state.bosses_beaten = 0;
    run_state.world_mode = 0;
    run_state.room_counter = run_state_boss_room(0);
    run_state.dungeon_law = 0;
    run_state_ensure_dungeon_law();
    R->cursor = 0;
    // Solmar joins the HERO row under class select's rule (#1302); his
    // unlock reads the trophies class select loads on entry.
    sram_meta_hero_trophies(class_select_hero_wins, class_select_hero_tier);
    R->heroes = solmar_unlocked() ? RUSH_HERO_SOLMAR + 1u : RUSH_HERO_SOLMAR;
    apply_kit();
}

// #1727: the hero and kit for (seed, hero, mode), in place. The seed's own
// hero draw is spent first, so the dealt hero gets the kit the rush came
// with. While the HERO row is on RANDOM (#1734) that draw is the hero.
static void deal(void) {
    R->rs = R->seed;
    R->dealt = rmod(5);
    if (!R->picked) R->hero = R->dealt;
    if (R->hero == RUSH_HERO_SOLMAR)
        // His attack and magic heroes are the seed's, outside the stream.
        player_init_solmar((u8)((u8)(R->seed >> 24) % 5u),
            (u8)((u8)(R->seed >> 16) % 5u));
    else player_init_from_class(R->hero);
    run_init_difficulty();
    R->base_atk = player.atk;
    apply_kit();
}

// The Colossus spoils (two half-hearts, coins, the class relic and, in a
// rush only since #1276, the #207 heart container) land around the boss. The campaign hero can walk over at
// leisure; the rush gives a 3 s beat before the intermission, which a hero
// across the arena cannot use. Gather them onto the hero so the normal pickup
// touch collects them: the rush keeps the campaign's per-Colossus power curve.
static void gather_spoils(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_PICKUP
            // Spoils only: never the boss-door Wayfarer or a landmark.
            && (entities[i].ai_data[0] <= PICKUP_ITEM
                || entities[i].ai_data[0] == PICKUP_MP)) {
            entities[i].x = FIX8(player.x);
            entities[i].y = FIX8(player.y);
        }
}

static u16 rush_total_time(void) {
    u8 i, n = R->k;
    u16 t = 0;
    if (n > RUSH_BOSSES) n = RUSH_BOSSES;
    for (i = R->first; i < n; ++i) t = (u16)(t + R->split[i]);
    // A ten-fight time never holds him; eleven fights' does.
    if (R->solmar == RUSH_SOLMAR_WON) t = (u16)(t + R->solmar_split);
    return t;
}

// Called once per rush, as it ends (clear or death). Better = more fights
// won; on a tie a Normal run beats an Easy one, then the faster time wins.
static void note_record_again(u8 again);
static void note_record(void) { note_record_again(0); }

// again: the rush was already stored as cleared at Hexa; this is the word after
// Solmar, which adds no try and no clear, only a better best.
static void note_record_again(u8 again) {
    rush_rec_t rec;
    u8 easy = RUN_IS_EASY() ? 1u : 0u;
    u8 old_easy;
    u16 t = rush_total_time();
    u8 better;
    if (R->first) return;   // practice never updates tries, clears or bests
    rush_rec_load(&rec);
    old_easy = (rec.best_tag & RUSH_TAG_EASY) ? 1u : 0u;
    if (rec.tries == 0) better = 1;
    else if (R->k != rec.best_k) better = R->k > rec.best_k;
    else if (easy != old_easy) better = old_easy;
    else better = t < rec.best_time;
    if (!again && rec.tries != 0xFFFFu) rec.tries++;
    if (!again && R->k >= RUSH_BOSSES && rec.clears != 0xFFFFu) rec.clears++;
    if (better) {
        rec.best_k = R->k;
        rec.best_time = t;
        rec.best_seed = R->seed;
        rec.best_tag = (u8)(rush_hero()
            | (R->picked ? RUSH_TAG_PICKED : 0u)
            | (R->rolls ? RUSH_TAG_REROLL : 0u)
            | (seed_brings_echo() ? RUSH_TAG_ECHO : 0u)
            | (easy ? RUSH_TAG_EASY : 0u));
    }
    rec_store(&rec);
}

static void boss_down_body(void) {
    run_state.victory = 0;
    gather_spoils();
    R->split[R->k] = (u16)(run_state.run_timer - R->fight_start);
    R->k++;
    R->page = (R->k >= RUSH_BOSSES) ? RUSH_PAGE_RESULTS
        : RUSH_PAGE_INTERMISSION;
    if (R->page == RUSH_PAGE_INTERMISSION) roll_offers();
    else {
        // Stored as cleared before he appears: losing to him, or switching
        // off, takes nothing away (#1915).
        note_record();
        if (solmar_unlocked()) R->page = RUSH_PAGE_SOLMAR;
    }
    rush_state = (u8)(RUSH_LIVE + RUSH_POST_KILL_FRAMES);
}

static screen_id_t death_body(void) {
    R->failed = 1;
    R->page = RUSH_PAGE_RESULTS;
    note_record();
    return SCREEN_BOSS;
}

// Heal and set up the next arena, then hand back to ROOM.
static screen_id_t next_fight(void) {
    u8 floor = (u8)((R->base_atk < RUSH_ATK_BASE_MIN
        ? RUSH_ATK_BASE_MIN : R->base_atk) + R->k);
    u8 want;
    if (floor > 15u) floor = 15u;
    if (player.atk < floor) player.atk = floor;   // stage-warp curve floor
    want = (u8)(((u16)player.hp_max * 3u + 4u) / 5u);   // 60%, rounded up
    if (RUN_IS_EASY()) want = player.hp_max;
    if (player.hp < want) player.hp = want;
    player.mp = player.mp_max;
    player.iframes = 0;
    run_state.victory = 0;
    run_state.pending_unseal = 0;
    run_state.world_mode = 0;
    room_stage_seen = 0xFF;
    if (R->k >= BOSSES_TO_WIN) {
        // Hexa Dragmar: the hidden-sanctum path, entered with bb == 9.
        run_state.bosses_beaten = BOSSES_TO_WIN;
        run_state.dungeon_puzzles |= RUN_HEXA_SANCTUM_BIT;
    } else {
        run_state.bosses_beaten = R->k;
        run_state.dungeon_puzzles = 0;
        run_state.room_counter = run_state_boss_room(R->k);
        run_state.dungeon_law = 0;
        run_state_ensure_dungeon_law();
    }
    return SCREEN_ROOM;
}

// Spend the seeded draws only on confirmation. Browsing back to Harkstone
// leaves the original hero, kit, RNG stream and ranked run intact.
static screen_id_t practice_start(void) {
    for (R->k = 1; R->k <= R->first; ++R->k) {
        grant((u8)(pickup_farfold_relic_for_class(rmod(3)) + 10u));
        grant(ITEM_ID_IRON_HEART);
        roll_offers();
        grant(R->offer[rmod(3)]);
    }
    R->k = R->first;
    player.hp = player.hp_max;
    player.coins = (u16)(10u * R->k);
    player.maxwill_xp = (u16)(8u * R->k);  // boss kills, at most 72 of 80
    if (R->k == BOSSES_TO_WIN)
        run_state.room_counter = run_state_boss_room(BOSSES_TO_WIN - 1);
    return next_fight();
}

static void put_time(u16 t) {
    text_u16((u16)(t / 60u));
    text_write(":");
    text_digit((u8)((t % 60u) / 10u));
    text_digit((u8)(t % 10u));
}

// A fight's time in the results' five cells: from 100 minutes on it stops.
static void put_split(u16 t) { put_time(t > 5999u ? 5999u : t); }

static void put_stats(u8 row) {
    gotoxy(0, row);
    text_write("HP"); text_u16(player.hp); text_write("/"); text_u16(player.hp_max);
    text_write(" ATK"); text_u16(player.atk);
    text_write(" DEF"); text_u16(player.def);
}

static void put_seed_of(u8 x, u8 y, u32 v) {
    u8 i;
    gotoxy(x, y);
    text_write("SEED ");
    for (i = 0; i < 8; ++i) {
        u8 d = (u8)(v >> 28);
        char c[2];
        c[0] = (char)(d < 10 ? '0' + d : 'A' + d - 10);
        c[1] = 0;
        text_write(c);
        v <<= 4;
    }
}

static void put_seed(u8 x, u8 y) { put_seed_of(x, y, R->seed); }

static const char * const rush_starter_name[5] = {
    "CLAW SWORD", "TAIL SPIKE", "FEATHERBARB", "BUBBLEBOLT", "STINGER",
};

// `text` into w cells at (x, y) of the build screen, padded with spaces.
static void put_padded(u8 x, u8 y, const char *text, u8 w) {
    char row[20];
    u8 n = 0;
    while (*text) row[n++] = *text++;
    while (n < w) row[n++] = ' ';
    row[n] = 0;
    rush_build_text(x, y, row);
}

// ---- build screen options (#1727) -----------------------------------------
//
// To add a row: a new OPT_* below, its label, and its case in opt_value() and
// opt_step(). The panel scrolls once there are more than RUSH_OPT_VISIBLE.
#define OPT_HERO  0u
#define OPT_BOSS  1u
#define OPT_MODE  2u
#define OPT_COUNT 3u

static const char * const opt_label[OPT_COUNT] = { "HERO", "BOSS", "MODE" };

// The row's value, at most RUSH_OPT_VALUE capitals, digits or spaces.
static const char *opt_value(u8 opt) {
    if (opt == OPT_HERO) return R->picked ? rush_class_name[R->hero] : "RANDOM";
    if (opt == OPT_BOSS)
        return short_name(R->first);
    return class_select_easy_mode ? "EASY" : "NORMAL";
}

static u8 cycled(u8 v, u8 n, u8 pressed) {
    if (pressed & J_LEFT) return v ? (u8)(v - 1u) : (u8)(n - 1u);
    return (u8)(v + 1u) >= n ? 0u : (u8)(v + 1u);
}

// LEFT or RIGHT on a row. Returns 1 when the hero has to be dealt again.
static u8 opt_step(u8 opt, u8 pressed) {
    if (opt == OPT_BOSS) {
        R->first = cycled(R->first, RUSH_BOSSES, pressed);
        return 0;
    }
    if (opt == OPT_HERO) {
        // RANDOM, then each hero on offer. A named hero stays through
        // rerolls and tags the run; RANDOM unlocks and untags (#1734).
        u8 at = cycled(R->picked ? (u8)(R->hero + 1u) : 0u,
            (u8)(R->heroes + 1u), pressed);
        R->picked = at != 0;
        if (at) R->hero = (u8)(at - 1u);
    } else class_select_easy_mode ^= 1u;
    return 1;
}

static u8 opt_changed(void) {
    return R->picked || R->first || class_select_easy_mode;
}

// The rows, and the lines that depend on them: the title, the seed or gift
// count, and the hint.
static void render_options(void) {
    char row[RUSH_OPT_LABEL + RUSH_OPT_VALUE + 1u];
    u8 i, n, opt;
    const char *s;
    opt = R->cursor < RUSH_OPT_VISIBLE ? 0u
        : (u8)(R->cursor - (RUSH_OPT_VISIBLE - 1u));
    for (i = 0; i < RUSH_OPT_VISIBLE && opt < OPT_COUNT; ++i, ++opt) {
        for (n = 0; n < sizeof(row); ++n) row[n] = ' ';
        for (n = 0, s = opt_label[opt]; *s; ) row[n++] = *s++;
        for (n = RUSH_OPT_LABEL, s = opt_value(opt); *s; ) row[n++] = *s++;
        rush_build_option(i, row, opt == R->cursor);
    }
    if (R->first) {
        n = (u8)(R->first + 1u);
        put_padded(3, 0, n > 9u ? "PRACTICE 10 10" : "PRACTICE  0 10", 14);
        if (n <= 9u) { gotoxy(13, 0); text_digit(n); }
        gotoxy(14, 0); text_write("/");
        put_padded(RUSH_BUILD_NOTE_X, RUSH_BUILD_NOTE_Y,
            R->first > 1u ? "0 GIFTS ADDED" : "0 GIFT ADDED", 13);
        gotoxy(RUSH_BUILD_NOTE_X, RUSH_BUILD_NOTE_Y); text_digit(R->first);
    } else {
        u32 v = R->seed;
        for (n = 0, s = "SEED "; *s; ) row[n++] = *s++;
        for (; n < 13u; ++n) {
            i = (u8)(v >> 28);
            row[n] = (char)(i < 10u ? '0' + i : 'A' + i - 10u);
            v <<= 4;
        }
        row[n] = 0;
        rush_build_text(RUSH_BUILD_NOTE_X, RUSH_BUILD_NOTE_Y, row);
        put_padded(3, 0, "  BOSS  RUSH", 14);
    }
    put_padded(1, RUSH_BUILD_HINT_Y,
        opt_changed() ? "A FIGHT  B RESET" : "A FIGHT  B BACK", 18);
}

// The dealt hero and kit. rush_build.c draws the stats, icons and portrait;
// this writes the names, which live in this bank.
static void render_hero(void) {
    char name[9];
    u8 kit[RUSH_KIT_ROWS];
    u8 k, n = 2, w = player.starter_weapon;
    const char *s = rush_class_name[rush_hero()];
    for (k = 1; k < RUSH_KIT_ROWS; ++k) kit[k] = RUSH_KIT_NONE;
    if (w == RUSH_IDX_FLAIL) kit[0] = RUSH_ID_FLAIL;
    else if (w == RUSH_IDX_SPEAR) kit[0] = RUSH_ID_SPEAR;
    else kit[0] = player.class_id < 5 ? player.class_id : 0;
    for (k = KEY_ITEM_FIRST; k < KEY_ITEM_FIRST + KEY_ITEM_COUNT; ++k)
        if (PLAYER_HAS_KEY(k)) kit[1] = k;
    for (k = 0; k < INVENTORY_SLOTS && n < RUSH_KIT_ROWS; ++k)
        if (player.inventory[k] != 0xFF) kit[n++] = player.inventory[k];
    rush_build_hero(kit);
    // The page comes up with the plain name on the panel; a reroll may have
    // to put it back.
    if (seed_brings_echo()) put_padded(2, 6, "KIT AND ECHO", 12);
    else if (!palette_veil) put_padded(2, 6, "STARTING KIT", 12);
    for (k = 0; s[k]; ++k) {}
    n = (u8)(4u - (k >> 1));                 // centred in its eight cells
    for (k = 0; k < 8u; ++k) name[k] = ' ';
    name[8] = 0;
    while (*s) name[n++] = *s++;
    rush_build_text(RUSH_BUILD_NAME_X, RUSH_BUILD_NAME_Y, name);
    for (k = 0; k < RUSH_KIT_ROWS; ++k)
        put_padded(RUSH_BUILD_KIT_X, (u8)(RUSH_BUILD_KIT_Y + k),
            kit[k] == RUSH_KIT_NONE ? "" : kit[k] < 5u ? rush_starter_name[kit[k]]
                : card_for(kit[k])->name, 14);
}

static void render_reveal(void) {
    rush_build_dress();
    render_hero();
    render_options();
}

// A new hero, mode or seed, with the page up. The grants load the hero's art
// and colours, and paint HUD colours into the BG slots the page uses: park
// the sprites first, and lock the slots.
static void redeal(void) {
    rush_gift_hide();
    wait_vbl_done();
    palette_bg_lock = 0xFFu;
    deal();
    palette_bg_lock = 0;
    render_hero();
}

// Gift cards: framed rows with a 16x16 icon on the left (game/rush_gift.c).
// The lit card is the cursor; moving it only recolours (rush_gift_select).
static void render_cards(void) {
    u8 i;
    for (i = 0; i < 3; ++i) {
        const rush_card_t *c = card_for(R->offer[i]);
        u8 top = RUSH_CARD_TOP(i);
        gotoxy(RUSH_CARD_TEXT_X, (u8)(top + 1u));
        text_write(c->name);
        gotoxy(RUSH_CARD_TEXT_X, (u8)(top + 2u));
        text_write(c->what);
    }
}

static void render_intermission(void) {
    u16 t = R->split[R->k - 1];
    if (R->first) {
        // Inside the title rule, which keeps columns 3 to 16 (#2008): 13 or
        // 14 cells, so a two-digit count fits too.
        gotoxy(R->k > 9u ? 3u : 4u, 0);
        text_write("PRACTICE "); text_u16(R->k); text_write("/10");
    } else {
        gotoxy(4, 0); text_u16(R->k); text_write(" OF 10 DOWN");
    }
    gotoxy(1, 1); text_write(rush_boss_name[R->k - 1]);
    gotoxy(t >= 600u ? 14u : 15u, 1); put_time(t);
    gotoxy(3, 2); text_write("CHOOSE A GIFT");
    render_cards();
    put_stats(16);
    gotoxy(1, 17); text_write("NEXT");
    gotoxy(7, 17); text_write(rush_boss_name[R->k]);
}

// After Hexa, once he is unlocked: who comes is not said.
static void render_solmar(void) {
    gotoxy(4, 0); text_write(R->first ? "PRACTICE" : "RUSH CLEARED");
    gotoxy(4, 7); text_write("NEXT  ? ? ?");
    gotoxy(1, 15); text_write("A      GO IN");
    gotoxy(1, 16); text_write("B      STOP HERE");
}

static void render_results(void) {
    u8 k;
    u16 total = 0;
    gotoxy(4, 0);
    if (R->first) text_write("PRACTICE");
    else text_write(R->failed ? "RUSH  FALLEN" : "RUSH CLEARED");
    for (k = 0; k < RUSH_BOSSES; ++k) {
        gotoxy(2, (u8)(2 + k));
        text_write(short_name(k));
        gotoxy(14, (u8)(2 + k));
        if (k < R->first) text_write("SKIP");
        else if (k < R->k) { put_split(R->split[k]); total = (u16)(total + R->split[k]); }
        else if (k == R->k && R->failed) text_write("DIED");
        else text_write("--");
    }
    if (R->solmar == RUSH_SOLMAR_WON) total = (u16)(total + R->solmar_split);
    gotoxy(1, 13); text_write("TIME"); gotoxy(7, 13); put_time(total);
    gotoxy(1, 14); text_write("SCORE"); gotoxy(7, 14); text_u16(run_state.score);
    put_seed(1, 16);
    gotoxy(1, 15); text_write(rush_class_name[rush_hero()]);
    if (R->picked) text_write(" PICKED");
    if (RUN_IS_EASY()) text_write(" EASY");
    gotoxy(1, 17); text_write("START"); gotoxy(8, 17); text_write("TITLE");
    // Not the console: its last cell scrolls the page up a row.
    if (R->rolls) put_padded(14, 17, "REROLL", 6);
    if (seed_brings_echo()) put_padded(15, 16, "ECHO", 4);
}

// His line, set into the ladder's bottom edge, only when he came; after the
// frame, which draws that edge.
static void render_solmar_line(void) {
    gotoxy(2, 12); text_write("SOLMAR");
    gotoxy(14, 12);
    if (R->solmar == RUSH_SOLMAR_WON) put_split(R->solmar_split);
    else text_write("FELL");
}

static void enter_body(void) {
    // Behind the palette veil, not DISPLAY_OFF: font_init() and cls() turn
    // the LCD back on, and a CGB drops palette writes made while it draws a
    // line, so the pages came up in the last screen's colours (#1708).
    OBJ_HIDE();
    lcd_veil_up();
    VBK_REG = 0;
    HIDE_WIN;
    palette_bg_load(0, rush_palette);
    palette_bg_load(7, rush_palette);
    lcd_veil_font_min();        // clears the tile map too
    if (R->page == RUSH_PAGE_REVEAL) render_reveal();
    else if (R->page == RUSH_PAGE_SOLMAR) {
        rush_gift_hide();               // the arena's hero and spoils
        render_solmar();
    }
    else if (R->page == RUSH_PAGE_INTERMISSION) {
        recheck_offers();
        render_intermission();
    } else {
        render_results();
        music_play_gameover();
    }
    // The build screen colours every cell itself, before its text.
    if (R->page != RUSH_PAGE_REVEAL) palette_bg_fill_attrs(0);
    if (R->page == RUSH_PAGE_INTERMISSION) rush_gift_dress_cards(R->offer, R->cursor);
    else if (R->page == RUSH_PAGE_RESULTS) {
        rush_gift_dress_results(R->k, R->failed, R->first);
        if (R->solmar) {
            rush_gift_dress_solmar(R->solmar == RUSH_SOLMAR_WON);
            render_solmar_line();
        }
    }
    SHOW_BKG;
    lcd_veil_down_sprites();
}

void rush_exit(void) { rush_gift_hide(); }

static screen_id_t tick_body(u8 pressed) {
    if (R->page == RUSH_PAGE_REVEAL) {
        if (pressed & (J_UP | J_DOWN)) {
            if (pressed & J_UP) R->cursor = R->cursor ? (u8)(R->cursor - 1u) : OPT_COUNT - 1u;
            else if (++R->cursor >= OPT_COUNT) R->cursor = 0;
            sfx_play_cue(SFX_CUE_CURSOR);
            render_options();
            return SCREEN_SELF;
        }
        if (pressed & (J_LEFT | J_RIGHT)) {
            if (opt_step(R->cursor, pressed)) redeal();
            sfx_play_cue(SFX_CUE_CURSOR);
            render_options();
            return SCREEN_SELF;
        }
        if (pressed & J_SELECT) {
            // A new seed: a new kit, and on RANDOM a new hero. Tagged REROLL.
            new_seed();
            if (R->rolls != 0xFFu) R->rolls++;
            redeal();
            sfx_play_cue(SFX_CUE_CONFIRM);
            render_options();
            return SCREEN_SELF;
        }
        if (pressed & J_B) {
            u8 again;
            // B undoes the options first; with none changed it leaves (#1749).
            if (!opt_changed()) {
                sfx_play_cue(SFX_CUE_CANCEL);
                rush_state = RUSH_OFF;
                return SCREEN_TITLE;
            }
            again = R->picked || class_select_easy_mode;
            R->picked = R->first = class_select_easy_mode = 0;
            if (again) redeal();
            sfx_play_cue(SFX_CUE_CANCEL);
            render_options();
            return SCREEN_SELF;
        }
        if (pressed & (J_A | J_START)) {
            sfx_play_cue(SFX_CUE_CONFIRM);
            R->fight_start = run_state.run_timer;
            if (R->first) return practice_start();
            room_stage_seen = 0xFF;
            return SCREEN_ROOM;
        }
    } else if (R->page == RUSH_PAGE_INTERMISSION) {
        if (pressed & J_UP) {
            R->cursor = R->cursor ? (u8)(R->cursor - 1) : 2u;
            rush_gift_select(R->cursor); sfx_play(SFX_DOOR);
        } else if (pressed & J_DOWN) {
            R->cursor = (R->cursor < 2u) ? (u8)(R->cursor + 1) : 0u;
            rush_gift_select(R->cursor); sfx_play(SFX_DOOR);
        } else if (pressed & J_A) {
            grant(R->offer[R->cursor]);
            sfx_play(SFX_HEART);
            R->fight_start = run_state.run_timer;
            return next_fight();
        }
    } else if (R->page == RUSH_PAGE_SOLMAR) {
        if (pressed & (J_START | J_A)) {
            // The eleventh fight: his arena, the rush's hero and gear, equal hearts.
            sfx_play_cue(SFX_CUE_CONFIRM);
            R->solmar = RUSH_SOLMAR_LOST;          // until he falls
            R->fight_start = run_state.run_timer;
            run_state.victory = run_state.pending_unseal = run_state.world_mode = 0;
            room_stage_seen = 0xFF;
            duel_on = duel_rush = 1;
            return SCREEN_ROOM;
        }
        if (pressed & J_B) {
            sfx_play_cue(SFX_CUE_CANCEL);
            R->page = RUSH_PAGE_RESULTS;
            enter_body();
        }
    } else if (pressed & (J_START | J_A)) {
        rush_state = RUSH_OFF;
        return SCREEN_TITLE;
    }
    return SCREEN_SELF;
}

void rush_draw(void) {}

screen_id_t rush_start_from_title(void) BANKED {
    rush_sav_t s;
    screen_id_t r;
    R = &s;
    r = start_body();
    rush_store();
    return r;
}

void rush_on_run_init(void) BANKED {
    rush_sav_t s;
    rush_load(&s);
    run_init_body();
    rush_store();
}

void rush_on_boss_down(void) BANKED {
    rush_sav_t s;
    rush_load(&s);
    boss_down_body();
    rush_store();
}

screen_id_t rush_after_solmar(u8 won) BANKED {
    rush_sav_t s;
    rush_load(&s);
    if (won) {
        R->solmar = RUSH_SOLMAR_WON;
        R->solmar_split = (u16)(duel_fell_at - R->fight_start);
        R->k = RUSH_BOSSES + 1u;
        note_record_again(1);
    }
    R->page = RUSH_PAGE_RESULTS;
    rush_store();
    return SCREEN_BOSS;
}

screen_id_t rush_on_death(void) BANKED {
    rush_sav_t s;
    screen_id_t r;
    rush_load(&s);
    r = death_body();
    rush_store();
    return r;
}

void rush_enter(void) {
    rush_sav_t s;
    rush_load(&s);
    enter_body();
    rush_store();
}

screen_id_t rush_tick(u8 keys, u8 pressed) {
    rush_sav_t s;
    screen_id_t r;
    keys;
    if (!pressed) return SCREEN_SELF;
    rush_load(&s);
    r = tick_body(pressed);
    rush_store();
    return r;
}
