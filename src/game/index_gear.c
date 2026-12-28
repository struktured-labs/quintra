#pragma bank 69   /* pinned: banks 1-63 are full or nearly so (#1899) */
// The Rift Index's gear (#1925). See index_gear.h.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/companion.h"
#include "game/index_gear.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/run_state.h"
#include "game/warp_plan.h"
#include "game/warp_rift.h"
#include "game/room.h"
#include "input/input.h"
#include "audio/audio.h"
#include "render/hud.h"
#include "render/obj_band.h"
#include "render/lcd_veil.h"
#include "render/page_panel.h"
#include "render/page_words.h"
#include "render/palette.h"

extern u8 shake_timer;

#define PAGE_FRAMES 480u         // then the run starts by itself
#define PAGE_DEAF    20u         // class select's own A is not this page's

#define RELICS 6u
static const u8 relics[RELICS] = {
    ITEM_ID_PHOENIX_THREAD, ITEM_ID_ECHO_PRISM, ITEM_ID_RICOCHET_RUNE,
    ITEM_ID_THORN_CROWN, ITEM_ID_WAR_DRUM, ITEM_ID_MOON_FLASK,
};
// Mirror Shard, the rarest, one in five.
static const u8 charges[5] = {
    ITEM_ID_RIFT_BOMB, ITEM_ID_RIFT_BOMB, ITEM_ID_ECHO_CHIME,
    ITEM_ID_ECHO_CHIME, ITEM_ID_MIRROR_SHARD,
};

static u32 rs;
static u8 page_due;              // 1 to draw, 2 up
static u16 page_t;

static u8 roll(u8 n) {
    u8 r;
    rs ^= rs << 13;
    rs ^= rs >> 17;
    rs ^= rs << 5;
    r = (u8)(rs >> 8);
    while (r >= n) r = (u8)(r - n);
    return r;
}

static u8 carried(u8 id) {
    u8 i;
    for (i = 0; i < INVENTORY_SLOTS; ++i) if (player.inventory[i] == id) return 1;
    return 0;
}

// What this page tells of: everything an Index run starts with, or only what a
// rift ahead gave (#1926).
#define GOT 12u
#define GOT_ECHO 0x80u           // in got_way
static u8 got[GOT], got_n, got_way;

static void tell(u8 id) {
    if (got_n < GOT) got[got_n++] = id;
}

static u8 told(u8 id) {
    u8 i, n = 0;
    for (i = 0; i < got_n; ++i) if (got[i] == id) ++n;
    return n;
}

#define FULL_PACK_COINS 8u

static void carry(u8 id) {
    u8 i;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] == 0xFF) { player.inventory[i] = id; tell(id); return; }
    player.coins += FULL_PACK_COINS;
}

// n B tools the hero does not own yet.
static void give_tools(u8 n) {
    u8 k = roll(KEY_ITEM_COUNT), left = KEY_ITEM_COUNT, i;
    for (i = 0; i < KEY_ITEM_COUNT; ++i) if (PLAYER_HAS_KEY(KEY_ITEM_FIRST + i)) --left;
    for (; n; --n) {
        if (left) {
            --left;
            while (PLAYER_HAS_KEY(KEY_ITEM_FIRST + k)) k = (u8)((k + 1u) & 3u);
            player.waygear_owned |= KEY_ITEM_BIT(KEY_ITEM_FIRST + k);
            tell(KEY_ITEM_FIRST + k);
        }
        k = roll(KEY_ITEM_COUNT);
    }
}

// n of the merchants' relics, none twice.
static void give_relics(u8 n) {
    u8 k, i;
    for (; n; --n) {
        k = roll(RELICS);
        for (i = 0; i < RELICS && carried(relics[k]); ++i) k = k == RELICS - 1u ? 0u : (u8)(k + 1u);
        if (i < RELICS) carry(relics[k]);
    }
}

static u8 fifths(u8 v) {
    u8 n = 0;
    for (; v >= 5u; v = (u8)(v - 5u)) ++n;
    return n;
}

