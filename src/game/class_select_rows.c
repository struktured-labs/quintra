#pragma bank 43
// Class select's ROLE, A, B and TRAIT rows and prompt row, and Solmar's rows
// (#1302). Moved out of class_select.c: bank 3 holds combat and has no room
// for a sixth hero. Banks 1-31 are full; new files live in bank 32 and up.
#include <gb/gb.h>
#include <gbdk/console.h>
#include "core/types.h"
#include "game/class_select.h"
#include "game/solmar.h"
#include "render/crown_tiles.h"
#include "render/text.h"
#include "content.h"

BANKREF(class_select_draw_rows)

// Selection copy is deliberately player language, not content-table jargon.
// Each complete prefixed line fits the physical 20-column LCD.
static const char *const role_tips[N_CLASSES] = {
    "BLADE FIGHTER", "ARMORED TANK", "RANGED HUNTER",
    "MAGIC CASTER", "FAST STRIKER",
};

static const char *const primary_tips[N_CLASSES] = {
    "STAB SLASH DASH", "HEAVY TAIL STRIKE", "RETURNING FEATHER",
    "PIERCING BUBBLE", "FAST STINGER",
};

static const char *const signature_tips[N_CLASSES] = {
    "HOMING FIRE + WARD", "THUNDER + SHIELD", "HEX + SHADOW VEIL",
    "STEER ICE + CURE", "BRAMBLE + MIRROR",
};

static const char *const trait_tips[N_CLASSES] = {
    "FAST MOVEMENT", "HEALTH REGEN", "CROSSES HOLES",
    "FAST MP REGEN", "ELEMENT POWER",
};
static void stat(const char *label, u8 v) {
    text_write(label);
    text_u16((u16)v);
}

// Same text and order as before for the five heroes; the redraw sits close
// to a frame edge (see cs_immune_text), so the heroes' rows add nothing.
void class_select_draw_rows(void) BANKED {
    u8 sol = class_select_cursor == SOLMAR_CURSOR;
    // Solmar's A and TRAIT rows are his attack hero's, his B row his magic
    // hero's.
    u8 ka = sol ? solmar_pick_atk : class_select_cursor;
    u8 kb = sol ? solmar_pick_mag : class_select_cursor;
    if (solmar_visible) {
        gotoxy(2, SOLMAR_ROW);
        text_write(sol ? "> SOLMAR" : "  SOLMAR");
        // His win count, as the heroes' (class_select_draw_crowns); the
        // row's colours are palette_vblank.c's cs_row_solmar_*.
        if (class_select_hero_wins[SOLMAR_TROPHY]) {
            gotoxy(CS_COUNT_COL, SOLMAR_ROW);
            text_u16((u16)class_select_hero_wins[SOLMAR_TROPHY]);
        }
    }
    gotoxy(0, 9);  text_write("ROLE  ");
    text_write(sol ? "ANY HERO KIT" : role_tips[class_select_cursor]);
    gotoxy(0, 10); text_write("A ");
    text_write(primary_tips[ka]);
    gotoxy(0, 11); text_write("B ");
    text_write(signature_tips[kb]);
    gotoxy(0, 12); text_write("TRAIT ");
    text_write(trait_tips[ka]);
    if (sol) {
        gotoxy(0, 14);
        stat("HP", SOLMAR_HP); stat(" MP", SOLMAR_MP); stat(" AT", SOLMAR_ATK);
        stat(" DF", SOLMAR_DEF); stat(" SP", SOLMAR_SPD);
        class_select_name_len = 6;   // SOLMAR
    }
    gotoxy(1, 17);
    text_write(sol && solmar_focus ? "LR HERO    A NEXT" : "A CHOOSE   B BACK");
}
