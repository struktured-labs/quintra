#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// The Sun Golem's bear (#1908). See golem_bears.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/golem_bears.h"
#include "game/golem_bear_art.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sun_golem.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()
#define BEAR_W 24
#define BEAR_TOP ((u8)(GH_PX_Y + GH_PX_H - 8))       // under the torso, as the fists'
#define BEAR_LOW ((u8)(room_world_height - 24))
#define BEAR_EDGE ((u8)(room_world_width - 8 - BEAR_W))
#define BEAR (sun_state + SS_FIST2)                  // the third fist's bytes
#define WAIT (sun_state[SS_BEAR_WAIT])
#define SS_GRID    8                                 // sun_golem.c's
#define SS_PILLAR 36

// 82..111 of OBJ bank 1: nothing else loads them in his arena. The ring of its
// mark, then its four poses, six tiles each.
#define MARK_TILE 82
#define BEAR_TILE (MARK_TILE + 6)

static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}

static u8 state(const u8 *f) { return (u8)(f[GH_FS] & 0x7F); }

static void go(u8 *f, u8 to, u8 ticks) {
    f[GH_FS] = (u8)((f[GH_FS] & 0x80) | to);
    f[GH_FT] = ticks;
}

static void go_home(u8 *f) {
    f[GH_FS] = GH_RETURN;
    f[GH_FH] = 0;
    WAIT = BEAR_WAIT;
}

static u8 blocked(u8 x, u8 y) {
    return sun_pillar_blocks(x, y) || sun_pillar_blocks((i16)x + 8, y);
}

static u8 clamp_row(u8 y) {
    if (y < BEAR_TOP) return BEAR_TOP;
    return y > BEAR_LOW ? BEAR_LOW : y;
}

