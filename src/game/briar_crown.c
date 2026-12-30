#pragma bank 51   // own bank, clear of Harkstone's 49 (#1464), so either PR merges first
// Briar Crown (#1467), the Storm Serpent rebuilt. The serpent files keep the
// body: the trail history, its BG-tile cells, the feed route, the plated
// hedge that blocks shots. This file owns the crown's armour, the buds,
// the withered hedge and the fight's state. See briar_crown.h and the
// design doc (docs/superpowers/specs/2026-12-17-briar-crown-overhaul.md).
#include <gb/gb.h>
#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "game/boss_touch.h"
#include "game/boss_phase.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/briar_bar.h"
#include "game/briar_crown.h"
#include "game/unnamer_refuse.h"
#include "game/bullet_kit.h"
#include "game/briar_snake.h"
#include "game/briar_wreath.h"
#include "game/boss_rush.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/tiles.h"
#include "generated/enemies.h"
#include "game/briar_tiles_gen.h"

// Bud clock, in boss ticks (design doc §4).
#define BUD_SWELL_T  32
#define BUD_RIPE_T   240
#define BUD_CLOSE_T  16
#define BUD_HITS     3
#define BUD_HITS_E   2              // Easy (§10)
#define BUD_FIRST    24             // segments 24, 32, 40 behind the crown
#define BUD_STEP     8
#define BUD_GAP_T    150            // a new bud at most this often
#define BLOOM_PRUNE  170
#if BLOOM_PRUNE + BLOOM_PRUNE / 2 > 255
#error "Easy's prune bloom (1.5x) must fit br_bloom (u8)"
#endif

// Acts (§6), by boss_act 0..3 (boss_phase.c gives Briar four).
#define ACT_HEDGE    1
#define ACT_BLOOM    2
#define ACT_WITHER   BR_ACT_WITHER
// States past the Storm Serpent's feed 0, constrict 1 and unwind 2.
#define ST_TELL      3              // the lunge lane is marked
#define ST_DASH      BRIAR_ST_DASH
#define ST_SNAG      5              // tangled in its own briar, open
#define ST_LAST      6              // Last Bloom at the arena centre
#define ST_DOOM      7              // Crown of Thorns' omen (briar_bar.c, #1579)
// The lane's mark (#1766): an average player sees it after 21 ticks and needs
// 14 to walk out of it. It was 24, and 20 in Act IV.
#define LUNGE_TELL   36
#define LUNGE_TELL_E 40             // Easy
#define LUNGE_SPEED  3              // px a tick
#define LUNGE_MAX    80             // ticks: a dash always ends
#define BLOOM_SNAG   120
#define SNAG_STAGGER 40
#define DIEBACK_T    32
#define DIEBACK_MIN  16
#define RING_TELL    12
#define LAST_EVERY   BR_LAST_EVERY
#define LAST_TELL    16
#define LAST_OPEN    50
#define ROSE_HOLD    480            // Act III flowering, in ticks
#define POLLEN_EVERY 3
#define POLLEN_TELL  24
#define POLLEN_FALL  72             // marks stay while the grains fall
// Burn (§7, way to win 3): a fire hit on live hedge lights it.
#define BURN_STEP    8              // ticks per segment toward the crown
#define BLOOM_BURN   65             // #1968: was 40; her open mouth now fights back
#define BURN_COOL    120            // after a burn arrives
// #1481: each element's creep opens the crown for its own length (Easy
// 1.5x, capped at 255): ice 120, poison 170 (a prune's), shadow 220.
#define BLOOM_ICE    140
#define BLOOM_POISON 200
#define BLOOM_SHADOW 240
// Lightning (Sauran) races down the hedge but opens it the least: it lit
// nothing at all until #1726, and pruning alone left him 0 wins (#1724).
#define BLOOM_LIGHTNING 100
#define BURN_STEP_LIGHTNING 3
#define ELEM_FIRE    0x01
#define ELEM_LIGHTNING 0x04
// #1481: the elements whose hit lights a creep. Every hero's primary carries
// its class element (room.c), and fire alone lit one: 43 of Wolfkin's 70
// openings in 6 fights were burns, while the shooters (ice, shadow, poison)
// had only pruning. Now each element's front creeps the same way; only fire
// burns the crown on arrival.
#ifndef BRIAR_CREEP_ELEMS
#define BRIAR_CREEP_ELEMS 0x1F      // fire 1, ice 2, lightning 4, shadow 8, poison 16
#endif

u8 br_bloom;
u8 br_bud_seg[BR_BUDS];
u8 br_bud_phase[BR_BUDS];
u8 br_bud_x[BR_BUDS];
u8 br_bud_y[BR_BUDS];
u8 br_wither;
static u8 bud_t[BR_BUDS];
u8 br_bud_hits[BR_BUDS];      // global for tests
u8 br_bud_gap;                  // global for tests
u8 br_rose;
static u8 last_act;
// Exported (br_*) for the tests, as the bud state is.
u8 br_rose_dir;                     // 1 spreading, 2 holding, 3 fading
static u16 rose_t;
u8 br_dieback_t;
u8 br_lunge_dir, br_lunge_t;
u8 br_ring_t;                       // global for tests
u8 br_unwinds;                      // Act IV unwinds, for the Last Bloom
u8 br_volleys;
u8 br_pollen_t;
static u8 was_open, rest;             // the crown was open a tick ago; skip a volley
u8 br_pollen_col[4];
static u8 spin, spin_r;
static u8 bloom_len(u8 t);
static void to_unwind(entity_t *e);
static u8 br_ready;
u8 br_burn_seg;                     // the burn front's segment, 0 none
static u8 burn_t, burn_from, burn_cool, burn_fire, burn_pal, burn_bloom, burn_step;
u8 br_wind, br_auto_open;
u8 br_shut_at;                      // run_timer (low byte) as it last shut
#define BURN_TAIL 5                 // lit segments behind the front
static u8 chime_t;                  // the opening chime, after a crash
u8 br_dead;
static u8 dead_room, wreck_tx, wreck_ty;
static u8 wreck_cells[68];
static u8 br_clank_cool;

