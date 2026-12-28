#pragma bank 69   /* pinned: banks 1-63 are full or nearly so (#1899) */
// The Rift Index's gear (#1925). See index_gear.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/companion.h"
#include "game/index_gear.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/run_state.h"
#include "game/warp_plan.h"
#include "render/lcd_veil.h"
#include "render/page_panel.h"
#include "render/page_words.h"
#include "render/palette.h"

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

static void carry(u8 id) {
    u8 i;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] == 0xFF) { player.inventory[i] = id; return; }
}

void index_gear_grant(u8 cleared) BANKED {
    u8 n, k;
    page_due = 0;
    if (!cleared) return;
    if (cleared > 8u) cleared = 8;
    rs = run_state.run_seed ^ 0x1D3E9EA2UL;
    if (!rs) rs = 1;

    n = cleared > 3u ? 3u : cleared;
    for (k = 0; k < n; ++k) player.waygear_owned |= (u8)(1u << k);
    // The Pack's Gear page opens on the last, as waygear_grant leaves it. The
    // high nibble stays set: every B tool below shows as NEW.
    player.waygear_equipped = (u8)((player.waygear_equipped & 0xF0u) | (u8)(n - 1u));

    // Two stages in five had a tool on the counter.
    k = (u8)((u8)(cleared << 1) + roll(5));
    for (n = 0; k >= 5u; k = (u8)(k - 5u)) ++n;
    k = roll(KEY_ITEM_COUNT);
    for (; n; --n) {
        while (PLAYER_HAS_KEY(KEY_ITEM_FIRST + k)) k = (u8)((k + 1u) & 3u);
        player.waygear_owned |= KEY_ITEM_BIT(KEY_ITEM_FIRST + k);
        k = roll(KEY_ITEM_COUNT);
    }
    for (n = (u8)((u8)(cleared + roll(4)) >> 2); n; --n) {
        k = roll(RELICS);
        while (carried(relics[k])) k = k == RELICS - 1u ? 0u : (u8)(k + 1u);
        carry(relics[k]);
    }
    for (n = (u8)(1u + ((u8)(cleared + roll(4)) >> 2)); n; --n) carry(charges[roll(5)]);
    // The Road Echo, who follows, shoots and helps: rarer than any item. Drawn
    // last, so the gear above does not move. He is found once a run, in a
    // hidden cache; that cache now has its other prize (companion_discover).
    if (roll(64) < (u8)(cleared + (u8)(cleared << 1)))
        run_state.companion_cooldown = COMPANION_DISCOVERED_BIT;
    projectile_sync_player_relics();
    page_due = 1;
}

// ------------------------------------------------------------ the page

static const char *relic_name(u8 id) {
    switch (id) {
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
    u8 i, k, n;
    lcd_veil_up();
    HIDE_WIN;
    lcd_veil_font_min();
    cls();
    page_frame(PAGE_PAL_GOLD);
    page_palettes();
    palette_bg_load(0, text_pal);
    for (i = 1; i < 18u; ++i) page_paint(0, i, 20, 0);
    page_centred(3, 0, "RIFT GEAR");
    page_panel(0, 2, 19, 14, PAGE_PAL_PURPLE);
    row_y = 3;
    line((player.waygear_owned & 4u) ? "GLOVE RAFT HOOK"
        : (player.waygear_owned & 2u) ? "GLOVE AND RAFT" : "TITAN GLOVE");
    page_paint(1, 3, 18, PAGE_PAL_PURPLE_GOLD);
    for (i = KEY_ITEM_FIRST; i < KEY_ITEM_FIRST + KEY_ITEM_COUNT; ++i)
        if (PLAYER_HAS_KEY(i)) line(relic_name(i));
    for (i = 0; i < RELICS; ++i) if (carried(relics[i])) line(relic_name(relics[i]));
    for (i = ITEM_ID_RIFT_BOMB; i <= ITEM_ID_MIRROR_SHARD; ++i) {
        n = 0;
        for (k = 0; k < INVENTORY_SLOTS; ++k) if (player.inventory[k] == i) ++n;
        if (!n) continue;
        line(relic_name(i));
        if (n > 1u) {
            u8 t[2];
            t[0] = PAGE_FONT('X');
            t[1] = PAGE_FONT((u8)('0' + n));
            page_tiles(16, (u8)(row_y - 1u), 2, t);
        }
    }
    if (companion_discovered()) {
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
        warp_plan_ensure();
        page_t = PAGE_DEAF;
    }
    if (page_t < PAGE_FRAMES
        && !(page_t > PAGE_DEAF && (pressed & (J_A | J_B | J_START)))) return 1;
    page_due = 0;
    return 0;
}
