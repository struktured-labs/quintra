#pragma bank 255
// Hexa Dragmar. Five class limbs tick independently. The spotlight and the
// fairness shunt never pause another limb's state machine.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_arena.h"
#include "game/boss_doom.h"
#include "game/boss_projectile.h"
#include "game/boss_rush.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_brood_art.h"
#include "game/hexa_curtain.h"
#include "game/hexa_doom.h"
#include "game/hexa_fall.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/status.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"
#include "render/hexa_tell.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"

u8 hexa_boss_active;
u8 hexa_core_entity;
u8 hexa_spotlight_limb;
u8 hexa_spotlight_timer;
u8 hexa_phase;
u8 hexa_limb_state[5];
u8 hexa_limb_timer[5];
u8 hexa_mark_x;
u8 hexa_mark_y;
u8 hexa_audio_ch1_claims;
u8 hexa_audio_ch4_claims;

static u8 last_spot;
static u8 applied_spot;
static u8 hit_part;
static u8 sauran_guard;
static u8 roar_timer;
static u8 converge;
static u8 half_tick;
static u16 fight_clock;
static u8 limb_aim[5];
static u8 limb_attack[5];
static u8 limb_cycle[5];
u8 hexa_limb_flash[5];
static u8 limb_burst[5];
u8 hexa_limb_breath[5];
static u8 breath_retry[5];    // beats a starved breath may still wait  // #1300 step 5: the head is breathing a sweep (test-visible)
u8 hexa_area_kind;
u8 hexa_area_box[6];
static u8 area_n;
i8 hexa_limb_ox[5];
i8 hexa_limb_oy[5];

/* #1300 step 4: the limbs are the sanctum's BG art. Each limb's world
   centre is its pose box's (hexa_sanctum_art.h); the tail is limb 5. */