// The crown is live only in a skin-1 Colossus arena, where the serpent body
// is bound to it (room_world.c, stage = bosses_beaten % 9). That includes
// the post-win descent's, which keeps the full-cap HP (procgen.c).
static u8 is_crown(u8 j) {
    entity_t *e;
    if (!procgen_current_room_is_boss || !serpent_tail_active
        || j != serpent_head_index || j >= MAX_ENTITIES) return 0;
    e = &entities[j];
    return e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
        && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
        && e->ai_data[2] == BRIAR_SKIN;
}

// The same for a body in hand. No `e - entities`: dividing by the 28-byte
// entity cost each of the two per-tick calls about 3% of a frame (#1726).
static u8 is_crown_body(entity_t *e) {
    return serpent_head_index < MAX_ENTITIES && e == &entities[serpent_head_index]
        && is_crown(serpent_head_index);
}

// Ask serpent_body_draw to repaint cell (x, y) next time.
static void touch(u8 x, u8 y) {
    if (x >= 32 || y >= 17) return;
    serpent_body_touch[(u8)((y << 2) + (x >> 3))] |= (u8)(1 << (x & 7));
    serpent_body_dirty = 1;
}

static void touch_seg(u8 seg) {
    if (seg < SERPENT_TAIL_POINTS)
        touch((u8)(serpent_tail_x[seg] >> 3), (u8)(serpent_tail_y[seg] >> 3));
}

// Repaint the cells of segments from..to (either order). A touched cell is
// always repainted, so touch only what changed: the draw writes VRAM.
static void touch_range(u8 from, u8 to) {
    u8 t;
    if (from > to) { t = from; from = to; to = t; }
    if (to > SERPENT_TAIL_MAX) to = SERPENT_TAIL_MAX;
    for (; from <= to; ++from) touch_seg(from);
}

static void bud_clear(u8 k) {
    touch(br_bud_x[k], br_bud_y[k]);
    br_bud_phase[k] = BR_BUD_NONE;
    br_bud_seg[k] = 0;
    br_bud_x[k] = br_bud_y[k] = 0xFF;
}

void briar_reset(void) BANKED {
    u8 k;
    br_ready = 0;
    br_bloom = 0;
    br_dead = 0;
    br_burn_seg = burn_t = burn_from = burn_cool = 0;
    br_clank_cool = 0;
    br_wither = 0xFF;
    br_rose = 0;
    burn_step = BURN_STEP;
    chime_t = 0;
    br_wind = br_auto_open = 0;
    briar_snake_reset();
    last_act = br_rose_dir = 0;
    rose_t = 0;
    br_dieback_t = br_lunge_dir = br_lunge_t = br_ring_t = br_unwinds = br_volleys = br_pollen_t = 0;
    was_open = rest = br_beat = 0;
    br_bud_gap = BUD_GAP_T;
    briar_bar_reset();
    briar_wreath_off();
    for (k = 0; k < BR_BUDS; ++k) {
        br_bud_phase[k] = BR_BUD_NONE;
        br_bud_seg[k] = 0;
        br_bud_x[k] = br_bud_y[k] = 0xFF;
        bud_t[k] = br_bud_hits[k] = 0;
    }
}

void briar_upload_tiles(void) BANKED {
    VBK_REG = 1;
    set_bkg_data(BR_T_BUD, 2, br_bud_tiles);
    set_bkg_data(BR_T_DEAD, 3, br_dead_tiles);
    set_bkg_data(BR_T_ROSE, 2, br_rose_tiles);
    set_bkg_data(BR_T_POLLEN, 1, br_pollen_tiles);
    set_bkg_data(BR_T_CRACK, 6, br_cue_tiles);     // 15..20, in id order
    set_bkg_data(BR_T_VINE, 1, br_vine_tile);
    VBK_REG = 0;
    briar_fx_load();
    briar_wreath_load();
}

static void setup(entity_t *e) {
    br_ready = 1;
    br_bloom = 0;
    br_shut_at = (u8)run_state.run_timer;
    // Its br_volleys and body hit for 1 (the design doc's §5).
    e->damage = BR_HIT;
    // Easy shares the Normal stage share (procgen.c); scale it down here.
    // The max is latched before this tick (enemy_ai.c), so set both.
    if (RUN_IS_EASY() && !rush_active) {
        e->hp = (u8)((u16)e->hp * BR_EASY_HP_PCT / 100u);
        e->ai_data[6] = e->hp;
    }
}

// The hedge withers from trail segment seg to the tip.
static void wither_from(u8 seg) {
    if (seg >= br_wither) return;
    br_wither = seg;
    briar_snake_cut();
    touch_range(seg, serpent_tail_visible);
}

// The look and the sound every trigger ends in: it springs open.
static void open_up(entity_t *e) {
    briar_open_fx(e);
    sfx_play(SFX_WEAK);
}

// The lowest live trail segment on cell (x, y), or 0 if none covers it.
static u8 cell_seg(u8 x, u8 y) {
    u8 i, lim = serpent_tail_visible;
    if (br_wither < lim) lim = br_wither;
    for (i = 1; i < lim && i < SERPENT_TAIL_POINTS; ++i)
        if ((u8)(serpent_tail_x[i] >> 3) == x && (u8)(serpent_tail_y[i] >> 3) == y)
            return i;
    return 0;
}

