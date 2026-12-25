#pragma bank 43
// Class select's kit copy: ROLE, A, B, PERK and IMMUNE rows (#1302, #1748),
// for the five heroes and Solmar. class_select_page.c (bank 57) draws them.
// Banks 1-31 are full; new files live in bank 32 and up.
#include <gb/gb.h>
#include "core/types.h"
#include "game/class_select.h"
#include "game/solmar.h"
#include "content.h"

BANKREF(class_select_row_text)

// Selection copy is deliberately player language, not content-table jargon.
// Each line fits the kit panel: CS_KIT_W cells with its label.
static const char *const role_tips[N_CLASSES] = {
    "BLADE FIGHTER", "ARMORED TANK", "RANGED HUNTER",
    "MAGIC CASTER", "FAST STRIKER",
};

static const char *const primary_tips[N_CLASSES] = {
    "STAB SLASH DASH", "HEAVY TAIL SWING", "RETURN FEATHER",
    "PIERCING BUBBLE", "FAST STINGER",
};

static const char *const signature_tips[N_CLASSES] = {
    "HOMING FIRE+WARD", "THUNDER+SHIELD", "HEX+SHADOW VEIL",
    "STEER ICE+CURE", "BRAMBLE+MIRROR",
};

static const char *const trait_tips[N_CLASSES] = {
    "FAST MOVEMENT", "HEALTH REGEN", "CROSSES HOLES",
    "FAST MP REGEN", "ELEMENT POWER",
};

// #1294, status_class_immune_kind's order. Solmar: Stun, which the game
// calls STOP.
static const char *const immune_tips[N_CLASSES + 1] = {
    "BLIND", "BURN", "CONFUSION", "SLOW", "POISON", "STUN",
};

static const char *const labels[CS_KIT_ROWS] = {
    "ROLE ", "A ", "B ", "PERK ", "IMMUNE ",
};

void class_select_row_text(u8 row, char *out) BANKED {
    u8 c = class_select_cursor;
    const char *s = labels[row];
    u8 n = 0;
    while (*s) out[n++] = *s++;
    if (row == 4) s = immune_tips[c];
    else if (c == SOLMAR_CURSOR) {
        // Solmar's A and PERK rows are his attack hero's, his B row his
        // magic hero's.
        if (row == 0) s = "ANY HERO KIT";
        else if (row == 1) s = primary_tips[solmar_pick_atk];
        else if (row == 2) s = signature_tips[solmar_pick_mag];
        else s = trait_tips[solmar_pick_atk];
    }
    else if (row == 0) s = role_tips[c];
    else if (row == 1) s = primary_tips[c];
    else if (row == 2) s = signature_tips[c];
    else s = trait_tips[c];
    while (*s) out[n++] = *s++;
    while (n < CS_KIT_W) out[n++] = ' ';
    out[n] = 0;
}
