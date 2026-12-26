#pragma bank 58   /* pinned: enemy_hexa.c's 47 has no room */
// Hexa Dragmar's heads and their broods: the fight's rules (#1818, #1300).
// See hexa_heads.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_arena.h"
#include "game/boss_doom.h"
#include "game/boss_rush.h"
#include "game/bullet_kit.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_brood_art.h"
#include "game/hexa_curtain.h"
#include "game/hexa_doom.h"
#include "game/hexa_fall.h"
#include "game/hexa_heads.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/status.h"
#include "render/hexa_bg.h"
#include "render/hexa_open.h"
#include "render/hexa_sanctum_art.h"
#include "render/hexa_tell.h"
#include "render/tiles.h"
#include "content.h"

u8 hexa_head_hp[5];
u8 hexa_head_open;
u8 hexa_head_t;
u8 hexa_heads_out;
u8 hexa_heads_busy;
u8 hexa_brood_slot[HEXA_BROOD_CAP];
u8 hexa_brood_owed;     // hatchlings the challenger still owes: unspawned + alive
u8 hexa_brood_unspawned;
u8 hexa_heart_open;
static u8 heart_hp;     // the heart's HP once open (Boss Rush scales it)
static u8 foe;          // the challenger, or HEXA_NO_HEAD
static u8 last;         // the challenger before it
static u8 cracked;      // bit k: head k's first brood has begun
static u8 firsts;       // how many have
static u8 first_on;     // the challenger's brood is its first
static u8 break_h, break_t;      // the head breaking, and the step it is at
static u8 bar;          // the boss bar while the heart is shut

