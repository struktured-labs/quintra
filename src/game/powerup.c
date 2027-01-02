#pragma bank 20

// Pinned to bank 20: banks 1..19 sit at their 256-byte floors and autobank
// would otherwise land this file in bank 2.
// Temporary power-ups, Phases 1-4: framework + all Carmelo-list power-ups.
// Combat copies, roulette, shrines and Wingmates live in powerup_extra.c
// (bank 29) so this file stays inside bank 20's remaining room.
// See docs/superpowers/specs/2026-11-16-temporary-powerups.md.

#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/hero_clones.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/stage_perk.h"
#include "game/powerup.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/will.h"
#include "game/oath_arts.h"
#include "render/hud.h"
#include "render/text.h"
#include "render/tiles.h"
#include "content.h"
#include "game/stat_curve.h"

void status_effect(u8 kind, u8 palette, i16 x, i16 y) BANKED;

u8 powerup_id;
u8 powerup_ticks;
u8 powerup_aegis_hits;
u8 powerup_drop_cool;
static u16 powerup_drop_at;
void powerup_note_drop(void) BANKED {
    powerup_drop_cool = (u8)(DROP_COOL_SECONDS * 15u / 2u);
    // run_timer sticks at 0 before the first second; store 1 so
    // pu_cool_blocked does not treat this as "no drop yet".
    powerup_drop_at = run_state.run_timer ? run_state.run_timer : 1;
}
static u8 pu_last_drop;     // the last Capsule face monsters paid (#1744)
u8 powerup_world_live;
u8 powerup_test_cmd;
static u8 powerup_clock;
static u8 powerup_aux;
static u8 powerup_flags;
static u8 powerup_last_mp;
#define PF_BOSS_CLIPPED 0x01
#define PF_CURSE_WARNED 0x02

// Normal durations in beats (8 frames).
static const u8 pu_duration[POWERUP_COUNT] = {
    0, 90, 112, 90, 180, 75, 75, 90, 150, 160  // clones: 21 s, Easy 27 s
};
// #2087: Formation (the triple shot) 180 beats, 24 s (was 90, 12 s).
// Colossus / mini-boss rooms clip (never extend) on entry.
static const u8 pu_boss_duration[POWERUP_COUNT] = {
    0, 60, 75, 90, 75, 45, 45, 60, 90, 90     // Formation 10 s (#2087: was 8)
};
static const u8 pu_tile[POWERUP_COUNT] = {
    0, SPR_ITEM_WARD_CHARM, SPR_ITEM_MANA_GEM, SPR_HEART,
    SPR_FX_SWING, SPR_SURGE_ORB, SPR_FX_SPEAR, SPR_ITEM_BLAST_SEED,
    SPR_FX_IMPACT, SPR_HERO_CLONES_ICON
};
// OBJ palettes per the spec colour table.
static const u8 pu_pal[POWERUP_COUNT] = {
    0, 0x01, 0x06, 0x07, 0x02, 0x05, 0x04, 0x04, 0x01, 0x01
};
static const u8 pu_name[POWERUP_COUNT] = {
    0, NW_AEGIS, NW_LIMIT, NW_MEND,
    NW_FORM, NW_HALO, NW_REACH, NW_ASST, NW_WINGS, NW_CLONES
};
static const u8 pu_effect[POWERUP_COUNT] = {
    0, NW_BLOCK3, NW_FREEMP, NW_REGEN,
    NW_COPIES, NW_RING8, NW_AREA4, NW_BLOOM, NW_MATES, NW_HUNT
};
static const u8 pu_hud_icon[POWERUP_COUNT] = {
    0, HUD_OFFER_VITAL, HUD_OFFER_RUNE, HUD_OFFER_HEAL,
    HUD_OFFER_WEAPON, HUD_OFFER_SURGE, HUD_OFFER_FORGE, HUD_OFFER_RELIC,
    HUD_OFFER_CHART, HUD_OFFER_VAMP
};

void powerup_reset(void) BANKED {
    powerup_id = POWERUP_NONE;
    powerup_ticks = 0;
    powerup_aegis_hits = 0;
    powerup_clock = 0;
    powerup_aux = 0;
    powerup_flags = 0;
    // The capsule-drop cooldown is run time: a new run or a loaded
    // suspend must not inherit the previous run's last-drop stamp (it
    // leaked across attract demos and back-to-back runs).
    powerup_drop_cool = 0;
    powerup_drop_at = 0;
    pu_last_drop = 0;
    powerup_helpers_on_end();
    hero_clones_n = 0;
}

