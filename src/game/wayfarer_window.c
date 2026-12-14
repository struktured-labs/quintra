#pragma bank 38
/* The turn-court wayfarer (PICKUP_WAYFARER) draws OBJ 208..211, the same
   window the Hex Walker and Bane Brute stream their frames into
   (render/enemy_anim_gen.c). A door crossing regenerates the room without
   the full-entry atlas upload, so a walker from an earlier room, or one
   primed at spawn and then trimmed, left the wayfarer drawn as a blue
   wizrobe until a conversation reloaded the room's tiles. A dungeon court
   is a quiet beat: it keeps neither body, and the wayfarer's art goes back
   in.
   Split from enemy_new_ai.c (bank 25 is full). Runs after the room body, so
   procgen RNG and C/Rust parity are untouched. */
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/enemy_new_ai.h"
#include "game/pack_alpha.h"
#include "game/pickup.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "content.h"

void wayfarer_claim_window(void) BANKED {
    u8 i, lost_alpha = 0;
    entity_t *e = entities;
    // Runs after the room's spawns, which primed their own frames over any
    // earlier civic upload (room_enter loads it before procgen).
    actor_window_stale = 0;
    // Dungeon courts only. A Riftwild field with a wayfarer can still roll a
    // walker or brute; trimming those changes the overworld's encounters
    // (and test_pilot_shuttle_column's route), which is a balance call.
    if (run_state.world_mode) return;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if ((e->flags & EF_ACTIVE) && e->type == ENT_PICKUP
            && e->ai_data[0] == PICKUP_WAYFARER) break;
    if (i == MAX_ENTITIES) return;
    e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e) {
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->ai_data[0] != ENEMY_HEX_WALKER
            && e->ai_data[0] != ENEMY_BANE_BRUTE) continue;
        if (e->flags & EF_ALPHA) lost_alpha = 1;
        entity_kill(i);
    }
    if (lost_alpha) enemy_pack_promote_heir();
    tiles_load_town_resident_big_sprite();
}

/* The reverse case. The Pack screens, and every Riftwild field load,
   upload the civic atlas (208..223) after the room's enemies primed their
   specialist frames there, so a live Hex Walker, Zag Dart, Vault Hand, Bane
   Brute, Veil Magus or Fuse Hurler drew as a resident or merchant until its
   next 16-frame animation beat. room_load_dynamic_fx_identity calls this
   only when actor_window_stale says such an upload happened, so an ordinary
   dungeon door crossing pays nothing: puzzle rooms are frame-phase
   sensitive (test_ferry_room). Boss rooms keep 208..223 for their shots. A
   wayfarer's court has already retired the 208 window's species above. */
void actor_window_reprime(void) BANKED {
    u8 i;
    entity_t *e = entities;
    actor_window_stale = 0;
    if (!run_state.world_mode
        && (run_state_is_boss_room() || run_state_was_cleared_boss())) return;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY
            && e->sprite_tile >= SPR_TOWN_RESIDENT_BIG
            && e->sprite_tile < SPR_TOWN_BIG_END)
            enemy_anim_prime(e->ai_data[0]);
}
