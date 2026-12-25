#pragma bank 56   /* pinned: banks 1-31 are full; 55 is Duskharrow's, 54 Bogheart's, 58 the boss songs' */
// The Sun Golem, Solar Judgment: the boss bar v2 overhaul (#1583). See
// sun_golem.h and docs/superpowers/specs/2026-12-19-sun-golem-overhaul.md.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/boss_rush.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/golem_huge.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sun_golem.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"
#include "game/sun_tiles_gen.h"

#define EASY RUN_IS_EASY()

// The exported state: WRAM, outside the overlay (tests and the pilot read
// it; sg_live guards the block).
u8 sg_mode, sg_layout, sg_open, sg_hold, sg_live;
static u8 sg_room;               // run_state.room_counter of the fight

// Everything else lives in boss_overlay's SUN guest (boss_overlay.h),
// read only while sg_live. Offsets (tests parse these lines):
extern u8 sun_state[];
#define SS_T          0          // the Judgment's own clock
#define SS_ACT        1          // the act last set up
#define SS_JUDGES     2          // Judgments this act
#define SS_SINCE      3          // u16: ticks since the last Judgment
#define SS_FHIT       5          // [2] hits on each raised fist
#define SS_DROP_T     7          // the slam's wait
#define SS_GRID       8          // 0 off, 1 warn, 2 burn
#define SS_GRID_T     9          // ticks left in the grid's state
#define SS_GRID_PAR  10          // the burning parity
#define SS_GRID_CUR  11          // u16: the repaint cursor (cell index)
#define SS_GRID_FLIP 13          // a flipped cast follows this one
#define SS_GRID_CD   14          // u16: ticks to the next cast
#define SS_MET_CD    16          // u16: ticks to the next meteor
#define SS_TRAIL_X   18          // [4]
#define SS_TRAIL_Y   22          // [4]
#define SS_TRAIL_I   26
#define SS_TRAIL_T   27
#define SS_IDOL      28          // [2] 0 none, 1 warning, 2 live, 3 broken
#define SS_IDOL_HP   30          // [2]
#define SS_IDOL_T    32          // [2] fire countdown / warning ticks
#define SS_IDOL_POSE 34          // [2] firing-pose ticks
#define SS_PILLAR    36          // 0 none, 1 falling, 2 standing
#define SS_PILLAR_T  37
#define SS_WALK_T    38
#define SS_CRACK_T   39
#define SS_SAFE_X    40          // the hero's last pose clear of the grid's
#define SS_SAFE_Y    41          // fire (px; x 0: none yet)
#define SS_HALF      42          // the fists were struck down: half strike
#define SS_CARRY     43          // the stone's remainder, carried
#define SS_SLACKED   44          // slack given to this volley pause (0-2)
#define SS_BYTES     45          // used of the guest's BOV_SUN_BYTES
#define S(i)  (sun_state[i])
#define S16(i) (*(u16 *)(sun_state + (i)))

// ------------------------------------------------------------ geometry

// The Judgment's shadows: two 4x3 rectangles, one each half of the arena,
// on row 9 under the torso's reach (its rows are 1..8 wherever it walks).
// Every floor cell is within 120 ticks of one (test_sun_golem.py).
const u8 sg_lay_x[3][2] = { { 3, 21 }, { 6, 18 }, { 1, 23 } };
const u8 sg_lay_y = 9;
// The pillars, left and right of the centre (sun_golem.h).
static const u8 pil_x[2] = { SG_PIL_X0, SG_PIL_X1 };
#define PIL_Y SG_PIL_Y
// The idols' sockets: in the side walls' faces, 16x16 (world px).
static const u8 idol_px[2] = { 8, 200 };
#define IDOL_PY 64

// The grid's cells: columns 1..26, rows 2..14, 26 a row.
#define GRID_X0 1
#define GRID_W 26
#define GRID_Y0 2
#define GRID_H 13
#define GRID_N ((u16)GRID_W * GRID_H)

static u8 normal_campaign(void) {
    return !EASY && !rush_active && run_state.bosses_beaten < BOSSES_TO_WIN;
}

static u8 is_golem(const entity_t *e) {
    return e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
        && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
        && e->ai_data[2] == GOLEM_SKIN;
}

// ------------------------------------------------------------ VRAM

static void vram_poke(u8 bank, u8 x, u8 y, u8 v) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        *p = v;
        VBK_REG = 0;
    }
}