// A bud grows on the cell under segment 24, 32 or 40 and stays on that
// cell: the trail keeps a cell covered until the tail passes it, so the
// bud is a still target while the crown roams (a bud that rode its
// segment slid 8-16 px every few frames and could not be hit, #1467
// playtest).
static void bud_spawn(void) {
    u8 k, seg, n, x, y;
    if (br_bud_gap) { br_bud_gap--; return; }
    br_bud_gap = BUD_GAP_T;
    for (k = 0; k < BR_BUDS; ++k) {
        if (br_bud_phase[k] != BR_BUD_NONE) continue;
        seg = (u8)(BUD_FIRST + k * BUD_STEP);
        if (seg >= serpent_tail_visible || seg >= br_wither) return;
        x = (u8)(serpent_tail_x[seg] >> 3);
        y = (u8)(serpent_tail_y[seg] >> 3);
        for (n = 0; n < BR_BUDS; ++n)
            if (br_bud_phase[n] != BR_BUD_NONE && br_bud_x[n] == x && br_bud_y[n] == y)
                break;
        if (n < BR_BUDS) continue;
        br_bud_seg[k] = seg;
        br_bud_phase[k] = BR_BUD_SWELL;
        bud_t[k] = BUD_SWELL_T;
        br_bud_hits[k] = 0;
        br_bud_x[k] = x;
        br_bud_y[k] = y;
        touch(x, y);
        return;
    }
}

static void buds_tick(void) {
    u8 k, seg, phase;
    for (k = 0; k < BR_BUDS; ++k) {
        phase = br_bud_phase[k];
        if (phase == BR_BUD_NONE) continue;
        // The tail passed its cell, or the hedge withered there: gone.
        // Each bud looks one tick in four: the search walks the trail, and
        // the trail moves on at most once in three (#1726, fps).
        if ((entity_anim_counter & 3) == k) {
            seg = cell_seg(br_bud_x[k], br_bud_y[k]);
            if (!seg) { bud_clear(k); continue; }
            br_bud_seg[k] = seg;
        }
        if (bud_t[k]) bud_t[k]--;
        // In flower (Act III) buds swell twice as fast and hold half as long.
        if (br_rose && phase == BR_BUD_SWELL && bud_t[k]) bud_t[k]--;
        if (bud_t[k]) continue;
        if (phase == BR_BUD_SWELL) {
            br_bud_phase[k] = BR_BUD_RIPE;
            bud_t[k] = br_rose ? BUD_RIPE_T / 2 : BUD_RIPE_T;
        } else if (phase == BR_BUD_RIPE) {
            br_bud_phase[k] = BR_BUD_CLOSE;
            bud_t[k] = BUD_CLOSE_T;
        } else {
            bud_clear(k);
            continue;
        }
        touch(br_bud_x[k], br_bud_y[k]);
    }
}


// ---- Act III: the hedge flowers (§6) -------------------------------------


static void rose_tick(void) {
    u8 old = br_rose;
    if (br_rose_dir == 1) {
        // The wave runs crown to tip, two segments a tick.
        br_rose = (u8)(br_rose + 2);
        if (br_rose >= serpent_tail_visible + 1) {
            br_rose = (u8)(serpent_tail_visible + 1);
            br_rose_dir = 2;
            rose_t = ROSE_HOLD;
        }
        // Petals lift off the flowering hedge.
        // br_rose is always odd here (it starts at 1 and steps by 2).
        if ((br_rose & 7) == 1 && br_rose < SERPENT_TAIL_POINTS)
            fx_spawn(SPR_SHIELD_AURA, BR_FX_PAL, serpent_tail_x[br_rose],
                (i16)serpent_tail_y[br_rose] - 6, 24);
    } else if (br_rose_dir == 2) {
        // Growth while in flower blooms too.
        if (br_rose < serpent_tail_visible + 1) br_rose = (u8)(serpent_tail_visible + 1);
        if (--rose_t) return;
        br_rose_dir = 3;
    } else if (br_rose_dir == 3) {
        br_rose = br_rose > 2 ? (u8)(br_rose - 2) : 0;
        if (!br_rose) br_rose_dir = 0;
    } else return;
    if (br_rose != old) touch_range(old, br_rose);
}

// ---- Pollen Storm (§6): marked columns, then a slow drop -----------------

// Mark or clear one column. A column is up to 15 VRAM cell writes, so the
// four go one a tick rather than all in one frame.
static void pollen_mark(u8 c, u8 on) {
    u8 y, x = br_pollen_col[c], at, bit;
    if (!x) return;
    at = (u8)(4 + (x >> 3));              // row 1
    bit = (u8)(1 << (x & 7));
    for (y = 1; y < 16; ++y, at += 4) {
        if (on) {
            if (!room_tile_walkable(room_tile_at_px((i16)x << 3, (i16)y << 3))) continue;
            serpent_body_pollen[at] |= bit;
        } else serpent_body_pollen[at] &= (u8)~bit;
        serpent_body_touch[at] |= bit;
    }
    serpent_body_dirty = 1;
}

static void pollen_start(void) {
    // Four 8 px columns, 5 tiles apart, one on the hero's: the four
    // columns between two marks are always safe, and a hero is two wide.
    // Walk out from the hero's column, both ways, keeping those in the room.
    static const i8 step[8] = { 0, 5, -5, 10, -10, 15, -15, 20 };
    u8 c = 0, k, hero = (u8)((player.x + 8) >> 3);
    i8 x;
    for (k = 0; k < 8 && c < 4; ++k) {
        x = (i8)(hero + step[k]);
        if (x >= 1 && x <= 26) br_pollen_col[c++] = (u8)x;
    }
    while (c < 4) br_pollen_col[c++] = 0;
    br_pollen_t = POLLEN_TELL + POLLEN_FALL;
    sfx_play(SFX_TICK);
}

// A storm whose grains have not fallen yet ends (the omen's roses must stay
// clear): its marks come up.
static void pollen_cancel(void) {
    u8 c;
    if (!br_pollen_t) return;
    for (c = 0; c < 4; ++c) pollen_mark(c, 0);
    br_pollen_t = 0;
}

