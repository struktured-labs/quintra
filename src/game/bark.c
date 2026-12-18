#pragma bank 39
// Lore A6 (lane 14): wayfarer and resident proximity barks. Walking near a
// speaker shows one line of its own lore in a strip under the HUD for two
// seconds without pausing play; A still opens the full conversation.
//
// The strip is window row 1. The HUD stays window row 0; raising WY from
// 136 to 128 shows both (the HUD rises 8 px for the bark). Room VRAM holds
// no font, so the text uses the HUD's own letter tiles (BGT_AREA_*, HUD
// status letters). They cover A-I K-P R-X: lines never use J Q Y Z
// (scripts/test_lore_copy.py checks every line against this set).
//
// One WRAM byte (WRAM sits at the stack floor): bark_state is 0 armed,
// 1 spent, or 0x80 | a 7-bit sys_time/8 stamp while the strip shows. A
// stamp, not a countdown, because every speaker in the room calls in.

#include <gb/gb.h>

#include "core/types.h"
#include "game/bark.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define BARK_UNITS  15      // x 8 frames = 2 s
#define BARK_ARMED  0
#define BARK_SPENT  1
#define BARK_REACH  40
#define BARK_WY     128
#define HUD_WY      136
#define BARK_PAL    7

u8 bark_state;

// Wayfarer topics 0..15 (dialog.c wayfarer_lore, verbatim lines).
static const char *const bark_wayfarer[WAYFARER_TOPICS] = {
    "HE GUARDED THE ROAD",  "ROOTS REMEMBER FIVE", "EMBER FED THE OATH",
    "ICE HOLDS A NAME",     "OLD WATER ENDURES",   "SHADOW IS A DOOR",
    "GOLD RECALLS FIRE",    "THE FIVE STILL OWE",  "SPEAK NAMES ALOUD",
    "THIS ARCH IS AWAKE",   "ANOTHER BURNS BLUE",  "DESCEND TO CROSS",
    "ONE VAULT PER WILD",   "ANOTHER ARCH WAITS",  "I STILL SING TO IT",
    "I WAS LEFT BEHIND",    "START A DROPS LURE",
};

static u8 bark_glyph(char c) {
    switch (c) {
        case 'A': return BGT_AREA_A; case 'B': return HUD_STATUS_B;
        case 'C': return HUD_STATUS_C; case 'D': return BGT_AREA_D;
        case 'E': return BGT_AREA_E; case 'F': return BGT_AREA_F;
        case 'G': return BGT_AREA_G; case 'H': return BGT_AREA_H;
        case 'I': return BGT_AREA_I; case 'K': return BGT_AREA_K;
        case 'L': return BGT_AREA_L; case 'M': return BGT_AREA_M;
        case 'N': return BGT_AREA_N; case 'O': return BGT_AREA_O;
        case 'P': return BGT_AREA_P; case 'R': return BGT_AREA_R;
        case 'S': return HUD_STATUS_S; case 'T': return BGT_AREA_T;
        case 'U': return HUD_STATUS_U; case 'V': return BGT_AREA_V;
        case 'W': return BGT_AREA_W; case 'X': return HUD_STATUS_X;
        default: return HUD_BLANK;
    }
}

static const char *bark_resident(u8 kind) {
    switch (kind) {
        case PICKUP_VILLAGER:     return "FIVE SPARKS PASS ON";
        case PICKUP_SMITH:        return "FANG ONCE CUT STONE";
        case PICKUP_APOTHECARY:   return "FIN TAUGHT WATER";
        case PICKUP_CARTOGRAPHER: return "ROADS SHIFT PER RUN";
        case PICKUP_WAYKEEPER:    return "THE NEXT RIFT WAITS";
        case PICKUP_LOREKEEPER:   return "FANG SCALE WING FIN";
        case PICKUP_BELLKEEPER:   return "BELLS NAME THE LOST";
        default:                  return 0;   // merchant: talks on A
    }
}

static const char *bark_line(entity_t *e) {
    u8 kind = e->ai_data[0];
    // #1533: the streets' townsfolk share the Bellkeeper's kind and talk
    // only on A; the arrival Bellkeeper is topic 0.
    if (kind == PICKUP_BELLKEEPER && e->ai_data[1]) return 0;
    if (kind != PICKUP_WAYFARER) return bark_resident(kind);
    {
        u8 topic = e->ai_data[1] < WAYFARER_TOPICS ? e->ai_data[1] : 12;
        if (topic == 13 && run_state.world_screen
                == run_state_riftwild_gate_screen())
            return "A WARDEN HOLDS IT";
        if (topic == 14 && (run_state.riftwild_flags & 0x20))
            return "THEN HE SAVED IT";
        return bark_wayfarer[topic];
    }
}

