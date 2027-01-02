#pragma bank 8

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "enemies.h"
#include "game/picsean_vortex.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/will.h"
#include "game/loop.h"
#include "game/wolfkin_wave.h"
#include "game/wolfkin_max.h"
#include "game/will_maxfx.h"
#include "game/will_levels.h"
#include "render/tiles.h"
#include "content.h"

u8 will_corvin_mark_slot = 0xFF;
u8 will_corvin_mark_ticks;
u8 will_corvin_mark_damage;
u8 will_howl_giant_hits;
u8 will_vespine_swarm_ticks;

u8 will_vespine_swarm_dir;
u8 will_vespine_swarm_damage;

static u8 dir_toward(i16 dx, i16 dy) {
    u16 ax = dx < 0 ? (u16)-dx : (u16)dx;
    u16 ay = dy < 0 ? (u16)-dy : (u16)dy;
    if (ax > (ay << 1)) return dx < 0 ? 6 : 2;
    if (ay > (ax << 1)) return dy < 0 ? 0 : 4;
    if (dx >= 0) return dy < 0 ? 1 : 3;
    return dy < 0 ? 7 : 5;
}

// MAX volleys are one authored attack. Mark their overlapping pieces with
// the existing chord limiter so spectacle does not become a one-frame boss
// deletion while each lane can still hit a different ordinary monster.
static u8 max_spawn(i8 dx, i8 dy, u8 damage, u8 kind) {
    u8 shot = projectile_spawn_player(dx, dy, damage, kind);
    if (shot != 0xFF)
        entities[shot].ai_data[3] |= PROJ_FLAG_CONVERGENCE;
    return shot;
}

static u8 corvin_mark_aimed(u8 dir, u8 damage) {
    u8 i;
    u8 best = 0xFF;
    u16 best_score = 0xFFFF;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 dx, dy;
        i16 dot, cross;
        u16 score;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (!(e->flags & EF_ON_SCREEN) && !ENEMY_IS_COLOSSUS(e)) continue;
        if (ENEMY_IS_IMMORTAL_BUBBLE(e)) continue;   // #226: never a mark
        dx = (i16)(FIX8_TO_INT(e->x) + 4) - (i16)(player.x + 8);
        dy = (i16)(FIX8_TO_INT(e->y) + 4) - (i16)(player.y + 8);
        dot = (i16)(dx * dir8_dx[dir] + dy * dir8_dy[dir]);
        cross = (i16)(dx * dir8_dy[dir] - dy * dir8_dx[dir]);
        if (cross < 0) cross = -cross;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        // A foe in the chosen half-plane wins over a merely closer body.
        // Cross-track error then breaks ties, so B follows the same visible
        // aim used by Corvin's primary weapon and by controller play.
        score = (u16)dx + (u16)dy + ((u16)cross << 1);
        if (dot <= 0) score = (u16)(score + 1024);
        if (score < best_score) {
            best_score = score;
            best = i;
        }
    }
    if (best == 0xFF) return 0;
    will_corvin_mark_slot = best;
    will_corvin_mark_ticks = 180;
    will_corvin_mark_damage = damage;
    fx_spawn(SPR_FX_IMPACT, 6,
        (i16)FIX8_TO_INT(entities[best].x),
        (i16)FIX8_TO_INT(entities[best].y), 12);
    // One opening dart makes the mark responsive even before the next held-A
    // cadence. It is a single focus lane—not Murderstorm's five-way fan.
    {
        i16 tx = (i16)(FIX8_TO_INT(entities[best].x) + 4)
            - (i16)(player.x + 8);
        i16 ty = (i16)(FIX8_TO_INT(entities[best].y) + 4)
            - (i16)(player.y + 8);
        u8 lock_dir = dir_toward(tx, ty);
        i = projectile_spawn_player(
            dir8_dx[lock_dir], dir8_dy[lock_dir], damage, PROJ_SHURIKEN);
    }
    if (i != 0xFF) {
        // The opening raven is responsive but cannot repeatedly blender the
        // same large body. Two later lock-on dives carry the sustained mark.
        entities[i].hp = 1;
        entities[i].hitbox = 0xBB;
    }
    return 1;
}

