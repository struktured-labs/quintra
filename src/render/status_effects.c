#pragma bank 41
// Bank 41 since #1293 (bank 33, then 42, fell under the floor); was bank 16 before #316.
//
// Status icons (#1293): one cute 2bpp 8x8 icon per condition, in OBJ VRAM
// bank 1 (kinds 1..14 at 224..237, Seal at 255; 238 is the Antidote,
// 239..254 other art). Tired sits at tile 255 of OBJ bank 0. Tile 255 was
// empty in both banks in every one of the 230 stage-state checkpoints
// (entry, court, sanctuary, live boss, Riftwild, village; #1293), and this
// runs on each room entry after the stage loaders. Each icon has its own fixed OBJ palette
// (0, 3, 4, 5 or 7: the ones an ordinary room never swaps). The hero wears
// the icon of its condition as a badge over the head (status_badge_update);
// an enemy's condition still pops the same icon as a short particle.
// Art: gpt-image-2.6-sunburst through sprite-eval, hand-finished where the
// 8x8 winner did not read (see each entry); tables made by
// quintra-artifacts/status-fx/gen_icons.py.
#include <gb/gb.h>
#include <gb/cgb.h>
#include "game/briar_minis.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/status.h"
#include "game/tool_fx.h"

#define STATUS_ICON_COUNT 16      // kinds 1..15, then Tired
#define STATUS_ICON_TIRED 16
#define SPR_STATUS_ICON_SEAL  255   // OBJ VRAM bank 1
#define SPR_STATUS_ICON_TIRED 255   // OBJ VRAM bank 0

