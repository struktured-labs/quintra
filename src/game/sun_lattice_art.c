#pragma bank 34
// (Bank 30 is full; moved to 33 with the #316 crawler targeting checks,
// then to 34 when the #185 impact spark pushed bank 33 over 16 KiB.)
// Sun Lattice animation frames (issue #250), kept apart from the runtime in
// sun_lattice.c so the two can sit in different banks. Pure display.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/sun_lattice.h"
#include "render/tiles.h"

// Animation frames, drawn in scripts/gen_sun_lattice_art.py. Frame 0 of
// each is also in sl_tile_art in sun_lattice.c. The mirror's highlight slides along
// the glass; the beam's bulge travels 2px a frame, so four frames loop.
static const u8 sl_vane_anim[4][16] = {
    {
        0x07, 0x00, 0x0F, 0x06, 0x1D, 0x0E, 0x3A, 0x1C, 0x74, 0x38, 0xC8, 0x70, 0x90, 0x60, 0xE0, 0x00,
    },
    {
        0x07, 0x00, 0x0F, 0x06, 0x1D, 0x0E, 0x32, 0x1C, 0x64, 0x38, 0xE8, 0x70, 0xD0, 0x60, 0xE0, 0x00,
    },
    {
        0x07, 0x00, 0x0D, 0x06, 0x19, 0x0E, 0x3A, 0x1C, 0x74, 0x38, 0xE8, 0x70, 0xD0, 0x60, 0xE0, 0x00,
    },
    {
        0x07, 0x00, 0x0F, 0x06, 0x1D, 0x0E, 0x3A, 0x1C, 0x74, 0x38, 0xE8, 0x70, 0xD0, 0x60, 0xE0, 0x00,
    },
};
static const u8 sl_beam_anim[4][48] = {
    {
        0xC0, 0x00, 0x3F, 0xC0, 0xC0, 0xFF, 0xFB, 0xFF, 0xFF, 0xFF, 0xC0, 0xFF, 0x3F, 0xC0, 0xC0, 0x00,
        0xBD, 0x7E, 0xBD, 0x7E, 0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0x4A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C,
        0xBD, 0x7E, 0x3D, 0xFE, 0xD8, 0xFF, 0xFB, 0xFF, 0xFF, 0xFF, 0xC8, 0xFF, 0x1B, 0xFC, 0xDA, 0x3C,
    },
    {
        0x30, 0x00, 0xCF, 0x30, 0x30, 0xFF, 0xFF, 0xFF, 0xEF, 0xFF, 0x30, 0xFF, 0xCF, 0x30, 0x30, 0x00,
        0x5A, 0x3C, 0x5A, 0x3C, 0xBD, 0x7E, 0xB5, 0x7E, 0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C,
        0x5A, 0x3C, 0xDB, 0x3C, 0x3C, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x3C, 0xFF, 0xDB, 0x3C, 0x5A, 0x3C,
    },
    {
        0x0C, 0x00, 0xF3, 0x0C, 0x0C, 0xFF, 0xBF, 0xFF, 0xFF, 0xFF, 0x0C, 0xFF, 0xF3, 0x0C, 0x0C, 0x00,
        0x5A, 0x3C, 0x4A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0xBD, 0x7E, 0xBD, 0x7E, 0x5A, 0x3C, 0x5A, 0x3C,
        0x5A, 0x3C, 0xCB, 0x3C, 0x1C, 0xFF, 0xBF, 0xFF, 0xFF, 0xFF, 0x3C, 0xFF, 0xDB, 0x3C, 0x5A, 0x3C,
    },
    {
        0x03, 0x00, 0xFC, 0x03, 0x03, 0xFF, 0xFF, 0xFF, 0xFE, 0xFF, 0x03, 0xFF, 0xFC, 0x03, 0x03, 0x00,
        0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0x5A, 0x3C, 0xBD, 0x7E, 0xB5, 0x7E,
        0x5B, 0x3C, 0xD8, 0x3F, 0x3F, 0xFF, 0xFF, 0xFF, 0xFE, 0xFF, 0x3F, 0xFF, 0xBC, 0x7F, 0xB5, 0x7E,
    },
};

#define SL_ANIM_STEP  6    // game frames per animation frame
#define SL_GLINT_STEP 16   // game frames between reflection sparkles

static u8 sl_anim_div;
static u8 sl_anim_frame;
static u8 sl_glint_div;
static u8 sl_glint_at;

static u8 beam_bit(const u8 *b, u16 c) {
    return (u8)(b[(u8)(c >> 3)] & (u8)(1u << (u8)(c & 7)));
}

