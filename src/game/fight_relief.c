#pragma bank 34
#include "game/fight_relief.h"
#include "game/enemy_ai.h"
#include "game/player.h"
#include "game/run_state.h"

// Stop was the top status killer: the frozen hero was hit as it thawed.
// Normal and Easy both get the grace; it never shortens existing i-frames.
void fight_stop_thaw(void) BANKED {
    if (player.iframes < STOP_END_IFRAMES) player.iframes = STOP_END_IFRAMES;
}

// The Cinder Rex fight (stage 3 Colossus, every phase: pack, Rex, fire
// pack) costs 85% of its raw hits on Normal: projectiles, body contact,
// Kilnbacks and floor brands alike. Damage arrives in whole half-hearts, so
// the cut is carried as a remainder: about one hit in seven costs nothing.
// Easy already caps every hit at one half-heart with long i-frames.
static u8 rex_soak_carry;

u8 fight_rex_soak(u8 taken) BANKED {
    u16 v;
    if (RUN_IS_EASY() || !cinder_pack_active) return taken;
    v = (u16)((u16)taken * REX_NORMAL_HIT_PCT + rex_soak_carry);
    rex_soak_carry = (u8)(v % 100);
    return (u8)(v / 100);
}