static const u8 head_x[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 head_y[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;
// Round the coil: Sauran, Wolfkin, Corvin, Vespine, Picsean.
static const u8 next_head[5] = { 2, 0, 4, 1, 3 };
static const u8 phase_of[5] = { 0, 1, 1, 2, 2 };       // by heads out
// The k-th first brood's size, and the bar's points still to come after k.
static const u8 brood_n[5] = { HEXA_BROOD_1, HEXA_BROOD_2, HEXA_BROOD_2, HEXA_BROOD_3, HEXA_BROOD_3 };
static const u8 later[6] = { HEXA_BROOD_1 + 2 * HEXA_BROOD_2 + 2 * HEXA_BROOD_3,
    2 * HEXA_BROOD_2 + 2 * HEXA_BROOD_3, HEXA_BROOD_2 + 2 * HEXA_BROOD_3,
    2 * HEXA_BROOD_3, HEXA_BROOD_3, 0 };

// One ordinary enemy per class aspect, steering or anchored, no pathing:
// Wolfkin's charger, Sauran's counter guard, Corvin's shooter, Picsean's
// leech, Vespine's hornet.
const u8 hexa_brood_eid[5] = {
    ENEMY_ROPE, ENEMY_ECHO_GUARD, ENEMY_WISP, ENEMY_GLOAM_LEECH, ENEMY_HORNET
};
// Each head's summoning point: the top-left of an open 2x2 floor patch
// (no body art, so a burning coil's BG priority never hides the brood)
// 30-40 px from its head (scripts/test_hexa_dragmar.py checks the map).
const u8 hexa_brood_x[5] = { 64, 40, 80, 200, 192 };
const u8 hexa_brood_y[5] = { 16, 104, 32, 176, 64 };

// What is left of the fight, summed again after every change.
static void sum(void) {
    u8 k;
    bar = (u8)(heart_hp + later[firsts]);
    for (k = 0; k < 5; ++k) bar = (u8)(bar + hexa_head_hp[k]);
    if (foe != HEXA_NO_HEAD && first_on) bar = (u8)(bar + hexa_brood_owed);
}

u8 hexa_heads_reset(void) BANKED {
    u8 k, hp = HEXA_HEAD_HP;
    heart_hp = HEXA_HEART_HP;
    // #813: Boss Rush fight 10 keeps the rush's finale share as the heart's,
    // each head's and each hatchling's HP, never as more of them.
    if (rush_active) {
        heart_hp = rush_colossus_hp(HEXA_STAGE, HEXA_HEART_HP);
        hp = rush_colossus_hp(HEXA_STAGE, HEXA_HEAD_HP);
    }
    for (k = 0; k < 5; ++k) hexa_head_hp[k] = hp;
    for (k = 0; k < HEXA_BROOD_CAP; ++k) hexa_brood_slot[k] = 0xFF;
    hexa_head_open = foe = HEXA_NO_HEAD;
    last = 3;                    // Sauran's head, beside the hero, is first
    hexa_head_t = hexa_heads_out = hexa_heads_busy = 0;
    cracked = firsts = break_t = 0;
    hexa_brood_owed = hexa_brood_unspawned = hexa_heart_open = 0;
    hexa_open_reset();
    sum();
    return bar;
}

static u8 off_view(u8 x, u8 y) {
    return (x < room_camera_x || (u8)(x - room_camera_x) >= ROOM_VIEW_W_PX
            || y < room_camera_y || (u8)(y - room_camera_y) >= ROOM_VIEW_H_PX) ? 1 : 0;
}

// The challenger summons a hatchling at its floor point, if it still owes one
// and fewer than HEXA_BROOD_CAP are alive (two hornets: their swarm costs 8% of
// a frame each, and three put the last act under its frame floor). A full entity table just waits for
// the next turn. The summon is the head's, never the core's: a Mute a Hex ring
// left on the closed core must not cancel it.
static void summon(void) {
    u8 k, idx, actor, slot = 0xFF;
    entity_t *b;
    if (!hexa_brood_unspawned) return;
    for (k = foe == 4; k < HEXA_BROOD_CAP; ++k)
        if (hexa_brood_slot[k] == 0xFF) slot = k;
    if (slot == 0xFF) return;
    actor = status_enemy_actor;
    status_enemy_actor = 0xFF;
    idx = enemy_spawn(hexa_brood_eid[foe], 0, 0);
    status_enemy_actor = actor;
    if (idx == 0xFF) return;
    b = &entities[idx];
    b->x = hexa_brood_x[foe];
    b->y = hexa_brood_y[foe];
    if (rush_active) b->hp = rush_colossus_hp(HEXA_STAGE, b->hp);
    hexa_brood_dress(idx, foe);    // its own hatchling art (#1300)
    hexa_brood_slot[slot] = idx;
    hexa_brood_unspawned--;
    fx_spawn(SPR_FX_IMPACT, 6, (i16)b->x, (i16)b->y, 12);
    // One arriving out of view is cued at the edge (#1301's arrows).
    if (off_view((u8)(b->x + 8), (u8)(b->y + 8)))
        (void)boss_arena_cue((u8)(b->x + 8), (u8)(b->y + 8), 90, 0);
}

u8 hexa_heads_turn(void) BANKED {
    u8 bit;
    if (hexa_heart_open || hexa_heads_out == 5) return HEXA_NO_HEAD;
    if (foe == HEXA_NO_HEAD) {
        // The next standing head round the coil: at most four others first.
        do { last = next_head[last]; } while (hexa_limb_state[last] == HEXA_LIMB_BROKEN);
        foe = last;
        bit = (u8)(1u << foe);
        if (cracked & bit) {
            hexa_brood_owed = (u8)((brood_n[hexa_heads_out] + 1) >> 1);
            first_on = 0;
        } else {
            cracked |= bit;
            hexa_brood_owed = brood_n[firsts++];
            first_on = 1;
        }
        hexa_brood_unspawned = hexa_brood_owed;
        sum();
    }
    summon();
    return foe;
}

// A slot whose body died (or was reused by a shot or a pickup) is released,
// and counts as cleared.
static void count_brood(void) {
    u8 k, s;
    entity_t *b;
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        s = hexa_brood_slot[k];
        if (s == 0xFF) continue;
        b = &entities[s];
        if (!(b->flags & EF_ACTIVE) || b->type != ENT_ENEMY
            || b->ai_data[0] != hexa_brood_eid[last]) {
            hexa_brood_slot[k] = 0xFF;
            if (hexa_brood_owed) hexa_brood_owed--;
            sum();
            hexa_tell_fell();
            continue;
        }
        // Its hurt face after a hit: one of them a tick is soon enough.
        if ((entity_anim_counter & 3) == k) hexa_brood_look(s, last);
    }
}

// A hatchling out of view sleeps where it stands (entity.c ticks only bodies
// on camera). When none is in view, every 128 frames the first live one is
// cued at the view's edge, so the hero can always find it.
static void recue(void) {
    u8 k, s, first = 0xFF;
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        s = hexa_brood_slot[k];
        if (s == 0xFF) continue;
        if (entities[s].flags & EF_ON_SCREEN) return;
        if (first == 0xFF) first = s;
    }
    if (first != 0xFF)
        (void)boss_arena_cue((u8)(entities[first].x + 8), (u8)(entities[first].y + 8), 90, 0);
}

static void wipe_shots(void) {
    u8 i;
    kit_stream.left = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_PROJECTILE && (entities[i].flags & EF_ACTIVE)
            && !(entities[i].flags & EF_PLAYER_PROJ)) entity_kill(i);
}

// Four sparks thrown off head k.
static void burst(u8 k) {
    u8 i, f;
    for (i = 0; i < 4; ++i) {
        f = fx_spawn(SPR_FX_IMPACT, 5, (i16)head_x[k] - 4, (i16)head_y[k], 14);
        if (f == 0xFF) return;
        entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;    // moves by vx, vy
        entities[f].vx = (i & 1) ? 2 : -2;
        entities[f].vy = (i & 2) ? 1 : -2;
    }
}

static void open_head(u8 k) {
    hexa_head_open = k;
    hexa_heads_busy = 1;
    hexa_limb_timer[k] = 0;
    hexa_limb_state[k] = HEXA_LIMB_RECOVERY;
    hexa_open_show(k);
    burst(k);
}

