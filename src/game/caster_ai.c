#pragma bank 255
// #1279: the two wizrobe casters, the Veil Magus (red) and the Hex Walker
// (blue). Their ticks moved here from enemy_new_ai.c, whose bank 25 is full.
//
// Veil Magus: vanish, reappear, tell, bolt (the bolt is unchanged). It now
// reappears inside the camera view, so a scrolled room never hides it.
// About 1 teleport in 11 (never twice running) it may land off-screen for
// tension; the next one always comes back on. Every 2-4 cycles, at random,
// it lingers ~60 frames after its bolt: the one opening.
//
// Hex Walker: walk, tell, then an energy wave instead of the slow bolt. The
// aim is locked to one of 8 lanes when the tell starts (a spark blinks on
// it), and the wave moves 5 px a frame per axis: a crescent head with one
// dimmer trail segment. A hero who steps off the lane during the tell is
// safe.
//
// Both: a reactive ring. It arms when the hero comes within 20 px, or when
// the caster is hit with the hero within 32 px. After a 14-frame tell it
// grows 2 px a frame to 28 px, hits once, pops, then cools down 120
// frames. Magus 1 damage, Hex Walker 2.
//
// No WRAM: all state is in the caster's ai_data. ai_data[2] stays <= 0x3F,
// below every generic tag compared against it (0x4F ooze fragment, 0xB1
// Bellwarden, 0xB7 clear hazard), and ai_data[3] is never written: an odd
// ai_data[3] reads as a Colossus (#1298).
//   [1] timer  [2] phase bits 0-1, then per caster (below)
//   [4] ring cooldown  [5] ring step (bit 7: hit landed)  [6] last hp
//   [7] shimmer / hit flash (shared with the hit code, as before)
// Veil [2]: bits 2-4 linger countdown, bit 5 last teleport was off-screen.
// Hex  [2]: bits 2-4 the locked lane 0-7 (kept after the shot), bit 5 its
//          wave is live; its heading lives in e->state.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/caster_ai.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "render/caster_fx_art.h"
#include "content.h"

// FX art (#1304): bank-1 tiles 26-29 while room entry loaded them, else
// the shared tiles (a Basilisk or blast room owns 26-39).
enum { CFX_HEAD, CFX_TRAIL, CFX_SPARK, CFX_BEAD };
static const u8 cfx_pick[2][4] = {
    { SPR_FX_BEAM_HEAD, SPR_FX_BEAM_TAIL, SPR_FX_MUZZLE, SPR_FX_MUZZLE },
    { CFX_WAVE_HEAD, CFX_WAVE_TRAIL, CFX_AIM_SPARK, CFX_RING_BEAD },
};

static u8 cfx_spawn(u8 which, i16 px, i16 py, u8 ttl) {
    return fx_spawn(cfx_pick[cfx_loaded][which], (u8)(3 | (cfx_loaded << 3)),
        px, py, ttl);
}

#define TIMER  e->ai_data[1]
#define PHASE  (e->ai_data[2] & 3)
#define SET_PHASE(p) (e->ai_data[2] = (u8)((e->ai_data[2] & 0xFC) | (p)))
#define RING_COOL  e->ai_data[4]
#define RING_STEP  e->ai_data[5]
#define LAST_HP    e->ai_data[6]

#define RING_NEAR       20   // hero this close arms the ring
#define RING_HIT_NEAR   32   // ... or this close when the caster is hit
#define RING_TELL       14
#define RING_GROW       14   // 2 px a frame: 28 px
#define RING_RADIUS     28
#define RING_COOLDOWN  120
#define RING_HIT_DONE  0x80

#define WAVE_SPEED       5
#define VEIL_LINGER     60
#define VEIL_HOLD       16
#define VEIL_OFF_ODDS   11   // 1 in VEIL_OFF_ODDS teleports may go off-screen
#define VEIL_OFF_LAST 0x20

static const i8 lane_dx[8] = { 0, 1, 1, 1, 0, -1, -1, -1 };
static const i8 lane_dy[8] = { -1, -1, 0, 1, 1, 1, 0, -1 };
static const i8 card_dx[4] = { 0, 1, 0, -1 };
static const i8 card_dy[4] = { -1, 0, 1, 0 };

static i16 abs16(i16 v) { return v < 0 ? (i16)-v : v; }

// The hero's contact box is x+5..x+11, y+9..y+15 and a specialist's is
// its 6x6 hitbox at (x, y): these are the offsets between their centres.
#define HERO_DX 5
#define HERO_DY 9