// The pillar art over the arena's floor tile, into bank-1 tiles: a '.'
// pixel keeps the floor's.
static void pillar_upload(void) {
    u8 floor_tile[16], out[16], k, r;
    const u8 *art = sg_pillar_art;
    VBK_REG = 0;
    get_bkg_data(BGT_FLOOR, 1, floor_tile);
    VBK_REG = 1;
    for (k = 0; k < SG_PILLAR_W * SG_PILLAR_H; ++k) {
        for (r = 0; r < 8; ++r) {
            u8 m = art[2], keep = (u8)~m;
            out[r << 1] = (u8)((floor_tile[r << 1] & keep) | art[0]);
            out[(r << 1) + 1] = (u8)((floor_tile[(r << 1) + 1] & keep) | art[1]);
            art += 3;
        }
        set_bkg_data((u8)(SG_PILLAR_TILE + k), 1, out);
    }
    VBK_REG = 0;
}

static void floor_cells(u8 x, u8 y, u8 w, u8 h) {
    u8 cx, cy, t, a;
    for (cy = 0; cy < h; ++cy)
        for (cx = 0; cx < w; ++cx) {
            room_floor_cell((u8)(x + cx), (u8)(y + cy), &t, &a);
            vram_poke(0, (u8)(x + cx), (u8)(y + cy), t);
            vram_poke(1, (u8)(x + cx), (u8)(y + cy), a);
        }
}

static void pillar_draw(u8 k) {
    u8 cx, cy, n = 0;
    for (cy = 0; cy < 2; ++cy)
        for (cx = 0; cx < 2; ++cx, ++n) {
            vram_poke(0, (u8)(pil_x[k] + cx), (u8)(PIL_Y + cy), (u8)(SG_PILLAR_TILE + n));
            vram_poke(1, (u8)(pil_x[k] + cx), (u8)(PIL_Y + cy), 0x08 | 5);
        }
}

// ------------------------------------------------------------ the hero

static u8 hurt(u8 damage, u8 iframes) {
    if (player.iframes || player.shield_timer) return 0;
    if (EASY) damage = 1;
    damage = fight_colossus_soak(damage);
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = iframes;
    fight_hurt_feedback(damage, SFX_HURT);   // #1645: 0 is a block
    return 1;
}

static u8 hero_tx(void) { return (u8)((u8)(player.x + 8) >> 3); }
static u8 hero_ty(void) { return (u8)((u8)(player.y + 12) >> 3); }

// ------------------------------------------------------------ the grid

// A floor cell of the arena the grid may burn: inside the walls, not the
// torso (wherever it stands), a pillar, or a live meteor's patch.
static u8 grid_cell_ok(u8 x, u8 y) {
    u8 k;
    if (x < ROOM_W) {
        if (!room_tile_walkable(room_tilemap[y][x])) return 0;
    } else if (y < 3 || y > 13 || x >= 27) return 0;
    if ((u8)(x - gh_box_x) < gh_box_w && (u8)(y - gh_box_y) < gh_box_h) return 0;
    if (S(SS_PILLAR) == 2)
        for (k = 0; k < 2; ++k)
            if ((u8)(x - pil_x[k]) < 2 && (u8)(y - PIL_Y) < 2) return 0;
    if (boss_floor_at(0, x, y)) return 0;
    return 1;
}

static u8 grid_parity(u8 x, u8 y) {
    return (u8)(((x >> 2) + (y >> 2) + S(SS_GRID_PAR)) & 1);
}

// The look a grid cell wants now: the warning's cracked sunlit floor, the
// burn's bright fire, else the room's own floor.
static void grid_look(u8 x, u8 y, u8 *t, u8 *a) {
    room_floor_cell(x, y, t, a);
    if (!S(SS_GRID) || !grid_parity(x, y)) return;
    *a = (u8)((*a & 0xF8) | BGPAL_CRACK);
    *t = S(SS_GRID) == 1 ? BGT_FLOOR2 : BGT_FLOOR;
}

// Repaint SG_GRID_CELLS cells from the cursor; returns 1 once done.
static u8 grid_paint(void) {
    u8 n, x, y, t, a;
    u16 c = S16(SS_GRID_CUR);
    if (c >= GRID_N) return 1;
    // One division a pass, then step x and y (review: frame time).
    y = (u8)(c / GRID_W);
    x = (u8)((u8)(c - (u16)y * GRID_W) + GRID_X0);
    y += GRID_Y0;
    for (n = 0; n < SG_GRID_CELLS && c < GRID_N; ++n, ++c) {
        if (grid_cell_ok(x, y)) {
            grid_look(x, y, &t, &a);
            vram_poke(0, x, y, t);
            vram_poke(1, x, y, a);
        }
        if (++x == GRID_X0 + GRID_W) { x = GRID_X0; ++y; }
    }
    S16(SS_GRID_CUR) = c;
    return c >= GRID_N;
}