static u8 pu_blocked_room(void) {
    return (procgen_current_room_is_boss || run_state_is_boss_room()
        || run_state_is_miniboss() || run_state_is_shop()
        || run_state_room_is_town(run_state.room_counter)) ? 1 : 0;
}


static u8 pu_cool_blocked(void) {
    if (!powerup_drop_at) return 0;
    // DROP_COOL_SECONDS of run time since the last Capsule or Roulette.
    if ((u16)(run_state.run_timer - powerup_drop_at) < DROP_COOL_SECONDS)
        return 1;
    powerup_drop_at = 0;
    powerup_drop_cool = 0;
    return 0;
}

static u8 pu_live_capsule(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_PICKUP
            && (entities[i].ai_data[0] == PICKUP_POWERUP
                || entities[i].ai_data[0] == PICKUP_ROULETTE))
            return 1;
    return 0;
}

u8 powerup_spawn(u8 id, fix8_t x, fix8_t y) BANKED {
    u8 idx;
    if (id == POWERUP_NONE || id >= POWERUP_COUNT) return 0xFF;
    idx = pickup_spawn(PICKUP_POWERUP, x, y);
    if (idx != 0xFF) {
        entity_t *e = &entities[idx];
        e->ai_data[1] = id;
        e->sprite_tile = pu_tile[id];
        e->palette = pu_pal[id];
        e->hitbox = 0x88;
        e->state_timer = 255;   // lingers like a relic (~4 s)
        powerup_note_drop();
    }
    return idx;
}

// Common 45 / uncommon 45 / rare 10, rolled when the Capsule spawns. It was
// 70 / 25 / 5, so most Capsules were one of the same three (#1744).
// Formation takes more of the uncommon band (#2087, stat_curve.h).
static u8 pu_roll_id(void) {
    u8 r = rng_percent();
    if (r < 45) return (u8)(POWERUP_AEGIS + rng_range(3));
    if (r < 90) {
        // #2087: the band's first FORMATION_CAPSULE_PCT is Formation. The
        // face byte is drawn either way, so the run's stream does not move.
        u8 f = rng_range(4);
        return (u8)(POWERUP_FORMATION
            + ((r < 45 + FORMATION_CAPSULE_PCT) ? 0 : f));
    }
    // Clones (#1743) share the rare band with Wingmates.
    return r < 95 ? POWERUP_WINGMATES : POWERUP_CLONES;
}

// A monster never pays the same Capsule twice running: the next face stands
// in. No extra RNG byte, so the run's stream does not move.
static void pu_drop_capsule(u8 id, fix8_t x, fix8_t y) {
    if (id == pu_last_drop && ++id >= POWERUP_COUNT) id = POWERUP_AEGIS;
    pu_last_drop = id;
    powerup_spawn(id, x, y);
}

static void powerup_roll_capsule(fix8_t x, fix8_t y) {
    if (pu_blocked_room() || pu_cool_blocked() || pu_live_capsule()) return;
    pu_drop_capsule(pu_roll_id(), x, y);
}

static void powerup_roll_roulette_drop(fix8_t x, fix8_t y) {
    if (pu_blocked_room() || pu_cool_blocked() || pu_live_capsule()) return;
    powerup_spawn_roulette(x, y, 0);
}

