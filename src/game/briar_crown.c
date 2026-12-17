#pragma bank 51   // own bank, clear of Harkstone's 49 (#1464), so either PR merges first
// Briar Crown (#1467), the Storm Serpent rebuilt. The serpent files keep the
// body: the trail history, its BG-tile cells, the feed route, the plated
// hedge that blocks shots. This file owns the crown's armour, the buds,
// the withered hedge and the fight's state. See briar_crown.h and the
// design doc (docs/superpowers/specs/2026-12-17-briar-crown-overhaul.md).
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/briar_crown.h"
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
#define BUD_FIRST    24             // segments 24, 32, 40 behind the crown
#define BUD_STEP     8
#define BUD_GAP_T    150            // a new bud at most this often
#define BLOOM_PRUNE  60
#define REGROW_T     16             // one withered segment regrows

u8 br_bloom;
u8 br_bud_seg[BR_BUDS];
u8 br_bud_phase[BR_BUDS];
u8 br_bud_x[BR_BUDS];
u8 br_bud_y[BR_BUDS];
u8 br_wither;
static u8 bud_t[BR_BUDS];
u8 br_bud_hits[BR_BUDS];      // global for tests
u8 br_bud_gap;                  // global for tests
static u8 regrow_t;
static u8 br_ready;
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

// Ask serpent_body_draw to repaint cell (x, y) next time.
static void touch(u8 x, u8 y) {
    if (x >= 32 || y >= 17) return;
    serpent_body_touch[(u8)((y << 2) + (x >> 3))] |= (u8)(1 << (x & 7));
    serpent_body_dirty = 1;
}

static void touch_all(void) {
    u8 i;
    for (i = 0; i < 68; ++i) serpent_body_touch[i] = 0xFF;
    serpent_body_dirty = 1;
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
    br_clank_cool = 0;
    br_wither = 0xFF;
    regrow_t = 0;
    br_bud_gap = BUD_GAP_T;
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
    VBK_REG = 0;
}

static void setup(entity_t *e) {
    br_ready = 1;
    br_bloom = 0;
    // Its volleys and body hit for 1 (the design doc's §5).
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
    regrow_t = 0;
    touch_all();
}

static void regrow_tick(void) {
    u8 seg;
    if (br_wither == 0xFF) return;
    if (++regrow_t < REGROW_T) return;
    regrow_t = 0;
    seg = br_wither;
    // That segment's cell turns live again; its neighbours keep theirs.
    if (seg < SERPENT_TAIL_POINTS)
        touch((u8)(serpent_tail_x[seg] >> 3), (u8)(serpent_tail_y[seg] >> 3));
    seg++;
    if (seg >= serpent_tail_visible) seg = 0xFF;
    br_wither = seg;
}

static void bud_spawn(void) {
    u8 k, seg, used, n;
    if (br_bud_gap) { br_bud_gap--; return; }
    br_bud_gap = BUD_GAP_T;
    for (k = 0; k < BR_BUDS; ++k) {
        if (br_bud_phase[k] != BR_BUD_NONE) continue;
        seg = (u8)(BUD_FIRST + k * BUD_STEP);
        if (seg >= serpent_tail_visible || seg >= br_wither) return;
        used = 0;
        for (n = 0; n < BR_BUDS; ++n)
            if (br_bud_phase[n] != BR_BUD_NONE && br_bud_seg[n] == seg) used = 1;
        if (used) continue;
        br_bud_seg[k] = seg;
        br_bud_phase[k] = BR_BUD_SWELL;
        bud_t[k] = BUD_SWELL_T;
        br_bud_hits[k] = 0;
        br_bud_x[k] = br_bud_y[k] = 0xFF;
        return;
    }
}

static void buds_tick(void) {
    u8 k, seg, nx, ny, phase;
    for (k = 0; k < BR_BUDS; ++k) {
        phase = br_bud_phase[k];
        if (phase == BR_BUD_NONE) continue;
        seg = br_bud_seg[k];
        // The hedge shrank or withered under it: the bud is gone.
        if (seg >= serpent_tail_visible || seg >= br_wither) { bud_clear(k); continue; }
        if (bud_t[k]) bud_t[k]--;
        if (!bud_t[k]) {
            if (phase == BR_BUD_SWELL) {
                br_bud_phase[k] = BR_BUD_RIPE; bud_t[k] = BUD_RIPE_T;
                touch(br_bud_x[k], br_bud_y[k]);
            } else if (phase == BR_BUD_RIPE) {
                br_bud_phase[k] = BR_BUD_CLOSE; bud_t[k] = BUD_CLOSE_T;
                touch(br_bud_x[k], br_bud_y[k]);
            } else {
                bud_clear(k);
                continue;
            }
        }
        // The bud rides its segment as the trail shifts.
        nx = (u8)(serpent_tail_x[seg] >> 3);
        ny = (u8)(serpent_tail_y[seg] >> 3);
        if (nx != br_bud_x[k] || ny != br_bud_y[k]) {
            touch(br_bud_x[k], br_bud_y[k]);
            br_bud_x[k] = nx;
            br_bud_y[k] = ny;
            touch(nx, ny);
        }
    }
}

void briar_tick(entity_t *e) BANKED {
    u8 j = (u8)(e - entities);
    if (!is_crown(j)) return;
    if (!br_ready) setup(e);
    if (br_clank_cool) br_clank_cool--;
    if (br_bloom) br_bloom--;
    // Buds come once the hedge is long enough to carry them (growth 2).
    if (serpent_tail_visible > BUD_FIRST) bud_spawn();
    buds_tick();
    regrow_tick();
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
            // Unripe or closing: a leaf flick, no count.
            fx_spawn(SPR_FX_IMPACT, 3, (i16)(tx << 3), (i16)(ty << 3), 4);
            return 1;
        }
        fx_spawn(SPR_FX_IMPACT, 6, (i16)(tx << 3), (i16)(ty << 3), 8);
        if (++br_bud_hits[k] < BUD_HITS) { sfx_play(SFX_TICK); return 1; }
        // Popped: the hedge withers from here and the crown blooms.
        seg = br_bud_seg[k];
        bud_clear(k);
        wither_from(seg);
        br_bloom = BLOOM_PRUNE;
        sfx_play(SFX_WEAK);
        return 1;
    }
    return 0;
}

u8 briar_shut(u8 j) BANKED {
    return is_crown(j) && !br_bloom;
}

u8 briar_reject(u8 i, u8 j) BANKED {
    entity_t *s;
    if (!briar_shut(j)) return 0;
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
