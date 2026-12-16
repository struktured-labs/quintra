#pragma bank 39
// Lane 14 lore text that runs outside the nearly-full screen banks.
// Lore A1: each vessel's spirit epithet (class select row 8, class accent)
// and vow (row 15, lavender). Both are the title's own couplets.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/class_select.h"
#include "game/lore_text.h"
#include "game/boss_rush.h"
#include "game/dialog.h"
#include "game/run_state.h"
#include "audio/boss_voice.h"
#include "game/attract.h"
#include "game/vignette.h"
#include "render/text.h"

BANKREF(class_select_draw_lore)

// Lore A3: the Colossus title card text (dialog.c draws the frame).
// Names are lane 15's finals; the lines are lane 14's Colossus codex copy.
static const char *const boss_card_name[9] = {
    "HARKSTONE", "STORM SERPENT", "CINDER REX", "RIMEWEAVER", "BOGHEART",
    "DUSKHARROW", "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER",
};
static const char *const boss_card_lines[9][3] = {
    { "IT HEARS YOUR NAME", "STONE THAT LISTENS", "IT HEARD THE TEAR" },
    { "COIL OF THE ROOTS",  "ROOTS FED IT RAIN",  "NOW IT EATS STORMS" },
    { "THE KILN KING",      "THE KILN WOKE IT",   "ASH KEEPS THE OATH" },
    { "IT BINDS THE THAW",  "IT SPINS THE COLD",  "INTO SILVER WEBS" },
    { "THE DROWNED PULSE",  "A HEART SANK HERE",  "STILL IT BEATS" },
    { "SCYTHE AT THE GATE", "ITS SCYTHE KEEPS",   "NONE PASS TWICE" },
    { "NOON WITHOUT END",   "GOLD THAT RECALLS",  "THE FIRST FIRE" },
    { "THREE MOUTHS BLEED", "THE MOON BLEEDS",    "INTO THREE MOUTHS" },
    { "LORD OF THE VOID",   "IT EATS NAMES",      "THEN THE ROADS" },
};

// dialog.c's line writer: ^n sets the accent palette for what follows.
static void boss_card_line(u8 row, const char *text) {
    u8 col = 1;
    u8 accent = 0;
    gotoxy(col, row);
    while (*text && col < 20) {
        if (*text == '^' && text[1] >= '0' && text[1] <= '4') {
            accent = (u8)(text[1] - '0');
            text += 2;
        } else {
            text_putc(*text++);
            VBK_REG = 1;
            set_tiles(col++, row, 1, 1, (u8 *)0x9800, &accent);
            VBK_REG = 0;
        }
    }
}

// part 0: the title (at the dialog's cursor); part 1: the card body.
void boss_card_draw(u8 stage, u8 part) BANKED {
    if (stage > 8) stage = 8;
    if (!part) {
        text_write(boss_card_name[stage]);
        return;
    }
    boss_card_line(5, "^4COLOSSUS");
    boss_card_line(7, boss_card_lines[stage][0]);
    boss_card_line(9, boss_card_lines[stage][1]);
    boss_card_line(11, boss_card_lines[stage][2]);
    boss_card_line(16, "^3A/B/START^0 FACE IT");
}

// The hero reached a Colossus door: its call, then (dungeons, not Boss
// Rush) the title card. Returns 1 so the room opens SCREEN_DIALOG. Like
// the stage vignettes, the card honours cutscenes-off and attract_mute
// (set every frame by the PyBoy harness; test_colossus_card_barks.py
// opts back in).
u8 boss_door(u8 stage) BANKED {
    boss_voice(stage, BOSS_VOICE_DOOR);
    if (rush_active || attract_mute || run_state.world_mode || stage >= 9)
        return 0;
    if (vignette_cutscenes_off()) return 0;
    dialog_arm_boss(stage);
    return 1;
}

static const char *const cs_epithets[6] = {
    "FANG OF FLAME", "SCALE OF STONE", "WING OF SHADOW",
    "FIN OF TIDE", "STING OF BLOOM", "SPARK OF DAWN",
};

static const char *const cs_vows[6] = {
    "FANG GUARDS FLAME", "SCALE HOLDS STONE", "WING READS SHADOW",
    "FIN REMEMBERS TIDE", "STING DEFIES ROT", "SPARK WAKES DAWN",
};

void class_select_draw_lore(void) BANKED {
    u8 c = class_select_cursor < 6 ? class_select_cursor : 0;   // 5: Solmar
    gotoxy(1, 8);  text_write(cs_epithets[c]);
    gotoxy(1, 15); text_write(cs_vows[c]);
}