static void grid_set(u8 state, u8 ticks) {
    S(SS_GRID) = state;
    S(SS_GRID_T) = ticks;
    S16(SS_GRID_CUR) = 0;
}

// Burning under the hero's feet: the cell has been painted alight.
static u8 grid_burns_hero(void) {
    u8 x = hero_tx(), y = hero_ty();
    u16 c;
    if (S(SS_GRID) != 2) return 0;
    if ((u8)(x - GRID_X0) >= GRID_W || (u8)(y - GRID_Y0) >= GRID_H) return 0;
    if (!grid_cell_ok(x, y) || !grid_parity(x, y)) return 0;
    c = (u16)(y - GRID_Y0) * GRID_W + (u8)(x - GRID_X0);
    return c < S16(SS_GRID_CUR);
}

static void grid_tick(void) {
    u8 x, y;
    // The repaint pass of the current state.
    if (S16(SS_GRID_CUR) < GRID_N) grid_paint();
    if (S(SS_GRID)) {
        if (grid_burns_hero()) {
            // Stumbled back out, as on lava, to a pose the hero stood in
            // (never into the torso or a wall, review).
            if (hurt(2, 50) && S(SS_SAFE_X)
                && room_player_position_clear(S(SS_SAFE_X), S(SS_SAFE_Y))) {
                player.x = S(SS_SAFE_X);
                player.y = S(SS_SAFE_Y);
            }
        } else if (S(SS_GRID) == 2) {
            x = hero_tx();
            y = hero_ty();
            if (!grid_parity(x, y)) {
                S(SS_SAFE_X) = (u8)player.x;
                S(SS_SAFE_Y) = (u8)player.y;
            }
        }
        if (--S(SS_GRID_T)) return;
        if (S(SS_GRID) == 1) {
            grid_set(2, SG_GRID_BURN);
            sfx_play(SFX_DEATH);
            room_shake(1, 8);
            return;
        }
        // The burn ends: the flipped cast, or the floor back.
        if (S(SS_GRID_FLIP)) {
            S(SS_GRID_FLIP) = 0;
            S(SS_GRID_PAR) ^= 1;
            S(SS_SAFE_X) = 0;                 // the old safe squares burn now
            grid_set(1, EASY ? 90 : SG_GRID_WARN);
            sfx_play(SFX_TICK);
            return;
        }
        grid_set(0, 0);
        S16(SS_GRID_CD) = S(SS_ACT) >= 3 ? SG_GRID_TICKS_IV : SG_GRID_TICKS;
        return;
    }
    if (S16(SS_GRID_CUR) < GRID_N) return;
    if (S16(SS_GRID_CD) && --S16(SS_GRID_CD)) return;
    S(SS_GRID_PAR) = (u8)(S(SS_GRID_PAR) ^ 1);
    S(SS_GRID_FLIP) = S(SS_ACT) >= 3;
    S(SS_SAFE_X) = 0;
    grid_set(1, EASY ? 90 : SG_GRID_WARN);
    sfx_play(SFX_TICK);
}

// The grid at once: the floor back on every cell (the kill, an omen).
static void grid_clear_now(void) {
    grid_set(0, 0);
    S(SS_GRID_FLIP) = 0;
    while (!grid_paint()) ;
}

static u8 grid_idle(void) {
    return !S(SS_GRID) && S16(SS_GRID_CUR) >= GRID_N;
}

// ------------------------------------------------------------ meteors

static void trail_tick(void) {
    if (++S(SS_TRAIL_T) < 22) return;
    S(SS_TRAIL_T) = 0;
    sun_state[SS_TRAIL_X + S(SS_TRAIL_I)] = hero_tx();
    sun_state[SS_TRAIL_Y + S(SS_TRAIL_I)] = hero_ty();
    S(SS_TRAIL_I) = (u8)((S(SS_TRAIL_I) + 1) & 3);
}

