#pragma bank 3
#include <stddef.h>
#include "audio/sfx.h"
#include "game/bomber_burst.h"
#include "game/briar_crown.h"
#include "game/powerup.h"
#include "audio/boss_voice.h"
#include "render/large_boss.h"
#include "game/golem_huge.h"
#include "game/sun_golem.h"
#include "game/harkstone.h"
#include "game/frost_wyrm.h"

u8 large_boss_contact(const entity_t *boss) BANKED;
u8 large_boss_shot_hit(entity_t *shot, u8 i, u8 j) BANKED;
#include "core/rng.h"
#include "core/types.h"
#include "game/antidote.h"
#include "game/combat.h"
#include "game/claw_knock.h"
#include "game/hexa_boss.h"
#include "game/wolfkin_sword.h"
#include "game/enemy_def.h"
#include "content.h"
#include "game/enemy_ai.h"
#include "game/dungeon_director.h"
#include "game/puzzle_spawner.h"
#include "game/entity.h"
#include "game/enemy_new_ai.h"
#include "game/rare_enemy.h"
#include "game/boss_phase.h"
#include "game/mire_roots.h"
#include "game/bogheart.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/fight_relief.h"
#include "game/status.h"
#include "game/waygear.h"
#include "game/will.h"
#include "game/will_levels.h"
#include "game/wolfkin_wave.h"
#include "game/picsean_vortex.h"
#include "render/tiles.h"
#include "render/hud.h"
#include "content.h"
#include "game/enemy_def.h"
#include "game/combat_cut.h"
#include "game/bullet_kit.h"
#include "game/hue_mimic.h"
#include "game/boss_arena.h"
#include "game/hexa_fall.h"
#include "game/duskharrow.h"

u8 status_enemy_effective_poise(u8 idx, u8 poise) BANKED;
u8 status_enemy_hit_damage(u8 idx, u8 damage) BANKED;
u8 status_hostile_damage_taken(u8 idx) BANKED;

// Global hit-stop: freezes the room loop for a few frames on impact for weight.
u8 g_hitstop;

// Knock an enemy 3px along a bullet's travel direction, unless it's too poised
// (bosses, heavy enemies). Blocked by walls via enemy_try_step.
static void knockback_enemy(entity_t *e, i8 bvx, i8 bvy, u8 poise) {
    u8 n;
    if (poise >= 3) return;                 // heavy: immovable
    {
        i8 kx = (bvx > 0) ? 1 : (bvx < 0) ? -1 : 0;
        i8 ky = (bvy > 0) ? 1 : (bvy < 0) ? -1 : 0;
        for (n = 0; n < 3; ++n) enemy_try_step(e, kx, ky);
    }
}

static void score_add(u16 points) {
    u16 before = run_state.score;
    run_state.score = (u16)(before + points);
    if (run_state.score < before) run_state.score = 0xFFFF;
}

static u8 combat_has_relic(u8 item_id) {
    u8 k;
    for (k = 0; k < INVENTORY_SLOTS; ++k)
        if (player.inventory[k] == item_id) return 1;
    return 0;
}

static u8 shield_catches_projectile(const entity_t *e) {
    i16 dx = (i16)(FIX8_TO_INT(e->x) + 3) - (i16)(player.x + 8);
    i16 dy = (i16)(FIX8_TO_INT(e->y) + 3) - (i16)(player.y + 8);
    // The gear tier is cosmetic only (#254 ruling, 2026-12-10): the
    // shield's reach no longer grows with it.
    u8 radius = player.class_id == 3 ? 14 : 10;
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    return dx <= radius && dy <= radius;
}

static u8 splash_reaches_enemy(const entity_t *burst, const entity_t *enemy) {
    i16 dx = (FIX8_TO_INT(enemy->x) + 4)
        - (FIX8_TO_INT(burst->x) + 7);
    i16 dy = (FIX8_TO_INT(enemy->y) + 4)
        - (FIX8_TO_INT(burst->y) + 7);
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    return dx <= 18 && dy <= 18;
}

// A bullet-hell kill must leave room for its guaranteed rewards.  Retiring
// hostile shots at the death beat is both a readable clear signal and avoids
// a full 32-slot entity table letting explosion FX crowd out hearts/relics.
static void boss_clear_hostile_projectiles(void) {
    u8 k;
    for (k = 0; k < MAX_ENTITIES; ++k) {
        if ((entities[k].flags & EF_ACTIVE)
            && entities[k].type == ENT_PROJECTILE
            && !(entities[k].flags & EF_PLAYER_PROJ)) {
            entity_kill(k);
        }
    }
}

// Set when a piercing shot splits a Rift Ooze into a later slot. The
// prefiltered enemy list would miss that new body; the caller finishes
// the slot walk with the original pointer scan.
static u8 combat_tail_rescan;