static const u8 limb_cx[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 limb_cy[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;
#define LIMB_HALF 12          // a limb's hit and touch box is 24x24
#define CORE_X (HEXA31_HEART_X - 8)
#define CORE_Y (HEXA31_HEART_Y - 8)
// The hero arrives in the floor pocket south-west of the heart (feet on
// cell 11,20), clear of every coil segment.
#define HERO_START_X 84
#define HERO_START_Y 152
static u8 limb_pose_req[HEXA_BG_LIMBS];
u8 hexa_chirp_count;          // test-visible: off-screen telegraph chirps
u8 hexa_chirp_limb;
u8 hexa_chirp_mask;           // test-visible: bit per limb that chirped
u8 hexa_coil_phase;           // HEXA_COIL_OFF / _WARN / _HOT, the scheduler's
static u8 coil_timer;
static u8 coil_wave;
static u8 tail_state;
static u8 tail_timer;
// #1300 step 4: bit i set once limb i (5 the tail) has chirped in its
// current wind-up, and the frames a head has waited for its wind-up pose.
static u8 limb_warned;
static u8 pose_wait[5];
static const u8 idle_reload[5] = { 37, 43, 35, 41, 29 };
static const u8 tele_len[5] = { 20, 24, 18, 22, 16 };
static const u8 active_a[5] = { 18, 20, 16, 14, 10 };
static const u8 active_b[5] = { 12, 28, 16, 36, 80 };
static const u8 rec_len[5] = { 34, 32, 30, 36, 28 };
static const u8 spawn_idle[5] = { 19, 43, 11, 53, 31 };

/* #1300 step 4, the fight rules: the limbs are characters, not targets.
   Each limb summons its brood when its spotlight turn starts; a phase owes
   brood_quota broods, at most HEXA_BROOD_CAP alive at once; clearing them
   all makes the beast recoil into the next phase, and clearing phase 3
   opens the heart, the only target, whose kill is the Colossus kill. */
static const u8 brood_quota[3] = { HEXA_QUOTA_0, HEXA_QUOTA_1, HEXA_QUOTA_2 };
// One ordinary enemy per class aspect, steering or anchored, no pathing:
// Wolfkin's charger, Sauran's counter guard, Corvin's shooter, Picsean's
// leech, Vespine's hornet.
const u8 hexa_brood_eid[5] = {
    ENEMY_ROPE, ENEMY_ECHO_GUARD, ENEMY_WISP, ENEMY_GLOAM_LEECH, ENEMY_HORNET
};
// Each limb's summoning point: the top-left of an open 2x2 floor patch
// (no body art, so a burning coil's BG priority never hides the brood)
// 30-40 px from its head (scripts/test_hexa_dragmar.py checks the map).
const u8 hexa_brood_x[5] = { 64, 40, 80, 200, 192 };
const u8 hexa_brood_y[5] = { 16, 104, 32, 176, 64 };
u8 hexa_brood_slot[HEXA_BROOD_CAP];
static u8 brood_limb[HEXA_BROOD_CAP];
u8 hexa_brood_owed;     // broods this phase still owes: unspawned + alive
u8 hexa_brood_unspawned;
u8 hexa_heart_open;
u8 hexa_fight_max;      // the boss bar's whole-fight maximum (ai_data[6])
static u8 heart_hp;     // the heart's HP once open (Boss Rush scales it)

static const u16 tele_obj[4] = {
    BGR555(0, 0, 0), BGR555(31, 24, 12), BGR555(31, 31, 20), BGR555(31, 31, 31)
};
static const u16 spot_obj[20] = {
    BGR555(0, 0, 0), BGR555(14, 6, 4), BGR555(28, 12, 6), BGR555(31, 31, 28),
    BGR555(0, 0, 0), BGR555(4, 12, 4), BGR555(8, 26, 8), BGR555(31, 31, 28),
    BGR555(0, 0, 0), BGR555(6, 6, 16), BGR555(12, 14, 30), BGR555(31, 31, 28),
    BGR555(0, 0, 0), BGR555(4, 10, 14), BGR555(8, 22, 28), BGR555(31, 31, 28),
    BGR555(0, 0, 0), BGR555(16, 12, 2), BGR555(30, 24, 4), BGR555(31, 31, 28)
};

static u8 aim_toward(i16 x, i16 y, i16 tx, i16 ty) {
    i8 sx = (tx > x) ? 1 : (tx < x) ? -1 : 0;
    i8 sy = (ty > y) ? 1 : (ty < y) ? -1 : 0;
    u8 d;
    for (d = 0; d < 8; ++d)
        if (dir8_dx[d] == sx && dir8_dy[d] == sy) return d;
    return 4;
}

static u8 aim8(i16 x, i16 y) {
    return aim_toward(x, y, player.x, player.y);
}

static void note_ch1(void) {
    if (hexa_audio_ch1_claims < 255) hexa_audio_ch1_claims++;
}

static void note_ch4(void) {
    if (hexa_audio_ch4_claims < 255) hexa_audio_ch4_claims++;
}

static void motif(u8 limb) {
    static const u16 pitch[5] = { 1480, 1120, 1760, 1600, 1880 };
    static const u8 duty[5] = { 0x80, 0xC0, 0x40, 0x80, 0x40 };
    u16 freq = pitch[limb];
    sfx_claim_channels(14, 0);
    NR10_REG = 0x15;
    NR11_REG = duty[limb];
    NR12_REG = 0xA2;
    NR13_REG = (u8)freq;
    NR14_REG = (u8)(0x80 | (freq >> 8));
    note_ch1();
}

// The off-screen warning chirp (#1300 step 4): a short CH1 note sweeping
// up from the head's own pitch; the tail's starts an octave down.
// The view the camera shows, in world pixels.
static u8 off_view(u8 x, u8 y) {
    return (x < room_camera_x || (u8)(x - room_camera_x) >= ROOM_VIEW_W_PX
            || y < room_camera_y || (u8)(y - room_camera_y) >= ROOM_VIEW_H_PX) ? 1 : 0;
}

static void chirp(u8 limb);

// A head (or the tail, 5) winding up out of view: the first frame of its
// wind-up it is out of view, it chirps in its own pitch, is cued at the
// view's edge if a cue slot is free (two are shared by six), and its
// wind-up runs at least ARENA_CUE_MIN_WARN more frames. This does not
// depend on the cue slot, and it also catches a head the camera leaves
// mid-wind-up.
static void warn_if_hidden(u8 i, u8 *timer) {
    u8 bit = (u8)(1u << i);
    if ((limb_warned & bit) || !off_view(limb_cx[i], limb_cy[i])) return;
    limb_warned |= bit;
    chirp(i);
    (void)boss_arena_cue(limb_cx[i], limb_cy[i], (u8)(ARENA_CUE_MIN_WARN + 30), 0);
    if (*timer < ARENA_CUE_MIN_WARN) *timer = ARENA_CUE_MIN_WARN;
}

static void chirp(u8 limb) {
    static const u16 pitch[HEXA_BG_LIMBS] = { 1480, 1120, 1760, 1600, 1880, 900 };
    u16 freq = pitch[limb];
    sfx_claim_channels(14, 0);
    NR10_REG = 0x16;          // sweep: 1 step a 1/128 s, frequency rising
    NR11_REG = 0x40;
    NR12_REG = 0xC1;          // loud, quick decay
    NR13_REG = (u8)freq;
    NR14_REG = (u8)(0x80 | (freq >> 8));
    note_ch1();
    hexa_chirp_limb = limb;
    hexa_chirp_mask |= (u8)(1u << limb);
    if (hexa_chirp_count < 255) hexa_chirp_count++;
}

static void attack_noise(u8 roar) {
    if (roar) {
        sfx_play(SFX_ROAR);
        note_ch1();
    } else {
        sfx_play(SFX_HIT);
    }
    note_ch4();
}

static u8 spawn_ang(i16 x, i16 y, u8 angle, u8 pattern, u8 speed,
                    u8 dmg, u8 ttl, u8 limb, u8 hitbox) {
    u8 slot, i, tag;
    u8 dir = (u8)(((u8)(angle + 2) >> 2) & 7);
    angle &= 31;
    slot = boss_projectile_spawn(x, y, angle, pattern, 0, dmg);
    if (slot == 0xFF) {
        for (i = 0; i < MAX_ENTITIES; ++i) {
            if ((entities[i].flags & EF_ACTIVE)
                && entities[i].type == ENT_PROJECTILE
                && !(entities[i].flags & EF_PLAYER_PROJ)
                && entities[i].state_timer < 20) {
                entity_kill(i);
                break;
            }
        }
        slot = boss_projectile_spawn(x, y, angle, pattern, 0, dmg);
    }
    if (slot == 0xFF) return 0xFF;
    entities[slot].state = (speed >= 4) ? 3 : (speed <= 2) ? 1 : 0;
    if (ttl) entities[slot].state_timer = ttl;
    if (hitbox) entities[slot].hitbox = hitbox;
    tag = (u8)(0x80 | (limb & 7));
    if (dir == 0 || dir == 4) {
        if (!hitbox) entities[slot].hitbox = 0x6E;
        tag |= 0x10;
    } else if (dir == 6) {
        tag |= 0x08;
    }
    entities[slot].ai_data[5] = tag;
    return slot;
}

static u8 spawn_at(i16 x, i16 y, u8 dir, u8 pattern, u8 speed,
                   u8 dmg, u8 ttl, u8 limb, u8 hitbox) {
    return spawn_ang(x, y, (u8)((dir & 7) << 2), pattern, speed, dmg, ttl, limb, hitbox);
}

static void clear_player_near(i16 x, i16 y) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 dx, dy;
        entity_t *s = &entities[i];
        if (!(s->flags & EF_ACTIVE) || s->type != ENT_PROJECTILE) continue;
        if (!(s->flags & EF_PLAYER_PROJ) || s->hp > 1) continue;
        dx = s->x - x;
        dy = s->y - y;
        if (dx < 0) dx = (i16)-dx;
        if (dy < 0) dy = (i16)-dy;
        if (dx <= 32 && dy <= 32) entity_kill(i);
    }
}

static void load_spot(u8 limb) {
    palette_obj_load(6, &spot_obj[limb * 4]);
}

static void load_body_pals(void) {
    palette_obj_load(7, tele_obj);
}

void hexa_refresh_attrs(void) BANKED {
    load_body_pals();
    hexa_bg_stamp(hexa_spotlight_limb, hexa_phase);
    if (hexa_spotlight_limb < 5) load_spot(hexa_spotlight_limb);
    applied_spot = hexa_spotlight_limb;
    boss_doom_repaint();
}

void hexa_boss_clear(void) BANKED {
    hexa_boss_active = 0;
    hexa_fall_t = 0;   // a death beat never outlives its room
}