static void meteor_tick(void) {
    u8 old = S(SS_TRAIL_I), ox, oy, hx = hero_tx(), hy = hero_ty();
    if (S16(SS_MET_CD) && --S16(SS_MET_CD)) return;
    ox = sun_state[SS_TRAIL_X + old];
    oy = sun_state[SS_TRAIL_Y + old];
    S16(SS_MET_CD) = S(SS_ACT) >= 3 ? SG_METEOR_TICKS_IV : SG_METEOR_TICKS;
    // Never on the hero's feet now; where they were 1.5 s ago.
    if (!ox || ((u8)(ox - hx + 2) < 5 && (u8)(oy - hy + 2) < 5)) {
        S16(SS_MET_CD) = 40;
        return;
    }
    if (ox < 2) ox = 2;
    if (ox > 25) ox = 25;
    if (oy < 3) oy = 3;
    if (oy > 14) oy = 14;
    // Never on the torso, nor the column a step would take (review): the
    // patch's stamp and unstamp would punch floor into the statue. Below it
    // instead.
    if ((u8)(ox + 1 - gh_box_x) < (u8)(gh_box_w + 2) && oy - 1 < gh_box_y + gh_box_h) {
        oy = (u8)(gh_box_y + gh_box_h + 1);
        if ((u8)(ox - hx + 2) < 5 && (u8)(oy - hy + 2) < 5) {
            S16(SS_MET_CD) = 40;
            return;
        }
    }
    // Nor on a pillar (#1741): the rubble's unstamp would leave bare floor
    // where a pillar still stands.
    if (S(SS_PILLAR)) {
        u8 k;
        for (k = 0; k < 2; ++k)
            if ((u8)(ox - pil_x[k]) < 3 && (u8)(oy - PIL_Y) < 3) {
                S16(SS_MET_CD) = 40;
                return;
            }
    }
    boss_floor_add(BF_COMET, (u8)(ox - 1), (u8)(oy - 1), 2, 2,
                   SG_METEOR_WARN, SG_METEOR_LIVE);
}

// ------------------------------------------------------------ pillars

u8 sun_pillar_blocks(i16 x, i16 y) BANKED {
    u8 k;
    if (!sg_live || S(SS_PILLAR) != 2 || sg_room != run_state.room_counter) return 0;
    if (y + 15 < PIL_Y * 8 || y + 8 >= (PIL_Y + 2) * 8) return 0;
    for (k = 0; k < 2; ++k) {
        i16 px = (i16)pil_x[k] * 8;
        if (x + 13 >= px && x + 2 < px + 16) return 1;
    }
    return 0;
}

// A pillar landed on the hero: put them beside it, nearest clear side first,
// or they could not step at all while it stands. The impact is the hit.
static void pillar_shove(void) {
    u8 k, i, d, best = 255;
    i16 px, x, y, bx = 0, by = 0;
    i16 hx = player.x, hy = player.y;
    if (!sun_pillar_blocks(hx, hy)) return;
    k = hx + 8 < (i16)pil_x[1] * 8 - 16 ? 0 : 1;
    px = (i16)pil_x[k] * 8;
    for (i = 0; i < 4; ++i) {
        x = hx;
        y = hy;
        if (i == 0) x = px - 14;                    // its last column is x+13
        else if (i == 1) x = px + 14;               // its first is x+2
        else if (i == 2) y = PIL_Y * 8 - 16;        // its feet end at y+15
        else y = (PIL_Y + 2) * 8 - 8;               // and start at y+8
        d = (u8)((x < hx ? hx - x : x - hx) + (y < hy ? hy - y : y - hy));
        if (d < best && room_player_position_clear(x, y)) {
            best = d;
            bx = x;
            by = y;
        }
    }
    if (best == 255) return;
    player.x = (ppos_t)bx;
    player.y = (ppos_t)by;
}

static void pillars_tick(void) {
    u8 k;
    if (S(SS_PILLAR) != 1) return;
    if (--S(SS_PILLAR_T)) return;
    S(SS_PILLAR) = 2;
    pillar_upload();
    for (k = 0; k < 2; ++k) pillar_draw(k);
    pillar_shove();
    room_shake(2, 12);
    sfx_play(SFX_HIT);
}

static void pillars_fall(void) {
    u8 k;
    S(SS_PILLAR) = 1;
    // Drawn once the impact's rubble is gone: its unstamp puts floor back.
    // boss_floor_add stretches a warning 1.5x on Easy (review).
    S(SS_PILLAR_T) = (u8)((EASY ? SG_METEOR_WARN + (SG_METEOR_WARN >> 1) : SG_METEOR_WARN) + 8 + 2);
    for (k = 0; k < 2; ++k)
        boss_floor_add(BF_COMET, pil_x[k], PIL_Y, 2, 2, SG_METEOR_WARN, 8);
}

// ------------------------------------------------------------ idols

static void idol_fire(u8 k) {
    i16 cx = (i16)idol_px[k] + 8, cy = IDOL_PY + 8;
    i16 dx = (i16)player.x + 8 - cx, dy = (i16)player.y + 8 - cy;
    i8 vx = dx > 12 ? 1 : dx < -12 ? -1 : 0;
    i8 vy = dy > 12 ? 1 : dy < -12 ? -1 : 0;
    if (!vx && !vy) vx = k ? -1 : 1;
    boss_projectile_vector(cx, cy, vx, vy, 1, BOSS_SHOT_LANE, 0);
    sun_state[SS_IDOL_POSE + k] = 12;
    sfx_play(SFX_TICK);
}

