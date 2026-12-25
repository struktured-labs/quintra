#pragma bank 32

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/finale_acts.h"
#include "game/player.h"
#include "game/unnamer_bar.h"
#include "render/tiles.h"

// The Unnamer's (Void Lord's) curtains between World Collapses (#318), on the
// bullet kit since #1766. It unmakes the room round the hero, so most of them
// do not come out of its body: lances out of the anchors it left, and a ring
// of stars that appears round the hero, falls in on them through its one
// gap and blooms out of the far side. boss_phase.c adds an act at 3/4 health.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md

// Its warp anchors (enemy_boss_motion.c), as the body's centre. 1 and 3 sit
// 8 px apart, so 3 counts only while the body holds 1.
static const u8 anchor_x[4] = { 52, 116, 172, 116 };
static const u8 anchor_y[4] = { 44, 44, 76, 52 };

// tan() band edges for 11.25-degree steps, as minor*64/major.
u8 aim32(i16 dx, i16 dy) BANKED {
    u16 ax = (u16)(dx < 0 ? -dx : dx), ay = (u16)(dy < 0 ? -dy : dy);
    u16 major = ax > ay ? ax : ay, minor = ax > ay ? ay : ax, r;
    u8 k = 4, a;
    if (!major) return 16;
    r = (u16)((minor << 6) / major);
    if (r < 6) k = 0;
    else if (r < 19) k = 1;
    else if (r < 34) k = 2;
    else if (r < 53) k = 3;
    // Angle 0 is up and 8 is right (boss_projectile.c sine table).
    a = ax > ay ? (u8)(8 - k) : k;
    if (dy > 0) a = (u8)(16 - a);
    if (dx < 0) a = (u8)((32 - a) & 31);
    return a;
}

static u8 vacant(entity_t *e, u8 k) {
    u8 at = e->state & 3;
    return k != at && (k != 3 || at == 1);
}

// Rift Lances: a fast needle at the hero out of every anchor left behind,
// between two crescents that shut the easy way round. RIFTS shows where.
static void lances(entity_t *e, u8 fire) {
    u8 k, a;
    for (k = 0; k < 4; ++k) {
        if (!vacant(e, k)) continue;
        if (!fire) {
            fx_spawn(SPR_FX_IMPACT, 5, anchor_x[k], anchor_y[k], 22);
            continue;
        }
        a = kit_aim(anchor_x[k], anchor_y[k]);
        kit_shot(anchor_x[k], anchor_y[k], a, KIT_NEEDLE);
        kit_shot(anchor_x[k], anchor_y[k], (u8)(a + 4u), KIT_SHARD);
        kit_shot(anchor_x[k], anchor_y[k], (u8)(a + 28u), KIT_SHARD);
    }
}

// Gravity Well: sixteen places on a ring 52 px round the hero, four of them
// open. Each star falls in, crosses and flies out the other side.
static void well(void) {
    static const i8 off[16] = {
        0, 20, 37, 48, 52, 48, 37, 20, 0, -20, -37, -48, -52, -48, -37, -20 };
    u8 gap = rng_range(16), k, i;
    i16 x, y;
    for (k = 2; k < 14; ++k) {
        i = (u8)((gap + k) & 15u);
        x = (i16)player.x + 8 + off[i];
        y = (i16)player.y + 12 - off[(u8)((i + 4u) & 15u)];
        if (x < 14 || x > 208 || y < 14 || y > 118) continue;
        kit_shot((u8)x, (u8)y, (u8)((i << 1) + 16u), KIT_STAR);
    }
}

// The beats of one cycle, by act: {what, pause}. 0 hands over to the next
// Collapse. A helix or a spiral runs for about 135 ticks, on through the
// beats after it. The cycles stay as short as before #1766: with longer ones
// the hero spent less of the fight running to a corner and won more often.
#define RIFTS   1u
#define LANCES  2u
#define WELL    3u
#define HELIX   4u               // two woven arms of diamonds
#define SPIRAL  5u               // two arms of stars
#define PETALS  6u               // a petal burst led by a carrier
static const u8 cycle[4][5][2] = {
    { { HELIX, 134 }, { 0, 0 } },
    { { HELIX, 56 }, { RIFTS, 22 }, { LANCES, 58 }, { 0, 0 } },
    { { SPIRAL, 72 }, { WELL, 66 }, { 0, 0 } },
    { { RIFTS, 18 }, { LANCES, 40 }, { WELL, 50 }, { PETALS, 74 }, { 0, 0 } },
};

u8 finale_volley(entity_t *e) BANKED {
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 12), a;
    // ai_data[4]: 0 the cycle begins, 1 World Collapse is charging, 2 on the
    // beats done. A blast clears it to 0.
    u8 state = e->ai_data[4];
    const u8 *b;
    if (e->ai_data[2] != 8 || state == 1) return 0;
    if (state) state--;
    b = cycle[boss_act & 3u][state];
    if (!b[0] || !kit_ready()) {
        kit_stream.left = 0;             // a charge has no bullets
        e->ai_data[4] = 0;
        return 0;
    }
    kit_damage = UB_BULLET;
    a = kit_aim(x, y);
    switch (b[0]) {
    case RIFTS:
    case LANCES:
        lances(e, (u8)(b[0] == LANCES));
        break;
    case WELL:
        well();
        break;
    case PETALS:
        // The carrier first: the ring takes what the cap leaves. Its gap opens
        // to one side of the hero.
        kit_shot(x, y, a, KIT_CARRIER);
        kit_ring(x, y, (u8)(a + 4u), 2, 16, KIT_BLADE | KIT_PETAL);
        break;
    default:
        kit_stream.arms = 2;
        kit_stream.t = 24;               // the warning
        kit_stream.angle = (u8)(a + 8u);
        if (b[0] == HELIX) {
            kit_stream.left = 12;
            kit_stream.period = 9;
            kit_stream.turn = 3;
            kit_stream.style = KIT_DIAMOND | KIT_WEAVE;
        } else {
            kit_stream.left = 16;
            kit_stream.period = 7;
            kit_stream.turn = 5;
            kit_stream.style = KIT_STAR;
        }
        fx_spawn(SPR_FX_IMPACT, 5, x, y, 20);
    }
    if (b[0] == RIFTS) sfx_play(SFX_TICK);
    e->ai_data[4] = (u8)(state + 2u);
    e->ai_data[1] = b[1];
    return 1;
}

void finale_quiet(void) BANKED {
    u8 i;
    entity_t *o = entities;
    kit_stream.left = 0;
    for (i = 0; i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE)
            && !(o->flags & EF_PLAYER_PROJ))
            entity_kill(i);
}