u8 will_fire_signature(u8 dir, u8 damage) BANKED {
    u8 d;
    u8 shot;
    u8 made = 0;

    switch (player.class_id) {
        case 0:   // Wolfkin HOWL: eight crowd lanes, capped on Colossi
            will_howl_clear_nearby_shots();
            will_howl_giant_hits = 0;
            for (d = 0; d < 8; ++d) {
                shot = projectile_spawn_player(
                    dir8_dx[d], dir8_dy[d], damage, PROJ_SPIKE);
                if (shot != 0xFF) {
                    entities[shot].ai_data[3] |= PROJ_FLAG_HOWL;
                    made = 1;
                }
            }
            // Howl is a committed point-blank burst, not a durable shield.
            if (player.iframes < (room_weapon_surge_ticks ? 42 : 30))
                player.iframes = room_weapon_surge_ticks ? 42 : 30;
            sfx_play(SFX_ROAR);
            return 1; // the activation ward remains useful at entity capacity

        case 1:   // Sauran STONESKIN: timed shot/body shield
            player.shield_timer = room_weapon_surge_ticks ? 90 : 60;
            if (player.iframes < 8) player.iframes = 8;
            sfx_play(SFX_HIT);
            return 1;

        case 2:   // Corvin RAVEN MARK: aimed focus; no duplicate fan
            made = corvin_mark_aimed(dir,
                room_weapon_surge_ticks ? (u8)(damage + 1) : damage);
            if (made) sfx_play_weapon(PROJ_SHURIKEN);
            return made;

        case 3:   // Picsean UNDERTOW: directional bubble wall + guard
            shot = projectile_spawn_player(
                dir8_dx[dir], dir8_dy[dir], damage, PROJ_BUBBLE);
            if (shot != 0xFF && room_weapon_surge_ticks) entities[shot].hp++;
            shot = projectile_spawn_player(
                dir8_dx[(u8)((dir + 2) & 7)],
                dir8_dy[(u8)((dir + 2) & 7)], damage, PROJ_BUBBLE);
            if (shot != 0xFF && room_weapon_surge_ticks) entities[shot].hp++;
            shot = projectile_spawn_player(
                dir8_dx[(u8)((dir + 6) & 7)],
                dir8_dy[(u8)((dir + 6) & 7)], damage, PROJ_BUBBLE);
            if (shot != 0xFF && room_weapon_surge_ticks) entities[shot].hp++;
            if (player.shield_timer < (room_weapon_surge_ticks ? 112 : 100))
                player.shield_timer = room_weapon_surge_ticks ? 112 : 100;
            if (player.iframes < 8) player.iframes = 8;
            sfx_play_weapon(PROJ_BUBBLE);
            return 1;

        default:  // Vespine SWARM: six rotating stings over 1.6 seconds
            will_vespine_swarm_dir = dir;
            will_vespine_swarm_damage = (damage > 2) ? (u8)(damage - 2) : 1;
            if (room_weapon_surge_ticks) will_vespine_swarm_damage++;
            // 97 lets this frame's update launch the first aimed stinger,
            // followed by five turns at sixteen-frame intervals.
            will_vespine_swarm_ticks = VESPINE_SWARM_TICKS;
            if (player.iframes < (room_weapon_surge_ticks ? 28 : 18))
                player.iframes = room_weapon_surge_ticks ? 28 : 18;
            sfx_play_weapon(PROJ_SPIKE);
            return 1;
    }
}