// Centre to centre, the larger axis (the ring is drawn on the axes).
static u8 hero_reach(const entity_t *e) {
    i16 dx = abs16((i16)player.x + HERO_DX - (i16)e->x);
    i16 dy = abs16((i16)player.y + HERO_DY - (i16)e->y);
    if (dy > dx) dx = dy;
    return dx > 255 ? 255 : (u8)dx;
}

static void hurt_hero(u8 damage) {
    if (player.iframes || player.shield_timer || !player.hp || death_timer) return;
    if (RUN_IS_EASY()) damage = 1;
    // Like every area hit here, it never kills: death stays combat's.
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 1;
    player.iframes = 30;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

// A soft noise pop that falls to silence (vol 9, one step a 64th).
// It yields to a melody that owns the bus, and claims CH4 only.
void sfx_play_ring_pop(void) BANKED {
    if (sfx_melody_locked()) return;
    sfx_claim_channels(0, 12);
    NR41_REG = 0x00;
    NR42_REG = 0x91;
    NR43_REG = 0x24;
    NR44_REG = 0x80;
}

// The ring: returns 1 while it owns the caster (tell or growth).
static u8 ring_tick(entity_t *e, u8 visible, u8 damage) {
    u8 step = RING_STEP & 0x7F;
    u8 hp = e->hp, last = LAST_HP, hit = 0;
    // Explicit temporaries and an if: SDCC 4.5.1 compiled the one-line
    // `hit = (u8)(e->hp < LAST_HP); LAST_HP = e->hp;` to `hit = e->hp`
    // and dropped the store (a #444 relative), so every caster read as hit.
    // scripts/check_sdcc_dropped_compare.py fails the link on that shape (#1303).
    LAST_HP = hp;
    if (hp < last) hit = 1;
    if (!step) {
        u8 reach;
        if (RING_COOL) { RING_COOL--; return 0; }
        if (!visible) return 0;
        reach = hero_reach(e);
        if (reach > RING_NEAR && !(hit && reach <= RING_HIT_NEAR)) return 0;
        RING_STEP = 1;
        sfx_play(SFX_TICK);
        return 1;
    }
    if (step <= RING_TELL) {
        // The tell: the caster flashes.
        if (!(step & 3)) e->ai_data[7] = 4;
        if (step == RING_TELL) {
            u8 d;
            for (d = 0; d < 8; d += 2) {
                // An 8x8 segment centred on the 6x6 body.
                u8 fx = cfx_spawn(CFX_BEAD,
                    (i16)e->x - 1, (i16)e->y - 1, RING_GROW);
                if (fx != 0xFF) {
                    entities[fx].vx = (i8)(lane_dx[d] * 2);
                    entities[fx].vy = (i8)(lane_dy[d] * 2);
                    entities[fx].ai_data[6] = PROJ_AUX_BEAM_TRAIL;  // fx moves
                }
            }
        }
        RING_STEP++;
        return 1;
    }
    {
        u8 r = (u8)((step - RING_TELL) * 2);
        if (!(RING_STEP & RING_HIT_DONE) && hero_reach(e) <= r) {
            RING_STEP |= RING_HIT_DONE;
            hurt_hero(damage);
        }
        if (r >= RING_RADIUS) {
            sfx_play_ring_pop();
            RING_STEP = 0;
            RING_COOL = RING_COOLDOWN;
            return 0;
        }
        RING_STEP++;
    }
    return 1;
}

/* ---- Veil Magus ---- */

static void veil_bolt(entity_t *e, const enemy_def_t *def) {
    i16 ex = (i16)e->x, ey = (i16)e->y;
    i8 sx = (i8)(((i16)player.x > ex) - ((i16)player.x < ex));
    i8 sy = (i8)(((i16)player.y > ey) - ((i16)player.y < ey));
    if (!sx && !sy) sy = -1;
    projectile_spawn_enemy_v(ex, ey, (i8)(sx * 2), (i8)(sy * 2), def->stats.damage);
}

// A spot in [lo, lo + span), span > 0.
static i16 pick(u8 lo, u8 span) {
    return (i16)(lo + rng_range(span));
}

static u8 veil_place(entity_t *e) {
    u8 tries = 8;
    u8 view_x0 = room_camera_x, view_y0 = room_camera_y;
    u8 scrolls = (u8)(room_world_width > ROOM_VIEW_W_PX
        || room_world_height > ROOM_VIEW_H_PX);
    // Off-screen only in a scrolled room, never twice running.
    u8 off = (u8)(scrolls && !(e->ai_data[2] & VEIL_OFF_LAST)
        && rng_range(VEIL_OFF_ODDS) == 0);
    while (tries--) {
        i16 nx, ny, adx, ady;
        if (off) {
            nx = pick(8, (u8)(room_world_width - 24));
            ny = pick(8, (u8)(room_world_height - 24));
            if (nx + 16 > view_x0 && nx < view_x0 + ROOM_VIEW_W_PX
                && ny + 16 > view_y0 && ny < view_y0 + ROOM_VIEW_H_PX) continue;
        } else {
            // Inside the view, 8 px in from its edges and the HUD band.
            nx = (i16)(view_x0 + 8 + rng_range(ROOM_VIEW_W_PX - 32));
            ny = (i16)(view_y0 + 8 + rng_range(ROOM_VIEW_H_PX - 40));
        }
        adx = abs16(nx - (i16)player.x);
        ady = abs16(ny - (i16)player.y);
        if (adx + ady < 24) continue;
        // The spawn rule (enemy_spawn_position_clear: the hero's pose test
        // for ids from Facet Ram on). One probe at (nx+4, ny+4) let the
        // 16 px figure reappear over a pillar or the border wall.
        if (!room_player_position_clear(nx, ny)) continue;
        e->x = nx;
        e->y = ny;
        // Off-view it drops the flag (the #1255 rule: a teleport never keeps
        // a stale one); entity.c keeps it ticking by bit 5, and the next
        // camera sector change or teleport re-flags it.
        if (off) {
            e->flags &= (u8)~EF_ON_SCREEN;
            e->ai_data[2] |= VEIL_OFF_LAST;
        } else {
            e->flags |= EF_ON_SCREEN;
            e->ai_data[2] &= (u8)~VEIL_OFF_LAST;
        }
        return 1;
    }
    return 0;
}

void caster_veil_tick(entity_t *e, const enemy_def_t *def) BANKED {
    u8 vanish = def->ai_p0 ? def->ai_p0 : 20;
    u8 tell = def->ai_p1 ? def->ai_p1 : 24;
    if (RUN_IS_EASY() && tell < 250) tell = (u8)(tell + (tell >> 2));

    if (ring_tick(e, PHASE != 2, 1)) return;
    if (PHASE == 2) {
        if (++TIMER < 30 && TIMER < vanish) return;
        TIMER = 0;
        if (veil_place(e)) {
            e->ai_data[7] = 6;
            SET_PHASE(0);
            fx_spawn(SPR_FX_IMPACT, 2, (i16)e->x, (i16)e->y, 8);
            sfx_play(SFX_TICK);
        }
        return;   // else stay gone and retry
    }
    if (PHASE == 0) {
        if ((++TIMER & 3) == 0) e->ai_data[7] = 4;
        if (TIMER >= tell) {
            SET_PHASE(1);
            TIMER = 0;
            // Out of view it only lurks: no shot the hero cannot see, and
            // the linger (its one opening) is kept for a cycle in view.
            // The flag, not bit 5: a hero who walks up to it sees it.
            if (e->flags & EF_ON_SCREEN) {
                u8 left = (u8)((e->ai_data[2] >> 2) & 7);
                veil_bolt(e, def);
                sfx_play(SFX_WEAK);
                // The linger countdown: every 2-4 cycles (at random), one
                // ~1 s linger. Zero only before the first bolt.
                if (!left) left = (u8)(2 + rng_range(3));
                if (!--left) {
                    TIMER = (u8)(0 - VEIL_LINGER);   // counts up through 0
                    left = (u8)(2 + rng_range(3));
                }
                e->ai_data[2] = (u8)((e->ai_data[2] & 0xE3) | (u8)(left << 2));
            }
        }
        return;
    }
    /* hold (a linger starts the timer VEIL_LINGER low), then vanish */
    if (++TIMER == VEIL_HOLD) {
        fx_spawn(SPR_FX_IMPACT, 2, (i16)e->x, (i16)e->y, 8);
        e->flags &= (u8)~EF_ON_SCREEN;
        e->x = 80;
        e->y = 200;
        SET_PHASE(2);
        TIMER = 0;
    }
}

/* ---- Hex Walker ---- */

static u8 lane_to_hero(const entity_t *e) {
    // The shot's 6x6 box starts on the caster's: aim it at the hero's.
    i16 dx = (i16)player.x + HERO_DX - (i16)e->x;
    i16 dy = (i16)player.y + HERO_DY - (i16)e->y;
    i16 ax = abs16(dx), ay = abs16(dy);
    i8 sx = (i8)((dx > 0) - (dx < 0)), sy = (i8)((dy > 0) - (dy < 0));
    u8 d;
    // Within ~27 degrees of an axis it is that axis; else the diagonal.
    if (ax > (ay << 1)) sy = 0;
    else if (ay > (ax << 1)) sx = 0;
    if (!sx && !sy) sy = 1;
    for (d = 0; d < 8; ++d)
        if (lane_dx[d] == sx && lane_dy[d] == sy) return d;
    return 4;
}

#define HEX_WAVE_LIVE 0x20

// The wave's dimmer trail: one segment a step behind the head, for a frame.
// The walker draws it for its own live wave (the one on its locked lane), so
// the per-shot path in projectile_update_hostile costs nothing extra: a
// compare there for every hostile shot moved frame timing enough to change
// a PyBoy pilot's route through rooms with no caster at all (#1313).
static void hex_wave_trail(entity_t *e) {
    u8 d = (u8)((e->ai_data[2] >> 2) & 7);
    i8 vx = (i8)(lane_dx[d] * WAVE_SPEED), vy = (i8)(lane_dy[d] * WAVE_SPEED);
    u8 i, live = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *w = &entities[i];
        if (!(w->flags & EF_ACTIVE) || w->ai_data[6] != PROJ_AUX_HEX_WAVE
            || w->vx != vx || w->vy != vy) continue;
        live = 1;
        // A Basilisk or blast load took tiles 26-29 mid-flight (#1304).
        // Without the art the head is the shared tile already; rewriting
        // it is cheaper than testing it.
        if (!cfx_loaded) {
            w->sprite_tile = SPR_FX_BEAM_HEAD;
            w->palette &= (u8)~0x08u;
        }
        cfx_spawn(CFX_TRAIL, (i16)w->x - vx, (i16)w->y - vy, 1);
    }
    if (!live) e->ai_data[2] &= (u8)~HEX_WAVE_LIVE;
}