// The challenger's brood is gone: its armour cracks, and it drops.
static void crack(void) {
    hexa_curtain_end();
    hexa_flinch();
    wipe_shots();
    hexa_spotlight_limb = 0xFF;
    hexa_spotlight_timer = 60;
    hexa_head_t = RUN_IS_EASY() ? HEXA_OPEN_EASY_TICKS : HEXA_OPEN_TICKS;
    open_head(foe);
    room_shake(1, 12);
    sfx_play(SFX_WEAK);
    hexa_tell_phase();
}

static void shut(void) {
    u8 k = hexa_head_open;
    hexa_open_hide();
    hexa_head_open = HEXA_NO_HEAD;
    hexa_heads_busy = 0;
    hexa_limb_state[k] = HEXA_LIMB_IDLE;
    hexa_limb_timer[k] = 60;
    sfx_play(SFX_BLOCK);
}

void hexa_heads_omen(u8 k) BANKED { open_head(k); hexa_head_t = 0; }

static void knock_out(u8 k) {
    u8 bit = (u8)(1u << k);
    if (hexa_head_open == k) {
        hexa_open_hide();
        hexa_head_open = HEXA_NO_HEAD;
    }
    hexa_limb_state[k] = HEXA_LIMB_BROKEN;
    hexa_limb_timer[k] = 0;
    ++hexa_heads_out;
    if (!(cracked & bit)) { cracked |= bit; ++firsts; }
    if (foe == k) {
        foe = HEXA_NO_HEAD;
        hexa_brood_owed = hexa_brood_unspawned = 0;
    }
    sum();
    break_h = k;
    break_t = 1;
    hexa_heads_busy = 1;
    burst(k);
    room_shake(2, 18);
    sfx_play(SFX_DEATH);
}

// The next act begins, or the heart opens: the shots are wiped, it roars, the
// heart's colours and the arena camera follow.
static void recoil(void) {
    wipe_shots();
    sfx_play(SFX_ROAR);
    room_shake(1, 16);
    hexa_bg_set_phase(hexa_phase, hexa_spotlight_limb);
    hexa_tell_phase();
    boss_arena_set_phase(hexa_phase);
}

static void rules(void) {
    u8 k;
    if (break_t) {
        if (!hexa_fall_break(break_h, break_t++)) return;
        break_t = 0;
        hexa_heads_busy = hexa_head_open != HEXA_NO_HEAD;
    }
    for (k = 0; k < 5; ++k)
        if (!hexa_head_hp[k] && hexa_limb_state[k] != HEXA_LIMB_BROKEN) {
            knock_out(k);
            return;
        }
    if (HEXA_DOOM_STATE == DOOM_OMEN) return;
    if (hexa_head_open != HEXA_NO_HEAD) {
        if (!hexa_open_ready) return;
        if (hexa_head_t) { --hexa_head_t; return; }
        // The Breath's head only shuts its mouth. A missed challenger loses
        // the turn.
        if (hexa_head_open == foe && !hexa_brood_owed) foe = HEXA_NO_HEAD;
        shut();
        return;
    }
    if (HEXA_DOOM_STATE) return;
    if (hexa_heads_out == 5) {
        hexa_heart_open = 1;
        hexa_phase = 2;
        entities[hexa_core_entity].hp = heart_hp;
        recoil();
        return;
    }
    if (hexa_phase != phase_of[hexa_heads_out]) {
        hexa_phase = phase_of[hexa_heads_out];
        recoil();
    }
    if (foe == HEXA_NO_HEAD) return;
    count_brood();
    if (!(entity_anim_counter & 127)) recue();
    if (!hexa_brood_owed) crack();
}

void hexa_heads_tick(entity_t *e) BANKED {
    hexa_open_tick();
    if (!hexa_heart_open) rules();
    if (hexa_heart_open) return;
    // Rewritten every tick, so Miasma, a DOT or a linked hit never drains it.
    e->hp = bar;
}

u8 hexa_head_hit(u8 dmg) BANKED {
    u8 k = hexa_head_open;
    if (k == HEXA_NO_HEAD || !hexa_head_hp[k]) return 0;
    if (dmg > 3) dmg = 3;
    if (!dmg) dmg = 1;
    if (dmg > hexa_head_hp[k]) dmg = hexa_head_hp[k];
    hexa_head_hp[k] -= dmg;
    sum();
    hexa_open_jolt();
    if (hexa_lane_hp) hexa_doom_hit(dmg);
    return dmg;
}

void hexa_heads_repaint(void) BANKED {
    u8 k;
    for (k = 0; k < 5; ++k)
        if (hexa_limb_state[k] == HEXA_LIMB_BROKEN && !(break_t && break_h == k))
            hexa_fall_restamp(k);
    if (break_t) break_t = 1;
    hexa_open_repaint();
}