u8 combat_defeat_enemy(u8 j, u8 i, u8 weak) BANKED {
    u8 eid=entities[j].ai_data[0];
    u8 boss_retired_for_rewards=0, shot_spent_for_split=0;
    sfx_play(SFX_DEATH);
    if (entities[j].ai_data[0] == ENEMY_STONE_SENTINEL
        && (entities[j].ai_data[3] & 1))
        boss_voice(entities[j].ai_data[2], BOSS_VOICE_DEATH);
    if (weak) {
        fx_spawn(SPR_FX_IMPACT, 3,
                 FIX8_TO_INT(entities[j].x) + 4,
                 FIX8_TO_INT(entities[j].y) + 4, 10);
    }
    // #544: a whirlwind kill keeps the turn going (claw_knock.c).
    if (g_hitstop < 2 && !(i < MAX_ENTITIES && claw_is_whirlwind(&entities[i])))
        g_hitstop = 2;
    {
        if (eid < N_ENEMIES && !PUZZLE_SPAWNED(&entities[j])) {
            // Endless descent pays double
            enemy_def_t edef;
            u16 pts;
            enemy_load_def(eid, &edef);
            pts = edef.stats.score;
            if (run_state.bosses_beaten >= BOSSES_TO_WIN) pts = (u16)(pts << 1);
            score_add(pts);
        }
        run_state_record_enemy_kill(j);
        will_levels_on_kill(j);
        if (eid == ENEMY_STAGE_REAPER) {
            run_state.dungeon_puzzles |= RUN_REAPER_CLEARED_BIT;
            run_state.powerup_shrines |= RUN_REAPER_RUN_BIT;
        }
        // Vampiric Sigil (item id 29): slow dungeon sustain.
        // Multiple copies keep their stat boosts but do not
        // multiply the heal, avoiding runaway immortality.
        if (!PUZZLE_SPAWNED(&entities[j])
            && !STATUS_PLAYER_HEALING_BLOCKED()
            && (run_state_enemies_killed_total() % 5) == 0
            && player.hp < player.hp_max) {
            u8 vi;
            for (vi = 0; vi < INVENTORY_SLOTS; ++vi) {
                if (player.inventory[vi] == 29) {
                    player.hp++;
                    hud_redraw_hp();
                    sfx_play(SFX_HEART);
                    break;
                }
            }
        }
        // War Drum turns the same five-kill cadence into a
        // class-shaped resource swing: every champion gets
        // B back immediately, while restored MP feeds the
        // separate A+B/Oath magic ladder.
        if ((run_state_enemies_killed_total() % 5) == 0
            && combat_has_relic(ITEM_ID_WAR_DRUM)) {
            player.active_charge = 0;
            if (player.mp < player.mp_max) {
                player.mp++;
                hud_redraw_mp();
            }
            sfx_play(SFX_CLEAR);
        }
        // Enemy id 1 is used by BOTH the large stage boss
        // (giant flag ai_data[3]=1) and the room-3 mini-boss.
        // Only the GIANT advances the stage — a mini-boss kill
        // must not skip the stage boss (bug: it used to).
        if (eid == ENEMY_STONE_SENTINEL && entities[j].ai_data[3]) {
            fix8_t boss_x = entities[j].x;
            fix8_t boss_y = entities[j].y;
            i16 bx = FIX8_TO_INT(entities[j].x) + 12;
            i16 by = FIX8_TO_INT(entities[j].y) + 12;
            g_hitstop = 8;   // boss kill: big freeze
            room_shake(2, 26);   // the colossus hits the floor
            run_state.bosses_beaten++;
            // Campaign order is also the Oath unlock table:
            // this victory grants a permanent new active verb
            // for the current run, selectable in the Pack.
            // Every defeated arena opens before its reward or
            // ending screen. The final boss used to jump
            // straight to Victory with every threshold still
            // sealed, trapping endless descent in the arena.
            run_state.pending_unseal = 1;
            if (run_state.bosses_beaten >= BOSSES_TO_WIN) {
                run_state.victory = 1;
            }
            // The giant and its bullets release their slots
            // before effects. Rewards therefore remain real
            // pickups even in a completely saturated fight.
            // #1575: Bogheart dries into its husk (its roots first).
            if (entities[j].ai_data[2] == 4) { mire_roots_clear(); bog_fall(); }
            // #1445: Harkstone cracks into its wreck where it stood.
            else if (entities[j].ai_data[2] == HARK_SKIN) harkstone_fall();
            // #1505: the Frost Wyrm shatters into its ice-block wreck.
            else if (entities[j].ai_data[2] == WYRM_SKIN) wyrm_fall();
            // #1467: Briar Crown wilts into its wreck where it fell.
            else if (entities[j].ai_data[2] == BRIAR_SKIN) briar_fall(j);
            // #1300: Hexa Dragmar's heads break before the card.
            else if (hexa_boss_active && j == hexa_core_entity) hexa_fall_start();
            // #1582: Duskharrow leaves its robe and scythe where it fell.
            else if (entities[j].ai_data[2] == DUSK_SKIN) dusk_fall(j);
            // #1583: the Sun Golem's temple goes quiet (grid, idols, pillars).
            else if (entities[j].ai_data[2] == GOLEM_SKIN) sun_fall();
            entity_kill(j);
            boss_retired_for_rewards = 1;
            boss_link_active = boss_link_pending = 0;
            hud_show_boss_link(3);
            boss_clear_hostile_projectiles();
            // A stage clear is the run's deliberate recovery
            // beat. Grant one visible heart immediately so a
            // player who won the fight at low health enters
            // the next procedurally dangerous room with a
            // buffer, while the two physical heart drops
            // below still reward careful positioning and can
            // be saved at full health. This is sustain, not
            // a boss-fight heal: it happens only after the
            // colossus and its bullet storm are gone.
            if (!STATUS_PLAYER_HEALING_BLOCKED()
                && player.hp < player.hp_max) {
                if (player.hp <= (u8)(player.hp_max - 2))
                    player.hp = (u8)(player.hp + 2);
                else
                    player.hp = player.hp_max;
                hud_redraw_hp();
                sfx_play(SFX_HEART);
            }
            // Hearts, coins and the class relic (a heart container only in
            // a Boss Rush, #1276), spawned in bank 13 to keep bank 3 over
            // its floor.
            pickup_boss_spoils(boss_x, boss_y);
            // Death explosion: staggered ring of impact FX.
            // These are allowed to drop if a later effect
            // burst fills the table; the rewards are not.
            fx_spawn(SPR_FX_IMPACT, 2, bx - 10, by - 10, 14);
            fx_spawn(SPR_FX_IMPACT, 2, bx + 10, by - 10, 18);
            fx_spawn(SPR_FX_IMPACT, 2, bx - 10, by + 10, 22);
            fx_spawn(SPR_FX_IMPACT, 2, bx + 10, by + 10, 26);
            fx_spawn(SPR_FX_IMPACT, 2, bx,      by,      30);
            // Stage clears themselves advance visible gear;
            // the guaranteed relic can advance it early too.
            room_refresh_player_appearance(1);
        } else if (eid == ENEMY_BOMBER) {
            // Bomber: death detonation — a 4-way revenge
            // burst. Kill it from a diagonal, or eat sparks.
            // Sparks hit harder each stage (bank 44).
            bomber_burst(j);
        } else if ((eid == ENEMY_STONE_SENTINEL)
                   || (eid == ENEMY_DREAD_BELL
                       && entities[j].ai_data[2] == ENEMY_AUX_BELLWARDEN)) {
            // Mini-boss down: solid reward, no stage advance.
            // Bellwarden is a Dread Bell mechanically, but it
            // is tagged by procgen so it receives this same
            // weapon-orb preparation reward. Ordinary late
            // roster Bells remain ordinary enemy drops.
            u8 world_guard = (run_state.world_mode
                && run_state_riftwild_guard_active(
                    run_state.world_screen));
            // The first Warden is a meaningful stage fixture,
            // not an optional combat room. Its weapon orb is
            // the mechanical boon; this persistent mark tells
            // the sanctuary that the trial was completed.
            if (world_guard) {
                u8 gear = run_state_riftwild_guard_gear(
                    run_state.world_screen);
                run_state_riftwild_clear_guard();
                // First-region Wardens carry the three
                // permanent traversal implements. In later
                // regions the same distant fights remain
                // rewarding through a volatile Wildcard.
                if (gear < WAYGEAR_COUNT
                    && !(player.waygear_owned
                        & WAYGEAR_BIT(gear)))
                    pickup_mark_persistent(pickup_spawn_waygear(gear,
                        entities[j].x + FIX8(12),
                        entities[j].y));
                else pickup_mark_persistent(pickup_spawn_wildcard(
                    entities[j].x + FIX8(12),
                    entities[j].y));
            } else if (!run_state.world_mode) {
                u8 local = run_state_dungeon_local();
                if (local == run_state.mission_warden_cell)
                    run_state.dungeon_puzzles |= RUN_WARDEN_BOON_BIT;
                else if (local
                    == run_state.mission_deep_warden_cell)
                    run_state.dungeon_phase |= RUN_DEEP_WARDEN_BIT;
            }
            g_hitstop = 5;
            pickup_mark_persistent(pickup_spawn(PICKUP_HEART_HALF,
                entities[j].x, entities[j].y - FIX8(8)));
            pickup_mark_persistent(pickup_spawn(PICKUP_COIN_5,
                entities[j].x, entities[j].y + FIX8(8)));
            if (!world_guard) {
                u8 w = pickup_weapon_from_roll(
                    rng_range(pickup_weapon_count()));
                if (w == player.starter_weapon)
                    w = pickup_next_weapon(w);
                pickup_mark_persistent(pickup_spawn_weapon(w,
                    entities[j].x + FIX8(12), entities[j].y));
            }
        }
    }
    // Impact FX at enemy position
    fx_spawn(SPR_FX_IMPACT, 2,
        (i16)FIX8_TO_INT(entities[j].x),
        (i16)FIX8_TO_INT(entities[j].y), 8);
    if (entities[j].flags & (EF_ELITE | EF_ALPHA | EF_RARE)) {
        u8 recovery = (entities[j].flags & EF_ELITE)
            ? player.hp < player.hp_max
            : RUN_IS_EASY() ? player.hp < player.hp_max
            : (u16)player.hp * 2u <= player.hp_max;
        pickup_spawn(recovery
            ? PICKUP_HEART_HALF : PICKUP_COIN_5,
            entities[j].x, entities[j].y);
        pickup_roll_elite_bonus(entities[j].x, entities[j].y);
        if (eid < N_ENEMIES) {
            enemy_def_t edef;
            enemy_load_def(eid, &edef);
            score_add(edef.stats.score);
        }
    } else {
        // #1280: spawner bodies, then the Antidote, then the ordinary roll.
        puzzle_spawner_kill_drop(j, eid);
    }
    {
        // Rift Ooze: the apparent kill is only phase one.
        // Free its slot first so a full entity table still
        // guarantees at least one fragment, then seed two
        // fragile crawlers on opposite sides of the corpse.
        u8 split = (eid == ENEMY_RIFT_OOZE);
        u8 sx = (u8)(FIX8_TO_INT(entities[j].x) >> 3);
        u8 sy = (u8)(FIX8_TO_INT(entities[j].y) >> 3);
        // Boss rewards can occupy the just-freed boss slot.
        // Do not erase that first heart/item in the generic
        // cleanup after the giant has already been retired.
        if (!boss_retired_for_rewards) entity_kill(j);
        if (split) {
            u8 a, b;
            // Generic pierce cleanup happens later, but its
            // lethal shot is the second free slot we need at
            // entity capacity. Retire it before fragment spawn.
            if (entities[i].hp <= 1) {
                entity_kill(i);
                shot_spent_for_split = 1;
            }
            a = enemy_spawn(ENEMY_BLUE_CRAWLER, sx, sy);
            b = enemy_spawn(ENEMY_BLUE_CRAWLER, sx, sy);
            // #1059: each fragment lands on a legal tile or not at all.
            if (a != 0xFF) {
                entities[a].hp = 2;
                entities[a].ai_data[1] = 90; // scatter beat
                entities[a].ai_data[2] = ENEMY_AUX_OOZE_FRAGMENT;
                if (ooze_fragment_settle(a)) enemy_try_step(&entities[a], -1, 0);
                else entity_kill(a);
            }
            if (b != 0xFF) {
                entities[b].hp = 2;
                entities[b].ai_data[1] = 90;
                entities[b].ai_data[2] = ENEMY_AUX_OOZE_FRAGMENT;
                if (ooze_fragment_settle(b)) enemy_try_step(&entities[b], 1, 0);
                else entity_kill(b);
            }
            // A still-piercing shot must see a fragment that landed past j.
            if (!shot_spent_for_split) combat_tail_rescan = 1;
        }
    }
    return shot_spent_for_split;
}