void index_gear_grant(u8 cleared) BANKED {
    u8 n, k;
    page_due = got_n = 0;
    if (!cleared) return;
    if (cleared > 8u) cleared = 8;
    rs = run_state.run_seed ^ 0x1D3E9EA2UL;
    if (!rs) rs = 1;

    n = cleared > 3u ? 3u : cleared;
    for (k = 0; k < n; ++k) player.waygear_owned |= (u8)(1u << k);
    // The Pack's Gear page opens on the last, as waygear_grant leaves it. The
    // high nibble stays set: every B tool below shows as NEW.
    got_way = player.waygear_owned & 7u;
    player.waygear_equipped = (u8)((player.waygear_equipped & 0xF0u) | (u8)(n - 1u));

    // Two stages in five had a tool on the counter.
    give_tools(fifths((u8)((u8)(cleared << 1) + roll(5))));
    give_relics((u8)((u8)(cleared + roll(4)) >> 2));
    for (n = (u8)(1u + ((u8)(cleared + roll(4)) >> 2)); n; --n) carry(charges[roll(5)]);
    // The Road Echo, who follows, shoots and helps: rarer than any item. Drawn
    // last, so the gear above does not move. He is found once a run, in a
    // hidden cache; that cache now has its other prize (companion_discover).
    if (roll(64) < (u8)(cleared + (u8)(cleared << 1)))
    {
        run_state.companion_cooldown = COMPANION_DISCOVERED_BIT;
        got_way |= GOT_ECHO;
    }
    projectile_sync_player_relics();
    page_due = 1;
}

// A rift ahead (#1926): what the skipped stages `from`..`to` - 1 would have given.
// The bosses' part is run_init.c's, stage by stage; the rest is rolled as above
// for those stages alone. No score: nobody was beaten.
static void warp_gear_grant(u8 from, u8 to) {
    static const u8 rewards[3] = {
        ITEM_ID_POWER_STONE, ITEM_ID_SWIFT_FANG, ITEM_ID_BLOOD_SIGIL,
    };
    u8 i, k, n;
    got_n = got_way = 0;
    for (i = from; i < to; ++i) run_state.rift_sigils |= (u16)1u << i;
    // After a way back some of them have paid already.
    if (from < run_state.warp.paid) from = run_state.warp.paid;
    if (from >= to) return;
    n = (u8)(to - from);
    rs = run_state.run_seed ^ 0x47454152UL ^ from;
    if (!rs) rs = 1;
    for (i = from, k = from; k >= 3u; k = (u8)(k - 3u)) ;
    for (; i < to; ++i) {
        if (i == 4u || i == 7u) {
            player.hp_max = (u8)(player.hp_max + 2 > HP_CAP ? HP_CAP : player.hp_max + 2);
            player.hp = (u8)(player.hp + 2 > player.hp_max ? player.hp_max : player.hp + 2);
        }
        carry(rewards[k]);
        if (player.atk < 15) player.atk++;
        if (k == 1u && player.spd < PLAYER_SPD_MAX) player.spd++;
        k = k == 2u ? 0u : (u8)(k + 1u);
        player.coins += 8u;
    }
    for (k = 0; k < 3u; ++k)
        if (k < to && !(player.waygear_owned & (u8)(1u << k))) got_way |= (u8)(1u << k);
    player.waygear_owned |= got_way;
    give_tools(fifths((u8)((u8)(n << 1) + roll(5))));
    give_relics((u8)((u8)(n + roll(4)) >> 2));
    for (i = (u8)((u8)(n + roll(4)) >> 2); i; --i) carry(charges[roll(5)]);
    k = roll(64);
    if (!companion_discovered() && k < (u8)(n + (u8)(n << 1))) {
        run_state.companion_cooldown = COMPANION_DISCOVERED_BIT;
        got_way |= GOT_ECHO;
    }
    projectile_sync_player_relics();
}

// ------------------------------------------------------------ the page

static const char *relic_name(u8 id) {
    switch (id) {
        case ITEM_ID_POWER_STONE:    return "POWER STONE";
        case ITEM_ID_SWIFT_FANG:     return "SWIFT FANG";
        case ITEM_ID_BLOOD_SIGIL:    return "BLOOD SIGIL";
        case ITEM_ID_PHOENIX_THREAD: return "PHOENIX";
        case ITEM_ID_ECHO_PRISM:     return "ECHO PRISM";
        case ITEM_ID_RICOCHET_RUNE:  return "RICOCHET";
        case ITEM_ID_THORN_CROWN:    return "THORN CROWN";
        case ITEM_ID_WAR_DRUM:       return "WAR DRUM";
        case ITEM_ID_MOON_FLASK:     return "MOON FLASK";
        case ITEM_ID_RIFT_BOMB:      return "RIFT BOMB";
        case ITEM_ID_ECHO_CHIME:     return "ECHO CHIME";
        case ITEM_ID_MIRROR_SHARD:   return "MIRROR SHARD";
        case ITEM_ID_BOOMERANG:      return "BOOMERANG";
        case ITEM_ID_HOOKSHOT:       return "HOOKSHOT";
        case ITEM_ID_MORNINGSTAR:    return "MORNINGSTAR";
        default:                     return "BOMB BAG";
    }
}

static u8 row_y;

static void line(const char *text) {
    page_centred(1, row_y, text);
    ++row_y;
}