void hexa_sanctum_enter(void) BANKED {
    u8 i, idx;
    // #1300 step 4: the 248x248 sanctum, the whole beast coiled around it.
    room_world_width = ROOM_WIDE_W_PX;
    room_world_height = ROOM_WIDE_H_PX;
    // The view starts on the hero (the arena camera eases from there).
    room_camera_x = (u8)(HERO_START_X + 8 - ROOM_VIEW_W_PX / 2);
    room_camera_y = (u8)(HERO_START_Y + 8 - ROOM_VIEW_H_PX / 2);
    room_bg_origin_x = 0;
    room_bg_origin_y = 0;
    hexa_fall_t = 0;   // a beat cut short by a death never resumes on a live fight
    procgen_current_room_is_boss = 1;
    ARENA_ON = 0;   // #1301: never a stale arena byte
    ARENA_BODY = 0;
    ARENA_CUE(0)[2] = ARENA_CUE(1)[2] = 0;
    procgen_current_room_is_large = 0;
    // An arrival label still counting down from the room before (the Void
    // Lord's arena) would end by redrawing row 1 with default attributes,
    // over the carapace's top edge: the sanctum shows no label.
    room_district_label_ticks = 0;
    room_label_phase = 0;
    room_pending_directive = 0;
    serpent_tail_active = 0;
    cinder_pack_active = 0;
    large_boss_index = 255;
    room_combat_sealed = 0;
    entity_init_room();
    hexa_bg_prepare();
    boss_projectile_load_art();
    player.x = HERO_START_X;
    player.y = HERO_START_Y;
    player.iframes = 45;
    idx = enemy_spawn(ENEMY_STONE_SENTINEL, 9, 5);
    if (idx == 0xFF) idx = entity_spawn(ENT_ENEMY);
    hexa_core_entity = idx;
    if (idx != 0xFF) {
        entity_t *e = &entities[idx];
        e->x = CORE_X;
        e->y = CORE_Y;
        e->vx = 0;
        e->vy = 0;
        e->damage = 1;
        e->hitbox = 0xEE;
        e->palette = 5;
        e->sprite_tile = HEXA_LIMB_TILE;   // never drawn: the heart is BG art
        e->ai_data[0] = ENEMY_STONE_SENTINEL;
        e->ai_data[1] = 0;
        e->ai_data[2] = HEXA_STAGE;
        e->ai_data[3] = 1;
        e->ai_data[4] = 0;
        e->ai_data[5] = 0;
        e->ai_data[6] = 255;
        e->ai_data[7] = 0;
        e->flags |= EF_ON_SCREEN | EF_ACTIVE | EF_ALIVE;
        e->type = ENT_ENEMY;
        // The core's HP is the fight's remaining foreground (#1300 step
        // 4): the heart plus HEXA_BROOD_UNIT for every brood still owed.
        // #813: Boss Rush fight 10 keeps the rush's finale share as the
        // heart's and each brood's HP, never as more broods.
        heart_hp = rush_active ? rush_colossus_hp(HEXA_STAGE, HEXA_HEART_HP)
                               : HEXA_HEART_HP;
        hexa_fight_max = (u8)(heart_hp + (u8)(HEXA_QUOTA_0 + HEXA_QUOTA_1
                                              + HEXA_QUOTA_2) * HEXA_BROOD_UNIT);
        e->hp = hexa_fight_max;
        e->ai_data[6] = hexa_fight_max;
        // #1301 step 4: the sanctum runs on the arena engine. Its camera
        // phases follow hexa_phase, the core is the focus, and the body is
        // a free one (Hexa keeps its own world-space limb hooks) whose
        // anchor stays live off-screen and which shows the threat cues.
        boss_arena_begin(ARENA_HEXA);
        boss_arena_set_focus(idx);
        boss_arena_body_begin(idx, ARENA_BODY_FREE);
        boss_arena_cue_tiles_load();
    }
    for (i = 0; i < HEXA_BG_LIMBS; ++i) limb_pose_req[i] = HEXA_POSE_IDLE;
    hexa_chirp_count = 0;
    hexa_chirp_limb = 0xFF;
    hexa_coil_phase = HEXA_COIL_OFF;
    coil_timer = 120;          // the first wave after two seconds
    coil_wave = 0;
    area_n = 0;
    hexa_area_kind = HEXA_AREA_COIL;
    hexa_area_box[0] = 0xFF;
    for (i = 0; i < 5; ++i) hexa_limb_breath[i] = 0;
    tail_state = 0;
    tail_timer = 150;
    limb_warned = 0;
    for (i = 0; i < 5; ++i) pose_wait[i] = 0;
    for (i = 0; i < 5; ++i) {
        hexa_limb_state[i] = HEXA_LIMB_IDLE;
        hexa_limb_timer[i] = spawn_idle[i];
        limb_aim[i] = 4;
        limb_attack[i] = 0;
        limb_cycle[i] = 0;
        hexa_limb_flash[i] = 0;
        limb_burst[i] = 0;
        hexa_limb_ox[i] = 0;
        hexa_limb_oy[i] = 0;
    }
    hexa_spotlight_limb = 0xFF;
    hexa_spotlight_timer = 90;
    last_spot = 0xFF;
    applied_spot = 0xFE;
    hit_part = 0xFF;
    sauran_guard = 0;
    roar_timer = 0;
    converge = 0;
    half_tick = 0;
    fight_clock = 0;
    hexa_phase = 0;
    hexa_heart_open = 0;
    hexa_brood_owed = hexa_brood_unspawned = brood_quota[0];
    for (i = 0; i < HEXA_BROOD_CAP; ++i) hexa_brood_slot[i] = 0xFF;
    hexa_mark_x = HEXA31_HEART_X;
    hexa_mark_y = HEXA31_HEART_Y;
    hexa_audio_ch1_claims = 0;
    hexa_audio_ch4_claims = 0;
    hexa_boss_active = 1;
    hexa_tell_reset();
    hexa_doom_reset();
    hexa_curtain_reset();
    load_body_pals();
    attack_noise(1);
}

// The BG pose that shows a limb's state: idle, wind-up, strike. A pose is
// asked for only when it changes, and hexa_bg_tick swaps it in.
static void want_pose(u8 i, u8 pose) {
    if (limb_pose_req[i] == pose) return;
    limb_pose_req[i] = pose;
    hexa_bg_pose(i, pose);
}

static void place_head(u8 i) {
    u8 st = hexa_limb_state[i];
    want_pose(i, (st == HEXA_LIMB_TELEGRAPH) ? HEXA_POSE_TELEGRAPH
                 : (st == HEXA_LIMB_ACTIVE) ? HEXA_POSE_ATTACK : HEXA_POSE_IDLE);
}

