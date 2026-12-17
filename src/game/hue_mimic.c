#pragma bank 40
/* Hue Mimic: the colour clock, the hit rule and its room placement.
   docs/superpowers/specs/2026-12-14-hue-mimic.md

   Movement and attack are the shared odd-body Behavior (Figure8 +
   Shockwave, enemy_odd.c). This file only decides what colour the body
   wears and whether a hit lands:

   - Every 60-120 frames it takes a new colour, never the one it had.
     Choices: the hero's starting colour (open) and three decoys from OBJ
     palettes every dungeon room already holds (0 bone, 3 blue, 4 red,
     5 gold, 7 green). Decoys never look like the hero's starting colour
     nor like the armour colour the hero wears now.
   - After two decoys in a row the next colour is the open one, so the
     longest wait is about six seconds.
   - Open, the body draws with OBJ 1, and OBJ 1 is loaded with the hero's
     tier-0 palette for that window: hero and mimic wear the same colour.
     Closing puts the earned tier back.
   - It never opens during its attack tell, and it does not start an attack
     while open.
   - One per room. The clock uses its own generator, so the run's RNG
     stream is the same with or without a mimic in the room. */

#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_rush.h"
#include "game/dungeon_director.h"
#include "game/enemy_def.h"
#include "game/enemy_odd.h"
#include "game/entity.h"
#include "game/hue_mimic.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/rare_enemy.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/odd_art.h"
#include "content.h"

BANKREF(hue_mimic_tick)

#define PHASE e->ai_data[2]
#define CD    e->ai_data[5]
#define HUE_NONE 0xFE           /* no colour yet */
#define REFUSE_GAP 60           /* frames between "can't" sounds */

u8 hue_slot = 0xFF;
u8 hue_colour;
u8 hue_timer;
u8 hue_obj1_dirty;
static u8 hue_misses;
static u8 hue_refuse_cd;
static u16 hue_rng;

/* Per hero, decoys in order of preference (OBJ palette slots). The first
   three that do not match the worn armour tier are used. Each list leaves
   out the room colours that sit close to that hero's starting colour:
   Wolfkin tan / gold, Sauran green / green, Corvin violet / blue,
   Picsean blue / blue and green, Vespine amber / gold. */
static const u8 hue_prefs[5][4] = {
    { 3, 4, 7, 0 },   /* Wolfkin: blue, red, green, bone */
    { 3, 0, 4, 5 },   /* Sauran:  blue, bone, red, gold */
    { 0, 5, 7, 4 },   /* Corvin:  bone, gold, green, red */
    { 0, 4, 5, 7 },   /* Picsean: bone, red, gold, green */
    { 3, 0, 4, 7 },   /* Vespine: blue, bone, red, green */
};
/* Armour tier 1 is blue, 2 red, 3 pearl: the room colour each resembles. */
static const u8 tier_lookalike[4] = { 0xFF, 3, 4, 0 };

static u8 hue_rand(void) {
    hue_rng = (u16)(hue_rng * 25173u + 13849u);
    return (u8)(hue_rng >> 8);
}

static u8 alive_mimic(u8 i) {
    entity_t *e = &entities[i];
    return (e->flags & EF_ACTIVE) && e->type == ENT_ENEMY && e->hp
        && e->ai_data[0] == ENEMY_HUE_MIMIC;
}

static u8 decoys(u8 *out) {
    u8 c = player.class_id < 5 ? player.class_id : 0;
    u8 t = room_appearance_tier < 4 ? room_appearance_tier : 3;
    u8 i, n = 0;
    for (i = 0; i < 4 && n < 3; ++i)
        if (hue_prefs[c][i] != tier_lookalike[t]) out[n++] = hue_prefs[c][i];
    return n;
}

/* `tell` = the attack telegraph is running: no opening now. */
static u8 next_colour(u8 tell) {
    u8 d[3], opts[4], n, m = 0, i;
    n = decoys(d);
    if (!tell && hue_colour != HUE_OPEN_SLOT && hue_misses >= 2)
        return HUE_OPEN_SLOT;
    if (!tell && hue_colour != HUE_OPEN_SLOT) opts[m++] = HUE_OPEN_SLOT;
    for (i = 0; i < n; ++i)
        if (d[i] != hue_colour) opts[m++] = d[i];
    return opts[rng_mod8(hue_rand(), m)];
}

static void hero_colour_back(void) {
    if (!hue_obj1_dirty) return;
    hue_obj1_dirty = 0;
    /* A gear-tier blink owns OBJ 1 and settles it itself. */
    if (!room_gear_flash_ticks) room_hero_palette_tier(room_appearance_tier);
}

/* Rising glass chime on pulse 1, about a tenth of a second. The player's
   shot zap shares the channel and can cut its tail. */
static void hue_chime(void) {
    if (sfx_melody_locked()) return;
    sfx_will_active = 0;
    sfx_claim_channels(8, 0);
    NR10_REG = 0x36;            /* sweep up, 3 x 7.8 ms, shift 6 */
    NR11_REG = 0x00;            /* 12.5% duty: thin, glassy */
    NR12_REG = 0x91;            /* volume 9, fading */
    NR13_REG = (u8)(1900u & 0xFF);
    NR14_REG = (u8)(0x80 | (1900u >> 8));
}