static void pollen_tick(void) {
    u8 c, x;
    if (!br_pollen_t) return;
    // Marks go down one column a tick at the start of the tell.
    c = (u8)(POLLEN_TELL + POLLEN_FALL - br_pollen_t);
    if (c < 4) pollen_mark(c, 1);
    br_pollen_t--;
    // Two grains per column, 16 ticks apart, falling 2 px a tick.
    if ((br_pollen_t == POLLEN_FALL || br_pollen_t == POLLEN_FALL - 16) && kit_ready()) {
        kit_damage = BR_HIT;
        for (c = 0; c < 4; ++c) {
            x = br_pollen_col[c];
            if (!x) continue;
            kit_shot((u8)((x << 3) + 4), 12, 16, KIT_BOLT);
        }
    }
    // ...and come up one a tick as the storm ends.
    if (br_pollen_t < 4) pollen_mark(br_pollen_t, 0);
}

// ---- Burn (§7): a fire hit creeps along the hedge to the crown ---------------

u8 briar_burn_shot(u8 tx, u8 ty, u8 element) BANKED {
    u8 i, lim;
    if (!(element & BRIAR_CREEP_ELEMS) || br_burn_seg || burn_cool) return 0;
    lim = serpent_tail_visible;
    if (br_wither < lim) lim = br_wither;
    for (i = 1; i < lim && i < SERPENT_TAIL_POINTS; ++i) {
        if ((u8)(serpent_tail_x[i] >> 3) != tx || (u8)(serpent_tail_y[i] >> 3) != ty) continue;
        br_burn_seg = burn_from = br_lit_end = i;
        burn_fire = element & ELEM_FIRE;
        // The front glows in its element's OBJ palette (magic.c's): fire 4,
        // shadow and ice 1, poison 7.
        burn_pal = burn_fire ? 4 : (element & 0x10) ? 7 : (element & ELEM_LIGHTNING) ? 5 : 1;
        burn_bloom = burn_fire ? BLOOM_BURN : (element & 0x10) ? BLOOM_POISON
            : (element & 0x08) ? BLOOM_SHADOW
            : (element & ELEM_LIGHTNING) ? BLOOM_LIGHTNING : BLOOM_ICE;
        burn_t = burn_step = (element & ELEM_LIGHTNING) ? BURN_STEP_LIGHTNING : BURN_STEP;
        // It catches: a flash of its element and a rising roar.
        briar_sparks((u8)((tx << 3) + 4), (u8)((ty << 3) + 4), 8, SPR_FX_IMPACT, burn_pal);
        briar_sound(BRS_IGNITE);
        serpent_tail_flash = 0;
        touch(tx, ty);
        return 1;
    }
    return 0;
}

// The fuse: a gold front with BURN_TAIL lit segments behind it.
static void lit_update(u8 seg) {
    br_lit_end = (u8)(seg + BURN_TAIL);
    if (br_lit_end > burn_from) br_lit_end = burn_from;
}

static void burn_tick(entity_t *e) {
    u8 seg;
    if (burn_cool) burn_cool--;
    seg = br_burn_seg;
    if (!seg) return;
    // The hedge withered under the front: it goes out.
    if (seg >= br_wither || seg >= serpent_tail_visible) {
        br_burn_seg = 0;
        touch_range(seg, (u8)(seg + BURN_TAIL + 2));
        return;
    }
    if ((burn_t & 3) == (burn_step & 3)) {     // lightning steps every 3
        // Flames in the element's colour leap off the front, either side.
        u8 f = fx_spawn(SPR_FX_MUZZLE, burn_pal, (i16)serpent_tail_x[seg] - 4,
            (i16)serpent_tail_y[seg] - ((burn_t & 4) ? 10 : 6), 7);
        if (f != 0xFF) {
            entities[f].vy = -1;
            entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;
        }
    }
    if (--burn_t) return;
    burn_t = burn_step;
    if (!(seg & 1)) briar_crackle(seg);
    if (--seg) {
        br_burn_seg = seg;
        touch_seg(seg);
        touch_seg((u8)(seg + 1));
        touch_seg((u8)(br_lit_end));
        lit_update(seg);
        return;
    }
    touch_range(1, BURN_TAIL + 2);
    // At the crown: it blooms, catches the burn, and the burnt hedge dies.
    br_burn_seg = 0;
    burn_cool = BURN_COOL;
    {
        u8 len = bloom_len(burn_bloom);
        if (br_bloom < len) br_bloom = len;
    }
    wither_from(burn_from);
    if (burn_fire) status_enemy_apply((u8)(e - entities), QSTATUS_BURN, 0);
    open_up(e);
}

// ---- Act changes ------------------------------------------------------------

static void act_change(entity_t *e) {
    u8 k;
    briar_bar_act();
    if (e->state == ST_DOOM) to_unwind(e);
    if (boss_act == ACT_BLOOM && !br_rose_dir) {
        // The stunner: the whole hedge bursts into flower, crown to tip.
        br_rose_dir = 1;
        br_rose = 1;
        room_shake(2, 20);
        sfx_play(SFX_HEART);
    }
    if (boss_act >= ACT_WITHER) {
        // The briar is spent: no more buds, and the hedge dies back.
        for (k = 0; k < BR_BUDS; ++k)
            if (br_bud_phase[k] != BR_BUD_NONE) bud_clear(k);
        if (br_rose_dir && br_rose_dir != 3) br_rose_dir = 3;
        if (br_pollen_t) {
            br_pollen_t = 0;
            for (k = 0; k < 4; ++k) pollen_mark(k, 0);
        }
        br_unwinds = 0;
    }
    (void)e;
}

static void dieback_tick(void) {
    u8 front;
    // Easy keeps the whole hedge (§10).
    if (boss_act < ACT_WITHER || RUN_IS_EASY()) return;
    if (++br_dieback_t < DIEBACK_T) return;
    br_dieback_t = 0;
    front = br_wither == 0xFF ? serpent_tail_visible : br_wither;
    if (front <= DIEBACK_MIN) return;
    front--;
    br_wither = front;
    touch_seg(front);
}