void caster_hex_tick(entity_t *e, const enemy_def_t *def) BANKED {
    u8 walk = def->ai_p0 ? def->ai_p0 : 48;
    u8 tell = def->ai_p1 ? def->ai_p1 : 16;
    if (e->ai_data[2] & HEX_WAVE_LIVE) hex_wave_trail(e);
    if (ring_tick(e, 1, 2)) return;
    if (PHASE == 0) {
        if ((++e->state_timer & 3) == 0) {
            u8 h = e->state & 3;
            if (!enemy_try_step(e, card_dx[h], card_dy[h]))
                e->state = (u8)((h + 1 + (rng_next_u8() & 1)) & 3);
        }
        if (++TIMER >= walk) {
            // Lock the lane now; the spark shows it through the tell.
            e->ai_data[2] = (u8)((e->ai_data[2] & HEX_WAVE_LIVE) | 1
                | (lane_to_hero(e) << 2));
            TIMER = 0;
            e->ai_data[7] = 8;
            sfx_play(SFX_TICK);
        }
        return;
    }
    if (PHASE == 1) {
        u8 d = (u8)((e->ai_data[2] >> 2) & 7);
        if ((TIMER & 7) < 4 && !(TIMER & 3))
            cfx_spawn(CFX_SPARK, (i16)e->x - 1 + lane_dx[d] * 14,
                (i16)e->y - 1 + lane_dy[d] * 14, 3);
        if (++TIMER >= tell) {
            u8 idx = projectile_spawn_enemy_v((i16)e->x, (i16)e->y,
                (i8)(lane_dx[d] * WAVE_SPEED), (i8)(lane_dy[d] * WAVE_SPEED),
                def->stats.damage);
            if (idx != 0xFF) {
                entities[idx].sprite_tile = cfx_pick[cfx_loaded][CFX_HEAD];
                // Bank 1 with the art; keeps a confused caster's recolour (6).
                entities[idx].palette |= (u8)(cfx_loaded << 3);
                entities[idx].ai_data[6] = PROJ_AUX_HEX_WAVE;
                e->ai_data[2] |= HEX_WAVE_LIVE;
            }
            sfx_play(SFX_FIRE);
            SET_PHASE(2);
            TIMER = 0;
        }
        return;
    }
    if (++TIMER >= 12) {
        SET_PHASE(0);
        TIMER = 0;
        /* new cardinal: heading +/- 90 */
        e->state = (u8)((e->state + ((rng_next_u8() & 1) ? 1 : 3)) & 3);
    }
}

