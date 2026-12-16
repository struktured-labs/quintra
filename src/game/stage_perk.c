#pragma bank 49
// Bank 49, not 35 (#1371 hazard stack): room_collision.c's trap-tile edits
// left bank 35 under its 256-byte floor. Every export here is BANKED and its
// strings are read only while this bank is mapped (text_write is home-bank).
// Banks 1-31 are full; new files live in bank 32 and up (33 is full too).
//
// Farfold stage relics (#256). See stage_perk.h and the spec
// docs/superpowers/specs/2026-11-27-stage-perk-items.md (Option A).
// Every string here is drawn from this bank with the NONBANKED text
// writers, so no string pointer crosses a bank switch.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/stage_perk.h"
#include "game/status.h"
#include "audio/sfx.h"
#include "game/room.h"
#include "render/hud.h"
#include "render/text.h"
#include "render/tiles.h"

static const char * const perk_names[STAGE_PERK_LIVE] = {
    "PRISM SHARD", "BLOOM SEED", "CINDER SPUR",
    "STILL HEART", "MIRE GLAND", "GLOAM THREAD",
    "SUN CENSER", "RED TITHE", "RIFT CORE"
};
static const char * const perk_line_a[STAGE_PERK_LIVE] = {
    "CLEAR A ROOM FOR", "CLEAR AT HALF HP", "^2DASH RECOVERS FAST",
    "^2WILL CHARGES", "^3B^0 SPELL RETURNS", "^3OATH^0 RETURNS",
    "^2SURGE^0 AND CAPSULES", "FOES DROP HEARTS", "^3OATH^0 ARTS COST"
};
static const char * const perk_line_b[STAGE_PERK_LIVE] = {
    "^2+2 MP^0 INSTEAD OF 1", "^2HEALS HALF A HEART", "^2LONGER DASH GUARD",
    "^2A QUARTER FASTER", "^2A QUARTER SOONER", "^2A THIRD SOONER",
    "^2LAST A QUARTER MORE", "^2MORE OFTEN", "^2NO MP"
};
// Existing item glyphs (spec open question 5: no new tiles yet).
static const u8 perk_sprites[STAGE_PERK_LIVE] = {
    SPR_ITEM_MIRROR_SHARD, SPR_ITEM_IRON_HEART, SPR_ITEM_SPEED_RING,
    SPR_ITEM_WARD_CHARM, SPR_ITEM_FLASK, SPR_ITEM_ECHO_CHIME,
    SPR_ITEM_SURGE, SPR_ITEM_BLOOD_SIGIL, SPR_ITEM_ASCEND
};

static u8 owned_count(void) {
    u16 bits = run_state.stage_perks;
    u8 n = 0, s;
    for (s = 0; s < 9; ++s, bits >>= 1)
        if (bits & 1) n++;
    return n;
}

// Tier I at 3 relics, II at 6, III at 9 (spec §3.2).
static u8 tier_of(u8 n) {
    return n >= 9 ? 3 : n >= 6 ? 2 : n >= 3 ? 1 : 0;
}

u8 stage_perk_attuned(void) BANKED {
    return tier_of(owned_count()) >= 2;
}

u8 stage_perk_crowned(void) BANKED {
    return owned_count() >= 9;
}

u8 stage_perk_crown_revive(void) BANKED {
    u8 hi = (u8)(run_state.stage_perks >> 8);
    if (owned_count() < 9 || (hi & STAGE_PERK_CROWN_SPENT_HI)) return 0;
    run_state.stage_perks |= (u16)STAGE_PERK_CROWN_SPENT_HI << 8;
    player.hp = (u8)((player.hp_max + 1) >> 1);
    player.iframes = 120;
    hud_redraw_hp();
    room_shake(2, 18);
    fx_spawn(SPR_SURGE_ORB, 0x06, (i16)player.x + 4, (i16)player.y - 8, 32);
    sfx_play(SFX_CLEAR);
    return 1;
}

void stage_perk_spawn_cache(u8 roll) BANKED {
    u8 stage = (u8)(run_state.bosses_beaten % 9);
    u8 idx;
    // The post-win descent revisits stages 1-9: a relic already owned would
    // pay nothing, so those caches keep the class stat relic.
    if (stage < STAGE_PERK_LIVE && run_state.bosses_beaten < BOSSES_TO_WIN
        && !STAGE_PERK_HAS(stage)) {
        idx = pickup_spawn_farfold_relic((u8)(STAGE_PERK_TOPIC + stage),
            FIX8(216), FIX8(208));
        if (idx != 0xFF) entities[idx].sprite_tile = perk_sprites[stage];
    } else {
        pickup_spawn_farfold_relic(pickup_farfold_relic_for_class(roll),
            FIX8(216), FIX8(208));
    }
}