// ---- Motion: lunge, snag, ring, Last Bloom -----------------------------------

static i16 iabs(i16 v) { return v < 0 ? -v : v; }

// The 8-way lane nearest the hero, from the crown's centre.
static u8 aim8(entity_t *e) {
    i16 dx = (i16)player.x + 8 - (FIX8_TO_INT(e->x) + 16);
    i16 dy = (i16)player.y + 12 - (FIX8_TO_INT(e->y) + 12);
    i16 ax = iabs(dx), ay = iabs(dy);
    if (ax > ay + ay) return dx > 0 ? 2 : 6;
    if (ay > ax + ax) return dy > 0 ? 4 : 0;
    if (dx > 0) return dy > 0 ? 3 : 1;
    return dy > 0 ? 5 : 7;
}

static u8 tell_len(void) {
    if (RUN_IS_EASY()) return LUNGE_TELL_E;
    return LUNGE_TELL;
}

// Easy blooms last half as long again (§10).
static u8 bloom_len(u8 t) {
    u16 v = RUN_IS_EASY() ? (u16)t + (t >> 1) : t;
    return v > 255 ? 255 : (u8)v;
}

static void lunge_start(entity_t *e) {
    briar_snag_unmark();
    briar_snag_scan_start();
    e->state = ST_TELL;
    e->vx = e->vy = 0;
    br_lunge_dir = aim8(e);
    br_lunge_t = tell_len();
    e->ai_data[7] = 10;
    boss_voice(1, BOSS_VOICE_ATTACK);
}

static void to_unwind(entity_t *e) {
    briar_snag_unmark();
    briar_snake_spend();
    e->state = 2;
    e->vx = e->vy = 0;
    e->state_timer = 0;
}

static void attack_over(entity_t *e) {
    if (br_bloom || !briar_wind(e)) { to_unwind(e); return; }
    briar_snag_unmark();
    e->state = ST_SNAG;
}

// A live hedge segment more than SNAG_BEHIND behind the crown, under it.
static u8 snag_seg(entity_t *e) {
    u8 i, lim, x = (u8)FIX8_TO_INT(e->x), y = (u8)FIX8_TO_INT(e->y);
    lim = serpent_tail_visible;
    if (br_wither < lim) lim = br_wither;
    i = SNAG_BEHIND + 1;
    if (i <= br_stretch) i = (u8)(br_stretch + 1);
    for (; i < lim && i < SERPENT_TAIL_POINTS; ++i)
        if ((u8)(serpent_tail_x[i] - x) < 32 && (u8)(serpent_tail_y[i] - y) < 24)
            return i;
    return 0;
}

static void tell_tick(entity_t *e) {
    u8 n;
    i16 cx = FIX8_TO_INT(e->x) + 12, cy = FIX8_TO_INT(e->y) + 8;
    // Thorn sprouts run down the fixed lane, one every 4 ticks.
    if (!(br_lunge_t & 3)) {
        n = (u8)((tell_len() - br_lunge_t) >> 2) + 1;
        // Green; gold once the lane runs into its own coil: this one can be baited.
        fx_spawn(br_snag_seg ? SPR_FX_IMPACT : SPR_SHIELD_AURA, BR_FX_PAL, cx + dir8_dx[br_lunge_dir] * (i16)(n << 4),
            cy + dir8_dy[br_lunge_dir] * (i16)(n << 4), br_lunge_t + 2);
    }
    briar_snag_scan(e, br_lunge_dir);
    if (br_lunge_t == 12) sfx_play(SFX_TICK);
    if (--br_lunge_t) return;
    e->state = ST_DASH;
    br_lunge_t = LUNGE_MAX;
    room_shake(1, 8);
}

static void dash_tick(entity_t *e) {
    u8 k, moved = 0, seg;
    for (k = 0; k < LUNGE_SPEED; ++k)
        moved |= enemy_try_step(e, dir8_dx[br_lunge_dir], dir8_dy[br_lunge_dir]);
    // Only once it is under way: a tight coil at the start is no snag.
    // And only where the tell said so (#1726): no mark, no snag.
    seg = br_snag_seg && br_lunge_t <= LUNGE_MAX - 4 ? snag_seg(e) : 0;
    if (seg) {
        // Tangled in its own briar: open, staggered, the tail side withers.
        e->state = ST_SNAG;
        br_lunge_t = bloom_len(BLOOM_SNAG);
        br_bloom = br_lunge_t;
        if (e->ai_data[1] < SNAG_STAGGER) e->ai_data[1] = SNAG_STAGGER;
        // Crash first, then the chime that always means "open".
        briar_open_fx(e);
        briar_sparks(serpent_tail_x[seg], serpent_tail_y[seg], 4, SPR_FX_IMPACT, BR_FX_PAL);
        briar_snag_unmark();
        wither_from(seg);
        room_shake(3, 20);
        briar_sound(BRS_SNAG);
        chime_t = 16;
        return;
    }
    if (moved && --br_lunge_t) return;
    room_shake(1, 10);
    attack_over(e);
}

// Act IV's answer to a corner: a ring of blades with a gap on the hero.
static void briar_ring(entity_t *e) {
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 8);
    if (!kit_ready()) return;
    kit_damage = BR_HIT;
    kit_ring(x, y, kit_aim(x, y), 3, 11, KIT_BLADE);
}

// The Last Bloom's two counter-rotating spirals, one petal each.
static void briar_petals(entity_t *e, u8 r) {
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 8);
    if (!kit_ready()) return;
    kit_damage = BR_HIT;
    kit_shot(x, y, (u8)((r & 7u) << 2), KIT_STAR);
    kit_shot(x, y, (u8)(((u8)(8u - r) & 7u) << 2), KIT_STAR);
}