static void fire_open(u8 i) {
    u8 d = limb_aim[i] & 7;
    i16 x = (i16)limb_cx[i];
    i16 y = (i16)limb_cy[i];
    i8 px = (i8)(-dir8_dy[d] * 6);
    i8 py = (i8)(dir8_dx[d] * 6);
    limb_burst[i] = 0;
    hexa_limb_breath[i] = 0;
    // #1300 step 5: from the second phase the spotlit head's strong attack
    // is a breath, a stream of bolts sweeping across the hero's line
    // (fire_sustain). Sauran's guard stays a guard.
    if (limb_attack[i] && hexa_spotlight_limb == i && hexa_phase >= 1 && i != 1) {
        hexa_limb_breath[i] = 1;
        breath_retry[i] = 12;
        hexa_limb_timer[i] = (u8)(HEXA_BREATH_SHOTS * 4 + 2);
        attack_noise(1);
        return;
    }
    if (!limb_attack[i]) {
        if (i == 0) {
            spawn_at(x, y, d, BOSS_SHOT_BOLT, 3, 1, 24, i, 0);
            spawn_at((i16)(x + px), (i16)(y + py), d, BOSS_SHOT_BOLT, 3, 1, 24, i, 0);
            spawn_at((i16)(x - px), (i16)(y - py), d, BOSS_SHOT_BOLT, 3, 1, 24, i, 0);
            if (hexa_phase >= 2) {   // the last phase fans five
                spawn_at((i16)(x + px * 2), (i16)(y + py * 2), d, BOSS_SHOT_BOLT, 3, 1, 24, i, 0);
                spawn_at((i16)(x - px * 2), (i16)(y - py * 2), d, BOSS_SHOT_BOLT, 3, 1, 24, i, 0);
            }
        } else if (i == 1) {
            spawn_at(x, y, d, BOSS_SHOT_BOLT, 4, 2, 28, i, 0);
        } else if (i == 2) {
            spawn_at(x, y, (u8)(d + 7), BOSS_SHOT_RETURN, 3, 1, 70, i, 0);
            spawn_at(x, y, (u8)(d + 1), BOSS_SHOT_RETURN, 3, 1, 70, i, 0);
        } else if (i == 3) {
            spawn_at(x, y, d, BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
            limb_burst[i] = 1;
        } else {
            spawn_at(x, y, d, BOSS_SHOT_BOLT, 4, 1, 24, i, 0);
            limb_burst[i] = 1;
        }
    } else if (i == 0) {
        u8 k;
        for (k = 0; k < 8; ++k)
            spawn_at(x, y, k, BOSS_SHOT_ARC, 3, 1, 28, i, 0x66);
        clear_player_near(x, y);
        attack_noise(1);
        return;
    } else if (i == 1) {
        sauran_guard = 1;
    } else if (i == 2) {
        spawn_at(x, y, aim_toward(x, y, hexa_mark_x, hexa_mark_y),
                 BOSS_SHOT_BOLT, 4, 1, 28, i, 0);
        {
            // The crossfire comes from the view's top corners, so it is
            // always on screen in the scrolling sanctum.
            i16 lx = (i16)room_camera_x + 16, rx = (i16)room_camera_x + 144;
            i16 ty = (i16)room_camera_y + 16;
            spawn_at(lx, ty, aim_toward(lx, ty, hexa_mark_x, hexa_mark_y),
                     BOSS_SHOT_BOLT, 4, 1, 28, i, 0);
            spawn_at(rx, ty, aim_toward(rx, ty, hexa_mark_x, hexa_mark_y),
                     BOSS_SHOT_BOLT, 4, 1, 28, i, 0);
        }
    } else if (i == 3) {
        spawn_at(x, y, d, BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
        spawn_at(x, y, (u8)(d + 2), BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
        spawn_at(x, y, (u8)(d + 6), BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
        spawn_at(x, y, (u8)(d + 1), BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
        if (hexa_phase >= 2) {
            spawn_at(x, y, (u8)(d + 3), BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
            spawn_at(x, y, (u8)(d + 5), BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
        }
        limb_burst[i] = 1;
    } else {
        spawn_at(x, y, d, BOSS_SHOT_ARC, 4, 1, 24, i, 0);
        limb_burst[i] = 1;
    }
    attack_noise(0);
}

static void fire_sustain(u8 i) {
    u8 d = limb_aim[i] & 7;
    i16 x = (i16)limb_cx[i];
    i16 y = (i16)limb_cy[i];
    if (hexa_limb_breath[i]) {
        if ((hexa_limb_timer[i] & 3) == 0 && limb_burst[i] < HEXA_BREATH_SHOTS) {
            // A full field (the engine's shot cap) holds the sweep for a
            // beat instead of leaving a hole in it, a few times at most.
            // Straight one-sprite orbs (the engine's sprite budget): a bolt
            // costs two, and five bolts filled the field.
            if (spawn_ang(x, y, (u8)((d << 2) - (HEXA_BREATH_SHOTS / 2) + limb_burst[i]),
                          BOSS_SHOT_LANE, 4, 1, 24, i, 0) != 0xFF) {
                limb_burst[i]++;
            } else if (breath_retry[i]) {
                breath_retry[i]--;
                hexa_limb_timer[i] = (u8)(hexa_limb_timer[i] + 4);
            }
        }
        return;
    }
    if (i == 1 && !limb_attack[i] && limb_burst[i] == 0
        && hexa_limb_timer[i] == 8) {
        spawn_at(x, y, (u8)(d + 7), BOSS_SHOT_BOLT, 3, 1, 16, i, 0);
        spawn_at(x, y, d, BOSS_SHOT_BOLT, 3, 1, 16, i, 0);
        spawn_at(x, y, (u8)(d + 1), BOSS_SHOT_BOLT, 3, 1, 16, i, 0);
        limb_burst[i] = 1;
    } else if (i == 3 && !limb_attack[i] && limb_burst[i] == 1
        && hexa_limb_timer[i] == 2) {
        spawn_at(x, y, (u8)(d + 1), BOSS_SHOT_WAVE, 2, 1, 80, i, 0xEE);
        limb_burst[i] = 2;
    } else if (i == 4 && !limb_attack[i] && limb_burst[i] == 1
        && hexa_limb_timer[i] == 1) {
        spawn_at(x, y, d, BOSS_SHOT_BOLT, 4, 1, 24, i, 0);
        limb_burst[i] = 2;
    } else if (i == 4 && limb_attack[i] && limb_burst[i] < 6) {
        u8 elapsed = (u8)(80 - hexa_limb_timer[i]);
        if (elapsed && (elapsed % 16) == 0) {
            spawn_at(x, y, (u8)(d + limb_burst[i]), BOSS_SHOT_ARC, 4, 1, 24, i, 0);
            limb_burst[i]++;
        }
    }
}

static void lock_mark(void) {
    i16 x = (i16)player.x + 8;
    i16 y = (i16)player.y + 8;
    u8 i;
    if (x < 20) x = 20;
    if (x > 228) x = 228;
    if (y < 20) y = 20;
    if (y > 228) y = 228;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 dx, dy;
        entity_t *s = &entities[i];
        if (!(s->flags & EF_ACTIVE)) continue;
        if ((s->ai_data[5] & 0x87) != (0x80 | 3)) continue;
        dx = x - s->x;
        dy = y - s->y;
        if (dx < 0) dx = (i16)-dx;
        if (dy < 0) dy = (i16)-dy;
        if (dx < 24 && dy < 24) y = (y > 120) ? (i16)(y - 40) : (i16)(y + 40);
    }
    hexa_mark_x = (u8)x;
    hexa_mark_y = (u8)y;
}

// Limb `limb` summons its brood at its floor point, if the phase still owes
// one and fewer than HEXA_BROOD_CAP are alive. A full entity table just
// waits for the next spotlight turn. The summon is the limb's, never the
// core's: a Mute a Hex ring left on the closed core must not cancel it.
static void summon(u8 limb) {
    u8 k, idx, actor, free = 0xFF;
    entity_t *b;
    if (hexa_heart_open || !hexa_brood_unspawned) return;
    for (k = 0; k < HEXA_BROOD_CAP; ++k)
        if (hexa_brood_slot[k] == 0xFF) free = k;
    if (free == 0xFF) return;
    actor = status_enemy_actor;
    status_enemy_actor = 0xFF;
    idx = enemy_spawn(hexa_brood_eid[limb], 0, 0);
    status_enemy_actor = actor;
    if (idx == 0xFF) return;
    b = &entities[idx];
    b->x = hexa_brood_x[limb];
    b->y = hexa_brood_y[limb];
    if (rush_active) b->hp = rush_colossus_hp(HEXA_STAGE, b->hp);
    hexa_brood_dress(idx, limb);   // its own hatchling art (#1300)
    hexa_brood_slot[free] = idx;
    brood_limb[free] = limb;
    hexa_brood_unspawned--;
    fx_spawn(SPR_FX_IMPACT, 6, (i16)b->x, (i16)b->y, 12);
    // A brood arriving out of view is cued at the edge (#1301's arrows).
    if (off_view((u8)(b->x + 8), (u8)(b->y + 8)))
        (void)boss_arena_cue((u8)(b->x + 8), (u8)(b->y + 8), 90, 0);
}

// The broods still alive: a slot whose body died (or was reused by a
// shot or a pickup) is released, and counts as cleared.
static u8 brood_alive(void) {
    u8 k, n = 0;
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        u8 s = hexa_brood_slot[k];
        entity_t *b;
        if (s == 0xFF) continue;
        b = &entities[s];
        if (!(b->flags & EF_ACTIVE) || b->type != ENT_ENEMY
            || b->ai_data[0] != hexa_brood_eid[brood_limb[k]]) {
            hexa_brood_slot[k] = 0xFF;
            if (hexa_brood_owed) hexa_brood_owed--;
            hexa_tell_fell();
            continue;
        }
        hexa_brood_look(s, brood_limb[k]);   // hurt face after a hit
        n++;
    }
    return n;
}

// A brood out of view sleeps where it stands (entity.c ticks only bodies on
// camera). When none is in view, every 128 frames the first live one is
// cued at the view's edge, so the hero can always find the foreground.
static void recue(void) {
    u8 k, first = 0xFF;
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        u8 s = hexa_brood_slot[k];
        if (s == 0xFF) continue;
        if (entities[s].flags & EF_ON_SCREEN) return;
        if (first == 0xFF) first = s;
    }
    if (first != 0xFF)
        (void)boss_arena_cue((u8)(entities[first].x + 8), (u8)(entities[first].y + 8), 90, 0);
}

static void spotlight_tick(void) {
    u8 gap = (hexa_phase >= 1) ? 45 : 90;
    if (hexa_spotlight_timer) hexa_spotlight_timer--;
    if (!hexa_spotlight_timer) {
        if (hexa_spotlight_limb == 0xFF) {
            u8 n = last_spot;
            u8 step = (u8)(1u + (run_state.room_counter & 1));
            if (n > 4) n = 4;
            n = (u8)((n + step) % 5);
            hexa_spotlight_limb = n;
            last_spot = n;
            hexa_spotlight_timer = 150;
            motif(n);
            summon(n);
        } else {
            hexa_spotlight_limb = 0xFF;
            hexa_spotlight_timer = gap;
        }
    }
    if (applied_spot != hexa_spotlight_limb) {
        if (hexa_spotlight_limb < 5) load_spot(hexa_spotlight_limb);
        applied_spot = hexa_spotlight_limb;
    }
    // The spotlit limb glints (OBJ palette 6, its class colour): the limbs
    // are BG art now, so the light is a sparkle around the head.
    if (hexa_spotlight_limb < 5 && (((u8)fight_clock) & 7) == 0) {
        u8 l = hexa_spotlight_limb;
        i8 ox = (((u8)fight_clock) & 8) ? 10 : -14;
        i8 oy = (((u8)fight_clock) & 16) ? 6 : -14;
        fx_spawn(SPR_FX_IMPACT, 6, (i16)limb_cx[l] + ox, (i16)limb_cy[l] + oy, 8);
    }
}

static void limb_tick(u8 i) {
    place_head(i);
    if (hexa_limb_flash[i]) hexa_limb_flash[i]--;
    if (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH
        && limb_attack[i] && i == 2 && (hexa_limb_timer[i] & 7) == 0)
        fx_spawn(SPR_FX_MUZZLE, 7, player.x, player.y, 8);
    if (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH)
        warn_if_hidden(i, &hexa_limb_timer[i]);
    if (hexa_limb_timer[i]) {
        hexa_limb_timer[i]--;
        if (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH && hexa_limb_timer[i] == 8) {
            hexa_limb_flash[i] = 8;
            sfx_play(SFX_TICK);
            note_ch4();
        }
        if (hexa_limb_state[i] == HEXA_LIMB_ACTIVE) fire_sustain(i);
        return;
    }
    if (hexa_limb_state[i] == HEXA_LIMB_IDLE) {
        limb_cycle[i]++;
        limb_aim[i] = aim8((i16)limb_cx[i], (i16)limb_cy[i]);
        limb_attack[i] = ((limb_cycle[i] % 3) == 0 || hexa_spotlight_limb == i) ? 1 : 0;
        hexa_limb_state[i] = HEXA_LIMB_TELEGRAPH;
        hexa_limb_timer[i] = tele_len[i];
        limb_burst[i] = 0;
        pose_wait[i] = 0;
        // A limb winding up out of view is cued and chirps, and its
        // telegraph lasts at least the engine's minimum warning (#1301,
        // #1300 step 4): warn_if_hidden, now and on every wind-up frame.
        limb_warned &= (u8)~(1u << i);
        warn_if_hidden(i, &hexa_limb_timer[i]);
        return;
    }
    if (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH) {
        // The wind-up pose is BG cells swapped in under a budget: strike
        // only once it is on screen, waiting at most 12 frames for it.
        if (HEXA_BG_POSE_LIMB == i || HEXA_BG_POSE_HAVE(i) != HEXA_POSE_TELEGRAPH) {
            if (pose_wait[i] < 12) {
                pose_wait[i]++;
                return;
            }
        }
        if (i == 2 && limb_attack[i]) lock_mark();
        hexa_limb_state[i] = HEXA_LIMB_ACTIVE;
        hexa_limb_timer[i] = limb_attack[i] ? active_b[i] : active_a[i];
        fire_open(i);
        return;
    }
    if (hexa_limb_state[i] == HEXA_LIMB_ACTIVE) {
        if (hexa_limb_breath[i]) {
            hexa_limb_breath[i] = 0;
        } else if (i == 4 && limb_attack[i] && limb_burst[i] < 6) {
            spawn_at((i16)limb_cx[i], (i16)limb_cy[i],
                     (u8)(limb_aim[i] + limb_burst[i]), BOSS_SHOT_ARC, 4, 1, 24, i, 0);
            limb_burst[i]++;
        }
        if (i == 1) sauran_guard = 0;
        hexa_limb_state[i] = HEXA_LIMB_RECOVERY;
        hexa_limb_timer[i] = rec_len[i];
        return;
    }
    hexa_limb_state[i] = HEXA_LIMB_IDLE;
    hexa_limb_timer[i] = (u8)(idle_reload[i] + HEXA_RELOAD_PAD);
    if (hexa_phase >= 1 && hexa_limb_timer[i] > 8)
        hexa_limb_timer[i] = (u8)(hexa_limb_timer[i] - 6);
}

// The beast recoils into the next phase: the shots are wiped, it roars,
// the heart's colours and the arena camera follow.
static void recoil(void) {
    u8 i;
    roar_timer = 40;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (entities[i].type == ENT_PROJECTILE
            && (entities[i].flags & EF_ACTIVE)
            && !(entities[i].flags & EF_PLAYER_PROJ))
            entity_kill(i);
    }
    attack_noise(1);
    room_shake(1, 16);
    hexa_bg_set_phase(hexa_phase, hexa_spotlight_limb);
    hexa_tell_phase();
    boss_arena_set_phase(hexa_phase);
}

// Clearing the foreground drives the fight: a phase whose broods are all
// spawned and killed advances, and phase 3's clear opens the heart. While
// the heart is closed the core's HP is the bar's remaining foreground,
// rewritten every tick so Miasma, a DOT or a linked hit never drains it.
static void phase_tick(entity_t *e) {
    u8 later = 0, i;
    if (!hexa_heart_open) {
        (void)brood_alive();
        if (!(((u8)fight_clock) & 127)) recue();
        if (!hexa_brood_owed) {
            if (hexa_phase < 2) {
                hexa_phase++;
                hexa_brood_owed = hexa_brood_unspawned = brood_quota[hexa_phase];
                recoil();
            } else {
                hexa_heart_open = 1;
                e->hp = heart_hp;
                recoil();
            }
        }
    }
    if (!hexa_heart_open) {
        for (i = (u8)(hexa_phase + 1); i < 3; ++i) later = (u8)(later + brood_quota[i]);
        e->hp = (u8)(heart_hp + (u8)(hexa_brood_owed + later) * HEXA_BROOD_UNIT);
    }
    if (roar_timer) roar_timer--;
}

static void converge_tick(void) {
    static const u8 ang[6] = { 0, 5, 11, 16, 22, 27 };
    u8 i;
    if (hexa_phase < 2) {
        converge = 0;
        return;
    }
    if (((u8)fight_clock) == 0 && converge == 0) converge = 48;
    if (!converge) return;
    converge--;
    if ((converge & 7) == 0) {
        fx_spawn(SPR_FX_IMPACT, 1, HEXA31_HEART_X - 52, HEXA31_HEART_Y - 4, 8);
        fx_spawn(SPR_FX_IMPACT, 1, HEXA31_HEART_X + 44, HEXA31_HEART_Y - 4, 8);
        fx_spawn(SPR_FX_IMPACT, 1, HEXA31_HEART_X - 4, HEXA31_HEART_Y - 52, 8);
        fx_spawn(SPR_FX_IMPACT, 1, HEXA31_HEART_X - 4, HEXA31_HEART_Y + 44, 8);
    }
    // Shut, it blinks through the charge; open, it keeps its beat.
    if (!hexa_heart_open && (converge & 3) == 0) hexa_bg_core_blink((converge & 4) ? 1 : 0);
    if (!converge) {
        if (!hexa_heart_open) hexa_bg_set_phase(hexa_phase, hexa_spotlight_limb);
        for (i = 0; i < 6; ++i) {
            u8 slot = boss_projectile_spawn(HEXA31_HEART_X, HEXA31_HEART_Y, ang[i], BOSS_SHOT_BOLT, 0, 1);
            if (slot == 0xFF) continue;
            entities[slot].state = 3;
            entities[slot].state_timer = 22;
            entities[slot].ai_data[5] = 0x80 | 5;
        }
        attack_noise(1);
    }
}

// Area attacks (#1300 steps 4-5), one at a time: each warns (flashing
// body/hot on palette 4), burns, then rests. The kinds rotate per phase:
// coil waves and slams first, the tail's sweep from the second phase, the
// shockwave in the last. More coil segments light in later phases, and the
// rests shorten.
static const u8 coil_rest[3] = { HEXA_AREA_REST_0, HEXA_AREA_REST_1, HEXA_AREA_REST_2 };
static const u8 area_rot[3][5] = {
    { HEXA_AREA_COIL, HEXA_AREA_SLAM, HEXA_AREA_COIL, HEXA_AREA_SLAM, 0xFF },
    { HEXA_AREA_COIL, HEXA_AREA_SLAM, HEXA_AREA_TAIL, HEXA_AREA_SLAM, 0xFF },
    { HEXA_AREA_SHOCK, HEXA_AREA_TAIL, HEXA_AREA_COIL, HEXA_AREA_SLAM, HEXA_AREA_TAIL },
};
static u8 coil_rng;

static void coil_begin(void) {
    u8 segs[HEXA_COIL_MAX] = { 0, 0, 0, 0 };
    u8 n = (u8)(2 + hexa_phase), k, j;
    if (n > HEXA_COIL_MAX) n = HEXA_COIL_MAX;
    for (k = 0; k < n; ++k) {
        u8 seg = (u8)(1 + ((u8)(coil_rng + k * 7 + coil_wave * 3) % HEXA31_SEGS));
        for (j = 0; j < k; ++j)
            if (segs[j] == seg) seg = (u8)(seg % HEXA31_SEGS + 1);
        segs[k] = seg;
    }
    coil_wave++;
    hexa_bg_coil_start(segs);
    coil_timer = HEXA_COIL_WARN_FRAMES;
}

static void mark_begin(u8 x0, u8 y0, u8 x1, u8 y1, u8 gap0, u8 gap1) {
    // A slam at the sanctum's edge is cut to it (cells 0..HEXA31_N-1).
    if (x1 >= HEXA31_N) x1 = HEXA31_N - 1;
    if (y1 >= HEXA31_N) y1 = HEXA31_N - 1;
    hexa_area_box[0] = x0; hexa_area_box[1] = y0;
    hexa_area_box[2] = x1; hexa_area_box[3] = y1;
    hexa_area_box[4] = gap0; hexa_area_box[5] = gap1;
    hexa_bg_mark_start(x0, y0, x1, y1, gap0, gap1);
}

static u8 lo_cell(u8 c, u8 r) { return (c > r) ? (u8)(c - r) : 0; }

static void area_begin(u8 kind) {
    // The hero's feet cell (hexa_touches_player's).
    u8 fx = (u8)((u8)(player.x + 8) >> 3);
    u8 fy = (u8)((u8)(player.y + 12) >> 3);
    hexa_area_kind = kind;
    hexa_area_box[0] = 0xFF;
    if (kind == HEXA_AREA_COIL) {
        coil_begin();
    } else if (kind == HEXA_AREA_TAIL) {
        // The band across the sanctum at the hero's row, with a safe lane
        // somewhere in view: step out of the band or into the lane.
        u8 cam = (u8)((u8)room_camera_x >> 3);
        u8 lane = (u8)(cam + 2 + coil_rng % (20 - 4 - HEXA_TAIL_LANE));
        mark_begin(0, lo_cell(fy, HEXA_TAIL_HALF), HEXA31_N - 1,
                   (u8)(fy + HEXA_TAIL_HALF), lane, (u8)(lane + HEXA_TAIL_LANE - 1));
        coil_timer = HEXA_TAIL_WARN_FRAMES;
        want_pose(5, HEXA_POSE_TELEGRAPH);
        limb_warned &= (u8)~(1u << 5);
        warn_if_hidden(5, &coil_timer);
    } else {
        mark_begin(lo_cell(fx, HEXA_SLAM_HALF), lo_cell(fy, HEXA_SLAM_HALF),
                   (u8)(fx + HEXA_SLAM_HALF), (u8)(fy + HEXA_SLAM_HALF), 0xFF, 0);
        coil_timer = HEXA_SLAM_WARN_FRAMES;
    }
    hexa_coil_phase = HEXA_COIL_WARN;
    sfx_play(SFX_TICK);
    note_ch4();
}

static void area_land(void) {
    hexa_bg_coil_hot();
    hexa_coil_phase = HEXA_COIL_HOT;
    if (hexa_area_kind == HEXA_AREA_COIL) {
        coil_timer = HEXA_COIL_HOT_FRAMES;
        room_shake(1, 6);
    } else if (hexa_area_kind == HEXA_AREA_TAIL) {
        coil_timer = HEXA_TAIL_HOT_FRAMES;
        want_pose(5, HEXA_POSE_ATTACK);
        room_shake(1, 10);
        attack_noise(0);
    } else {
        coil_timer = HEXA_SLAM_HOT_FRAMES;
        room_shake(2, 10);
        attack_noise(1);
        if (hexa_area_kind == HEXA_AREA_SHOCK) {
            i16 cx = (i16)(((hexa_area_box[0] + hexa_area_box[2] + 1) << 3) >> 1);
            i16 cy = (i16)(((hexa_area_box[1] + hexa_area_box[3] + 1) << 3) >> 1);
            u8 k;
            for (k = 0; k < 8; ++k)
                spawn_at(cx, cy, k, BOSS_SHOT_WAVE, 2, 1, 80, 5, 0xEE);
        }
    }
}

static void coil_tick(void) {
    if (coil_timer) {
        coil_timer--;
        return;
    }
    if (hexa_coil_phase == HEXA_COIL_OFF) {
        const u8 *rot = area_rot[hexa_phase > 2 ? 2 : hexa_phase];
        u8 kind;
        coil_rng = (u8)(coil_rng * 5 + 17 + coil_wave);
        kind = rot[area_n % 5];
        if (kind == 0xFF) {
            area_n = 0;
            kind = rot[0];
        }
        area_n++;
        area_begin(kind);
    } else if (hexa_coil_phase == HEXA_COIL_WARN) {
        area_land();
    } else {
        hexa_bg_coil_end();
        hexa_coil_phase = HEXA_COIL_OFF;
        coil_timer = coil_rest[hexa_phase > 2 ? 2 : hexa_phase];
        if (hexa_area_kind == HEXA_AREA_TAIL) {
            want_pose(5, HEXA_POSE_IDLE);
            tail_state = 0;
            tail_timer = 60;
        }
    }
}

// The tail (limb 5): it coils back (telegraph, with the off-screen cue and
// a low chirp), then sweeps, throwing a fan of slow waves at the hero.
static const u8 tail_rest[3] = { 220, 170, 120 };

static void tail_tick(void) {
    i16 x = limb_cx[5], y = limb_cy[5];
    if (hexa_area_kind == HEXA_AREA_TAIL && hexa_coil_phase != HEXA_COIL_OFF) return;
    if (tail_state == 1) warn_if_hidden(5, &tail_timer);
    if (tail_timer) {
        tail_timer--;
        if (tail_state == 2 && tail_timer == 16)
            spawn_at(x, y, aim8(x, y), BOSS_SHOT_WAVE, 2, 1, 90, 5, 0xEE);
        return;
    }
    if (tail_state == 0) {
        tail_state = 1;
        tail_timer = 44;
        want_pose(5, HEXA_POSE_TELEGRAPH);
        limb_warned &= (u8)~(1u << 5);
        warn_if_hidden(5, &tail_timer);
    } else if (tail_state == 1) {
        u8 d = aim8(x, y);
        tail_state = 2;
        tail_timer = 32;
        want_pose(5, HEXA_POSE_ATTACK);
        spawn_at(x, y, d, BOSS_SHOT_WAVE, 2, 1, 90, 5, 0xEE);
        spawn_at(x, y, (u8)(d + 1), BOSS_SHOT_WAVE, 2, 1, 90, 5, 0xEE);
        spawn_at(x, y, (u8)(d + 7), BOSS_SHOT_WAVE, 2, 1, 90, 5, 0xEE);
        attack_noise(0);
    } else {
        tail_state = 0;
        tail_timer = tail_rest[hexa_phase > 2 ? 2 : hexa_phase];
        want_pose(5, HEXA_POSE_IDLE);
    }
}

void hexa_boss_tick(entity_t *e) BANKED {
    u8 i;
    if (!hexa_boss_active || !e) return;
    e->x = CORE_X;
    e->y = CORE_Y;
    // The core is live wherever the arena camera is (#1301): this tick runs
    // after the camera's visibility pass and before combat, so a limb out
    // of view is still struck. (A free arena body's consumer keeps its
    // anchor live; the shared visibility pass stays as it was.)
    e->flags |= EF_ON_SCREEN;
    fight_clock++;
    half_tick ^= 1;
    phase_tick(e);
    spotlight_tick();
    if (hexa_doom_tick()) {
        // #1586: the Six-fold Breath holds every other attack.
        for (i = 0; i < 5; ++i) place_head(i);
        want_pose(5, (HEXA_DOOM_STATE == DOOM_OMEN) ? HEXA_POSE_ATTACK : HEXA_POSE_IDLE);
        sauran_guard = 0;
        tail_state = 0;
        tail_timer = 60;
    } else {
        // #1765: while a curtain gathers and falls, what is under way ends
        // and nothing else starts.
        u8 hold = hexa_curtain_tick();
        hexa_shunt();
        for (i = 0; i < 5; ++i)
            if (!hold || hexa_limb_state[i] || hexa_limb_timer[i]) limb_tick(i);
        if (!hold || tail_state || tail_timer) tail_tick();
        if (!hold || hexa_coil_phase || coil_timer) coil_tick();
        if (!hold) converge_tick();
    }
    hexa_tell_tick();
    hexa_bg_tick();
}

static u8 box_hit(const entity_t *shot, i16 x, i16 y, u8 w, u8 h) {
    i16 sr = (i16)(shot->x + (shot->hitbox >> 4));
    i16 sb = (i16)(shot->y + (shot->hitbox & 15));
    if (sr <= x || shot->x >= (i16)(x + w)) return 0;
    if (sb <= y || shot->y >= (i16)(y + h)) return 0;
    return 1;
}

static u8 hero_hits(i16 x, i16 y, u8 w, u8 h) {
    i16 px = (i16)player.x + 5;
    i16 py = (i16)player.y + 9;
    if ((i16)(px + 6) <= x || (i16)(x + w) <= px) return 0;
    if ((i16)(py + 6) <= y || (i16)(y + h) <= py) return 0;
    return 1;
}

// The limbs are not targets (#1300 step 4): a shot or a blade passes over
// them. Only the open heart takes hits.
u8 hexa_shot_overlap(const entity_t *shot) BANKED {
    hit_part = 0xFF;
    if (!hexa_boss_active) return 0;
    // #1586: in the omen the spotlit head can be felled.
    if (hexa_lane_hp && box_hit(shot, (i16)limb_cx[hexa_spotlight_limb] - LIMB_HALF,
                                (i16)limb_cy[hexa_spotlight_limb] - LIMB_HALF, 24, 24)) {
        hit_part = 0;
        return 1;
    }
    if (!hexa_heart_open) {
        hexa_tell_clink(shot);
        return 0;
    }
    if (box_hit(shot, CORE_X, CORE_Y, 16, 16)) {
        hit_part = 5;
        return 1;
    }
    return 0;
}

u8 hexa_touches_player(void) BANKED {
    u8 i;
    // Nothing but the breath itself hurts in its omen and recovery (#1586).
    if (!hexa_boss_active || HEXA_DOOM_STATE) return 0;
    for (i = 0; i < 5; ++i) {
        if (hero_hits((i16)limb_cx[i] - LIMB_HALF, (i16)limb_cy[i] - LIMB_HALF, 24, 24))
            return 1;
    }
    // A lit coil burns whoever stands on it (#1300 step 4): the hero's feet
    // cell, once the wave is fully drawn hot.
    {
        u8 fx = (u8)((u8)(player.x + 8) >> 3);
        u8 fy = (u8)((u8)(player.y + 12) >> 3);
        if (hexa_coil_phase == HEXA_COIL_HOT
            && (hexa_bg_coil_hits(fx, fy) || hexa_bg_mark_hits(fx, fy))) return 1;
    }
    return hero_hits(CORE_X, CORE_Y, 16, 16);
}

// A hit on the core (only the open heart is ever hit, hexa_shot_overlap):
// capped at 3 a hit, halved while Sauran's head guards. A closed heart
// takes nothing, whatever path reached it.
u8 hexa_filter_damage(u8 dmg) BANKED {
    if (!hexa_boss_active || hexa_core_entity >= MAX_ENTITIES) return dmg;
    if (hit_part == 0) hexa_doom_hit(dmg);
    if (!hexa_heart_open || hit_part != 5) return 0;
    if (dmg > 3) dmg = 3;
    if (sauran_guard) dmg >>= 1;
    return dmg ? dmg : 1;
}