static const u8 status_icons[STATUS_ICON_COUNT][16] = {
    /* poison (hand-drawn after sprite-eval candidates (bubbles)) */
    /*   ....222. */
    /*   ...21112 */
    /*   ...21112 */
    /*   .222.222 */
    /*   21112... */
    /*   21112... */
    /*   21112... */
    /*   .222.... */
    { 0x00,0x0E,0x0E,0x11,0x0E,0x11,0x00,0x77,0x70,0x88,0x70,0x88,0x70,0x88,0x00,0x70 },
    /* burn (sprite-eval winner A) */
    /*   ........ */
    /*   2222.... */
    /*   23322222 */
    /*   23332232 */
    /*   23332232 */
    /*   22133322 */
    /*   .223322. */
    /*   ..2222.. */
    { 0x00,0x00,0x00,0xF0,0x60,0xFF,0x72,0xFF,0x72,0xFF,0x3C,0xDF,0x18,0x7E,0x00,0x3C },
    /* slow (hand-drawn snail (sprite-eval winner J was a blob)) */
    /*   ....222. */
    /*   ...23332 */
    /*   ...23232 */
    /*   2..23332 */
    /*   22.2222. */
    /*   21111112 */
    /*   .222222. */
    /*   ........ */
    { 0x00,0x0E,0x0E,0x1F,0x0A,0x1F,0x0E,0x9F,0x00,0xDE,0x7E,0x81,0x00,0x7E,0x00,0x00 },
    /* stun (hand-drawn three dizzy stars (winner K did not read)) */
    /*   ........ */
    /*   .1....1. */
    /*   131..131 */
    /*   .1....1. */
    /*   ...1.... */
    /*   ..131... */
    /*   ...1.... */
    /*   ........ */
    { 0x00,0x00,0x42,0x00,0xE7,0x42,0x42,0x00,0x10,0x00,0x38,0x10,0x10,0x00,0x00,0x00 },
    /* blind (sprite-eval candidate B (gated on readability vs the floor)) */
    /*   ..2222.. */
    /*   .233332. */
    /*   23333332 */
    /*   23333332 */
    /*   23222232 */
    /*   23333332 */
    /*   .233332. */
    /*   ..2222.. */
    { 0x00,0x3C,0x3C,0x7E,0x7E,0xFF,0x7E,0xFF,0x42,0xFF,0x7E,0xFF,0x3C,0x7E,0x00,0x3C },
    /* confusion (sprite-eval winner C) */
    /*   ...222.. */
    /*   ..23332. */
    /*   .2332232 */
    /*   .2323232 */
    /*   .2322232 */
    /*   .232332. */
    /*   ..2322.. */
    /*   ...2.... */
    { 0x00,0x1C,0x1C,0x3E,0x32,0x7F,0x2A,0x7F,0x22,0x7F,0x2C,0x7E,0x10,0x3C,0x00,0x10 },
    /* mute (hand-drawn zipped-mouth face after candidate r1C) */
    /*   ..2222.. */
    /*   .211112. */
    /*   21211212 */
    /*   21111112 */
    /*   22323222 */
    /*   21111112 */
    /*   .211112. */
    /*   ..2222.. */
    { 0x00,0x3C,0x3C,0x42,0x5A,0xA5,0x7E,0x81,0x28,0xFF,0x7E,0x81,0x3C,0x42,0x00,0x3C },
    /* brittle (sprite-eval candidate r1-E (gated on anchor mass only)) */
    /*   ...22... */
    /*   .22332.. */
    /*   2333322. */
    /*   23322332 */
    /*   23323332 */
    /*   2333232. */
    /*   2332132. */
    /*   .22.22.. */
    { 0x00,0x18,0x18,0x7C,0x78,0xFE,0x66,0xFF,0x6E,0xFF,0x74,0xFE,0x6C,0xF6,0x00,0x6C },
    /* bleed (sprite-eval winner J) */
    /*   ...232.. */
    /*   ...232.. */
    /*   ..23332. */
    /*   ..23332. */
    /*   .2333332 */
    /*   .2333332 */
    /*   ..23332. */
    /*   ...232.. */
    { 0x08,0x1C,0x08,0x1C,0x1C,0x3E,0x1C,0x3E,0x3E,0x7F,0x3E,0x7F,0x1C,0x3E,0x08,0x1C },
    /* curse (hand-drawn skull (no candidate read)) */
    /*   .222222. */
    /*   21111112 */
    /*   21211212 */
    /*   21211212 */
    /*   21111112 */
    /*   .211112. */
    /*   .212212. */
    /*   ..2222.. */
    { 0x00,0x7E,0x7E,0x81,0x5A,0xA5,0x5A,0xA5,0x7E,0x81,0x3C,0x42,0x24,0x5A,0x00,0x3C },
    /* regen (hand-drawn plus (winner I did not read)) */
    /*   ..2222.. */
    /*   ..2112.. */
    /*   22211222 */
    /*   21111112 */
    /*   21111112 */
    /*   22211222 */
    /*   ..2112.. */
    /*   ..2222.. */
    { 0x00,0x3C,0x18,0x24,0x18,0xE7,0x7E,0x81,0x7E,0x81,0x18,0xE7,0x18,0x24,0x00,0x3C },
    /* haste (sprite-eval candidate C (gated on anchor mass only)) */
    /*   .2332... */
    /*   .21132.. */
    /*   ..21112. */
    /*   ...2112. */
    /*   ...21112 */
    /*   ..21112. */
    /*   .21112.. */
    /*   .2112... */
    { 0x30,0x78,0x38,0x4C,0x1C,0x22,0x0C,0x12,0x0E,0x11,0x1C,0x22,0x38,0x44,0x30,0x48 },
    /* inversion (hand-drawn swap arrows (winner K did not read)) */
    /*   ..2..... */
    /*   .2322222 */
    /*   23333332 */
    /*   .2322222 */
    /*   2222232. */
    /*   23333332 */
    /*   2222232. */
    /*   .....2.. */
    { 0x00,0x20,0x20,0x7F,0x7E,0xFF,0x20,0x7F,0x04,0xFE,0x7E,0xFF,0x04,0xFE,0x00,0x04 },
    /* disarm (hand-drawn sword with a red X (winner D read as a gem)) */
    /*   1..22..1 */
    /*   .123321. */
    /*   ..1331.. */
    /*   ..2112.. */
    /*   ..2112.. */
    /*   .213312. */
    /*   .123321. */
    /*   1..22..1 */
    { 0x81,0x18,0x5A,0x3C,0x3C,0x18,0x18,0x24,0x18,0x24,0x3C,0x5A,0x5A,0x3C,0x81,0x18 },
    /* seal (hand-tidied padlock after sprite-eval winner J) */
    /*   ........ */
    /*   ..2222.. */
    /*   .2.22.2. */
    /*   .2....2. */
    /*   22222222 */
    /*   23333332 */
    /*   23322332 */
    /*   22222222 */
    { 0x00,0x00,0x00,0x3C,0x00,0x5A,0x00,0x42,0x00,0xFF,0x7E,0xFF,0x66,0xFF,0x00,0xFF },
    /* tired (sprite-eval candidate r1-G, its Z hand-straightened) */
    /*   ..2222.. */
    /*   .233332. */
    /*   23222232 */
    /*   23332332 */
    /*   23323332 */
    /*   23222232 */
    /*   .233332. */
    /*   ..2222.. */
    { 0x00,0x3C,0x3C,0x7E,0x42,0xFF,0x76,0xFF,0x6E,0xFF,0x42,0xFF,0x3C,0x7E,0x00,0x3C },
};
static const u8 status_icon_pal[STATUS_ICON_COUNT] = { 7, 4, 5, 5, 0, 3, 0, 3, 4, 0, 7, 5, 3, 4, 5, 3 };