static void last_tick(entity_t *e) {
    i16 dx, dy;
    i8 sx, sy;
    if (br_lunge_t == 0) {
        // Walk to the centre first.
        dx = (i16)(room_world_width / 2 - 16) - FIX8_TO_INT(e->x);
        dy = (i16)(room_world_height / 2 - 12) - FIX8_TO_INT(e->y);
        sx = dx > 0 ? 1 : dx < 0 ? -1 : 0;
        sy = dy > 0 ? 1 : dy < 0 ? -1 : 0;
        // Step on until there, or until walled in: it opens where it stops.
        if ((sx || sy) && (enemy_try_step(e, sx, sy)
            || (sx && enemy_try_step(e, sx, 0)) || (sy && enemy_try_step(e, 0, sy))))
            return;
        br_lunge_t = LAST_TELL + LAST_OPEN;
        br_bloom = LAST_TELL + LAST_OPEN;
        spin = 5;
        spin_r = 0;
        e->ai_data[7] = LAST_TELL;
        if (e->ai_data[1] < LAST_TELL + LAST_OPEN) e->ai_data[1] = LAST_TELL + LAST_OPEN;
        boss_voice(1, BOSS_VOICE_PHASE);
        return;
    }
    // Two slow counter-rotating spirals: at most 2 of 8 lanes a burst.
    if (br_lunge_t <= LAST_OPEN && ++spin >= 6) {
        spin = 0;
        briar_petals(e, spin_r++);
    }
    if (--br_lunge_t) return;
    to_unwind(e);
}

u8 br_brace;

static u8 bud_ripe(void) {
    u8 k;
    for (k = 0; k < BR_BUDS; ++k)
        if (br_bud_phase[k] == BR_BUD_RIPE) return 1;
    return 0;
}

void briar_motion(entity_t *e) BANKED {
    u8 st = e->state, corner, n;
    if (!is_crown_body(e)) { serpent_motion_tick(e); return; }
    if (st >= ST_TELL && st <= ST_LAST) {
        serpent_tail_update(e);
        if (st == ST_TELL) tell_tick(e);
        else if (st == ST_DASH) dash_tick(e);
        else if (st == ST_SNAG) {
            // It struggles: thorns jerk either side of the caught head.
            if (!(br_lunge_t & 7))
                fx_spawn(SPR_SHIELD_AURA, BR_FX_PAL, e->x + ((br_lunge_t & 8) ? -6 : 30),
                    e->y + ((br_lunge_t & 16) ? 4 : 14), 7);
            if (br_lunge_t == br_wind) {
                if (br_bloom < br_wind) br_bloom = br_wind;
                br_wind = 0;
                br_auto_open = 1;
                open_up(e);
            }
            if (!--br_lunge_t) to_unwind(e);
        }
        else last_tick(e);
        return;
    }
    // The bite is retired (§5): the constrict ends in the lunge from Act II,
    // and before that simply br_unwinds.
    if (st == ST_DOOM) { serpent_tail_update(e); return; }
    if (st == 1) {
        // The coil (#1726): it runs a ring of tail round the hero, then
        // strikes across it. Its own ring is what the lunge can snag on.
        serpent_tail_update(e);
        if (!briar_snake_coil(e)) return;
        if (boss_act >= ACT_HEDGE && briar_bar_doom_due() && briar_bar_doom_begin(e)) {
            // Crown of Thorns: it holds and roars; the roses are safe.
            pollen_cancel();   // #1622: no grain falls through the omen
            e->state = ST_DOOM;
            e->vx = e->vy = 0;
            e->ai_data[7] = 12;
            return;
        }
        if (boss_act >= ACT_HEDGE) lunge_start(e);
        else attack_over(e);
        return;
    }
    // A ripe bud braces the hedge: it crawls at half pace so the bud's
    // cell stays put for its whole ripe window (at full pace the trail
    // carried a ripe bud off in 2-4 s; #1467 playtest).
    // Braced ticks still update the tail: its growth runs on
    // entity_anim_counter phase, and skipping half the updates outright
    // could miss that phase forever (the crown then waited at full growth
    // for a tail that never filled: a 900-frame stall).
    // Open, she skips one step in four (#1968): her wreath and volley both fly
    // then. A ripe bud keeps the half pace above.
    // The open pace can leave higher bits set. Only bit 0 alternates
    // while braced, or e.g. 118 and 119 both skip the step forever.
    if (bud_ripe() ? ((br_brace ^= 1) & 1u) : (br_bloom && !(++br_brace & 3u))) {
        serpent_tail_update(e);
        return;
    }
    // Open, she does not burst either: her wreath stands where it was read.
    if (br_bloom) { br_burst_t = 0; n = 1; }
    else n = briar_snake_steps(e);
    if (!n) { serpent_tail_update(e); return; }
    corner = (u8)e->vy;
    do {
        serpent_motion_tick(e);
        if (e->state != st || (u8)e->vy != corner) break;
    } while (--n);
    if (st != 2) return;
    if (e->state == 2 && (u8)e->vy == corner) return;
    briar_snake_eat(e, BR_MEAL);
    // A corner reached. Act IV answers each with a thorn ring.
    if (boss_act >= ACT_WITHER && !br_bloom) { br_ring_t = RING_TELL; e->ai_data[7] = RING_TELL; }
    if (e->state == 1 && boss_act >= ACT_WITHER && ++br_unwinds >= LAST_EVERY) {
        // Every fourth unwind ends in the Last Bloom, not a constrict.
        br_unwinds = 0;
        e->state = ST_LAST;
        br_lunge_t = 0;
    }
}

// ---- Volley ------------------------------------------------------------------