static void idols_tick(void) {
    u8 k;
    for (k = 0; k < 2; ++k) {
        u8 st = sun_state[SS_IDOL + k];
        if (sun_state[SS_IDOL_POSE + k]) sun_state[SS_IDOL_POSE + k]--;
        if (st == 1) {
            if (--sun_state[SS_IDOL_T + k]) continue;
            sun_state[SS_IDOL + k] = 2;
            sun_state[SS_IDOL_T + k] = (u8)(SG_IDOL_FIRE - (k ? 0 : SG_IDOL_FIRE / 2));
            sfx_play(SFX_PORTAL);
        } else if (st == 2) {
            if (--sun_state[SS_IDOL_T + k]) continue;
            sun_state[SS_IDOL_T + k] = SG_IDOL_FIRE;
            idol_fire(k);
        }
    }
}

// The idols push out of their sockets (a socket broken this act stays dark).
static void idols_raise(void) {
    u8 k;
    for (k = 0; k < 2; ++k) {
        if (sun_state[SS_IDOL + k] == 3 || sun_state[SS_IDOL + k] == 2) continue;
        sun_state[SS_IDOL + k] = 1;
        sun_state[SS_IDOL_T + k] = SG_IDOL_WARN;
        sun_state[SS_IDOL_HP + k] = EASY ? 4 : SG_IDOL_HP;
        sun_state[SS_IDOL_POSE + k] = 0;
    }
}

static void idols_hide(u8 forget) {
    u8 k;
    for (k = 0; k < 2; ++k)
        if (forget || sun_state[SS_IDOL + k] != 3) sun_state[SS_IDOL + k] = 0;
}

// ------------------------------------------------------------ shots

static u8 box_hit(const entity_t *p, i16 x, i16 y) {
    i16 sx = FIX8_TO_INT(p->x) + 4, sy = FIX8_TO_INT(p->y) + 4;
    return sx >= x && sx < x + 16 && sy >= y && sy < y + 16;
}

// One pass over the shots: the hero's against the idols and the raised
// fists; the hostile ones against the pillars.
static void shots_tick(void) {
    u8 i, k;
    entity_t *p = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++p) {
        if (p->type != ENT_PROJECTILE || !(p->flags & EF_ACTIVE)) continue;
        if (!(p->flags & EF_PLAYER_PROJ)) {
            if (S(SS_PILLAR) != 2) continue;
            for (k = 0; k < 2; ++k)
                if (box_hit(p, (i16)pil_x[k] * 8, PIL_Y * 8)) {
                    fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(p->x), FIX8_TO_INT(p->y), 6);
                    entity_kill(i);
                    break;
                }
            continue;
        }
        for (k = 0; k < 2; ++k) {
            if (sun_state[SS_IDOL + k] != 2) continue;
            if (!box_hit(p, idol_px[k], IDOL_PY)) continue;
            {
                u8 d = p->damage ? p->damage : 1;
                if (sun_state[SS_IDOL_HP + k] > d) {
                    sun_state[SS_IDOL_HP + k] -= d;
                    sfx_play(SFX_HIT);
                } else {
                    sun_state[SS_IDOL + k] = 3;
                    fx_spawn(SPR_FX_IMPACT, 3, (i16)idol_px[k] + 4, IDOL_PY + 4, 16);
                    pickup_spawn(PICKUP_HEART_HALF, FIX8((i16)idol_px[k] + (k ? -16 : 16)),
                                 FIX8(IDOL_PY + 4));
                    sfx_play(SFX_DEATH);
                }
            }
            entity_kill(i);
            break;
        }
        if (k < 2 || sg_mode != 1) continue;
        for (k = 0; k < 2; ++k) {
            u8 *f = gh_fist(k);
            if (sun_state[SS_FHIT + k] >= (EASY ? 1 : SG_FIST_HITS)) continue;
            if (!box_hit(p, f[GH_FX], (i16)f[GH_FY] - f[GH_FH])) continue;
            sun_state[SS_FHIT + k]++;
            fx_spawn(SPR_FX_IMPACT, 2, (i16)f[GH_FX] + 4, (i16)f[GH_FY] - f[GH_FH] + 4, 10);
            sfx_play(SFX_HIT);
            entity_kill(i);
            break;
        }
    }
}

// ------------------------------------------------------------ Solar Judgment

static void shadows_floor(void) {
    floor_cells(sg_lay_x[sg_layout][0], sg_lay_y, SG_SHADOW_W, SG_SHADOW_H);
    floor_cells(sg_lay_x[sg_layout][1], sg_lay_y, SG_SHADOW_W, SG_SHADOW_H);
}