// The shot box is invariant across one sweep. Absolute WRAM loads stay
// cheaper than stack slots, and the damage body lives in its own function
// so a miss does not spill those temps on every entity.
// Shared with combat_filter.c (bank 23).
i16 shot_sx, shot_sy, shot_right, shot_bottom;
u8 shot_sx_b, shot_sy_b, shot_right_b, shot_bottom_b, shot_box_wide;
// Shared with combat_filter.c (combat_next_ordinary_hit).
u8 shot_targets[MAX_ENTITIES];
u8 shot_list_n;
static u8 shot_list_ready;

/* combat_reset_shot_box is declared in combat.h and defined in bank 23. */

#define SHOT_MISSES(ej) ( \
    shot_right <= (ej)->x \
    || (i16)((ej)->x + (u8)((ej)->hitbox >> 4)) <= shot_sx \
    || shot_bottom <= (ej)->y \
    || (i16)((ej)->y + (u8)((ej)->hitbox & 0x0F)) <= shot_sy)

static void combat_box_bytes(void);

static void combat_load_shot_box(const entity_t *shot) {
    shot_sx = shot->x;
    shot_sy = shot->y;
    shot_right = (i16)(shot_sx + (u8)(shot->hitbox >> 4));
    shot_bottom = (i16)(shot_sy + (u8)(shot->hitbox & 0x0F));
    combat_box_bytes();
}

// The byte-grid copies of the shot box in shot_sx .. shot_bottom.
static void combat_box_bytes(void) {
    shot_sx_b = (u8)shot_sx;
    shot_sy_b = (u8)shot_sy;
    shot_right_b = (u8)shot_right;
    shot_bottom_b = (u8)shot_bottom;
    shot_box_wide = (u8)((u8)((u16)shot_sx >> 8) | (u8)((u16)shot_sy >> 8)
        | (u8)((u16)shot_right >> 8) | (u8)((u16)shot_bottom >> 8));
}