u8 stage_perk_claim(u8 topic) BANKED {
    u8 before = tier_of(owned_count());
    u8 s = (u8)(topic - STAGE_PERK_TOPIC);
    if (s < 9) run_state.stage_perks |= (u16)(1u << s);
    return tier_of(owned_count()) > before;
}

void stage_perk_room_clear(void) BANKED {
    if (player.mp < player.mp_max) {
        player.mp++;
        if (STAGE_PERK_HAS(STAGE_PERK_PRISM) && player.mp < player.mp_max)
            player.mp++;
        hud_redraw_mp();
    }
    if (STAGE_PERK_HAS(STAGE_PERK_BLOOM) && player.hp
        && player.hp < player.hp_max
        && (u8)(player.hp << 1) <= player.hp_max
        && !STATUS_PLAYER_HEALING_BLOCKED()) {
        // Silent: the clear's own unlock/clear cue owns this frame.
        player.hp++;
        hud_redraw_hp();
    }
}

extern u8 room_dash_cd;

void stage_perk_dash_start(void) BANKED {
    u8 ifr = STAGE_PERK_DASH_IFRAMES();
    room_dash_cd = STAGE_PERK_DASH_CD();
    if (player.iframes < ifr) player.iframes = ifr;
}

void stage_perk_compass(u8 cache_cell, u8 cache_done) BANKED {
    if (cache_done || cache_cell == 0xFF) return;
    if (tier_of(owned_count()) >= 1)
        run_state_reveal_dungeon_cell(cache_cell);
}

void stage_perk_write_name(u8 topic) BANKED {
    u8 s = (u8)(topic - STAGE_PERK_TOPIC);
    text_write(s < STAGE_PERK_LIVE ? perk_names[s] : "FARFOLD RELIC");
}

// dialog.c's line writer, local so the strings stay in this bank: '^n'
// switches the accent palette for the following cells.
static void perk_line(u8 row, const char *text) {
    u8 col = 1;
    u8 accent = 0;
    gotoxy(col, row);
    while (*text && col < 20) {
        if (*text == '^' && text[1] >= '0' && text[1] <= '4') {
            accent = (u8)(text[1] - '0');
            text += 2;
        } else {
            text_putc(*text++);
            VBK_REG = 1;
            set_tiles(col++, row, 1, 1, (u8 *)0x9800, &accent);
            VBK_REG = 0;
        }
    }
}

void stage_perk_dialog(u8 topic) BANKED {
    u8 s = (u8)(topic - STAGE_PERK_TOPIC);
    u8 n = owned_count();
    perk_line(5, "^2FARFOLD RELIC");
    gotoxy(16, 5); text_putc((char)('0' + n));
    text_putc('/'); text_putc('9');
    if (s < STAGE_PERK_LIVE) {
        perk_line(7, perk_line_a[s]);
        perk_line(9, perk_line_b[s]);
    }
    if (n == 3) perk_line(11, "^1SEEKER^0 TIER WOKEN");
    else if (n == 6) perk_line(11, "^1ATTUNED^0 WARD GROWS");
    else if (n == 9) perk_line(11, "^1CROWNED^0 ONE REVIVE");
}

u8 stage_perk_sprite(u8 topic) BANKED {
    u8 s = (u8)(topic - STAGE_PERK_TOPIC);
    return s < STAGE_PERK_LIVE ? perk_sprites[s] : SPR_ITEM_POWER_STONE;
}

void stage_perk_pack_rows(void) BANKED {
    // One row: the tier woken so far names it ("FARFOLD" before any), then
    // a digit per live stage's relic, "ATTUNED 123456". The label is padded
    // to eight cells so the digits never move, and nine digits will still
    // end at column 17 (column 19 would scroll the console).
    u16 bits = run_state.stage_perks;
    u8 s, tier = tier_of(owned_count());
    gotoxy(1, 17);
    if (tier == 0) text_write("FARFOLD ");
    else if (tier == 1) text_write("SEEKER  ");
    else if (tier == 2) text_write("ATTUNED ");
    else text_write("CROWNED ");
    for (s = 0; s < STAGE_PERK_LIVE; ++s, bits >>= 1)
        text_putc((bits & 1) ? (char)('1' + s) : '-');
}
