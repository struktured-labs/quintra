#pragma bank 16
// Cold player-shot damage. The miss scan stays in bank 3 and must not carry
// this frame: SDCC spills every local of the function that contains both.
#include "game/briar_crown.h"
#include "game/bullet_kit.h"
#include "game/frost_wyrm.h"
#include "game/bogheart.h"
#include "game/hydra_huge.h"
#include "game/harkstone.h"
#include "audio/sfx.h"
#include "game/boss_flash.h"
#include "game/hexa_boss.h"
#include "game/fight_relief.h"
#include "game/boss_rush.h"
#include "content.h"
#include "render/large_boss.h"
#include "audio/boss_voice.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/combat.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/enemy_bubble.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/powerup.h"
#include "game/rare_enemy.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/will.h"
#include "game/magic.h"
#include "render/tiles.h"
#include "content.h"
#include "game/enemy_def.h"
#include "game/colossus_guard.h"
#include "game/kiln_pack.h"
#include "game/rush_escalate.h"
#include "game/boss_rush.h"
#include "game/claw_knock.h"
#include "game/claw_forms.h"
#include "game/boss_arena.h"
#include "game/duskharrow.h"
#include "game/sun_golem.h"
#include "game/boss_bar.h"
extern u8 large_boss_index;

u8 combat_defeat_enemy(u8 j, u8 i, u8 weak) BANKED;
u8 status_enemy_effective_poise(u8 idx, u8 poise) BANKED;
u8 status_enemy_hit_damage(u8 idx, u8 damage) BANKED;

// #1545: a post-win descent Colossus loses stage_boss_descent_dealt_pct of
// each hero hit (content descent_dealt_pct, per silhouette), with a carried
// remainder, so the silhouettes that fall in a minute at their u8 HP ceiling
// last the minutes the descent asks for. Not static: a test hook like
// colossus_soak_carry (FIGHT_SOAK_OFF turns the share off).
u8 descent_dealt_carry;

static u8 descent_dealt(u8 dmg) {
    u16 v;
    if (descent_dealt_carry == FIGHT_SOAK_OFF) return dmg;
    v = (u16)((u16)dmg * stage_boss_descent_dealt_pct[
            (u8)(run_state.bosses_beaten % N_STAGES)] + descent_dealt_carry);
    descent_dealt_carry = (u8)(v % 100);
    return (u8)(v / 100);
}

/* BSS, not a function-local: two 16-byte enemy_def_t copies on this
   BANKED frame made the shot-hit stack 40 bytes and could prevent
   hit_body from applying a status after the impact FX. */
static enemy_def_t combat_edef;


static void knockback_enemy(entity_t *e, i8 bvx, i8 bvy, u8 poise) {
    u8 n;
    if (poise >= 3) return;
    {
        i8 kx = (bvx > 0) ? 1 : (bvx < 0) ? -1 : 0;
        i8 ky = (bvy > 0) ? 1 : (bvy < 0) ? -1 : 0;
        for (n = 0; n < 3; ++n) enemy_try_step(e, kx, ky);
    }
}