// In-room bodies fit in unsigned bytes. The signed fallback stays for a box
// that crosses 255 or goes negative, where a byte compare would wrap.
static u8 combat_shot_misses(entity_t *ej) {
    u8 ex, ey, hb;
    if (shot_box_wide) return SHOT_MISSES(ej);
    ex = (u8)ej->x;
    ey = (u8)ej->y;
    if ((u8)((u16)ej->x >> 8) | (u8)((u16)ej->y >> 8) || ex > 240 || ey > 240)
        return SHOT_MISSES(ej);
    hb = ej->hitbox;
    if (shot_right_b <= ex) return 1;
    if ((u8)(ex + (hb >> 4)) <= shot_sx_b) return 1;
    if (shot_bottom_b <= ey) return 1;
    if ((u8)(ey + (hb & 0x0F)) <= shot_sy_b) return 1;
    return 0;
}

static void combat_collect_targets(void) {
    u8 n = 0;
    u8 j;
    entity_t *ej = entities;
    for (j = 0; j < MAX_ENTITIES; ++j, ++ej) {
        u8 flags = ej->flags;
        if ((flags & (EF_ACTIVE | EF_ON_SCREEN)) != (EF_ACTIVE | EF_ON_SCREEN))
            continue;
        if (ej->type != ENT_ENEMY) continue;
        shot_targets[n++] = j;
    }
    shot_list_n = n;
    shot_list_ready = 1;
}

// Returns 1 when this shot is finished and the slot walk must stop.
u8 combat_apply_player_shot_hit(entity_t *shot, u8 i, entity_t *ej,
                                       u8 j, u8 *giant_hits) BANKED;

static u8 combat_cut_hostile_shot(entity_t *shot, u8 i, entity_t *ej, u8 j) {
    if (ej->type != ENT_PROJECTILE) return 0;
    if (ej->flags & EF_PLAYER_PROJ) return 0;
    // #1766: a pearl is batted, on time and by every hero alike, never cut.
    if (ej->ai_data[6] == KIT_MARKER && ej->state == KIT_PEARL) return 0;
    if (!shot->ai_data[2]) return 0;
    // The Reaper's warned scythe is dodged, not parried (#315).
    if (ej->ai_data[6] == PROJ_AUX_MORTAL_SCYTHE) return 0;
    if (combat_shot_misses(ej)) return 0;
    cut_list_ok = 0;                // the parry changes slots
    fx_spawn(SPR_FX_IMPACT, 6,
        FIX8_TO_INT(ej->x),
        FIX8_TO_INT(ej->y), 7);
    entity_kill(j);
    sfx_play(SFX_HIT);
    if (shot->hp <= 1) {
        entity_kill(i);
        return 1;
    }
    shot->hp--;
    return 0;
}

// One slot of the melee/splash walk. Returns 1 when the shot is spent.
// #1166: large_boss_shot_overlap (render/large_boss.c, bank 37) without
// its far call, read from the same live fields: the wide box is 40x24 at
// (x - 4, y + 4), the tall one (ai_data[2] == 4) 24x40 at (x + 4, y - 4).
// Each axis, shot.c + s > b && shot.c < b + n, is the one unsigned test
// (u16)(shot.c - b + s - 1) < n + s - 1, as aabb_overlap_player_wide does;
// room coordinates keep every difference far inside i16.
static u8 boss_box_test(const entity_t *shot, const entity_t *boss) {
    u8 hb = shot->hitbox, s;
    u8 tall = (u8)(boss->ai_data[2] == 4);
    u16 d;
    s = (u8)(hb >> 4);
    d = (u16)(shot->x - boss->x) + s;
    d = tall ? (u16)(d - 5) : (u16)(d + 3);          // - 1 - (+4 or -4)
    if (d >= (u16)(s + (tall ? 23 : 39))) return 0;
    s = (u8)(hb & 0x0F);
    d = (u16)(shot->y - boss->y) + s;
    d = tall ? (u16)(d + 3) : (u16)(d - 5);          // - 1 - (-4 or +4)
    return d < (u16)(s + (tall ? 39 : 23));
}

// A part body (#1301) passes every shot on to combat_apply_player_shot_hit,
// which tests its parts' world boxes. The box test above keeps main's code,
// and so do the per-shot walks that call this.
static u8 boss_box_overlap(const entity_t *shot, const entity_t *boss) {
    if (ARENA_BODY) return 1;
    return boss_box_test(shot, boss);
}

static u8 combat_scan_one(entity_t *shot, u8 i, entity_t *ej, u8 j,
                          u8 *giant_hits) {
    u8 flags = ej->flags;
    if (!(flags & EF_ACTIVE)) return 0;
    if (ej->type == ENT_ENEMY && !(flags & EF_ON_SCREEN)) return 0;
    if (combat_cut_hostile_shot(shot, i, ej, j)) return 1;
    if (ej->type != ENT_ENEMY) return 0;
    if (shot->ai_data[6] == PROJ_AUX_SPLASH) {
        if (shot->ai_data[5] == j || !splash_reaches_enemy(shot, ej))
            return 0;
    } else if (hexa_boss_active && j == hexa_core_entity) {
        if (!hexa_shot_overlap(shot)) return 0;
    } else if (j == large_boss_index) {
        // #1306: the huge Golem is hit anywhere on its statue and the huge
        // Hydra on a living head (large_boss_shot_hit, which also spends a
        // shot the Hydra's coil catches, #1352). Tested here,
        // not in boss_box_overlap: a branch there made SDCC spill the hot
        // box test (214 -> 310 asm lines; test_arena_frame_time pins it).
        if (HUGE_BG_SKIN(ej->ai_data[2])) {
            // #1352: 0 a miss (or the Hydra's coil spent it), 2 gone.
            u8 o = large_boss_shot_hit(shot, i, j);
            if (o != 1) return o >> 1;
        } else if (!boss_box_overlap(shot, ej)) return 0;
    } else if (combat_shot_misses(ej)) return 0;
    cut_list_ok = 0;                // a hit can kill, move or spawn
    if (combat_apply_player_shot_hit(shot, i, ej, j, giant_hits)) return 1;
    // A split fragment lands in a later slot; the walk reaches it.
    combat_tail_rescan = 0;
    return 0;
}

// Full slot walk used by melee, splash, and the tail after an ooze split.
// Returns 1 when the shot is spent.
static u8 combat_scan_slots(entity_t *shot, u8 i, u8 start, u8 *giant_hits) {
    u8 j;
    entity_t *ej = &entities[start];
    for (j = start; j < MAX_ENTITIES; ++j, ++ej) {
        if (j == i) continue;
        if (combat_scan_one(shot, i, ej, j, giant_hits)) return 1;
    }
    return 0;
}

