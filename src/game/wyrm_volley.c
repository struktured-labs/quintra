#pragma bank 60   /* pinned: banks 1-31 are full (CLAUDE.md); 53 holds the wyrm */
// Rimeweaver's ice curtains (#1766), on the shared bullet kit.
//
// They fly only while the wyrm idles or its eyes glide under the ice, never in
// a lunge's tell, an inhale or Absolute Zero's omen: those stay the only thing
// to read. A curtain is two wings with the hero in the open middle, and a
// second pair follows inside the first. Standing calm is safe, stepping into
// a wing is not. Whole rings lost half their bullets behind the body and the wall.
// Shots that must be dodged cost every player alike: two aimed ones a cycle
// took the skilled tier from 40% to 17%. So only two cycles add a needle.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/frost_wyrm.h"
#include "game/player.h"
#include "game/run_state.h"

// By act, two cycles in turn, two waves each: the wings' style, plus NEEDLE_TOO
// for a needle down the middle, or REST. One flake at a time under the
// whiteout: the thin ice and the icicles need the room.
#define NEEDLE_TOO 0x40u
#define REST       0x80u
#define CLOSE      44u        // px from the mouth, see wyrm_volley
static const u8 cycles[4][2][2] = {
    { { KIT_SHARD, KIT_STAR }, { KIT_STAR, KIT_SHARD | NEEDLE_TOO } },
    { { KIT_SHARD, KIT_SHARD }, { KIT_BLADE, KIT_BLADE } },
    { { KIT_STAR, REST }, { KIT_STAR, REST } },
    { { KIT_BLADE, KIT_SHARD | NEEDLE_TOO }, { KIT_SHARD, KIT_STAR } }
};

// The bullets in the icicles' frost. Not under the whiteout, where white would
// be lost on the ice.
static void frost(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_PROJECTILE && e->ai_data[6] == KIT_MARKER)
            e->palette = (u8)((e->palette & 0xF8u) | 2u);
}

// One curtain, a pair of bullets a pass from the open middle outward: ten at
// once froze the fight for three frames. Four pairs, then three: with 18
// bullets out a pass filled the whole frame, and the fight ran at half speed
// until some had left.
static u8 aim;                  // this curtain's line to the hero
#define NO_AIM 0xFFu            // it is not thrown

void wyrm_volley(u8 t, u8 cycle) BANKED {
    u8 x = (u8)(wy_tx * 8 + 40), y = (u8)(wy_ty * 8 + 48);
    u8 second = 0, step, c, d;
    if (wy_mode == WM_GLIDE) {          // from between the eyes, later on
        x = (u8)(wy_eye_x + 8);
        y = (u8)(wy_eye_y + 8);
        t = (u8)(t - 16);
    }
    step = (u8)(t - 4);
    if (step >= 4) {
        step = (u8)(t - 22);
        if (step >= 3) return;
        second = 1;
    }
    c = cycles[boss_act & 3u][cycle & 1u][second];
    if (!step) {
        aim = NO_AIM;
        if ((c & REST) || !kit_ready()) return;
        // None at a hero right under the mouth: the wings start on top of
        // them. Under the ice the eyes are always near, so not there.
        if (boss_act != 2u && (u8)(player.x + 8 + CLOSE - x) < 2u * CLOSE
                && (u8)(player.y + 12 - y) < CLOSE) return;
        aim = kit_aim(x, y);
    }
    if (aim == NO_AIM) return;
    kit_damage = 1;
    // The needle first: it must not be the bullet the cap drops.
    if (!step && (c & NEEDLE_TOO)) kit_shot(x, y, aim, KIT_NEEDLE);
    c &= 7u;
    d = (u8)(step + step + 4u + second + second);   // the second one wider
    if (RUN_IS_EASY()) ++d;
    kit_shot(x, y, (u8)(aim - d), c);
    kit_shot(x, y, (u8)(aim + d), c);
    if (boss_act != 2u) frost();
}
