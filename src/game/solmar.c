#pragma bank 43
// Solmar, the sixth hero (#1302): his run start, unlock and class-select
// input. Banks 1-31 are full; new files live in bank 32 and up.
#include <gb/gb.h>
#include "core/types.h"
#include "audio/sfx.h"
#include "game/class_select.h"
#include "game/player.h"
#include "game/solmar.h"
#include "game/sram.h"
#include "render/solmar_art.h"

BANKREF(player_init_solmar)

u8 solmar_session_unlock;
u8 solmar_focus;
u8 solmar_pick_atk;
u8 solmar_pick_mag;
u8 solmar_visible;
// Code progress 0..9; bit 7: this SELECT hold's press toggled Easy, and the
// first code key has not yet put it back.
static u8 solmar_code_step;

#define CODE_LEN 10u
#define CODE_TOGGLED 0x80u
static const u8 solmar_code[CODE_LEN] = {
    J_UP, J_UP, J_DOWN, J_DOWN, J_LEFT, J_RIGHT, J_LEFT, J_RIGHT, J_B, J_A,
};
#define CODE_KEYS (J_UP | J_DOWN | J_LEFT | J_RIGHT | J_B | J_A)

void player_init_solmar(u8 atk, u8 mag) BANKED {
    if (atk >= 5u) atk = 0;
    if (mag >= 5u) mag = 0;
    // The attack hero's run (weapon, Will, Oath, traits), then his body.
    player_init_from_class(atk);
    player.solmar = (u8)(SOLMAR_BIT | mag);
    player.hp_max = player.hp = SOLMAR_HP;
    player.mp_max = player.mp = SOLMAR_MP;
    player.atk = SOLMAR_ATK;
    player.def = SOLMAR_DEF;
    // Traits are the attack hero's: Wolfkin's +1 speed (player_apply_class's
    // perk 1) stays on top of his own.
    player.spd = (u8)(SOLMAR_SPD + (atk == 0 ? 1u : 0u));
    player.lck = 0;
    // The B item is the magic hero's power (items 10..14).
    player.active_item = (u8)(10u + mag);
}

// Wolfkin's +1 SPD goes on and comes off with his attack. At the cap it could
// not go on, so SOLMAR_SPD_CAPPED remembers there is nothing to take off.
void solmar_trait(u8 on) BANKED {
    if (!on) {
        if (player.solmar & SOLMAR_SPD_CAPPED)
            player.solmar &= (u8)~SOLMAR_SPD_CAPPED;
        else if (player.spd) player.spd--;
    } else if (player.spd < PLAYER_SPD_MAX) player.spd++;
    else player.solmar |= SOLMAR_SPD_CAPPED;
}

u8 solmar_unlocked(void) BANKED {
    u8 i;
    if (solmar_session_unlock) return 1;
    for (i = 0; i < HERO_TROPHY_SLOTS; ++i)
        if (class_select_hero_tier[i] < CROWN_TIER_NORMAL) return 0;
    return 1;
}

void solmar_cs_enter(void) BANKED {
    solmar_focus = SOLMAR_FOCUS_LIST;
    solmar_code_step = 0;
    solmar_visible = solmar_unlocked();
    solmar_preview_load(SOLMAR_PREVIEW_TILE);
}

// One code key. 1 when it completes the code.
static u8 code_key(u8 key) {
    u8 s = (u8)(solmar_code_step & (u8)~CODE_TOGGLED);
    if (key == solmar_code[s]) {
        s++;
    } else if (key == J_UP) {
        s = (s == 2u) ? 2u : 1u;   // Up Up Up still leaves Up Up typed
    } else {
        s = 0;
    }
    if (s == CODE_LEN) {
        solmar_code_step &= CODE_TOGGLED;
        return 1;
    }
    solmar_code_step = (u8)((solmar_code_step & CODE_TOGGLED) | s);
    return 0;
}

static u8 cycle(u8 v, u8 pressed) {
    if (pressed & J_LEFT) return v ? (u8)(v - 1u) : 4u;
    return (v >= 4u) ? 0u : (u8)(v + 1u);
}

