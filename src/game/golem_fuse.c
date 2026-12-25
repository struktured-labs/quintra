#pragma bank 52   /* pinned: 42 and 56, its callers', have no room */
// The Sun Golem's four fists fused into one (#1742). See
// golem_fuse.h and docs/superpowers/specs/2026-12-24-sun-golem-fists.md.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sun_golem.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()
#define S(i)  (sun_state[i])
#define FUSE_CD (*(u16 *)(sun_state + SS_FUSE_CD))

u8 sg_fuse;

static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}

static u8 toward(u8 v, u8 target, u8 s) {
    if (v < target) return (u8)(target - v <= s ? target : v + s);
    if (v > target) return (u8)(v - target <= s ? target : v - s);
    return v;
}

// ------------------------------------------------------------ the fusion

// The giant's lane: rows the fists' own marks reach (golem_huge.c clamp_y).
#define LANE_TOP ((u8)(GH_PX_Y + GH_PX_H - 8))
#define LANE_LOW ((u8)(room_world_height - 8 - SG_GIANT))
#define WALL_L   8
#define WALL_R   ((u8)(room_world_width - 8 - SG_GIANT))

static u8 lane_y(void) {
    i16 y = (i16)player.y - 5;           // the hero in the middle of its box
    if (y < LANE_TOP) return LANE_TOP;
    if (y > LANE_LOW) return LANE_LOW;
    return (u8)y;
}

// Where it winds up: at the edge of the screen on the side away from the
// hero, or the wall if that is nearer. The arena is wider than the view, and
// a tell off screen is no tell.
static u8 windup_x(void) {
    u8 x;
    if (S(SS_FUSE_DIR)) {
        x = (u8)(room_camera_x + 160 - SG_GIANT - 4);
        return x > WALL_R ? WALL_R : x;
    }
    x = (u8)(room_camera_x + 4);
    return x < WALL_L ? WALL_L : x;
}

u8 golem_fuse_due(void) BANKED {
    if (FUSE_CD) { --FUSE_CD; return 0; }
    return 1;
}

void golem_fuse_begin(void) BANKED {
    // On the far side of the hero, so the charge has the room to cross.
    S(SS_FUSE_DIR) = (u8)player.x + 8 < (room_world_width >> 1);
    S(SS_FUSE_X) = windup_x();
    S(SS_FUSE_Y) = lane_y();
    S(SS_FUSE_T) = SG_FUSE_GATHER;
    S(SS_FUSE_HELD) = 0;
    sg_fuse = FU_GATHER;
    sg_hold = 1;
    boss_voice(GOLEM_SKIN, BOSS_VOICE_PHASE);
}

static void part(void) {
    u8 k;
    for (k = 0; k < sg_fists; ++k) {
        u8 *f = fist_at(k);
        f[GH_FX] = (u8)(S(SS_FUSE_X) + ((k & 1) ? 16 : 0));
        f[GH_FY] = (u8)(S(SS_FUSE_Y) + ((k & 2) ? 16 : 0));
        f[GH_FH] = 0;
        f[GH_FS] = GH_RETURN;
    }
    sg_fuse = FU_NONE;
    sg_hold = 0;
    sg_open = 0;
    gh_fists_loaded = 0;                 // the fists' and idols' tiles again
    FUSE_CD = SG_FUSE_GAP;
}

static void burst(void) {
    i16 x = S(SS_FUSE_X), y = S(SS_FUSE_Y);
    fx_spawn(SPR_FX_IMPACT, 3, x + 4, y + 4, 16);
    fx_spawn(SPR_FX_IMPACT, 3, x + 20, y + 20, 16);
}

void golem_fuse_tick(void) BANKED {
    u8 k, lock;
    switch (sg_fuse) {
    case FU_GATHER:
        S(SS_FUSE_X) = windup_x();       // the camera moves with the hero
        for (k = 0; k < sg_fists; ++k) {
            u8 *f = fist_at(k);
            f[GH_FS] = GH_REST;          // open hands, harmless
            f[GH_FX] = toward(f[GH_FX], (u8)(S(SS_FUSE_X) + ((k & 1) ? 16 : 0)), 4);
            f[GH_FY] = toward(f[GH_FY], (u8)(S(SS_FUSE_Y) + ((k & 2) ? 16 : 0)), 3);
            f[GH_FH] = 0;
        }
        if (--S(SS_FUSE_T)) return;
        sg_fuse = FU_AIM;
        S(SS_FUSE_T) = EASY ? SG_FUSE_AIM + (SG_FUSE_AIM >> 1) : SG_FUSE_AIM;
        gh_fists_loaded = 0;
        burst();
        room_shake(2, 14);
        sfx_play(SFX_ROAR);
        return;
    case FU_AIM:
        lock = EASY ? SG_FUSE_LOCK + (SG_FUSE_LOCK >> 1) : SG_FUSE_LOCK;
        if (S(SS_FUSE_T) > lock) {
            S(SS_FUSE_Y) = toward(S(SS_FUSE_Y), lane_y(), 2);
            S(SS_FUSE_X) = toward(S(SS_FUSE_X), windup_x(), 3);
        } else if (!(S(SS_FUSE_T) & 7)) sfx_play(SFX_TICK);    // still: it shakes
        if (--S(SS_FUSE_T)) return;
        sg_fuse = FU_CHARGE;
        S(SS_FUSE_V) = 2;
        room_shake(1, 8);
        sfx_play(SFX_ROAR);
        return;
    case FU_CHARGE:
        golem_fuse_charge();
        return;
    default:
        // Stuck: the heart is open, and the fist itself takes its hits.
        sg_open = S(SS_FUSE_T);
        if (!(S(SS_FUSE_T) & 15))
            fx_spawn(SPR_SHIELD_AURA, 5, (i16)S(SS_FUSE_X) + 12, (i16)S(SS_FUSE_Y) + 12, 9);
        if (!--S(SS_FUSE_T)) part();
    }
}
