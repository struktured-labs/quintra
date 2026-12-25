#pragma bank 42   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Studio splash at power-on (#1277): "struktured labs" for about two
// seconds, faded in and out, before the lore intro. A or B skips it; START
// skips to the title (intro.c), as it does in the lore intro.
// A bass drop plays under it (#1762, audio/splash_sting.c), landing when the
// logo reaches full brightness; every way out silences it.
//
// intro.c runs it as a phase of the power-on intro, after the boot settle
// frames, so a muted harness or CUTSCENES OFF (which leave the intro at the
// settle check) never see it, and WATCH INTRO and attract replays (which are
// not the power-on intro) never show it.
//
// The frame counter borrows SCRATCH_VICTORY (spawn_reach.h): the victory
// screen cannot run before the title. It reads 1..SPLASH_FRAMES while the
// splash is up and SPLASH_DONE after, which the headless tests watch.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/splash_sting.h"
#include "core/types.h"
#include "game/splash.h"
#include "game/splash_wordmark_gen.h"
#include "game/spawn_reach.h"
#include "render/obj_band.h"
#include "render/palette.h"
#include "render/text.h"

#define splash_t (SCRATCH_VICTORY[0])

#define SPLASH_FADE   16u        // frames per fade, four 4-frame steps

// Midnight ground, blue shadows, cyan accents and ice lettering.
// The wordmark (splash_wordmark_gen.c) draws with indices 1..3 of this.
static const u16 splash_full[4] = {
    BGR555( 1,  2,  5),
    BGR555( 5, 11, 23),
    BGR555(6, 26, 31),
    BGR555(29, 30, 31),
};

// Palette at brightness k/4 of the full one (k = 0..4).
static void splash_level(u8 k) {
    u16 pal[4];
    u8 i;
    for (i = 0; i < 4; ++i) {
        u16 c = splash_full[i];
        u8 r = (u8)(c & 0x1F), g = (u8)((c >> 5) & 0x1F), b = (u8)((c >> 10) & 0x1F);
        r = (u8)((u8)(r * k) >> 2);
        g = (u8)((u8)(g * k) >> 2);
        b = (u8)((u8)(b * k) >> 2);
        pal[i] = BGR555(r, g, b);
    }
    palette_bg_load(0, pal);
}

void splash_begin(void) BANKED {
    DISPLAY_OFF;
    HIDE_WIN;
    OBJ_HIDE();
    SCX_REG = 0;
    SCY_REG = 0;
    // The wordmark (#1286): tile 0 is the blank ground.
    // splash_t and the timing do not depend on what is drawn here.
    VBK_REG = 0;
    set_bkg_data(0, SPLASH_WM_TILES, splash_wm_tiles);
    fill_bkg_rect(0, 0, 32, 32, 0);
    set_bkg_tiles(SPLASH_WM_X, SPLASH_WM_Y, SPLASH_WM_W, SPLASH_WM_H, splash_wm_map);
    palette_bg_fill_attrs(0);               // palette 0, tile bank 0
    text_glyph_have = 0;                    // the font's glyph cache is gone
    splash_level(0);
    splash_t = 1;
    SHOW_BKG;
    DISPLAY_ON;
}

u8 splash_step(u8 pressed) BANKED {
    u8 t = splash_t;
    if ((pressed & (J_A | J_B)) || t >= SPLASH_FRAMES) {
        splash_t = SPLASH_DONE;
        splash_sting(0);
        return 1;
    }
    splash_sting(t);
    if (t < SPLASH_FADE) splash_level((u8)(t >> 2));
    else if (t == SPLASH_FADE) splash_level(4);
    else if (t >= (u8)(SPLASH_FRAMES - SPLASH_FADE))
        splash_level((u8)((u8)(SPLASH_FRAMES - 1u - t) >> 2));
    splash_t = (u8)(t + 1);
    return 0;
}