// A reflector the light actually reaches: a beam cell on any side.
static u8 fixture_in_beam(u8 i) {
    u8 x = sl_x[i], y = sl_y[i];
    u16 c = (u16)((u16)y * SL_MAP_W + x);
    return (x > 0 && beam_bit(sl_beam_h, (u16)(c - 1)))
        || (x < SL_MAP_W - 1 && beam_bit(sl_beam_h, (u16)(c + 1)))
        || (y > 0 && beam_bit(sl_beam_v, (u16)(c - SL_MAP_W)))
        || (y < SL_MAP_H - 1 && beam_bit(sl_beam_v, (u16)(c + SL_MAP_W)));
}

// Laser impact (#185): follow fixture i's beams outward. Where one dies on
// terrain (a wall, pillar, crystal or the map edge) instead of inside
// another fixture, flash an impact spark on its last lit cell, nudged half
// a cell toward whatever stopped it. Walking back along an incoming beam
// always ends in the fixture that threw it, so only true wall hits flare.
// Stateless: at most four walks of under SL_MAP_W cells, no WRAM.
static u8 beam_flare(u8 i) {
    u8 d;
    for (d = 0; d < 4; ++d) {
        const u8 *b = (d & 1) ? sl_beam_h : sl_beam_v;
        i8 dx = (d == 1) ? 1 : (d == 3) ? -1 : 0;
        i8 dy = (d == 2) ? 1 : (d == 0) ? -1 : 0;
        u8 x = sl_x[i], y = sl_y[i], nx, ny, lit = 0;
        for (;;) {
            nx = (u8)(x + dx);
            ny = (u8)(y + dy);
            if (nx >= SL_MAP_W || ny >= SL_MAP_H) break;
            if (!beam_bit(b, (u16)((u16)ny * SL_MAP_W + nx))) break;
            x = nx;
            y = ny;
            lit = 1;
        }
        if (!lit) continue;
        if (nx < SL_MAP_W && ny < SL_MAP_H
            && beam_bit(sl_fixbits, (u16)((u16)ny * SL_MAP_W + nx)))
            continue;
        fx_spawn(SPR_FX_IMPACT, 0, (i16)(((i16)x << 3) + dx * 4),
            (i16)(((i16)y << 3) + dy * 4), 5);
        return 1;
    }
    return 0;
}

// Per-frame, and deliberately cheap: three 16-byte tile uploads every sixth
// frame, one more three frames later, and one short-lived spark sprite at a
// time. No map cells are rewritten, so beam logic and the trace are
// untouched. The tiles live in VRAM bank 1 (see sun_lattice.c).
void sun_lattice_animate(void) BANKED {
    u8 n;
    if (++sl_anim_div == SL_ANIM_STEP) {
        sl_anim_div = 0;
        sl_anim_frame = (u8)((sl_anim_frame + 1) & 3);
        VBK_REG = 1;
        set_bkg_data(SUN_LATTICE_TILE + 4, 3, sl_beam_anim[sl_anim_frame]);
        VBK_REG = 0;
    } else if (sl_anim_div == SL_ANIM_STEP / 2) {
        VBK_REG = 1;
        set_bkg_data(SUN_LATTICE_TILE + 1, 1, sl_vane_anim[sl_anim_frame]);
        VBK_REG = 0;
    }
    if (++sl_glint_div < SL_GLINT_STEP) return;
    sl_glint_div = 0;
    if (sl_glint_at >= sl_n) sl_glint_at = 0;
    // On odd beam frames the next fixture in turn may throw an impact
    // spark where its beam hits a wall (#185); otherwise, and when it has
    // none, a mirror glints as before. The cursor moves on either way: with
    // no mirror lit, the loop below wraps it back to where it started.
    if ((sl_anim_frame & 1) && sl_n) {
        n = beam_flare(sl_glint_at);
        if (++sl_glint_at >= sl_n) sl_glint_at = 0;
        if (n) return;
    }
    // Glint on the next mirror or wedge the light is bouncing off.
    for (n = 0; n < sl_n; ++n) {
        u8 i = sl_glint_at;
        u8 k = sl_kind[i];
        if (++sl_glint_at >= sl_n) sl_glint_at = 0;
        if ((k == SLK_VANE || k == SLK_FIXED || k == SLK_BIFROST)
            && fixture_in_beam(i)) {
            fx_spawn(SPR_FX_IMPACT, 0, (i16)((u16)sl_x[i] << 3),
                (i16)((u16)sl_y[i] << 3), 5);
            return;
        }
    }
}