static void page_draw(void) {
    static const u16 text_pal[4] = {
        PAGE_NAVY, BGR555(7, 4, 13), BGR555(12, 9, 20), BGR555(28, 27, 31)
    };
    u8 i, n;
    lcd_veil_up();
    HIDE_WIN;
    lcd_veil_font_min();
    cls();
    page_paint(0, 0, 20, 0);     // from a room (#1926), its walls and doors
    page_frame(PAGE_PAL_GOLD);
    page_palettes();
    palette_bg_load(0, text_pal);
    for (i = 1; i < 18u; ++i) page_paint(0, i, 20, 0);
    page_centred(3, 0, "RIFT GEAR");
    page_panel(0, 2, 19, 14, PAGE_PAL_PURPLE);
    row_y = 3;
    i = got_way & 7u;
    if (i) {
        page_paint(1, 3, 18, PAGE_PAL_PURPLE_GOLD);
        line(i == 7u ? "GLOVE RAFT HOOK" : i == 6u ? "RAFT AND HOOK" : i == 4u ? "RIFT HOOK"
            : i == 2u ? "TIDE RAFT" : i == 3u ? "GLOVE AND RAFT" : "TITAN GLOVE");
    }
    for (i = 0; i < 3u; ++i) {
        static const u8 boss[3] = {
            ITEM_ID_POWER_STONE, ITEM_ID_SWIFT_FANG, ITEM_ID_BLOOD_SIGIL,
        };
        if (told(boss[i])) line(relic_name(boss[i]));
    }
    for (i = KEY_ITEM_FIRST; i < KEY_ITEM_FIRST + KEY_ITEM_COUNT; ++i)
        if (told(i)) line(relic_name(i));
    for (i = 0; i < RELICS; ++i) if (told(relics[i])) line(relic_name(relics[i]));
    for (i = ITEM_ID_RIFT_BOMB; i <= ITEM_ID_MIRROR_SHARD; ++i) {
        n = told(i);
        if (!n) continue;
        line(relic_name(i));
        if (n > 1u) {
            u8 t[2];
            t[0] = PAGE_FONT('X');
            t[1] = PAGE_FONT((u8)('0' + n));
            page_tiles(16, (u8)(row_y - 1u), 2, t);
        }
    }
    if (got_way & GOT_ECHO) {
        i = companion_active_kind();
        page_paint(1, row_y, 18, PAGE_PAL_PURPLE_GOLD);
        line(i == COMPANION_HEARTH ? "WITH HEARTH ECHO"
            : i == COMPANION_AETHER ? "WITH AETHER ECHO" : "WITH WAY ECHO");
    }
    page_centred(0, 16, "START OPENS THE PACK");
    page_centred(0, 17, "A ENTER");
    page_paint(0, 16, 5, PAGE_PAL_GOLD);
    page_paint(6, 17, 1, PAGE_PAL_GOLD);
    SHOW_BKG;
    lcd_veil_down();
}

u8 index_gear_tick(u8 pressed) BANKED {
    if (!page_due) return 0;
    if (page_due == 1u) {
        page_draw();
        page_due = 2;
        page_t = 0;
        return 1;
    }
    ++page_t;
    // #1926: with the page up, not at the dungeon's door.
    // A press meanwhile counts as soon as it is done.
    if (page_t == 1u && warp_zones_on) {
        if (warp_plan_gate()) { page_due = 0; return 0; }   // tapped meanwhile
        page_t = PAGE_DEAF;
    }
    if (page_t < PAGE_FRAMES
        && !(page_t > PAGE_DEAF && (pressed & (J_A | J_B | J_START)))) return 1;
    page_due = 0;
    return 0;
}

// Through a rift ahead (warp_rift.c): out of this dungeon and to the entrance of
// `to`. The page stays up while the caller builds the room behind it, so only
// the dungeon's own card follows, as at a Riftwild gate.
void warp_travel(u8 to) BANKED {
    warp_gear_grant(run_state.bosses_beaten, to);
    run_state.bosses_beaten = to;
    run_state_begin_dungeon();
    run_state.room_counter = (u8)(run_state_stage_start(to) + run_state_dungeon_entry_cell());
    run_state_reveal_dungeon_cell(run_state_dungeon_entry_cell());
    warp_rift.x = 0;
    OBJ_HIDE();
    hud_hide();
    shake_timer = 0;
    SCX_REG = 0;
    SCY_REG = 0;
    if (!got_n && !got_way) return;      // nothing new to show
    page_due = 1;
    do {
        wait_vbl_done();
        input_poll();
        audio_tick();
    } while (index_gear_tick(input_pressed));
}