// RNG-driven enemy-death drop (moved here from pickup_wildcard.c).
// Bands in stat_curve.h; #1744 moved most of the Surge (Haste) band to
// Capsules and Roulettes.
void pickup_roll_drop(fix8_t x, fix8_t y) BANKED {
    u8 r = rng_next_u8();
    if (RUN_IS_EASY()) {
        if (r < 72) pickup_spawn(PICKUP_HEART_HALF, x, y);
        else if (r < 179) pickup_spawn(PICKUP_COIN_1, x, y);
        else if (r < 179 + STAT_ORB_DROP_EASY)
            pickup_spawn_item(pickup_roll_stat_relic(), x, y);
        else if (r < DROP_SURGE_END_EASY) pickup_spawn_surge(x, y);
        else if (r < DROP_WILDCARD_END_EASY) pickup_spawn_wildcard(x, y);
        else if (r < DROP_CAPSULE_END_EASY) powerup_roll_capsule(x, y);
        else if (r < DROP_ROULETTE_END_EASY)
            powerup_roll_roulette_drop(x, y);
        // Red Tithe (#256): 13/256 of the nothing band is a half-heart.
        // Red Tithe keeps Easy's old 227..239 slice (13/256).
        else if (r >= 227 && r < 240 && STAGE_PERK_HAS(STAGE_PERK_TITHE))
            pickup_spawn(PICKUP_HEART_HALF, x, y);
    } else {
        // Bands from stat_curve.h (#1268). Normal pays no stat relic for an
        // ordinary kill: stat relics come from secrets, Colossi and shops,
        // and the freed band is the nothing band.
        if (r < DROP_HEART_END) pickup_spawn(PICKUP_HEART_HALF, x, y);
        else if (r < DROP_COIN_END) pickup_spawn(PICKUP_COIN_1, x, y);
        else if (r < DROP_ORB_END) pickup_spawn_item(pickup_roll_stat_relic(), x, y);
        else if (r < DROP_SURGE_END) pickup_spawn_surge(x, y);
        else if (r < DROP_WILDCARD_END) pickup_spawn_wildcard(x, y);
        else if (r < DROP_CAPSULE_END) powerup_roll_capsule(x, y);
        else if (r < DROP_ROULETTE_END) powerup_roll_roulette_drop(x, y);
        // Red Tithe (#256) keeps its 187..199 slice of the nothing band.
        else if (r >= 187 && r < 200 && STAGE_PERK_HAS(STAGE_PERK_TITHE))
            pickup_spawn(PICKUP_HEART_HALF, x, y);
    }
}

void powerup_try_spawn_capsule(u8 id, fix8_t x, fix8_t y) BANKED {
    if (pu_blocked_room() || pu_cool_blocked() || pu_live_capsule()) return;
    pu_drop_capsule(id, x, y);
}

static u8 pu_base_duration(u8 id) {
    u16 d = (procgen_current_room_is_boss || run_state_is_miniboss())
        ? pu_boss_duration[id] : pu_duration[id];
    if (RUN_IS_EASY()) d += d >> 2;
    // Sun Censer (#256). Formation's 180 on Easy with it is 281: hold 255.
    if (STAGE_PERK_HAS(STAGE_PERK_SUN)) d += d >> 2;
    return (d > 255) ? 255 : (u8)d;
}

static void pu_announce(u8 id) {
    hud_show_word(pu_name[id]);
    hud_show_word(pu_effect[id]);
}

void powerup_collect(u8 id) BANKED {
    u8 base;
    if (id == POWERUP_NONE || id >= POWERUP_COUNT) return;
    base = pu_base_duration(id);
    if (powerup_id == id) {
        // Same power-up again: refresh plus 25%, capped at 1.5x. The cap can
        // pass a byte (Wingmates on Easy, Clones): hold it at 255 beats.
        u8 cap = base > 170 ? 255 : (u8)(base + (base >> 1));
        u16 t = (u16)(powerup_ticks > base ? powerup_ticks : base)
            + (u16)(base >> 2);
        powerup_ticks = (t > cap) ? cap : (u8)t;
    } else {
        powerup_helpers_on_end();
        hero_clones_end();
        powerup_id = id;
        powerup_ticks = base;
        powerup_aux = 0;
        powerup_aegis_hits = 0;
    }
    powerup_flags = (procgen_current_room_is_boss || run_state_is_miniboss())
        ? PF_BOSS_CLIPPED : 0;
    if (id == POWERUP_AEGIS) {
        powerup_aegis_hits = (procgen_current_room_is_boss
            || run_state_is_miniboss())
            ? POWERUP_AEGIS_BOSS_HITS : POWERUP_AEGIS_HITS;
    } else if (id == POWERUP_LIMITLESS) {
        // mp_max == 1 would make this bump look like a full meter and
        // re-arm Spirit Convergence. Leave a true empty bar empty then.
        if (player.mp_max > 1 && player.mp == 0) {
            player.mp = 1;
            hud_redraw_mp();
        }
        powerup_last_mp = player.mp;
        if (!player.will_level && !STATUS_PLAYER_MUTED()) {
            player.will_level = 1;
            player.will_charge = 0;
        }
    }
    powerup_helpers_on_collect(id);
    if (id == POWERUP_CLONES) hero_clones_begin();
    powerup_ceremony(pu_tile[id], pu_pal[id]);
    pu_announce(id);
}

