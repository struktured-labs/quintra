#pragma bank 32

#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_doom_harass.h"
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

static u8 vacant(entity_t *e, u8 k) {
    u8 at = e->state & 3;
    return k != at && (k != 3 || at == 1);
}

// #1872: a needle covers the reach of a player's eye (21 ticks) in 47 px, so a
// rift nearer than this to the hero stays shut. Half of the needles that hit
// came out of one beside them, before anybody could have moved.
#define LANCE_NEAR 56u

// Rift Lances: a fast needle at the hero out of the anchors left behind,
// between two crescents that shut the easy way round. RIFTS (no `marked`) shows
// where and returns the rifts it marked, a bit each. LANCES fires those alone,
// wherever the hero or the body has gone since.
static u8 lances(entity_t *e, u8 marked) {
    u8 k, a, bit = 1, shown = 0;
    u8 hx = (u8)player.x + (8u + LANCE_NEAR), hy = (u8)player.y + (12u + LANCE_NEAR);
    u8 ax, ay;
    for (k = 0; k < 4; ++k, bit <<= 1) {
        if (marked ? !(marked & bit) : !vacant(e, k)) continue;
        ax = anchor_x[k];
        ay = anchor_y[k];
        if ((u8)(hx - ax) < 2u * LANCE_NEAR && (u8)(hy - ay) < 2u * LANCE_NEAR) continue;
        if (!marked) {
            shown |= bit;
            fx_spawn(SPR_FX_IMPACT, 5, ax, ay, 22);
            continue;
        }
        a = kit_aim(ax, ay);
        kit_shot(ax, ay, a, KIT_NEEDLE);
        kit_shot(ax, ay, (u8)(a + 4u), KIT_SHARD);
        kit_shot(ax, ay, (u8)(a + 28u), KIT_SHARD);
    }
    return shown;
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
    // beats done. A blast clears it to 0. After RIFTS the high half holds the
    // rifts it marked.
    u8 state = e->ai_data[4] & 15u, marked = 0;
    const u8 *b;
    if (e->ai_data[2] != 8) return 0;
    kit_cap_room = KIT_CAP_UNNAMER;      // #1910: every shot he fires gets an OBJ
    if (state == 1) return 0;
    if (state) state--;
    b = cycle[boss_act & 3u][state];
    if (!b[0] || !kit_ready()) {
        kit_stream.left = 0;             // a charge has no bullets
        e->ai_data[4] = 0;
        return 0;
    }
    kit_damage = unnamer_bullet();
    a = kit_aim(x, y);
    switch (b[0]) {
    case RIFTS:
        marked = (u8)(lances(e, 0) << 4);
        if (marked) sfx_floor_wind();
        break;
    case LANCES:
        if (e->ai_data[4] & 0xF0u) {
            sfx_floor_strike();
            lances(e, e->ai_data[4] >> 4);
        }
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
    // The rifts and their lances have the floor cues (#1903): his shout would
    // hold the channel for the whole of that short warning.
    if (b[0] != RIFTS && b[0] != LANCES) boss_voice(8, BOSS_VOICE_ATTACK);
    e->ai_data[4] = (u8)(state + 2u) | marked;
    e->ai_data[1] = b[1];
    return 1;
}

void finale_quiet(void) BANKED {
    u8 i;
    entity_t *o = entities;
    kit_stream.left = 0;
    for (i = 0; i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE)
            && !(o->flags & EF_PLAYER_PROJ)
            && o->ai_data[5] != DOOM_HARASS_TAG)   // the omen's own (#2083)
            entity_kill(i);
}