static void bark_draw(const char *s) {
    u8 row[20];
    u8 attr[20];
    u8 i;
    for (i = 0; i < 20; ++i) { row[i] = HUD_BLANK; attr[i] = BARK_PAL; }
    for (i = 1; *s && i < 20; ++i) row[i] = bark_glyph(*s++);
    VBK_REG = 0; set_win_tiles(0, 1, 20, 1, row);
    VBK_REG = 1; set_win_tiles(0, 1, 20, 1, attr);
    VBK_REG = 0;
}

// Called every frame by each speaking pickup (pickup_update).
void bark_update(entity_t *e) BANKED {
    u8 now = (u8)((u8)(sys_time >> 3) & 0x7F);
    if (bark_state & 0x80) {
        if ((u8)((u8)(now - bark_state) & 0x7F) >= BARK_UNITS) {
            WY_REG = HUD_WY;
            bark_state = BARK_SPENT;
        }
        return;
    }
    if (bark_state == BARK_SPENT) return;
    if (run_state_is_boss_room()) return;
    // #1011: a Riftwild arrival card holds the strip for its beat. Stay
    // armed; the bark speaks once the card lowers, if still in reach.
    if (run_state.world_mode && room_district_label_ticks) return;
    {
        i16 dx = (i16)e->x - (i16)player.x;
        i16 dy = (i16)e->y - (i16)player.y;
        const char *s;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if (dx > BARK_REACH || dy > BARK_REACH) return;
        s = bark_line(e);
        if (!s) return;
        bark_draw(s);
        bark_state = (u8)(0x80 | now);
        WY_REG = BARK_WY;
    }
}

// Room setup (hud_init) puts the HUD back and re-arms one bark per room.
void bark_reset(void) BANKED {
    bark_state = BARK_ARMED;
}

// A door step (room.c) keeps the HUD window; only a full room setup runs
// hud_init. The strip's expiry lives in bark_update, which runs only while a
// speaker is updated, so leaving the speaker's room inside the 2 s left the
// strip up for good (QA: Void court, 6,000+ frames across three rooms) and
// no later room re-armed its bark. Put the HUD back and re-arm. A spent
// bark stays spent, as before; a rush card never shows across a door (it
// pauses the room).
//
// #1011: a Riftwild arrival card shares the strip. Its timer is zeroed when
// the next room is built (procgen, dens, caves), so lower the window on
// every step; the destination's own card is drawn after this.
void bark_room_change(void) BANKED {
    WY_REG = HUD_WY;
    if (bark_state & 0x80) bark_state = BARK_ARMED;
}

// #1011: the Riftwild arrival card, pinned to the screen. A panning field
// moved the world-space card (tiles_area.c) with the camera inside its
// two-second beat ("IFTWILD"); the window never scrolls. Same letters and
// columns as the BG card. room.c lowers the strip when the beat ends, and
// bark_room_change on any step.
void bark_area_card(u8 hollow) BANKED {
    static const u8 riftwild[8] = {
        BGT_AREA_R, BGT_AREA_I, BGT_AREA_F, BGT_AREA_T,
        BGT_AREA_W, BGT_AREA_I, BGT_AREA_L, BGT_AREA_D
    };
    static const u8 hollow_word[6] = {
        BGT_AREA_H, BGT_AREA_O, BGT_AREA_L,
        BGT_AREA_L, BGT_AREA_O, BGT_AREA_W
    };
    u8 row[20];
    u8 attr[20];
    u8 i;
    for (i = 0; i < 20; ++i) { row[i] = HUD_BLANK; attr[i] = BGPAL_DOOR; }
    if (hollow) for (i = 0; i < 6; ++i) row[7 + i] = hollow_word[i];
    else for (i = 0; i < 8; ++i) row[6 + i] = riftwild[i];
    VBK_REG = 0; set_win_tiles(0, 1, 20, 1, row);
    VBK_REG = 1; set_win_tiles(0, 1, 20, 1, attr);
    VBK_REG = 0;
    WY_REG = BARK_WY;
}