static void pu_end(void) {
    u8 id = powerup_id;
    powerup_id = POWERUP_NONE;
    powerup_ticks = 0;
    powerup_aegis_hits = 0;
    powerup_aux = 0;
    powerup_helpers_on_end();
    hero_clones_end();
    if (id < POWERUP_COUNT && id) {
        hud_show_word(pu_name[id]);
        hud_show_word(NW_ENDED);
    }
    hud_powerup_release();
}

static u8 pu_free_slots(void) {
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (!(entities[i].flags & EF_ACTIVE)) n++;
    return n;
}

void powerup_tick(void) BANKED {
    u8 id = powerup_id;
    if (id == POWERUP_NONE || id >= POWERUP_COUNT) { powerup_reset(); return; }
    if (procgen_current_room_is_boss || run_state_is_miniboss()) {
        if (!(powerup_flags & PF_BOSS_CLIPPED)) {
            powerup_flags |= PF_BOSS_CLIPPED;
            if (powerup_ticks > pu_boss_duration[id])
                powerup_ticks = pu_boss_duration[id];
            if (powerup_aegis_hits > POWERUP_AEGIS_BOSS_HITS)
                powerup_aegis_hits = POWERUP_AEGIS_BOSS_HITS;
        }
    } else powerup_flags &= (u8)~PF_BOSS_CLIPPED;

    powerup_clock++;
    if (id == POWERUP_LIMITLESS) {
        // Oath Arts cost OATH_MP_COST at their call site in room.c (bank 1
        // has no headroom), so refund that spend here on the same frame.
        // Convergence drains full MP and sets room_transform_ticks = 135,
        // which may decrement to 134 before this tick; any non-zero
        // transform timer means "do not refund" (full MP stays reserved).
        if (player.mp < powerup_last_mp
            && (u8)(powerup_last_mp - player.mp) <= OATH_MP_COST
            && !room_transform_ticks) {
            player.mp = powerup_last_mp;
            hud_redraw_mp();
        }
        powerup_last_mp = player.mp;
    }
    // Aegis: two ward shards orbit the hero (opposite corners, rotating),
    // faster and flickering on the last charge. Skips in a full field so
    // crowded-room spawn floors stay intact.
    if (id == POWERUP_AEGIS && powerup_aegis_hits
        && (powerup_clock & 3) == 0
        && (powerup_aegis_hits > 1 || (powerup_clock & 8))
        && pu_free_slots() > 6) {
        static const i8 ox[4] = { -12, 12, 12, -12 };
        static const i8 oy[4] = { -12, -12, 12, 12 };
        u8 ph = (u8)((powerup_clock >> 2) & 3);
        // 4-frame life, spawned every 4 frames: two live shards, not four.
        fx_spawn(SPR_SHIELD_AURA, 1, (i16)player.x + 4 + ox[ph],
            (i16)player.y + 4 + oy[ph], 4);
        fx_spawn(SPR_SHIELD_AURA, 1, (i16)player.x + 4 + ox[(u8)((ph + 2) & 3)],
            (i16)player.y + 4 + oy[(u8)((ph + 2) & 3)], 4);
    } else if (id == POWERUP_LIMITLESS && (powerup_clock & 31) == 0
        && pu_free_slots() > 6) {
        fx_spawn(SPR_FX_IMPACT, 0x06, (i16)player.x + 4,
            (i16)player.y - 10, 10);
    }
    powerup_helpers_tick();
    // The clones belong to the room they were called in: leaving it ends them.
    if (id == POWERUP_CLONES && !hero_clones_tick()) { pu_end(); return; }
    if (powerup_clock & 7) return;

    // ---- one beat ----
    if (powerup_ticks) powerup_ticks--;
    if (id == POWERUP_MEND) {
        u8 period = (procgen_current_room_is_boss || run_state_is_miniboss())
            ? 18 : 12;
        if (++powerup_aux >= period) {
            powerup_aux = 0;
            if (player.hp < player.hp_max) {
                if (STATUS_PLAYER_HEALING_BLOCKED()) {
                    if (!(powerup_flags & PF_CURSE_WARNED)) {
                        powerup_flags |= PF_CURSE_WARNED;
                        hud_show_healing_blocked();
                    }
                } else {
                    player.hp++;
                    hud_redraw_hp();
                    sfx_play(SFX_HEART);
                    status_effect(QSTATUS_REGEN, 7, (i16)player.x + 4,
                        (i16)player.y + 2);
                }
            }
        }
    } else if (id == POWERUP_LIMITLESS) {
        // Oath/Bomb costs are skipped at their call sites. Keep one MP
        // showing so an Oath stays castable after a Convergence drain.
        if (player.mp_max && player.mp == 0) {
            player.mp = 1;
            powerup_last_mp = 1;
            hud_redraw_mp();
        }
        // Will banks one MAX charge every two seconds when empty.
        if (++powerup_aux >= 16) {
            powerup_aux = 0;
            if (!player.will_level && !STATUS_PLAYER_MUTED()) {
                player.will_level = 1;
                player.will_charge = 0;
                sfx_play_will_bank();   // a stored tier like any other (#1901)
            }
        }
    }
    // Last three seconds: one soft tick per second.
    if (powerup_ticks && powerup_ticks <= 22
        && (powerup_ticks % 7) == 0) sfx_play(SFX_TICK);
    if (powerup_ticks == 0) pu_end();
}