static void set_colour(u8 c) {
    u8 was_open = hue_colour == HUE_OPEN_SLOT;
    hue_colour = c;
    hue_timer = (u8)(60 + rng_mod8(hue_rand(), 61));
    if (c == HUE_OPEN_SLOT) {
        hue_misses = 0;
        if (!room_gear_flash_ticks) {
            room_hero_palette_tier(0);
            hue_obj1_dirty = 1;
        }
        hue_chime();
    } else {
        hue_misses++;
        if (was_open) hero_colour_back();
    }
}

void hue_mimic_tick(entity_t *e, u8 period) BANKED {
    u8 slot = (u8)(e - entities);
    if (hue_slot != slot) {
        if (hue_slot < MAX_ENTITIES && alive_mimic(hue_slot)) {
            /* A second mimic stays a plain, hittable body (one per room). */
            e->sprite_tile = ODD_SLOT_B;
            e->palette = (u8)(3 | ODD_BODY_BANK);
            return;
        }
        hero_colour_back();
        hue_slot = slot;
        hue_rng = (u16)(run_state.room_counter
            ^ ((u16)run_state.run_seed << 3) ^ slot);
        hue_colour = HUE_NONE;
        hue_misses = 1;
        hue_refuse_cd = 0;
        set_colour(next_colour(1));      /* it starts closed */
    }
    if (hue_refuse_cd) hue_refuse_cd--;
    if (hue_timer) hue_timer--;
    if (!hue_timer) set_colour(next_colour(PHASE == 1));
    /* Open: hold the attack clock short of its period. */
    if (hue_colour == HUE_OPEN_SLOT && period > 2 && CD > (u8)(period - 2))
        CD = (u8)(period - 2);
    e->sprite_tile = (u8)(ODD_SLOT_B + (hue_colour == HUE_OPEN_SLOT ? 4 : 0));
    e->palette = (u8)(hue_colour | ODD_BODY_BANK);
}

u8 hue_mimic_reject(u8 shot_idx, u8 enemy_idx) BANKED {
    entity_t *s = &entities[shot_idx];
    if (enemy_idx != hue_slot || hue_colour == HUE_OPEN_SLOT) return 0;
    fx_spawn(SPR_FX_IMPACT, 0, FIX8_TO_INT(s->x), FIX8_TO_INT(s->y), 5);
    if (!hue_refuse_cd) {
        sfx_play(SFX_REFUSE);
        hue_refuse_cd = REFUSE_GAP;
    }
    return 1;
}

void hue_mimic_watch(void) BANKED {
    if (hue_slot < MAX_ENTITIES && alive_mimic(hue_slot)) return;
    hero_colour_back();
    hue_slot = 0xFF;
}

/* Ordinary stage-pool bodies only: no specialist, champion, hunt target,
   alpha, elite or rare body becomes a mimic. */
static u8 convertible(u8 i) {
    entity_t *e = &entities[i];
    u8 id = e->ai_data[0];
    return id < ENEMY_RIFT_CANTOR && id != ENEMY_STONE_SENTINEL
        && !(e->flags & (EF_ELITE | EF_ALPHA | EF_RARE))
        && i != room_encounter_target;
}

void hue_mimic_room_enter(void) BANKED {
    u8 i, n = 0, pick = 0xFF, stage = run_state.bosses_beaten;
    entity_t *e;
    hue_slot = 0xFF;
    hue_colour = 0;
    hue_timer = 0;
    hue_obj1_dirty = 0;      /* room load reloads OBJ 1 */
    /* Slot B belongs to the late mini-bosses and the Hexa limbs in their
       own rooms, so its art loads only where a mimic is placed. */
    odd_slot_b_wanted = 0;
    while (stage >= N_STAGES) stage -= N_STAGES;
    if (stage < 4 || run_state.world_mode || rush_active
        || procgen_current_room_is_boss || run_state_is_boss_room()
        || run_state_is_miniboss() || run_state_is_shop()
        || RUN_ROOM_IS_TOWN(run_state.room_counter)
        || room_puzzle_kind != PUZZLE_NONE
        || room_encounter_kind == ENCOUNTER_HUNT) return;
    /* About one room in four, fixed per run and room. */
    if ((u8)((u8)(run_state.room_counter * 7u) + (u8)run_state.run_seed) & 3)
        return;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->ai_data[0] == ENEMY_HUE_MIMIC) return;
        n++;
        if (pick == 0xFF && convertible(i)) pick = i;
    }
    if (n < 2 || pick == 0xFF) return;
    {
        enemy_def_t was, def;
        u8 hp_bonus, dmg_bonus;
        e = &entities[pick];
        enemy_load_def(e->ai_data[0], &was);
        enemy_load_def(ENEMY_HUE_MIMIC, &def);
        /* Keep the stage's HP/damage bonuses, as become_themed does. */
        hp_bonus = e->hp > was.stats.hp ? (u8)(e->hp - was.stats.hp) : 0;
        dmg_bonus = e->damage > was.stats.damage
            ? (u8)(e->damage - was.stats.damage) : 0;
        for (i = 1; i < 8; ++i) e->ai_data[i] = 0;
        e->ai_data[0] = ENEMY_HUE_MIMIC;
        e->sprite_tile = def.sprite_set;
        e->palette = (u8)(def.palette | ODD_BODY_BANK);
        e->hp = (u8)(def.stats.hp + hp_bonus);
        e->damage = (u8)(def.stats.damage + dmg_bonus);
        e->hitbox = (u8)0xDD;
        e->state = 0;
        odd_slot_b_wanted = 1;
        odd_art_load_slot_b();
    }
}