// The fists over the shadows' centres, raised (or set down, h 0).
static void fists_over(u8 h) {
    u8 k;
    for (k = 0; k < 2; ++k) {
        u8 *f = gh_fist(k);
        f[GH_FX] = (u8)(sg_lay_x[sg_layout][k] * 8 + 8);
        f[GH_FY] = (u8)(sg_lay_y * 8 + 6);
        f[GH_FH] = h;
        f[GH_FS] = GH_REST;
        f[GH_FT] = 60;
    }
}

static void judge_begin(entity_t *e) {
    sg_mode = 1;
    S(SS_T) = 0;
    S16(SS_SINCE) = 0;
    S(SS_JUDGES)++;
    S(SS_FHIT) = S(SS_FHIT + 1) = 0;
    S(SS_HALF) = 0;
    sg_layout = (u8)(S(SS_JUDGES) + S(SS_ACT));
    while (sg_layout >= 3) sg_layout -= 3;
    idols_hide(0);
    boss_floor_clear_all();
    boss_doom_reset();
    boss_doom_safe(sg_lay_x[sg_layout][0], sg_lay_y, SG_SHADOW_W, SG_SHADOW_H);
    boss_doom_safe(sg_lay_x[sg_layout][1], sg_lay_y, SG_SHADOW_W, SG_SHADOW_H);
    boss_doom_begin_len(SG_OMEN);
    sg_hold = 1;
    fists_over(SG_FIST_RISE);
    boss_voice(GOLEM_SKIN, BOSS_VOICE_PHASE);
    (void)e;
}

static void recover_begin(void) {
    sg_mode = 2;
    S(SS_T) = 0;
    S(SS_DROP_T) = EASY ? 45 : SG_DROP_WAIT;
    sg_open = SG_OPEN + (EASY ? 45 : SG_DROP_WAIT);
    boss_voice(GOLEM_SKIN, BOSS_VOICE_ATTACK);
}

static void judge_end(void) {
    u8 k;
    sg_mode = 0;
    sg_open = 0;
    // Fists still held (an act change in the omen) go home; slammed ones
    // are already on their way (golem_huge.c).
    if (sg_hold)
        for (k = 0; k < 2; ++k) {
            u8 *f = gh_fist(k);
            f[GH_FS] = GH_RETURN;
            f[GH_FH] = 6;
        }
    sg_hold = 0;
    if (S(SS_ACT) == 1 || S(SS_ACT) == 3) idols_raise();
}

static void judge_tick(void) {
    u8 d, k;
    S(SS_T)++;
    if (sg_mode == 1) {
        d = boss_doom_tick();
        // The sun-heart burns: the fists tremble as the omen closes.
        if (boss_doom_left() < 24 && (S(SS_T) & 2))
            for (k = 0; k < 2; ++k) gh_fist(k)[GH_FH] = (u8)(SG_FIST_RISE - (S(SS_T) & 1));
        if (S(SS_FHIT) >= (EASY ? 1 : SG_FIST_HITS)
            && S(SS_FHIT + 1) >= (EASY ? 1 : SG_FIST_HITS) && boss_doom_live()) {
            // The fists are struck down: a half strike, no doom.
            u8 safe = boss_doom_hero_safe();
            boss_doom_cancel_now();
            // boss_doom's finish() restores only a pending cell job (#1589).
            shadows_floor();
            S(SS_HALF) = 1;
            if (!safe) hurt(2, 50);
            room_shake(2, 10);
            recover_begin();
            return;
        }
        if (d == DOOM_STRUCK || d == DOOM_SPARED) recover_begin();
        return;
    }
    // The recovery: the doom's own recovery ticks are its business.
    boss_doom_tick();
    if (sg_open) sg_open--;
    if (S(SS_DROP_T)) {
        if (!--S(SS_DROP_T)) {
            // The slam onto the shadows: golem_huge.c runs the fists again.
            for (k = 0; k < 2; ++k) {
                u8 *f = gh_fist(k);
                f[GH_FS] = GH_DROP;
                f[GH_FT] = 0;
            }
            sg_hold = 0;
        }
        return;
    }
    // Hand the fists back once they have landed and the heart has closed.
    if (!sg_open) judge_end();
}

