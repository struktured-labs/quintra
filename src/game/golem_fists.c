#pragma bank 35   /* pinned: 42 and 56, its callers', have no room */
// The Sun Golem's fists beyond its first two, and what a Solar Judgment does
// with them all (#1742). See golem_fuse.h and
// docs/superpowers/specs/2026-12-24-sun-golem-fists.md.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/run_state.h"
#include "game/sun_golem.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()
#define S(i)  (sun_state[i])
#define FUSE_CD (*(u16 *)(sun_state + SS_FUSE_CD))

static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}

void golem_fists_act(u8 act) BANKED {
    u8 want = act >= 2 ? 4 : act ? 3 : 2;
    while (sg_fists < want) {
        u8 *f = fist_at(sg_fists);
        // Out of the torso's foot; GH_RETURN carries it to its mark, harmless.
        f[GH_FX] = (u8)((u8)(gh_box_x + (gh_box_w >> 1)) * 8 - 8);
        f[GH_FY] = GH_PX_Y + GH_PX_H - 8;
        f[GH_FH] = 6;
        f[GH_FS] = (u8)(GH_RETURN | (sg_fists == 3 ? 0x80 : 0));
        f[GH_FT] = 0;
        fx_spawn(SPR_FX_IMPACT, 3, (i16)f[GH_FX] + 4, (i16)f[GH_FY], 16);
        sfx_play(SFX_HIT);
        ++sg_fists;
    }
    if (act == 3) FUSE_CD = SG_FUSE_FIRST;
}

void golem_fists_raise(u8 x0, u8 x1, u8 y) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k) {
        u8 *f = fist_at(k);
        f[GH_FX] = (k & 1) ? x1 : x0;
        f[GH_FY] = y;
        f[GH_FH] = k < 2 ? SG_FIST_RISE : SG_FIST_RISE_2;
        f[GH_FS] = GH_REST;
        f[GH_FT] = 60;
        S(SS_FHIT + k) = 0;
    }
}

static u8 hits_to_break(u8 k) {
    return EASY || k >= 2 ? 1 : SG_FIST_HITS;
}

u8 golem_fists_shot(const entity_t *p) BANKED {
    u8 k;
    i16 sx = FIX8_TO_INT(p->x) + 4, sy = FIX8_TO_INT(p->y) + 4;
    for (k = 0; k < sg_fists; ++k) {
        const u8 *f = fist_at(k);
        i16 y = (i16)f[GH_FY] - f[GH_FH];
        // A broken fist lets the shot by, to the one above it.
        if (S(SS_FHIT + k) >= hits_to_break(k)) continue;
        if (sx < f[GH_FX] || sx >= (i16)f[GH_FX] + 16 || sy < y || sy >= y + 16) continue;
        S(SS_FHIT + k)++;
        fx_spawn(SPR_FX_IMPACT, 2, (i16)f[GH_FX] + 4, y + 4, 10);
        sfx_play(SFX_HIT);
        return 1;
    }
    return 0;
}

u8 golem_fists_broken(void) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k)
        if (S(SS_FHIT + k) < hits_to_break(k)) return 0;
    return 1;
}

static void send_home(u8 *f) {
    // From where it is on screen, not a jump to its ground mark.
    f[GH_FY] = (u8)(f[GH_FY] - f[GH_FH] + 6);
    f[GH_FH] = 6;
    f[GH_FS] = GH_RETURN;
}

void golem_fists_home(void) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k) send_home(fist_at(k));
}

void golem_fists_slam(void) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k) {
        u8 *f = fist_at(k);
        // Two shadows, two slams; the upper fists part and go home.
        if (k >= 2) { send_home(f); continue; }
        f[GH_FS] = GH_DROP;
        f[GH_FT] = 0;
    }
}