// Antidote vial: amber cork, glass neck, round green body with an amber
// cross (GPT Image 2.6 Sunburst reference, hand-quantized to 8x8, OBJ pal 7).
static const u8 antidote_icon[16] = {
    0x3C,0x3C,0x18,0x3C,0x00,0x18,0x3C,0x42,
    0x7E,0x99,0x7E,0xBD,0x7E,0x99,0x00,0x7E,
};

static u8 icon_bank(u8 icon) { return icon == STATUS_ICON_TIRED ? 0 : 8; }

static u8 icon_tile(u8 icon) {
    if (icon == QSTATUS_SEAL) return SPR_STATUS_ICON_SEAL;
    if (icon == STATUS_ICON_TIRED) return SPR_STATUS_ICON_TIRED;
    return (u8)(223 + icon);
}

void status_effects_load(void) BANKED {
    u8 i;
    VBK_REG = 1;
    for (i = 1; i < STATUS_ICON_TIRED; ++i)
        set_sprite_data(icon_tile(i), 1, status_icons[i - 1]);
    set_sprite_data(238, 1, antidote_icon); /* SPR_ITEM_ANTIDOTE */
    VBK_REG = 0;
    set_sprite_data(SPR_STATUS_ICON_TIRED, 1, status_icons[STATUS_ICON_TIRED - 1]);
}

// A short particle of the condition's icon (enemies, and the moment a
// condition lands on the hero). The caller's palette is ignored: each icon
// is drawn in its own palette.
void status_effect(u8 kind, u8 palette, i16 x, i16 y) BANKED {
    u8 i, free = 0, count = 0;
    (void)palette;
    if (!kind || kind >= QSTATUS_COUNT) return;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (!(entities[i].flags & EF_ACTIVE)) free++;
        // A B tool's element spark (#2059) and a mini Briar's bead (#2061)
        // are bank-1 art too, not icons.
        else if (entities[i].type == ENT_FX && (entities[i].palette & 8)
                 && entities[i].ai_data[5] != TOOL_FX_TAG
                 && (entities[i].sprite_tile & 0xFE) != SPR_BRIAR_BEAD) count++;
    }
    if (free <= 6 || count >= 3) return;
    i = fx_spawn(icon_tile(kind), status_icon_pal[kind - 1] | 8, x, y - 8, 12);
    if (i != 0xFF) {
        entities[i].ai_data[6] = PROJ_AUX_BEAM_TRAIL;
        entities[i].vy = (kind == QSTATUS_BLEED) ? 1
            : (kind == QSTATUS_POISON || kind == QSTATUS_BURN || kind == QSTATUS_REGEN) ? -1 : 0;
        entities[i].vx = kind == QSTATUS_HASTE ? -1 : 0;
    }
}

// Once a beat while the hero has a condition or is Tired (status_tick).
// Keeps one badge FX alive over the hero, showing the slot condition; with
// Tired as well the two alternate every ~1 s, and Tired alone shows Zz. No
// WRAM: the badge is found by its aux marker. When neither is left
// status_tick stops calling, and the badge's 12-frame life runs out.
void status_badge_update(void) BANKED {
    u8 icon = player_status_kind;
    u8 i, found = 0xFF, free = 0;
    if (icon >= QSTATUS_COUNT) icon = QSTATUS_NONE;
    if (STATUS_PLAYER_TIRED() && (icon == QSTATUS_NONE || (status_clock & 64)))
        icon = STATUS_ICON_TIRED;
    if (icon == QSTATUS_NONE) return;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (entities[i].type == ENT_FX
            && entities[i].ai_data[6] == PROJ_AUX_STATUS_BADGE
            && (entities[i].flags & EF_ACTIVE)) { found = i; break; }
    }
    if (found == 0xFF) {
        for (i = 0; i < MAX_ENTITIES; ++i)
            if (!(entities[i].flags & EF_ACTIVE)) free++;
        if (free <= 4) return;            // a crowded room keeps its slots
        found = fx_spawn(icon_tile(icon), 8, (i16)player.x + 4,
            (i16)player.y - 10, 12);
        if (found == 0xFF) return;
        entities[found].ai_data[6] = PROJ_AUX_STATUS_BADGE;
    }
    entities[found].sprite_tile = icon_tile(icon);
    entities[found].palette = (u8)(status_icon_pal[icon - 1] | icon_bank(icon));
    entities[found].state_timer = 12;
}