static u8 judge_due(entity_t *e) {
    u8 limit = S(SS_ACT) >= 3 ? 2 : 1;
    if (!S(SS_ACT) || S(SS_JUDGES) >= limit || S16(SS_SINCE) < SG_JUDGE_GAP) return 0;
    if (e->ai_data[3] & 0x40) return 0;     // Sunfall is charging
    if (!grid_idle() || S(SS_PILLAR) == 1) return 0;
    // Both fists at rest, so none is mid-slam.
    return (gh_fist(0)[GH_FS] & 0x7F) == GH_REST && (gh_fist(1)[GH_FS] & 0x7F) == GH_REST;
}

// ------------------------------------------------------------ the walk

static void walk_tick(void) {
    i8 d = 0;
    u8 hx = hero_tx(), mid;
    if (S(SS_CRACK_T)) {
        if (!--S(SS_CRACK_T)) S(SS_WALK_T) = SG_WALK_TICKS;
        return;
    }
    if (--S(SS_WALK_T)) return;
    S(SS_WALK_T) = SG_WALK_TICKS;
    mid = (u8)(gh_box_x + (gh_box_w >> 1));
    if (hx + 1 < mid) d = -1;
    else if (hx > mid + 1) d = 1;
    if (!d) return;
    if (d < 0 && (i8)gh_walk <= -SG_WALK_MAX) return;
    if (d > 0 && (i8)gh_walk >= SG_WALK_MAX) return;
    // Never onto a floor patch: its stamp would punch the torso (review).
    if (boss_floor_in_column(d < 0 ? (u8)(gh_box_x - 1) : (u8)(gh_box_x + gh_box_w),
                             gh_box_y, gh_box_h)) return;
    golem_huge_step(d);
    room_shake(1, 8);
    sfx_play(SFX_HIT);
}

// ------------------------------------------------------------ acts

static void act_begin(entity_t *e, u8 act) {
    // A new act ends a Judgment at once: no strike.
    if (sg_mode) {
        if (boss_doom_live()) boss_doom_cancel_now();
        shadows_floor();
        sg_mode = 0;
        judge_end();
    }
    S(SS_ACT) = act;
    S(SS_JUDGES) = 0;
    S16(SS_SINCE) = SG_JUDGE_GAP - SG_JUDGE_LEAD;
    if (normal_campaign()) {
        u16 hp = (u16)e->hp + SG_PHASE_HP;
        e->hp = hp > 255u ? 255u : (u8)hp;
    }
    // Sockets broken last act open again.
    idols_hide(1);
    if (act == 1 || act == 3) idols_raise();
    if (act == 1) S16(SS_MET_CD) = 120;
    if (act == 3) S16(SS_MET_CD) = 180;   // a breath after the cracks
    if (act == 2) {
        pillars_fall();
        S16(SS_GRID_CD) = 150;
    }
    if (act == 3) {
        golem_huge_crack();
        S(SS_CRACK_T) = SG_CRACK_TICKS;
        room_shake(2, SG_CRACK_TICKS);
        boss_voice(GOLEM_SKIN, BOSS_VOICE_PAIN);
    }
}

// ------------------------------------------------------------ the volley

// The heart's volley pauses longer (#1583 balance): the old Golem's volley
// and fists killed an average hero in 30 seconds, before the temple woke.
// boss_volley_tick sets the pause (ai_data[1], over 30); the burst's own
// gaps are 8. Stretch each pause twice (the pause is a u8: once is capped
// at 250), less in the later acts.
static void volley_slack(entity_t *e) {
    u8 slack = S(SS_ACT) >= 3 ? SG_VOLLEY_SLACK_IV : SG_VOLLEY_SLACK;
    if (e->ai_data[1] > 30) {
        if (!S(SS_SLACKED)) {
            u16 c = (u16)e->ai_data[1] + slack;
            e->ai_data[1] = c > 250 ? 250 : (u8)c;
            S(SS_SLACKED) = 1;
        } else if (S(SS_SLACKED) == 1 && e->ai_data[1] == 31) {
            e->ai_data[1] = slack;        // the second stretch
            S(SS_SLACKED) = 2;
        }
    } else S(SS_SLACKED) = 0;
}

// ------------------------------------------------------------ the API

void sun_spawn(entity_t *e) BANKED {
    u8 k;
    sg_live = 1;
    sg_room = run_state.room_counter;
    sg_mode = 0;
    sg_open = 0;
    sg_hold = 0;
    sg_layout = 0;
    for (k = 0; k < SS_BYTES; ++k) sun_state[k] = 0;
    S16(SS_SINCE) = SG_JUDGE_GAP;
    S16(SS_GRID_CUR) = GRID_N;
    boss_doom_reset();
    boss_floor_reset();
    if (normal_campaign()) e->hp = e->ai_data[6] = SG_HP;
}