u8 briar_volley(entity_t *e) BANKED {
    // No thorns on top of the lunge, the snag or the Last Bloom.
    if (e->state >= ST_TELL) return 20;
    // Open, her volley keeps on round her wreath (briar_wreath.c), never on
    // the tick a wreath flies: the two at once cost the game a frame.
    if (br_bloom && WR_STATE(e) && (wr_flew || (wr_phase >= WR_THORNS && wr_t <= 2))) return 3;
    if (rest) { rest = 0; return 40; }
    // Nor a storm while she coils: its grains would fall into the tell.
    if (br_rose_dir == 2 && !br_pollen_t && e->state != 1 && ++br_volleys >= POLLEN_EVERY) {
        br_volleys = 0;
        pollen_start();
        return 46;
    }
    {
        u8 n = briar_beat(e);    // thorns and petals (briar_volley.c)
        // Shut, the rain comes an eighth slower (#1968): the open mouth's
        // wreath is paid for out here.
        return br_bloom ? n : (u8)(n + (n >> 3));
    }
}

// The crown has just opened, however it came to (a bud, a creep, a snag, by
// itself): its first moments are the hero's. Call off what is still to come,
// a rosebud's burst, a corner's ring and a storm that has not fallen, and
// skip a volley. What already flies, flies on. Then the wreath stands up
// (briar_wreath.c, #1968).
static void hush(void) {
    u8 i;
    entity_t *p = entities;
    for (i = MAX_ENTITIES; i; --i, ++p)
        if (p->type == ENT_PROJECTILE && p->ai_data[6] == KIT_MARKER
            && (p->state == KIT_ORB || p->state == KIT_CARRIER)) p->flags = p->type = 0;
    br_ring_t = 0;
    if (br_pollen_t > POLLEN_FALL) pollen_cancel();
    rest = 1;
}

static void act_tick(entity_t *e) {
    if (boss_act != last_act) {
        last_act = boss_act;
        act_change(e);
    }
    rose_tick();
    pollen_tick();
    burn_tick(e);
    dieback_tick();
    if (br_ring_t && !--br_ring_t) briar_ring(e);
}

// Withered and in-flower are set by trail index, but serpent_body_draw
// repaints only cells whose occupancy changed or that were touched. Each
// 8 px the crown moves the trail shifts one index, so the cell that held
// the last live segment now holds the first withered one, with no
// occupancy change: repaint the boundary cells on every shift, or a
// withered hedge drifts back to looking live (#1467 review).
static u8 head_x, head_y;

static void hedge_shift(void) {
    if (serpent_tail_x[0] == head_x && serpent_tail_y[0] == head_y) return;
    head_x = serpent_tail_x[0];
    head_y = serpent_tail_y[0];
    briar_snake_shift();
    if (br_wither < serpent_tail_visible) {
        touch_seg(br_wither);
        // Act IV's die-back can take the segment before it on this same tick
        // (#1726): the cell that crossed the old boundary dried too.
        touch_seg((u8)(br_wither + 1));
    }
    if (br_rose && br_rose <= serpent_tail_visible) touch_seg(br_rose);
}

void briar_tick(entity_t *e) BANKED {
    u8 j = serpent_head_index;
    if (!is_crown_body(e)) return;
    if (!br_ready) setup(e);
    if (br_clank_cool) br_clank_cool--;
    if (chime_t && !--chime_t) sfx_play(SFX_WEAK);
    // An act change freezes the crown (boss_phase.c x_pad) while its open
    // window would run on: hold the window too, or a snag or prune spent
    // it frozen in place (#1467 review).
    if (br_bloom && !e->x_pad && !--br_bloom) {
        br_shut_at = (u8)run_state.run_timer;
        br_auto_open = 0;
    }
    BOSS_LIES_OPEN(br_bloom);
    if (!br_bloom) was_open = rest = 0;
    else if (!was_open) { was_open = 1; hush(); }
    if (br_bloom || wr_phase) briar_wreath_tick(e);
    act_tick(e);
    // Act I has no eruption, creep or adds: no call (the S2 fps floor).
    if (boss_act || e->state == ST_DOOM) {
        u8 d = briar_bar_tick(e);
        if (e->state == ST_DOOM && d != DOOM_OMEN) {
            // Spent, or wilted by a popped bud: the crown stands open,
            // tangled in its own thorns, then unwinds.
            if (d == DOOM_STRUCK || d == DOOM_SPARED) br_bloom = bloom_len(BB_OPEN);
            if (!br_bloom) br_bloom = 1;
            e->state = ST_SNAG;
            br_lunge_t = br_bloom;
            open_up(e);
            touch_range(1, serpent_tail_visible);   // the omen's cells under the hedge
        }
    }
    hedge_shift();
    // Buds come once the hedge is long enough to carry them (growth 2),
    // until Act IV.
    if (serpent_tail_visible > BUD_FIRST && boss_act < ACT_WITHER) bud_spawn();
    buds_tick();
    briar_snake_tick(e);
    // A shut crown shrugs off any status a hit carried in (spells apply
    // theirs after the pipeline turned the hit away), so no DoT chips it.
    if (!br_bloom) {
        enemy_status_kind[j] = 0;
        enemy_status_ticks[j] = 0;
    }
}

u8 briar_bud_shot(u8 tx, u8 ty) BANKED {
    u8 k, seg;
    for (k = 0; k < BR_BUDS; ++k) {
        if (br_bud_phase[k] == BR_BUD_NONE) continue;
        if (br_bud_x[k] != tx || br_bud_y[k] != ty) continue;
        if (br_bud_phase[k] != BR_BUD_RIPE) {
            // Unripe or closing: a leaf flick and a dull knock, no count.
            fx_spawn(SPR_FX_IMPACT, 3, (i16)(tx << 3), (i16)(ty << 3), 4);
            sfx_play(SFX_BLOCK);
            return 1;
        }
        if (++br_bud_hits[k] < (RUN_IS_EASY() ? BUD_HITS_E : BUD_HITS)) {
            // It cracks (the tile), sparks and rings, a step higher each hit.
            touch(tx, ty);
            briar_sparks((u8)((tx << 3) + 4), (u8)((ty << 3) + 4), 4, SPR_FX_IMPACT, BR_FX_PAL);
            briar_sound(br_bud_hits[k] == 1 ? BRS_BUD1 : BRS_BUD2);
            return 1;
        }
        briar_sparks((u8)((tx << 3) + 4), (u8)((ty << 3) + 4), 8, SPR_SHIELD_AURA, BR_FX_PAL);
        briar_sound(BRS_POP);
        room_shake(2, 12);
        // Popped: the hedge withers from here and the crown blooms.
        seg = cell_seg(tx, ty);
        if (!seg) seg = br_bud_seg[k];
        bud_clear(k);
        wither_from(seg);
        br_bloom = bloom_len(BLOOM_PRUNE);
        briar_bar_wilt();                // in the omen: the thorns wilt
        open_up(&entities[serpent_head_index]);
        return 1;
    }
    return 0;
}