// Melee arts (Wolfkin's claw lanes, Corvin's fan, blades) put several
// cutting shots on screen at once, and each walked all 32 slots through the
// spilled body above (~2.4k clocks per slot). A slot the shot box misses can
// never act, so a leaf in a roomy bank skips straight to the next slot that
// may (exact SHOT_MISSES test, giant/Hexa bodies always returned). It walks
// the sweep's cut list (combat_cut.c, #925): the slots a blade can act
// on, built once and dropped before anything changes a slot. After such a
// change the list is rebuilt and the walk resumes past slot j, so slots
// spawned, moved or killed by a hit are seen exactly as the full walk saw
// them.
u8 combat_next_ordinary_hit(u8 k) BANKED;

static void combat_scan_listed(entity_t *shot, u8 i, u8 *giant_hits) {
    u8 k = 0, j;
    if (!cut_list_ok) combat_cut_collect();
    while ((k = combat_next_cut_candidate(i, k)) != 0xFF) {
        j = CUT_SLOT(k);
        if (combat_scan_one(shot, i, &entities[j], j, giant_hits)) return;
        if (cut_list_ok) {
            ++k;
            continue;
        }
        k = combat_cut_collect_after(j);
    }
}

// #1166: the long stab is one collider. Its live segments (wolfkin_stab_
// live, slot order, from wolfkin_stab_update) walk the cut list once, with
// the box that covers them all, in place of one walk each. Each slot that
// box reaches is offered to every segment in slot order, through the same
// combat_scan_one as before, so each hit, parry and pierce is the one a
// segment of main's walk made. A giant's plain body box is first tested
// against the covering box: a segment inside it can touch the body only if
// that box does. What moves is the order: main finished one segment's walk
// before the next began, this offers each slot to the segments in turn.
static u8 stab_member(const entity_t *m) {
    return (m->flags & EF_ACTIVE) && m->type == ENT_PROJECTILE
        && m->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
        && m->ai_data[7] == wolfkin_stab_key;
}

// #1166 round 4: an ordinary enemy this swing has already hit. Every
// segment's combat_apply_player_shot_hit returns 0 at the sword latch (or
// earlier, at wolfkin_sword_live) without acting, unless a check before
// the latch acts first: the immortal Bubble's rejection, or an armoured
// body's (Facet Ram, Fold Star, Hue Mimic, a counter guard). Skip such a
// slot for the whole blade, and with it the cut-list rebuild that
// combat_scan_one's "a hit can kill" would force. The Colossus row is
// skipped too: boss_arena_shot_part only writes ARENA_HIT_PART, which
// nothing reads. The huge Golem and Hydra (large_boss_shot_hit spends a
// shot the coil catches) and the Hexa core are never skipped.
static enemy_def_t stab_edef;
static u8 stab_latched(entity_t *ej, u8 j) {
    u8 eid;
    if (ej->type != ENT_ENEMY || (hexa_boss_active && j == hexa_core_entity))
        return 0;
    if (j == large_boss_index
        && (HUGE_BG_SKIN(ej->ai_data[2])))
        return 0;
    if (!wolfkin_sword_already_hit(j)) return 0;
    eid = ej->ai_data[0];
    if (eid == ENEMY_BUBBLE && ej->ai_data[2] == ENEMY_AUX_BUBBLE_IMMORTAL)
        return 0;
    if (eid == ENEMY_FACET_RAM || eid == ENEMY_FOLD_STAR
        || eid == ENEMY_HUE_MIMIC)
        return 0;
    if (eid < N_ENEMIES) {
        enemy_load_def(eid, &stab_edef);
        if (stab_edef.ai_kind == AI_COUNTER_GUARD) return 0;
    }
    return 1;
}

static void combat_stab(u8 lead, u8 *giant_hits) {
    u8 k = 0, q, j, s, bit, spent = 0;
    u8 all = (u8)((1 << wolfkin_stab_live_n) - 1);
    // The covering box, from wolfkin_stab_update this pass: a segment
    // spent since only makes it larger than needed.
    i16 x0 = wolfkin_stab_box[0], y0 = wolfkin_stab_box[1];
    i16 x1 = wolfkin_stab_box[2], y1 = wolfkin_stab_box[3];
    entity_t *m, *ej;
    combat_tail_rescan = 0;
    if (!cut_list_ok) combat_cut_collect();
    for (;;) {
        shot_sx = x0; shot_sy = y0; shot_right = x1; shot_bottom = y1;
        combat_box_bytes();
        if ((k = combat_next_cut_candidate(lead, k)) == 0xFF) break;
        j = CUT_SLOT(k);
        ej = &entities[j];
        // boss_box_test's boxes: 40x24 at (x - 4, y + 4), tall 24x40 at
        // (x + 4, y - 4). Only for the plain body (combat_scan_one's
        // last giant case).
        if (j == large_boss_index && !ARENA_BODY
            && !(hexa_boss_active && j == hexa_core_entity)
            && !HUGE_BG_SKIN(ej->ai_data[2])) {
            u8 tall = (u8)(ej->ai_data[2] == 4);
            i16 bx = (i16)(ej->x + (tall ? 4 : -4));
            i16 by = (i16)(ej->y + (tall ? -4 : 4));
            if (x1 <= bx || x0 >= (i16)(bx + (tall ? 24 : 40))
                || y1 <= by || y0 >= (i16)(by + (tall ? 40 : 24))) goto next;
        }
        if (stab_latched(ej, j)) goto next;
        // A segment whose scan_one returns 1 is spent for this sweep, as
        // its own walk on main stopped there: each slot still goes to the
        // first unspent segment that reaches it, in slot order.
        for (q = 0, bit = 1; q < wolfkin_stab_live_n; ++q, bit <<= 1) {
            if (spent & bit) continue;
            s = wolfkin_stab_live[q];
            m = &entities[s];
            if (!stab_member(m)) continue;
            combat_load_shot_box(m);
            if (combat_scan_one(m, s, ej, j, giant_hits)) spent |= bit;
        }
        if (spent == all) break;
    next:
        if (cut_list_ok) {
            ++k;
            continue;
        }
        k = combat_cut_collect_after(j);
    }
    shot_list_ready = 0;
}