u8 will_fire_max(u8 weapon_index, u8 dir, u8 damage) BANKED {
    u8 first = 0xFF;
    u8 shot;
    u8 d;
    u8 kind = (weapon_index < N_ITEMS) ? items[weapon_index].p2 : PROJ_BULLET;
    u8 level = player.will_level;
    if (!level) return 0;
    if (level > WILL_LEVEL_CAP) level = WILL_LEVEL_CAP;
    damage += (u8)(level - 1);
    // Every champion's MAX shares the Tide Vortex's 360-frame recast
    // lock; A stays an ordinary shot meanwhile (2026-11-17 max-Will v2).
    // The lock and the art are bound to the champion, not the held A
    // weapon: a merchant trade or floor swap must not steal Murderstorm,
    // Tide Vortex, or the other authored signatures.
    if (will_maxfx_locked()) return 0;
    // A at a puzzle switch strikes it and keeps the tier (#2063): the MAX
    // arts skip those tiles, so it was spent and the switch never flipped.
    if (will_strike_target_near(dir)) return 0;

    // Wolfkin's MAX splits by input (#438). A alone is the held Whirlwind;
    // with a direction it is the Sword Dive: the Moonfang lanes and the Will
    // wave fire once here, then wolfkin_max.c flies him out and home.
    // Ordinary A still follows the held implement after a swap; the MAX
    // does not.
    if (player.class_id == 0) {
        if (wolfkin_max_pad_neutral())
            return wolfkin_max_begin_spin(damage);
        kind = PROJ_SPIKE;
        // Mastery L1 is one claw lane and no crescent (#1682).
        d = will_levels_art();
        first = max_spawn(dir8_dx[dir], dir8_dy[dir],
            (u8)(damage + (d > 1 ? 3 : 1)), PROJ_SPIKE);
        if (d > 1) {
            max_spawn(dir8_dx[(u8)((dir + 1) & 7)],
                dir8_dy[(u8)((dir + 1) & 7)], (u8)(damage + 2), PROJ_SPIKE);
            max_spawn(dir8_dx[(u8)((dir + 7) & 7)],
                dir8_dy[(u8)((dir + 7) & 7)], (u8)(damage + 2), PROJ_SPIKE);
        }
        // The rush throws a wave of force ahead and guards his front while
        // the body dash lasts (2026-11-12 Will wave spec).
        if (first != 0xFF) {
            if (d > 1) wolfkin_wave_begin(dir, damage);
            will_maxfx_begin(0, dir, damage);   // claw scars + cross-rend
            wolfkin_max_begin_dive(dir, damage);
            will_levels_on_max_cast();   // last: this cast keeps its level
        }
    // Tail Spike — Thunderline Bastion; Featherbarb — Murderstorm Eclipse.
    // Authored controllers in bank 30 own their art, sound and hits.
    } else if (player.class_id == 1) {
        return will_maxfx_begin(1, dir, damage);
    } else if (player.class_id == 2) {
        return will_maxfx_begin(2, dir, damage);
    // BubbleBolt — Tide Vortex. Four spiral arms spin out from Picsean and
    // grow until the front has swept the whole visible room, hitting every
    // body it passes and washing out hostile shots (2026-11-15 spec).
    } else if (player.class_id == 3) {
        // The shared 360-frame recast lock is checked above.
        picsean_vortex_slow_charge = 0;
        picsean_vortex_begin(damage);
        room_shake(2, 12);
        sfx_play(SFX_ROAR);
        will_levels_on_max_cast();   // the art fired is the cap's (§3.3)
        return 1;
    // Stinger — Royal Stinger and Venom Sac.
    } else if (player.class_id == 4) {
        return will_maxfx_begin(4, dir, damage);
    // Rift Flail — Worldwheel. A close eight-way sweep clears breathing room.
    } else if (kind == PROJ_FLAIL) {
        for (d = 0; d < 8; ++d) {
            shot = max_spawn(dir8_dx[d], dir8_dy[d],
                (u8)(damage + 3), PROJ_FLAIL);
            if (first == 0xFF) first = shot;
        }
    // Astral Spear (and future spear-class weapons) — Farstrike.
    } else if (kind == PROJ_SPEAR) {
        first = max_spawn(dir8_dx[dir], dir8_dy[dir],
            (u8)(damage + 5), PROJ_SPEAR);
        if (first != 0xFF) {
            entities[first].state_timer = 64;
            entities[first].hp = 8;
            entities[first].hitbox = 0x99;
        }
    // Generated future weapons receive a useful three-lane expression until
    // content gives them a bespoke branch above.
    } else {
        first = max_spawn(dir8_dx[dir], dir8_dy[dir],
            (u8)(damage + 3), kind);
        max_spawn(dir8_dx[(u8)((dir + 1) & 7)],
            dir8_dy[(u8)((dir + 1) & 7)], (u8)(damage + 2), kind);
        max_spawn(dir8_dx[(u8)((dir + 7) & 7)],
            dir8_dy[(u8)((dir + 7) & 7)], (u8)(damage + 2), kind);
    }

    if (first != 0xFF) {
        if (level > 1) {
            if (kind == PROJ_SPEAR || weapon_index == classes[1].starter_weapon) {
                entities[first].hp = (u8)(entities[first].hp + level);
                entities[first].state_timer += (u8)(level * 8);
                for (d = 1; d < level; ++d) {
                    i8 side;
                    for (side = -1; side <= 1; side += 2) {
                        shot = max_spawn(dir8_dx[dir], dir8_dy[dir],
                            damage, PROJ_SPEAR);
                        if (shot != 0xFF) {
                            entities[shot].x += dir8_dy[dir] * side * d * 5;
                            entities[shot].y -= dir8_dx[dir] * side * d * 5;
                            entities[shot].hp = (u8)(2 + level);
                            entities[shot].state_timer = (u8)(40 + level * 8);
                        }
                    }
                }
            } else if (kind == PROJ_SHURIKEN || kind == PROJ_BUBBLE) {
                for (d = 3; d <= (level == 4 ? 5 : 3); d += 2) {
                    shot = max_spawn(dir8_dx[(dir + d) & 7],
                        dir8_dy[(dir + d) & 7], damage, kind);
                    if (shot != 0xFF) entities[shot].hp = level;
                }
                if (level >= 3) {
                    shot = max_spawn(dir8_dx[(dir + 4) & 7],
                        dir8_dy[(dir + 4) & 7], damage, kind);
                    if (shot != 0xFF) entities[shot].hp = level;
                }
            } else {
                for (d = 2; d < level + 1 && d < 4; ++d) {
                    max_spawn(dir8_dx[(dir + d) & 7], dir8_dy[(dir + d) & 7],
                        damage, kind);
                    max_spawn(dir8_dx[(dir + 8 - d) & 7], dir8_dy[(dir + 8 - d) & 7],
                        damage, kind);
                }
                if (level == 4)
                    max_spawn(dir8_dx[(dir + 4) & 7], dir8_dy[(dir + 4) & 7],
                        damage, kind);
            }
        }
        room_shake(2, 12);
        // Moonfang voices its own dash-cut and cross-rend (max-Will v2).
        if (player.class_id) sfx_play(SFX_ROAR);
        return 1;
    }
    return 0;
}