// ---- The wreck (#1443) -------------------------------------------------------

static void put(u8 x, u8 y, u8 tile, u8 attr) {
    VBK_REG = 0; set_bkg_tiles(x, y, 1, 1, &tile);
    VBK_REG = 1; set_bkg_tiles(x, y, 1, 1, &attr);
}

static void wreck_draw(void) {
    u8 i, bit, x, y, mask, k;
    static const u8 pick[4] = { BR_T_DEAD, BR_T_DEAD + 1, BR_T_DEAD + 2, BR_T_DEAD + 1 };
    VBK_REG = 1;
    set_bkg_data(BR_T_DEAD, 3, br_dead_tiles);
    set_bkg_data(BR_T_WRECK, BR_WRECK_TILES, br_wreck_tiles);
    for (i = 4; i < 64; ++i) {
        if (!wreck_cells[i]) continue;
        y = i >> 2;
        x = (u8)((i & 3) << 3);
        for (bit = 0, mask = 1; bit < 8; ++bit, ++x, mask <<= 1)
            if (wreck_cells[i] & mask) put(x, y, pick[(u8)(x + y) & 3], BR_ATTR_DEAD);
    }
    // The wilted crown over it, where the crown fell.
    for (k = 0; k < 12; ++k) {
        if (br_wreck_map[k] == 0xFF) continue;
        put((u8)(wreck_tx + (k & 3)), (u8)(wreck_ty + (k >> 2)),
            (u8)(BR_T_WRECK + br_wreck_map[k]), BR_ATTR_DEAD);
    }
    VBK_REG = 0;
}

void briar_fall(u8 j) BANKED {
    entity_t *e;
    u8 i, x, y, mask, bit, t;
    if (!is_crown(j)) return;
    e = &entities[j];
    briar_bar_off();
    briar_wreath_off();
    for (i = 0; i < 68; ++i) wreck_cells[i] = serpent_body_cells[i];
    // Pollen marks go back to floor: the wreck covers only the hedge.
    for (i = 4; i < 64; ++i) {
        if (!serpent_body_pollen[i]) continue;
        y = i >> 2;
        x = (u8)((i & 3) << 3);
        for (bit = 0, mask = 1; bit < 8; ++bit, ++x, mask <<= 1) {
            if (!(serpent_body_pollen[i] & mask) || (wreck_cells[i] & mask)) continue;
            t = room_tile_at_px((i16)x << 3, (i16)y << 3);
            put(x, y, t, t == BGT_WALL ? BGPAL_WALL : t == BGT_DOOR ? BGPAL_DOOR : BGPAL_FLOOR);
        }
        serpent_body_pollen[i] = 0;
    }
    br_pollen_t = 0;
    // The crown's 4x3 block, kept inside the 28x17 arena (doors are on its
    // edge).
    x = (u8)((FIX8_TO_INT(e->x) + 4) >> 3);
    y = (u8)((FIX8_TO_INT(e->y) + 4) >> 3);
    if (x < 1) x = 1;
    if (x > 23) x = 23;
    if (y < 1) y = 1;
    if (y > 12) y = 12;
    wreck_tx = x;
    wreck_ty = y;
    br_dead = 1;
    br_wall = br_burn_seg = br_snag_seg = br_food_x = 0;
    briar_snakelets_clear();
    dead_room = run_state.room_counter;
    br_bloom = 0;
    // The serpent body stops drawing: a pending draw would see a dead head
    // and clear every cell to floor. Its bitmap is the wreck's now.
    serpent_tail_active = 0;
    serpent_tail_visible = 0;
    serpent_body_dirty = 0;
    for (i = 0; i < 68; ++i) serpent_body_cells[i] = serpent_body_touch[i] = 0;
    // Petals drop as the crown wilts.
    for (i = 0; i < 6; ++i)
        fx_spawn(SPR_SHIELD_AURA, BR_FX_PAL, (i16)((x << 3) + (i << 2) + 2),
            (i16)((y << 3) + ((i & 1) << 3)), (u8)(20 + (i << 2)));
    wreck_draw();
}

void briar_wreck_stamp(void) BANKED {
    if (!procgen_current_room_is_boss) return;
    if (!br_dead) { briar_bar_repaint(); return; }   // checks its own arena
    if (dead_room != run_state.room_counter) return;
    wreck_draw();
}

u8 briar_shut(u8 j) BANKED {
    return is_crown(j) && !br_bloom;
}

u8 briar_reject(u8 i, u8 j) BANKED {
    entity_t *s;
    if (!briar_shut(j))                      // #1910: his ring, the same way
        return entities[j].ai_data[2] == 8 ? unnamer_reject(i, j) : 0;
    s = &entities[i];
    if (!br_clank_cool) {
        br_clank_cool = 6;
        sfx_play(SFX_TICK);
        fx_spawn(SPR_FX_IMPACT, 0, FIX8_TO_INT(s->x), FIX8_TO_INT(s->y), 5);
    }
    s->flags &= (u8)~(EF_ACTIVE | EF_ALIVE);
    s->type = ENT_NONE;
    return 1;
}