u8 solmar_cs_input(u8 keys, u8 pressed) BANKED {
    u8 r = SOLMAR_CS_NONE;
    if (!(keys & J_SELECT)) {
        solmar_code_step = 0;
    } else if (pressed & J_SELECT) {
        // A new SELECT press toggles Easy: class_select_tick does it on the
        // list, here on the kit rows (whose other keys this returns before).
        solmar_code_step = CODE_TOGGLED;
        if (class_select_cursor == SOLMAR_CURSOR && solmar_focus) {
            class_select_easy_mode = class_select_easy_mode ? 0 : 1;
            sfx_play_cue(SFX_CUE_CURSOR);
            return SOLMAR_CS_REDRAW;
        }
        return SOLMAR_CS_NONE;
    } else if (pressed & CODE_KEYS) {
        // SELECT held: the keys are the code, never menu moves. The press
        // that began this hold toggled Easy; the first code key puts it back.
        u8 k;
        r = SOLMAR_CS_EATEN;
        if (solmar_code_step & CODE_TOGGLED) {
            solmar_code_step &= (u8)~CODE_TOGGLED;
            class_select_easy_mode = class_select_easy_mode ? 0 : 1;
            r = SOLMAR_CS_REDRAW;
        }
        for (k = 0; k < CODE_LEN; ++k) {
            u8 key = solmar_code[k];
            if (!(pressed & key)) continue;
            pressed &= (u8)~key;
            if (code_key(key)) {
                solmar_session_unlock = 1;
                solmar_visible = 1;
                solmar_focus = SOLMAR_FOCUS_LIST;
                class_select_cursor = SOLMAR_CURSOR;
                sfx_play_reward(SFX_REWARD_UNLOCK);
                return SOLMAR_CS_REDRAW;
            }
        }
        return r;
    }
    // His row sits above Wolfkin's: UP from Wolfkin or DOWN from Vespine
    // lands on him, and from him UP goes to Vespine, DOWN to Wolfkin.
    if (solmar_focus == SOLMAR_FOCUS_LIST && (pressed & (J_UP | J_DOWN))
            && solmar_visible) {
        u8 c = class_select_cursor;
        if (c == SOLMAR_CURSOR)
            c = (pressed & J_UP) ? (u8)(SOLMAR_CURSOR - 1u) : 0u;
        else if ((c == 0 && (pressed & J_UP))
                || (c == SOLMAR_CURSOR - 1u && (pressed & J_DOWN)))
            c = SOLMAR_CURSOR;
        else
            return SOLMAR_CS_NONE;
        class_select_cursor = c;
        sfx_play_cue(SFX_CUE_CURSOR);
        return SOLMAR_CS_REDRAW;
    }
    if (class_select_cursor != SOLMAR_CURSOR) return SOLMAR_CS_NONE;
    if (solmar_focus == SOLMAR_FOCUS_LIST) {
        if (!(pressed & J_A)) return SOLMAR_CS_NONE;
        solmar_focus = SOLMAR_FOCUS_ATTACK;
        sfx_play_cue(SFX_CUE_CONFIRM);
        return SOLMAR_CS_REDRAW;
    }
    // Picking his kit: LEFT/RIGHT the hero, UP/DOWN the row, A on, B back.
    if (pressed & (J_LEFT | J_RIGHT)) {
        if (solmar_focus == SOLMAR_FOCUS_ATTACK)
            solmar_pick_atk = cycle(solmar_pick_atk, pressed);
        else
            solmar_pick_mag = cycle(solmar_pick_mag, pressed);
        sfx_play_cue(SFX_CUE_CURSOR);
        return SOLMAR_CS_REDRAW;
    }
    if (pressed & (J_UP | J_DOWN)) {
        solmar_focus = (solmar_focus == SOLMAR_FOCUS_ATTACK)
            ? SOLMAR_FOCUS_MAGIC : SOLMAR_FOCUS_ATTACK;
        sfx_play_cue(SFX_CUE_CURSOR);
        return SOLMAR_CS_REDRAW;
    }
    if (pressed & J_A) {
        if (solmar_focus == SOLMAR_FOCUS_ATTACK) {
            solmar_focus = SOLMAR_FOCUS_MAGIC;
            sfx_play_cue(SFX_CUE_CONFIRM);
            return SOLMAR_CS_REDRAW;
        }
        sfx_play_cue(SFX_CUE_CONFIRM);
        player_init_solmar(solmar_pick_atk, solmar_pick_mag);
        return SOLMAR_CS_START;
    }
    if (pressed & J_B) {
        solmar_focus = (solmar_focus == SOLMAR_FOCUS_MAGIC)
            ? SOLMAR_FOCUS_ATTACK : SOLMAR_FOCUS_LIST;
        sfx_play_cue(SFX_CUE_CANCEL);
        return SOLMAR_CS_REDRAW;
    }
    return SOLMAR_CS_EATEN;
}