u8 powerup_pack_line(void) BANKED {
    static const char *const names[POWERUP_COUNT] = {
        "", "AEGIS ", "LIMIT ", "MEND  ",
        "FORM  ", "HALO  ", "REACH ", "BLAST ", "WINGS ", "CLONE "
    };
    u8 secs;
    if (!powerup_id || powerup_id >= POWERUP_COUNT) return 0;
    text_write(names[powerup_id]);
    secs = (u8)(((u16)powerup_ticks * 8u + 59u) / 60u);
    text_u16(secs);
    text_write("S");
    return 1;
}

u8 powerup_pips_loaded;   // 0xFF: the Will bar has drawn over the tile
void powerup_hud(void) BANKED {
    u8 secs, hits;
    if (!powerup_id || powerup_id >= POWERUP_COUNT) return;
    secs = (u8)(((u16)powerup_ticks * 8u + 59u) / 60u);
    hits = powerup_id == POWERUP_AEGIS ? powerup_aegis_hits : 0xFF;
    if (hits != 0xFF) {
        // Window-only pip tile lives at HUD_AEGIS_PIPS; data stays here
        // so bank 8 (hud.c) does not drop under its 256-byte floor.
        static const u8 pips[4][16] = {
            {0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0},
            {0,0,0,0,0xC0,0xC0,0xC0,0xC0,0xC0,0xC0,0,0,0,0,0,0},
            {0,0,0,0,0xD8,0xD8,0xD8,0xD8,0xD8,0xD8,0,0,0,0,0,0},
            {0,0,0,0,0xDB,0xDB,0xDB,0xDB,0xDB,0xDB,0,0,0,0,0,0},
        };
        u8 n = hits > 3 ? 3 : hits;
        if (n != powerup_pips_loaded) {
            set_bkg_data(HUD_AEGIS_PIPS, 1, pips[n]);
            powerup_pips_loaded = n;
        }
    }
    hud_show_powerup(pu_hud_icon[powerup_id], secs, hits,
        (powerup_ticks <= 22 && (powerup_clock & 16)) ? 1 : 0);
}

u8 powerup_aegis_absorb(u8 hostile_idx) BANKED {
    entity_t *e;
    if (powerup_id != POWERUP_AEGIS || !powerup_aegis_hits
        || hostile_idx >= MAX_ENTITIES) return 0;
    e = &entities[hostile_idx];
    powerup_aegis_hits--;
    if (player.iframes < 30) player.iframes = 30;
    fx_spawn(SPR_SHIELD_AURA, 1, FIX8_TO_INT(e->x), FIX8_TO_INT(e->y), 12);
    if (e->type == ENT_PROJECTILE) entity_kill(hostile_idx);
    room_shake(1, 4);
    sfx_play(SFX_WEAK);
    if (!powerup_aegis_hits) pu_end();
    return 1;
}