// Ordinary bullets only overlap on-screen enemies. Build that slot list
// once, in ascending order, and test the box inline. A split re-enters
// the full walk so a new fragment is not skipped.
static void combat_resolve_ordinary(entity_t *shot, u8 i, u8 *giant_hits) {
    u8 j, k;
    entity_t *ej;
    combat_load_shot_box(shot);
    combat_tail_rescan = 0;
    if (!shot_list_ready) combat_collect_targets();
    // The leaf skips inactive and missed targets in registers (exact
    // SHOT_MISSES) and always returns the giant/Hexa body, whose own
    // overlap test stays here. It re-reads the live list on every call.
    for (k = 0; (k = combat_next_ordinary_hit(k)) != 0xFF; ++k) {
        j = shot_targets[k];
        ej = &entities[j];
        if (hexa_boss_active && j == hexa_core_entity) {
            if (!hexa_shot_overlap(shot)) continue;
        } else if (j == large_boss_index) {
            if (HUGE_BG_SKIN(ej->ai_data[2])) {   // #1306, as above
                u8 o = large_boss_shot_hit(shot, i, j);   // #1352
                if (o != 1) {
                    if (o) return;
                    continue;
                }
            } else if (!boss_box_overlap(shot, ej)) continue;
        }
        cut_list_ok = 0;            // a hit can kill, move or spawn
        if (combat_apply_player_shot_hit(shot, i, ej, j, giant_hits)) return;
        if (combat_tail_rescan) {
            combat_tail_rescan = 0;
            shot_list_ready = 0;
            combat_scan_slots(shot, i, (u8)(j + 1), giant_hits);
            return;
        }
    }
}

static void combat_resolve_player_shot(entity_t *shot, u8 i, u8 *giant_hits) {
    combat_load_shot_box(shot);
    combat_tail_rescan = 0;
    if (shot->ai_data[6] == PROJ_AUX_SPLASH)
        combat_scan_slots(shot, i, 0, giant_hits);
    else
        combat_scan_listed(shot, i, giant_hits);
    shot_list_ready = 0;
}