static u8 apart(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

// ------------------------------------------------------------ the hero

static void hurt(u8 cost) {
    if (player.iframes || player.shield_timer) return;
    if (EASY) cost = 1;                              // no boss share: the price is the price
    player.hp = player.hp > cost ? (u8)(player.hp - cost) : 0;
    player.iframes = 50;
    fight_hurt_feedback(cost, SFX_HURT);
}

static u8 touches(const u8 *f) {
    return player.x + 13 > (i16)f[GH_FX] + 3 && player.x + 3 < (i16)f[GH_FX] + 21
        && player.y + 15 > (i16)f[GH_FY] + 4 && player.y + 9 < (i16)f[GH_FY] + 16;
}

// ------------------------------------------------------------ coming

static u8 may_come(void) {
    u8 k, s, n = 0;
    if (WAIT || sun_state[SS_GRID] || (boss_act != 1 && boss_act != 2)) return 0;
    for (k = 0; k < sg_fists; ++k) {
        s = state(fist_at(k));
        if (s == GH_SWEEP) return 0;
        if (s != GH_REST && s != GH_RETURN) ++n;
    }
    return n < SG_FIST_ATTACKERS;
}

static void come(u8 *f) {
    u8 y = clamp_row((u8)player.y);
    u8 left = (u8)player.x >= (u8)(room_world_width >> 1) - 8;
    f[GH_FX] = left ? (u8)((u8)player.x - BEAR_AWAY - 8) : (u8)((u8)player.x + BEAR_AWAY);
    if (f[GH_FX] < 8) f[GH_FX] = 8;
    if (f[GH_FX] > BEAR_EDGE) f[GH_FX] = BEAR_EDGE;
    // Beside a pillar, never in it.
    while (blocked(f[GH_FX], y)) f[GH_FX] = left ? (u8)(f[GH_FX] - 1) : (u8)(f[GH_FX] + 1);
    f[GH_FY] = y;
    f[GH_FH] = BEAR_HEIGHT;
    f[GH_FS] = left ? (u8)(0x80 | GH_BEAR_DROP) : GH_BEAR_DROP;   // it looks at the hero
    f[GH_FT] = BEAR_MARK_TICKS;
    sun_state[SS_BEAR_LIFE] = BEAR_LIFE;
    sfx_play(SFX_TICK);
}

// ------------------------------------------------------------ its day

static void walk(u8 *f) {
    u8 x = f[GH_FX], y = f[GH_FY], hx = (u8)((u8)player.x + 8), mx = (u8)(x + 12);
    u8 to = clamp_row((u8)player.y), dx = apart(hx, mx);
    u8 ny;
    if (hx < mx) f[GH_FS] &= 0x7F; else f[GH_FS] |= 0x80;
    if (dx <= BEAR_REACH && apart(y, to) <= 4) {
        go(f, GH_BEAR_REAR, EASY ? BEAR_TELL_EASY : BEAR_TELL);
        sfx_play(SFX_ROAR);
        return;
    }
    if (gh_glow & 1) return;                         // half a pixel a tick
    if (dx > 20) {
        u8 nx = hx < mx ? (u8)(x - 1) : (u8)(x + 1);
        if (nx >= 8 && nx <= BEAR_EDGE) {
            if (!blocked(nx, y)) f[GH_FX] = nx;
            else {
                // A pillar between them: past it by the nearer end, or it
                // stood there to be shot (#1974).
                if (y >= SG_PIL_Y * 8 - 4 || BEAR_TOP > SG_PIL_Y * 8 - 16) ++y;
                else --y;
                if (y >= BEAR_TOP && y <= BEAR_LOW) f[GH_FY] = y;
                return;
            }
        }
    }
    if (y == to) return;
    ny = y < to ? (u8)(y + 1) : (u8)(y - 1);
    if (!blocked(f[GH_FX], ny)) f[GH_FY] = ny;
}

static void lunge(u8 *f) {
    u8 x = (f[GH_FS] & 0x80) ? (u8)(f[GH_FX] + BEAR_LUNGE_PX) : (u8)(f[GH_FX] - BEAR_LUNGE_PX);
    if (x < 8) x = 8;
    if (x > BEAR_EDGE) x = BEAR_EDGE;
    if (blocked(x, f[GH_FY])) f[GH_FT] = 1;          // a pillar stops it
    else f[GH_FX] = x;
    if (touches(f)) hurt(BEAR_HURT);
}

// A pose's six tiles a tick, the ring's first.
static void art(u8 pose) {
    VBK_REG = 1;
    set_sprite_data((u8)(MARK_TILE + pose * 6), 6, bear_art + (u16)pose * 96);
    VBK_REG = 0;
}

u8 golem_bear_tick(u8 busy) BANKED {
    u8 *f = BEAR, s = state(f);
    if (sun_state[SS_PILLAR] == 1) busy = 1;         // not under a falling pillar
    if (!(gh_glow & 3)) {
        if (WAIT) --WAIT;
        if (sun_state[SS_BEAR_LIFE]) --sun_state[SS_BEAR_LIFE];
    }
    if (s < GH_BEAR) {
        if (s != GH_REST || busy || !may_come()) return 0;
        come(f);
        return 1;
    }
    // Called in, a new act without bears, or its time is up. Not from a lunge.
    if (busy || boss_act == 3 || (!sun_state[SS_BEAR_LIFE] && s == GH_BEAR_WALK)) {
        go_home(f);
        return 0;
    }
    switch (s) {
    case GH_BEAR_DROP:
        if (f[GH_FT]) {
            s = (u8)(BEAR_MARK_TICKS - f[GH_FT]--);
            if (s < 5) art(s);
            return 1;
        }
        if (f[GH_FH] > 6) { f[GH_FH] -= 6; return 1; }
        f[GH_FH] = EASY ? BEAR_HITS / 2 : BEAR_HITS;
        go(f, GH_BEAR_CURL, BEAR_CURL_TICKS);
        room_shake(1, 8);
        sfx_play(SFX_HIT);
        return 1;
    case GH_BEAR_WALK:
        walk(f);
        if (touches(f)) hurt(BEAR_TOUCH);
        return 1;
    case GH_BEAR_LUNGE:
        lunge(f);
        if (!f[GH_FT] || !--f[GH_FT]) go(f, GH_BEAR_REST, BEAR_REST_TICKS);
        return 1;
    default:                                         // curled, reared, winded
        if (--f[GH_FT]) return 1;
        if (s == GH_BEAR_REAR) {
            go(f, GH_BEAR_LUNGE, BEAR_LUNGE_TICKS);
            sfx_play(SFX_HIT);
        } else go(f, GH_BEAR_WALK, 0);
        return 1;
    }
}

u8 golem_bear_shot(const entity_t *p) BANKED {
    u8 *f = BEAR;
    i16 sx = FIX8_TO_INT(p->x) + 4, sy = FIX8_TO_INT(p->y) + 4;
    if (state(f) < GH_BEAR_WALK) return 0;           // still a fist, or a ball
    if (sx < f[GH_FX] || sx >= (i16)f[GH_FX] + BEAR_W
        || sy < f[GH_FY] || sy >= (i16)f[GH_FY] + 16) return 0;
    fx_spawn(SPR_FX_IMPACT, 2, (i16)f[GH_FX] + 8, (i16)f[GH_FY] + 4, 10);
    if (--f[GH_FH]) {
        sfx_play(SFX_HIT);
    } else {
        sfx_play(SFX_DEATH);
        go_home(f);
    }
    return 1;
}

// ------------------------------------------------------------ the picture

u8 golem_bear_draw(u8 oam, u8 prop) BANKED {
    const u8 *f = BEAR;
    u8 s = state(f), tile = BEAR_TILE, flip = f[GH_FS] & 0x80, c, r, col;
    i16 left = (i16)f[GH_FX] - room_camera_x + 8, y = (i16)f[GH_FY] - room_camera_y + 16, x;
    if (s == GH_BEAR_DROP) {
        if (f[GH_FT]) { tile = MARK_TILE; flip = 0; }    // the ring first, then the bear
        else { tile += 12; y -= f[GH_FH]; }
    }
    else if (s == GH_BEAR_CURL) { tile += 12; left += (f[GH_FT] >> 1) & 1; }
    else if (s == GH_BEAR_REAR) tile += 18;
    else if (s == GH_BEAR_LUNGE || (s == GH_BEAR_WALK && (gh_glow & 16))) tile += 6;
    prop |= flip ? 0x08 | S_FLIPX : 0x08;
    for (r = 0; r < 2; ++r)
        for (c = 0, x = left; c < 3; ++c, ++oam, x += 8) {
            col = flip ? (u8)(2 - c) : c;
            if (x <= -8 || x >= 168 || y <= 0) { hide_sprite(oam); continue; }
            set_sprite_tile(oam, (u8)(tile + col + (r ? 3 : 0)));
            set_sprite_prop(oam, prop);
            move_sprite(oam, (u8)x, (u8)(y + (r ? 8 : 0)));
        }
    return oam;
}