u8 sun_tick(entity_t *e) BANKED {
    if (!sg_live || sg_room != run_state.room_counter) return 0;
    if (boss_act > S(SS_ACT)) act_begin(e, boss_act);
    if (S16(SS_SINCE) < 0xFFF0u) S16(SS_SINCE)++;
    boss_floor_tick();
    shots_tick();
    if (sg_mode) {
        judge_tick();
        return sg_mode != 0;
    }
    volley_slack(e);
    trail_tick();
    // Meteors in Acts II and IV: in Act III the grid has the floor.
    if (S(SS_ACT) == 1 || S(SS_ACT) == 3) meteor_tick();
    if (S(SS_ACT) >= 2) grid_tick();
    pillars_tick();
    idols_tick();
    if (S(SS_ACT) >= 3) walk_tick();
    if (!e->x_pad && judge_due(e)) {
        judge_begin(e);
        return 1;
    }
    return 0;
}

void sun_stamp(void) BANKED {
    u8 k;
    if (!sg_live || !procgen_current_room_is_boss || sg_room != run_state.room_counter) return;
    boss_floor_repaint();
    if (S(SS_PILLAR) == 2) {
        pillar_upload();
        for (k = 0; k < 2; ++k) pillar_draw(k);
    }
    if (S(SS_GRID)) S16(SS_GRID_CUR) = 0;    // the pass paints it back
    if (sg_mode == 1 && boss_doom_live()) boss_doom_repaint();
}

u8 sun_draw(u8 oam) BANKED {
    u8 k, tile, n;
    i16 x, y;
    if (!sg_live) return oam;
    for (k = 0; k < 2; ++k) {
        u8 st = sun_state[SS_IDOL + k];
        // The warning blinks the idol in; a live one fires in its bright pose.
        if (!st || st == 3 || (st == 1 && (sun_state[SS_IDOL_T + k] & 4))) {
            for (n = 0; n < 4; ++n) hide_sprite((u8)(oam + n));
            oam += 4;
            continue;
        }
        tile = sun_state[SS_IDOL_POSE + k] ? SG_IDOL_TILE + 4 : SG_IDOL_TILE;
        x = (i16)idol_px[k] - room_camera_x + 8;
        y = IDOL_PY - room_camera_y + 16;
        if (x <= -8 || x >= 168) {
            for (n = 0; n < 4; ++n) hide_sprite((u8)(oam + n));
        } else {
            set_sprite_tile(oam, tile);           set_sprite_prop(oam, 6);
            move_sprite(oam, (u8)x, (u8)y);
            set_sprite_tile(oam + 1, tile + 1);   set_sprite_prop(oam + 1, 6);
            move_sprite(oam + 1, (u8)(x + 8), (u8)y);
            set_sprite_tile(oam + 2, tile + 2);   set_sprite_prop(oam + 2, 6);
            move_sprite(oam + 2, (u8)x, (u8)(y + 8));
            set_sprite_tile(oam + 3, tile + 3);   set_sprite_prop(oam + 3, 6);
            move_sprite(oam + 3, (u8)(x + 8), (u8)(y + 8));
        }
        oam += 4;
    }
    return oam;
}

// The idol tiles: with the fists' (golem_huge_tick).
void sun_load_idols(void) BANKED {
    set_sprite_data(SG_IDOL_TILE, 8, sg_idol_tiles);
}

void sun_fall(void) BANKED {
    u8 k;
    if (!sg_live) return;
    if (boss_doom_live()) boss_doom_cancel_now();
    if (sg_mode) shadows_floor();
    boss_floor_clear_all();
    grid_clear_now();
    // The pillars crumble with the statue.
    if (S(SS_PILLAR) == 2)
        for (k = 0; k < 2; ++k) floor_cells(pil_x[k], PIL_Y, 2, 2);
    idols_hide(1);
    sg_mode = 0;
    sg_open = 0;
    sg_hold = 0;
    sg_live = 0;
    boss_floor_live = 0;                  // the FLOOR guest is free again
}

// The sun-heart behind its stone takes a third of a hit (the remainder
// carried to the next, so a 1-damage kit still lands every third shot);
// open after a Solar Judgment, it takes double. Normal campaign only.
u8 sun_dealt(u8 j, u8 dmg) BANKED {
    u8 sum, out = 0;
    if (!sg_live || !is_golem(&entities[j])) return dmg;
    if (sg_open) return dmg > 127 ? 255 : (u8)(dmg << 1);
    if (!normal_campaign()) return dmg;
    sum = (u8)(dmg + S(SS_CARRY));
    if (sum < dmg) return 85;              // 255 + carry: no wrap
    while (sum >= 3) { sum -= 3; ++out; }  // no u8 % / on SM83
    S(SS_CARRY) = sum;
    return out;
}
