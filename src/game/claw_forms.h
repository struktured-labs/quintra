#ifndef QUINTRA_GAME_CLAW_FORMS_H
#define QUINTRA_GAME_CLAW_FORMS_H
#include "game/entity.h"
#include "game/will.h"

// Claw Sword forms (#210, spec 2026-12-10-claw-sword-forms.md). The form
// follows the Will ladder's ceiling, WILL_LEVEL_CAP (1 + Titan Glove, Tide
// Raft and Rift Hook owned), so it only grows in a run and never flickers.
// No state of its own: the blade's hit path reads it straight from the
// Waygear bits.
#define CLAW_FANG  0   // steel: baseline (every blade hit knocks back, #447)
#define CLAW_REND  1   // crimson: a short Bleed on ordinary bodies
#define CLAW_SHARD 2   // bone: +1 on heavy bodies; cracks amber walls
#define CLAW_REAP  3   // dark brown: spin hits drag small bodies in
#define CLAW_FORM() ((u8)(WILL_LEVEL_CAP - 1))

// The blade's per-form hit (claw_knock.c): Rendclaw bleed, Shardclaw's +1.
// A no-op unless the shot is a Claw Sword blade segment, the flick, or a
// MAX blade while the Claw Sword is worn (not a travelling Fang lane);
// returns the new damage.
u8 claw_form_hit(const entity_t *shot, u8 enemy_idx, u8 dmg) BANKED;
// A Rendclaw blade, flick or MAX blade on that enemy slot: CLAW_REND_OWNS on
// an ordinary body (status.c skips its random on-hit proc, because Rendclaw
// bleeds the hit itself), CLAW_REND_HEAVY on a heavy one (the proc runs as
// for every form, minus Bleed: Rendclaw never bleeds a heavy body), else 0.
#define CLAW_REND_OWNS  1u
#define CLAW_REND_HEAVY 2u
u8 claw_rend_status(const entity_t *shot, u8 enemy_idx) BANKED;
// The hit pops the form's tile, not the shared impact (slice 4).
u8 claw_form_pop(const entity_t *shot) BANKED;
// Spawn that pop off the struck body (enemy slot), drifting clear of it.
void claw_pop_spawn(u8 enemy_idx) BANKED;
// Wolfkin wields the Claw Sword (appearance.c, which reads the item table).
u8 player_has_claw_sword(void) BANKED;

#endif