// The sweep's slot walk (#1166): from slot i, the next active player
// projectile, its address left in combat_shot_at; 0xFF past the table.
// An active pickup on the way arms entity_pickup_pending, as the C walk
// did. The C loop spent ~4.6k clocks a pass stepping 32 slots.
// sdcccall(1): i in A.
static entity_t *combat_shot_at;
static u8 combat_next_player_shot(u8 i) __naked {
    (void)i;
    __asm
        ld  c, a            ; c = slot
        ld  l, a
        ld  h, #0
        add hl, hl
        add hl, hl
        ld  d, h
        ld  e, l            ; de = 4i
        add hl, hl
        add hl, hl
        add hl, hl          ; hl = 32i
        ld  a, l
        sub a, e
        ld  l, a
        ld  a, h
        sbc a, d
        ld  h, a            ; hl = 28i
        ld  de, #_entities
        add hl, de
    1$:
        ld  a, c
        cp  a, #32          ; MAX_ENTITIES
        jr  nc, 9$
        ld  a, (hl+)        ; type
        ld  b, (hl)         ; flags
        dec hl
        bit 0, b            ; EF_ACTIVE
        jr  z, 7$
        cp  a, #3           ; ENT_PICKUP
        jr  nz, 2$
        ld  a, #1
        ld  (_entity_pickup_pending), a
        jr  7$
    2$:
        dec a               ; ENT_PROJECTILE
        jr  nz, 7$
        bit 4, b            ; EF_PLAYER_PROJ
        jr  z, 7$
        ld  a, l
        ld  (_combat_shot_at), a
        ld  a, h
        ld  (_combat_shot_at + 1), a
        ld  a, c
        ret
    7$:
        ld  de, #28         ; sizeof(entity_t)
        add hl, de
        inc c
        jr  1$
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

static u8 stab_listed(u8 i) {
    u8 q;
    for (q = 0; q < wolfkin_stab_live_n; ++q)
        if (wolfkin_stab_live[q] == i) return 1;
    return 0;
}

static void combat_player_shots(void) {
    u8 i;
    entity_t *shot;
    // One chord may hit a giant at most four times in this sweep.
    u8 convergence_giant_hits = 0;
    u8 stab_done = 0;
    shot_list_ready = 0;
    cut_list_ok = 0;                // built on the sweep's first blade
    // 1) Player-projectile -> enemy collisions
    for (i = 0; (i = combat_next_player_shot(i)) != 0xFF; ++i) {
        shot = combat_shot_at;
        // The Tide Vortex applies its own hits through its carrier.
        if (shot->ai_data[6] == PROJ_AUX_VORTEX) continue;
        // Splash arming happens in the next frame's projectile update. It then
        // receives exactly one complete sweep independent of entity slot order.
        if (shot->ai_data[6] == PROJ_AUX_SPLASH) {
            if (shot->ai_data[7] == 3) {
                cut_list_ok = 0;
                entity_kill(i);
                continue;
            }
            if (shot->ai_data[7] != 2) continue;
            shot->ai_data[7] = 3;
        }
        // The Serpent's plated coil stops shots and deflects blades.
        if (serpent_tail_active) {
            cut_list_ok = 0;        // the plates may deflect
            if (serpent_tail_blocks(shot)) {
                entity_kill(i);
                continue;
            }
        }
        // Melee that cuts shots, and splash bursts, still walk every slot.
        // Ordinary bullets only test the on-screen enemy list.
        // Copy-vs-boss cap is applied in combat_apply_player_shot_hit when
        // a boss part is actually overlapped, so mid-air copies stay live.
        // #1166: a long stab segment: the blade's first one tests it all.
        if (wolfkin_stab_live_n && wolfkin_stab_pass == entity_update_pass
            && !serpent_tail_active
            && shot->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
            && shot->ai_data[7] == wolfkin_stab_key && stab_listed(i)) {
            if (!stab_done) {
                stab_done = 1;
                combat_stab(i, &convergence_giant_hits);
            }
            continue;
        }
        if (shot->ai_data[2] || shot->ai_data[6] == PROJ_AUX_SPLASH)
            combat_resolve_player_shot(shot, i, &convergence_giant_hits);
        else
            combat_resolve_ordinary(shot, i, &convergence_giant_hits);
    }
    cut_list_ok = 0;
}



// The contact walk (#925): next slot >= j that can touch the player, an
// active on-screen enemy that is not an attached Gloam Leech, or an active
// hostile (non-player) shot, else 0xFF; contact_at = &entities[slot]. Every other slot used to cost the C loop
// its full test, 32 slots every frame of every fight. j is 0 or one past
// the slot it last returned, so the walk resumes from contact_at instead
// of recomputing the slot address. It reads live state on each call, so
// kills in the loop body are seen as before.
// sdcccall(1): j in A.
typedef char contact_next_layout[(ENT_PROJECTILE == 1 && ENT_ENEMY == 2
    && EF_ACTIVE == 0x01 && EF_ON_SCREEN == 0x04 && EF_PLAYER_PROJ == 0x10
    && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1
    && offsetof(entity_t, ai_data) == 17 && ENEMY_GLOAM_LEECH == 13)
    ? 1 : -1];
static entity_t *contact_at;
static u8 contact_next(u8 j) __naked {
    j;
    __asm
        ld  c, a
        or  a, a
        jr  nz, 4$
        ld  hl, #(_entities + 1)
        jr  5$
    4$:                     ; resume one slot past contact_at
        cp  a, #32
        jr  nc, 9$
        ld  hl, #_contact_at
        ld  a, (hl+)
        ld  h, (hl)
        ld  l, a
        ld  de, #29         ; the next slot, flags byte
        add hl, de
    5$:
        ld  de, #28
    1$:
        ld  a, (hl)         ; flags
        rra
        jr  nc, 3$          ; inactive
        dec hl
        ld  a, (hl+)        ; type
        cp  a, #2
        jr  z, 2$
        dec a
        jr  nz, 3$          ; neither an enemy nor a shot
        bit 4, (hl)
        jr  nz, 3$          ; a player shot
        jr  8$              ; a hostile shot
    2$:
        bit 2, (hl)
        jr  z, 3$           ; an enemy off screen
        push hl
        ld  de, #16
        add hl, de          ; ai_data[0]
        ld  a, (hl)
        cp  a, #13          ; ENEMY_GLOAM_LEECH
        jr  nz, 6$
        ld  de, #6
        add hl, de          ; ai_data[6]: attached
        ld  a, (hl)
        or  a, a
        jr  z, 6$
        pop hl              ; an attached Leech drains on its own timer
        ld  de, #28
        jr  3$
    6$:
        pop hl
        jr  8$              ; an enemy on screen
    3$:
        inc c
        bit 5, c
        jr  nz, 9$
        add hl, de
        jr  1$
    8$:
        dec hl
        ld  a, l
        ld  (_contact_at), a
        ld  a, h
        ld  (_contact_at + 1), a
        ld  a, c
        ret
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

static void combat_contact_knockback(const entity_t *hostile, i8 kx, i8 ky) {
    u8 n;
    if (hostile->type == ENT_ENEMY && hostile->ai_data[0] == ENEMY_BANE_BRUTE) {
        bane_brute_apply_knockback(kx, ky);
        return;
    }
    for (n = 0; n < 6; ++n) {
        i16 nx = (i16)(player.x + kx);
        i16 ny = (i16)(player.y + ky);
        if (!room_player_push_clear(nx, ny)) break;
        player.x = (ppos_t)nx;
        player.y = (ppos_t)ny;
    }
}

u8 combat_resolve(void) BANKED {
    u8 i, j;
    u8 player_died = 0;

    if (!player.hp) {
        boss_link_pending = 0;
        return 1;
    }
    entity_pickup_pending = 0;

    // Tick down per-frame timers
    if (player.iframes > 0) player.iframes--;
    // #1645: the block's quiet share of the i-frames runs down with them
    // (and never outlasts them). Untouched outside a block: busy rooms sit
    // at their loop floor.
    if (fight_soak_quiet) {
        --fight_soak_quiet;
        if (fight_soak_quiet > player.iframes) fight_soak_quiet = player.iframes;
    }
    if (status_confused_projectiles)
        status_resolve_confused_projectiles();

    combat_player_shots();

    // Pickups are noted by the slot walk above, or by entity_spawn when a
    // drop appears during that walk. An empty field skips the banked scan.
    if (entity_pickup_pending) pickup_check_player_collision();

    // Sauran shield catches hostile shots; contact bodies are harmless while
    // it is raised. active_charge supplies the post-use cooldown.
    if (player.shield_timer > 0) {
        for (i = 0; i < MAX_ENTITIES; ++i) {
            if ((entities[i].flags & EF_ACTIVE)
                && entities[i].type == ENT_PROJECTILE
                && !(entities[i].flags & EF_PLAYER_PROJ)
                && shield_catches_projectile(&entities[i])) {
                fx_spawn(SPR_FX_IMPACT, 1,
                    FIX8_TO_INT(entities[i].x), FIX8_TO_INT(entities[i].y), 7);
                entity_kill(i);
                sfx_play(SFX_HIT);
            }
        }
    }

    // Wolfkin's Will wave: eat frontal shots, animate, end its flash.
    if (wolfkin_wave_guard_ticks | wolfkin_wave_fx_ticks) wolfkin_wave_tick();
    // A gear-tier rise: the hero's white blink (#254). The same call
    // takes OBJ 1 back from a Hue Mimic that died or left while open
    // (kept out of this bank, which is near full).
    if (room_gear_flash_ticks | hue_obj1_dirty) room_gear_flash_tick();
    // Picsean's Tide Vortex: grow, sweep, wash out shots.
    if (picsean_vortex_ticks) picsean_vortex_tick();

    // 3) Enemy bodies AND enemy projectiles -> player
    if (player.iframes == 0 && player.shield_timer == 0) {
        entity_t *hostile_entity;
        // contact_next skips inactive slots, player shots and pickups, and
        // enemies off screen: sleeping field bodies and authored vanish
        // phases share one authoritative collision flag. Compact enemies
        // spawn visible. It also skips an attached Gloam Leech, which uses
        // its own timed drain; ordinary body collision would double-charge
        // damage every iframe cycle.
        for (i = 0; (i = contact_next(i)) != 0xFF; ++i) {
            u8 touching, taken;
            hostile_entity = contact_at;
            if (i == large_boss_index) touching=large_boss_contact(hostile_entity);
            else if (hexa_boss_active && i == hexa_core_entity)
                touching = hexa_touches_player();
            else touching=aabb_overlap_player(hostile_entity);
            // #1119: the Ember Colossus anchor is on screen only while the
            // Cinder Rex's head is open (combat's targetability bit), and
            // its generic hitbox then hurt outside the Rex's 36x24 body box.
            // cinder_body_contact owns all Ember contact, so the anchor's
            // own box never hurts. Tested only after a touch.
            if (touching && hostile_entity->type == ENT_ENEMY
                    && hostile_entity->ai_data[0] == ENEMY_STONE_SENTINEL
                    && (hostile_entity->ai_data[3] & 1)
                    && hostile_entity->ai_data[2] == 2)
                touching = 0;
            // The rush's frontal guard absorbs this contact; sides and
            // back still land below. Nothing is shoved either way.
            if (touching && wolfkin_wave_guard_ticks
                && wolfkin_wave_absorb(i)) continue;
            if (touching) {
                u8 was_projectile = (hostile_entity->type == ENT_PROJECTILE);
                if (was_projectile
                    && hostile_entity->ai_data[6] == PROJ_AUX_MORTAL_SCYTHE) {
                    stage_reaper_mortal_hit(i);
                    break;
                }
                // AEGIS spends a charge instead of HP (never the Scythe).
                // This walk is already gated on iframes == 0 and
                // shield_timer == 0, so Stoneskin and i-frames consume
                // the hit first, as the power-up spec requires.
                if (powerup_aegis_absorb(i)) break;
                // DEF soaks incoming damage (min 1 half-heart gets through).
                // A giant colossus is already a moving wall inside a dense
                // bullet pattern. Its body is a positioning tax, not a
                // second full-strength projectile.
                taken = status_hostile_damage_taken(i);
                if (hostile_entity->type == ENT_ENEMY
                    && hostile_entity->ai_data[0] == ENEMY_STONE_SENTINEL
                    && hostile_entity->ai_data[3]) {
                    // Boss body contact is half its computed hit (round up,
                    // min 1): a real cost that scales with the stage without
                    // turning the body into a second full-strength bullet.
                    taken = (u8)((taken + 1) >> 1);
                    if (!taken) taken = 1;
                }
                // Tester Easy deliberately makes every impact legible but
                // inexpensive: one half-heart, regardless of late-game power.
                // Normal reaches this point unchanged.
                if (RUN_IS_EASY()) taken = 1;
                // Harkstone's closed body always costs one half-heart.
                // Guards and i-frames were checked above. Leave the damage
                // carry alone so body contact cannot prime the next volley.
                if (i == large_boss_index && HK_LIVE()) taken = 1;
                else taken = fight_colossus_soak(taken);   // #661: Normal stages 1-3
                taken = fight_body_share(i, taken);   // #710: melee classes
                if (boss_link_active) boss_link_share(i,taken);
                if (player.hp > taken) {
                    player.hp = (u8)(player.hp - taken);
                    // Riftwild is traversal pressure, not a sealed combat
                    // arena. A doubled recovery beat there prevents one
                    // optional body from re-contacting at the exact moment
                    // the normal 30-frame knockback grace expires, while
                    // dungeon and boss hit pacing remains unchanged.
                    {
                        u8 recovery = run_state.world_mode ? 60
                            : (hostile_entity->type == ENT_ENEMY
                               && hostile_entity->ai_data[0] == ENEMY_STONE_SENTINEL
                               && hostile_entity->ai_data[3]) ? 45 : 30;
                        // Easy is a deliberately coarse deep-test assist, not
                        // a separately authored encounter table. The extended
                        // post-hit read/reposition beat keeps late bullet hell
                        // observable while Normal retains its exact cadence.
                        if (RUN_IS_EASY()) {
                            recovery = (u8)(recovery * EASY_IFRAME_MULTIPLIER);
                        }
                        player.iframes = recovery;
                    }
                    fight_contact_recover(i);   // #710: Fold Stars cannot pin
                    // Thorn Crown makes a risky contact build tangible: the
                    // hit still costs full health, then four modest player
                    // shots answer on the next combat sweep. Keeping it
                    // cardinal avoids filling the 32-entity pool with an
                    // eight-way burst during already-dense boss patterns.
                    if (combat_has_relic(ITEM_ID_THORN_CROWN)) {
                        u8 counter_atk = status_player_effective_stat(
                            QSTATUS_STAT_ATK);
                        u8 counter = (u8)(1 + (counter_atk >> 1));
                        g_shot_element = 0;
                        projectile_spawn_player(0, -1, counter, PROJ_BULLET);
                        projectile_spawn_player(1, 0, counter, PROJ_BULLET);
                        projectile_spawn_player(0, 1, counter, PROJ_BULLET);
                        projectile_spawn_player(-1, 0, counter, PROJ_BULLET);
                    }
                    // #1645: a hit the soak or the room share cut to 0 is
                    // a block: the same recovery, knockback, counter and
                    // hitstop (the fight's timeline is unchanged), but a
                    // clink, no shake and no flicker.
                    g_hitstop = 3;
                    if (fight_hurt_feedback(taken, SFX_HURT))
                        room_shake(1, 6);   // small jolt: that one hurt
                    // Knockback: shove the player up to 6px away from the
                    // source, one wall-checked pixel at a time (Zelda feel +
                    // breaks contact so iframes aren't instantly re-spent).
                    {
                        i16 sx = FIX8_TO_INT(hostile_entity->x);
                        i16 sy = FIX8_TO_INT(hostile_entity->y);
                        i8 kx = ((i16)player.x > sx) ? 1 : ((i16)player.x < sx) ? -1 : 0;
                        i8 ky = ((i16)player.y > sy) ? 1 : ((i16)player.y < sy) ? -1 : 0;
                        combat_contact_knockback(hostile_entity, kx, ky);
                    }
                } else {
                    player.hp = 0;
                    player_died = 1;
                    // HP mutation and its visible contract belong to the
                    // same hit (fight_hurt_feedback redraws a survived one).
                    hud_redraw_hp();
                }
                // #213: a hit shatters a Stop. Normal's 30-frame grace is
                // shorter than Stop, so a frozen hero was hit again in 79%
                // of Stops; now one follow-up hit can land, never a chain,
                // and the shattering hit rolls no status. #579: the thaw
                // also grants the same ~1 s grace as a Stop that runs out.
                if (player_status_kind == QSTATUS_STOP) {
                    status_player_cure();
                    hud_show_cured();
                    fight_stop_thaw();
                } else status_try_hostile_hit(i);
                if (was_projectile) entity_kill(i);   // bullet spent
                break;   // one hit per frame
            }
        }
    }

    if (boss_link_pending) {
        // Finish the source hit before retiring its boss and projectile slots.
        j = boss_link_pending - 1;
        boss_link_pending = 0;
        if (player.hp && entities[j].type == ENT_ENEMY
            && (entities[j].flags & EF_ACTIVE) && !entities[j].hp
            && entities[j].ai_data[0] == ENEMY_STONE_SENTINEL
            && (entities[j].ai_data[3] & 1) && entities[j].ai_data[2] == 5)
            combat_defeat_enemy(j,0xFF,0);
    }
    if (!player.hp) player_died = 1;
    combat_reset_shot_box();
    return player_died;
}
