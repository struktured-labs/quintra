#pragma bank 49   // new files pin to bank 32 and up (Makefile); 49 has room
/* #1300: Hexa Dragmar's broods get their own look. Each limb's brood is a
   hatchling of that head (wolf pup, saurian, crow chick, fish fry, wasp),
   an 8x8 idle tile and an 8x8 hurt tile, drawn in the OBJ palette that
   brood already has in the sanctum. Only the look changes: the brood's
   enemy id, HP, palette and behaviour are enemy_hexa.c's (lane 5's).

   The ten tiles go into OBJ slots of enemies that never appear in the
   sanctum (scripts/test_hexa_brood_art.py checks that nothing else draws
   them during a fight, for every hero). room_enter reloads the whole enemy
   atlas on every room entry, so leaving the sanctum restores them. */
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/hexa_brood_art.h"
#include "render/hexa_brood_art_gen.h"

// Wolfkin, Sauran, Corvin, Picsean, Vespine: the limb order of hexa_brood_eid.
const u8 hexa_brood_tile_idle[HEXA_BROOD_LOOKS] = { 22, 23, 36, 37, 38 };
const u8 hexa_brood_tile_hurt[HEXA_BROOD_LOOKS] = { 68, 72, 73, 75, 76 };

// Callers pass the entity index (#444: the callee takes &entities[i]).
// Per entity slot: the HP the brood had on its last look, and the frames
// its hurt face still shows. The hurt face follows a real HP drop, not
// ai_data[7]: some broods (the rope) blink that counter as a wind-up.
// Both live in boss_overlay (boss_overlay.h, BROOD).
extern u8 brood_hp_seen[MAX_ENTITIES];
extern u8 brood_hurt_left[MAX_ENTITIES];

// At summon: upload the limb's two tiles (32 bytes; set_sprite_data waits
// for VRAM access itself) and dress the brood in its idle tile. Uploading
// here, not at sanctum entry, covers every way in: a fresh fight, CONTINUE
// and the boss rush.
void hexa_brood_dress(u8 i, u8 limb) BANKED {
    entity_t *b = &entities[i];
    if (limb >= HEXA_BROOD_LOOKS) return;
    set_sprite_data(hexa_brood_tile_idle[limb], 1, hexa_brood_art[limb][0]);
    set_sprite_data(hexa_brood_tile_hurt[limb], 1, hexa_brood_art[limb][1]);
    b->sprite_tile = hexa_brood_tile_idle[limb];
    brood_hp_seen[i] = b->hp;
    brood_hurt_left[i] = 0;
}

// Every fourth boss tick, per live brood (hexa_heads.c): the hurt face for
// HEXA_BROOD_HURT_FRAMES boss ticks after any HP loss, else the idle face.
void hexa_brood_look(u8 i, u8 limb) BANKED {
    entity_t *b = &entities[i];
    u8 hp;
    if (limb >= HEXA_BROOD_LOOKS) return;
    hp = b->hp;
    if (hp < brood_hp_seen[i]) brood_hurt_left[i] = HEXA_BROOD_HURT_FRAMES / 4;
    brood_hp_seen[i] = hp;
    if (brood_hurt_left[i]) {
        brood_hurt_left[i]--;
        b->sprite_tile = hexa_brood_tile_hurt[limb];
    } else {
        b->sprite_tile = hexa_brood_tile_idle[limb];
    }
}