u8 combat_apply_player_shot_hit(entity_t *shot, u8 i, entity_t *ej,
                                       u8 j, u8 *giant_hits) BANKED {
    u8 eid, weakness, poise, dmg;
    u8 shot_spent_for_split = 0;
    u8 weak, guarded = 0;

    eid = ej->ai_data[0];
    // A part body (#1301): boss_box_overlap passed the shot through; only a
    // live PART_HURT part takes it (ARENA_HIT_PART names which).
    if (ARENA_BODY && j == large_boss_index && !boss_arena_shot_part(shot))
        return 0;
    // #1266: the hookshot strikes once, from hookshot.c as it latches; the
    // body scan never hurts with it.
    if ((shot->ai_data[6] == PROJ_AUX_HOOKSHOT && shot->ai_data[4] != HOOK_STRIKE)
        || shot->ai_data[6] == PROJ_AUX_FUSE_BOMB) return 0;
    // #1467: Briar Crown's shut crown turns every path away here: shots,
    // blades, splash, and the spell, Vortex and Max-Will carriers.
    if (briar_reject(i, j)) return 1;
    // #1904, #1910: a batted orb asks the boss first: it may open his guard.
    if (shot->ai_data[6] == KIT_BATTED && kit_bat_home(i, j)) return 1;
    // #1505: the Frost Wyrm's shut head (and its eyes' pin in the whiteout)
    // turns splash away too; a blast skips the body scan's wyrm_shot.
    if (wyrm_shut(j) || bog_shut(j) || hydra_shut(j)) return 1;
    // #1522: so does Harkstone's shut stone. A splash blast never reaches
    // the large-boss branch that asks the armour (#1445), so the gate is
    // here, where every path to the body passes. 0, not 1: the stone takes
    // nothing and the blast's sweep goes on to any other body in reach,
    // as the direct-shot armour passes a shot on (hydra_huge_coil_hit).
    if (harkstone_shut(j)) return 0;
    // Per-volley cap of 2 copy hits on boss parts, counted only when the
    // copy actually overlaps a boss/miniboss body (not mid-air, not minions).
    if (shot->ai_data[3] & PROJ_FLAG_PU_COPY) {
        u8 boss_part = (j == large_boss_index);
        if (hexa_boss_active && j == hexa_core_entity) boss_part = 1;
        if (run_state_is_miniboss()
            && (eid == ENEMY_STONE_SENTINEL || eid == ENEMY_STAGE_REAPER))
            boss_part = 1;
        if (boss_part && !powerup_copy_hit_ok()) return 0;
    }
    // #316: a note crawler is not a target at all; every shot flies on.
    if (ENEMY_IS_NOTE_CRAWLER(ej)) return 0;
    if (shot->ai_data[6] == PROJ_AUX_BOOMERANG) {
        if (!(ej->flags & (EF_ELITE | EF_ALPHA | EF_RARE))
            && eid != ENEMY_STONE_SENTINEL
            && eid != ENEMY_STAGE_REAPER
            && ej->ai_data[2] != ENEMY_AUX_BELLWARDEN
            && enemy_status_kind[j] != QSTATUS_STOP) {
            status_enemy_apply(j, QSTATUS_STOP, 14);
        }
        return 0;
    }
    if (eid == ENEMY_BUBBLE && ej->ai_data[2] == ENEMY_AUX_BUBBLE_IMMORTAL) {
        if (bubble_reject_hit(i, j)) return 1;
    }
    // Keep specialist rejection out of the miss scan's stack frame. The
    // helper is entered only for authored armor, shell, or projection
    // bodies—not every ordinary contact.
    {
        u8 armor = (eid == ENEMY_FACET_RAM || eid == ENEMY_FOLD_STAR
            || eid == ENEMY_HUE_MIMIC);
        if (!armor && eid < N_ENEMIES) {
            enemy_load_def(eid, &combat_edef);
            armor = (combat_edef.ai_kind == AI_COUNTER_GUARD);
        }
        if (armor) {
            enemy_special_reject_hit(i, j);
            // Projectile retirement is the authoritative rejection result.
            if (!(shot->flags & EF_ACTIVE)) return 1;
        }
    }
    // Fang Forms is a two-body cleave, not two consecutive damage ticks
    // against one overlapping body. Preserve the projectile so it can
    // strike a different enemy farther down the same lane.
    if (PROJ_IS_WOLFKIN_BLADE(shot)
        || shot->ai_data[6] == PROJ_AUX_SWORD_BEAM) {
        if (shot->ai_data[6] != PROJ_AUX_SWORD_BEAM
            && !wolfkin_sword_live(shot)) return 0;
        if (wolfkin_sword_already_hit(j)) return 0;
    }
    // Fang and piercing spells (Blizzard) remember a locked-out body. A
    // spell has no aux kind, so a counter in another shot's ai_data[7]
    // never reads as a spell tag here.
    if ((shot->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
         || (!shot->ai_data[6] && MAGIC_IS_SHOT(shot)))
        && shot->ai_data[5] == j) return 0;
    if (eid == ENEMY_STONE_SENTINEL && ej->ai_data[3]
        && (shot->ai_data[3] & PROJ_FLAG_CONVERGENCE)) {
        if ((*giant_hits) >= 4) {
            entity_kill(i);
            return 1;
        }
        (*giant_hits)++;
    }
    if (eid == ENEMY_STONE_SENTINEL && ej->ai_data[3]
        && (shot->ai_data[3] & PROJ_FLAG_HOWL)) {
        if (will_howl_giant_hits >= WILL_HOWL_GIANT_HIT_CAP) {
            entity_kill(i);
            return 1;
        }
        will_howl_giant_hits++;
        // Each Howl lane may touch this giant only once. It retains its
        // normal pierce value against separate crowd bodies.
        shot->hp = 1;
    }
    weakness = 0;
    poise = 0;
    if (eid < N_ENEMIES) {
        enemy_load_def(eid, &combat_edef);
        weakness = combat_edef.stats.weakness;
        poise = combat_edef.stats.poise;
    }
    // Large bosses reuse the Stone Sentinel definition but must not inherit
    // its lightning-only weakness, and they have no elemental weakness.
    if (eid == ENEMY_STONE_SENTINEL && ej->ai_data[3]) weakness = 0;
    poise = status_enemy_effective_poise(j, poise);

    dmg = shot->damage;
    weak = (shot->ai_data[1] & weakness) ? 1 : 0;
    if (weak) {
        dmg = (u8)(dmg + ((dmg + 1) >> 1));
        if (player.class_id == 4) dmg++;
    }
    if (rng_percent()
        < (u8)(status_player_effective_stat(QSTATUS_STAT_LCK) * 5))
        dmg = (u8)(dmg << 1);
    if (player.class_id == 2 && will_corvin_mark_ticks
        && j == will_corvin_mark_slot) {
        dmg = (u8)(dmg + WILL_CORVIN_MARK_BONUS);
    }
    if (player.hp <= 2 && player.hp > 0) dmg++;
    if (dmg == 0) dmg = 1;
    /* #210: Claw Sword form, before every cap below. */
    if (PROJ_IS_WOLFKIN_BLADE(shot) || shot->ai_data[6] == PROJ_AUX_SWORD_BEAM)
        dmg = claw_form_hit(shot, j, dmg);
    dmg = status_enemy_hit_damage(j, dmg);
    if (j == room_encounter_target && room_return_echo_kind >= 4) {
        dmg = dungeon_return_hit_damage(dmg);
        if (!dmg) {
            entity_kill(i);
            return 1;
        }
    }
    if (PROJ_IS_WOLFKIN_BLADE(shot)
        || shot->ai_data[6] == PROJ_AUX_SWORD_BEAM)
        wolfkin_sword_mark_hit(j);
    if (shot->ai_data[6] == PROJ_AUX_WOLFKIN_FANG)
        shot->ai_data[5] = j;

    if (ej->ai_data[0] == ENEMY_STONE_SENTINEL
        && ej->ai_data[3]
        && ej->ai_data[2] <= 8) {
        // Crystal and Verdant were uncapped (up to 12 a hit); they take 4.
        u8 cap = RUN_IS_EASY() ? 5 : ej->ai_data[2] >= 2 ? 3 : 4;
        if (shot->ai_data[6] == KIT_BATTED) dmg = KIT_BAT_DAMAGE;
        else if (dmg > cap) dmg = cap;
        // Colossus guard credit (#323): see colossus_guard.c. Authored
        // volleys (Spirit Convergence, Will MAX, Oath, Howl) already obey
        // their per-giant hit caps above, so the guard only meters ordinary
        // fire, power-up copies included. Cinder Rex (Ember, stage index
        // 2) is exempt: its head window already meters damage (#277
        // measured twenty even hits a bar), and a guard on top only
        // lengthened the Ember fight and its status deaths.
        // Boss Rush rally ward (rush_escalate.c): the boss clinks until its
        // minions fall or the ward times out.
        // The ward byte is borrowed scratch, so only a Rush fight reads it.
        if (rush_active && rush_ward_slot1 == (u8)(j + 1)) guarded = 1;
        else if (shot->ai_data[6] != KIT_BATTED
            && (ej->ai_data[3] & 1) && ej->ai_data[2] != 2
            && ((shot->ai_data[3] & PROJ_FLAG_PU_COPY)
                || !(shot->ai_data[3] & (PROJ_FLAG_CONVERGENCE | PROJ_FLAG_HOWL)))
            && colossus_guard_refuses(dmg)) guarded = 1;
    }
    if (ej->ai_data[0] == ENEMY_STONE_SENTINEL
        && (ej->ai_data[3] & 1)
        && ej->ai_data[2] == HEXA_STAGE) {
        dmg = hexa_filter_damage(dmg);
        if (!dmg) {
            entity_kill(i);
            return 1;
        }
    }


    if (boss_link_active && boss_link_reflect(ej, shot, dmg)) {
        entity_kill(i);
        return 1;
    }
    if (guarded) {
        // Spent like a hit (pierce, blade lockout) but no damage. Not the
        // armour's ricochet (#1657 review): the guard refuses a volley's
        // later shots into an OPEN core, which must never sound shut.
        sfx_play(SFX_TICK);
        goto spent;
    }
    if (shot->ai_data[3] & PROJ_FLAG_SPLASH) {
        shot->ai_data[3] &= (u8)~PROJ_FLAG_SPLASH;
        projectile_spawn_splash(
            FIX8_TO_INT(shot->x) + 3,
            FIX8_TO_INT(shot->y) + 3,
            dmg > 1 ? (u8)((dmg + 1) >> 1) : 1, j);
    }

    // #1545: a post-win descent Colossus (not Boss Rush, not Hexa Dragmar)
    // loses its silhouette's share of a hit that lands. Applied here, after
    // the Soul Link reflect, the guard and the splash, so those still see
    // the full hit. A hit the share rounds to 0 still flashes, knocks back
    // and sounds as a hit: it costs no HP.
    if (ej->ai_data[0] == ENEMY_STONE_SENTINEL && (ej->ai_data[3] & 1)
        && ej->ai_data[2] != HEXA_STAGE && !hexa_boss_active
        && run_state.bosses_beaten >= BOSSES_TO_WIN && !rush_active)
        dmg = descent_dealt(dmg);

    // #1582: Duskharrow's Harvest recovery takes every shot double.
    dmg = dusk_dealt(j, dmg);
    // #1583: the Sun Golem's heart lies open after a Solar Judgment. The
    // WRAM flag keeps the bank-58 call out of every other fight's hits
    // (Briar Crown's frame floor, test_perf_survey).
    if (sg_live) dmg = sun_dealt(j, dmg);
    // #1738: a hit cut to 0 took nothing off a Colossus, so it must not
    // sound or look like one that did.
    if (!dmg && ENEMY_IS_COLOSSUS(ej)) {
        sfx_play(SFX_TICK);
        goto spent;
    }
    // #1753: one Kilnback takes several hits. After the test above: a hit
    // its cap rounds to 0 still landed, and shows it.
    if (cinder_pack_active) dmg = kiln_pack_dealt(j, dmg);
    magic_hit_status(j, i, ej->hp > dmg);
    if (ej->hp > dmg) {
        ej->hp = (u8)(ej->hp - dmg);
        ej->ai_data[7] = weak ? 7 : 4;
        // #1657: a hit that lands on a Colossus is an impact, never a tick:
        // the heavier sound (below) and the bar jolts. Its armour's catch
        // is the opposite (sfx_play_armour). The white flash is boss_flash.c's
        // (#1738), started by the HP drop, off ai_data[7], which stays the
        // volley tell's. Harkstone alone holds a second beat: the other
        // fights were tuned on one beat of hit-stop.
        if (ej->ai_data[0] == ENEMY_STONE_SENTINEL && (ej->ai_data[3] & 1)) {
            boss_bar_jolt_start();
            if (ej->ai_data[2] == HARK_SKIN) {
                ej->ai_data[7] = 7;
                if (g_hitstop < 2) g_hitstop = 2;
            }
        }
        if (!(shot->ai_data[3] & PROJ_FLAG_WILL_WAVE)) {
            i8 kvx = shot->vx, kvy = shot->vy;
            if (!kvx && !kvy) {   /* #447: see claw_knock.c */
                u8 d = claw_knock_dir(shot, ej);
                kvx = (i8)((d & 3) - 1);
                kvy = (i8)((d >> 2) - 1);
            }
            knockback_enemy(ej, kvx, kvy, poise);
        }
        /* #544: the MAX Whirlwind never freezes the world: it is one
         * continuous turn, and a crowd would stall it on every cut. */
        if (!claw_is_whirlwind(shot)
            && g_hitstop < (weak ? 2 : 1)) g_hitstop = weak ? 2 : 1;
        if (weak) {
            i16 hx = FIX8_TO_INT(ej->x) + 4;
            i16 hy = FIX8_TO_INT(ej->y) + 4;
            fx_spawn(SPR_FX_IMPACT, 3, hx, hy, 10);
            sfx_play(SFX_WEAK);
        } else if (ej->ai_data[0] == ENEMY_STONE_SENTINEL
                   && (ej->ai_data[3] & 1)) {
            // #1738: every Colossus's hit is the impact (#1657 had it on
            // Harkstone alone). The voice first: its CH4 growl would
            // overwrite the crunch.
            boss_voice(ej->ai_data[2], BOSS_VOICE_PAIN);
            sfx_play_boss_hit();
            boss_hit_burst((i16)FIX8_TO_INT(shot->x), (i16)FIX8_TO_INT(shot->y));
            guarded = 2;               // its spark replaces the one below
        } else {
            sfx_play(SFX_HIT);
        }
    } else {
        shot_spent_for_split = combat_defeat_enemy(j, i, weak);
    }
spent:
    if (shot_spent_for_split) return 1;
    // #210 slice 4: a Claw Sword form pops its own tile, in its own colour,
    // off the struck body (claw_knock.c).
    if (claw_form_pop(shot))
        claw_pop_spawn(j);
    else if (guarded != 2)
        fx_spawn(SPR_FX_IMPACT, 2,
            (i16)FIX8_TO_INT(shot->x),
            (i16)FIX8_TO_INT(shot->y), 4);
    if (shot->hp <= 1) {
        entity_kill(i);
        return 1;
    }
    shot->hp--;
    return 0;
}

