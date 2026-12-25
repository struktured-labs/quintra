// Player state — lives in WRAM at $C400 per the design.
#ifndef QUINTRA_GAME_PLAYER_H
#define QUINTRA_GAME_PLAYER_H

#include <gb/gb.h>

#include "core/types.h"

#define INVENTORY_SLOTS 16   // Phase 4-5; bumped to 64 in Phase 6+

// Key items (#302): the four permanent B tools. They are owned for the run,
// cannot be dropped, and take no Pack slot: each is one bit in the high
// nibble of player.waygear_owned, beside the Waygear they resemble. The ids
// are consecutive (Boomerang 45, Hookshot 46, Morningstar 47, Bomb Bag 48).
#define KEY_ITEM_FIRST 45u
#define KEY_ITEM_COUNT 4u
#define ITEM_IS_KEY(id)    ((u8)((u8)(id) - KEY_ITEM_FIRST) < KEY_ITEM_COUNT)
#define KEY_ITEM_BIT(id)   ((u8)(0x10u << ((u8)(id) - KEY_ITEM_FIRST)))
#define PLAYER_HAS_KEY(id) (player.waygear_owned & KEY_ITEM_BIT(id))
// Owned B items not yet shown on the B ITEMS page: START opens there (#71).
#define PLAYER_NEW_B_ITEMS() \
    ((u8)(player.waygear_owned & player.waygear_equipped & 0xF0u))
#define COIN_CAP        999  // HUD width and shop economy contract

// SPD is a movement rate in fifths of a pixel per frame (move_acc: 5 = 1px),
// so SPD 4 = 0.8 px/f and SPD 12 = 2.4 px/f. Movement is applied one
// collision-checked pixel at a time, so a higher cap cannot tunnel walls.
// Every run-earned SPD source clamps here.
#define PLAYER_SPD_MAX  12
// The slowest starting SPD. Will charge and signature-cooldown bonuses are
// measured from here, so lowering the starters did not slow Will.
#define PLAYER_SPD_WILL_BASE 4

// Facing direction (4-dir, mapped to D-pad bits in tick fns)
enum {
    FACE_S = 0,    // default-facing-down at game start
    FACE_E,
    FACE_N,
    FACE_W,
};

typedef struct {
    u8     class_id;
    u8     hp_max;       // half-hearts
    u8     hp;
    u8     mp_max;
    u8     mp;
    u8     atk, def, spd, lck;
    ppos_t x, y;         // pixel position within current room (i16, no fix-point)
    u8     facing;
    u8     anim_frame;
    u8     iframes;
    u16    coins;
    u8     active_item;  // item_id_t LSB (Phase 4 — extend to u16 later)
    u8     active_charge;
    u8     shield_timer;  // Sauran B guard; active_charge is its cooldown
    u8     starter_weapon;
    u8     fire_cooldown;                // ticks until next shot allowed
    u8     move_acc;                     // sub-pixel movement accumulator (5 = 1px)
    u8     inventory[INVENTORY_SLOTS];   // item id LSBs; 0xFF = empty
    u8     score_lo, score_hi;           // 16-bit score
    // Progress toward the next Will tier while A is released.
    // Kept last so every established emulator/debug offset remains stable.
    u8     will_charge;
    // Stage-earned active verb selected in the Pack. Appended after Will so
    // every historical field and the 43-byte Will-era suspend ABI stay put.
    u8     active_oath;
    // Ownership enables every traversal ability simultaneously.
    u8     waygear_owned;     // WAYGEAR_BIT(*) low nibble, KEY_ITEM_BIT(*) high
    // Low nibble: Gear page focus (legacy slot, 0x0F = none). High nibble:
    // KEY_ITEM_BIT(*) of B items the B ITEMS page has not shown yet (#71).
    u8     waygear_equipped;
    // Long-form run afflictions. Appended to preserve every historical
    // player/debug offset and keep old suspend records forward-migratable.
    u8     curse_flags;
    u8     curse_rooms;
    u8     will_level;    // banked charges; appended for suspend compatibility
    // Max-Will mastery (will_levels.c): the cap level 1..4 and the XP toward
    // the next one. Separate from will_level, the banked pips above.
    u8     maxwill_level;
    u16    maxwill_xp;
    // Solmar, the sixth hero (#1302): bit 7 set while he is the hero, low
    // bits the hero whose magic (B spell) he casts. class_id stays the hero
    // whose attack, Will, Oath and traits he carries. Appended last, so old
    // suspend records load with it 0 (one of the five heroes).
    u8     solmar;
} player_state_t;

#define SOLMAR_BIT          0x80u
// His attack is Wolfkin's but SPD was at its cap when the +1 came on (#1767).
#define SOLMAR_SPD_CAPPED   0x08u
#define SOLMAR_LOOK         5u      // class palettes' id for Solmar's colours
#define PLAYER_IS_SOLMAR    ((u8)(player.solmar & SOLMAR_BIT))
// The hero whose B spell the player casts: Solmar's pick, else the class.
#define PLAYER_MAGIC_CLASS  ((u8)(PLAYER_IS_SOLMAR \
    ? (u8)(player.solmar & 0x07u) : player.class_id))

extern player_state_t player;

void player_init_from_class(u8 class_id);
// Solmar with hero atk's attack and hero mag's magic (solmar.c).
void player_init_solmar(u8 atk, u8 mag) BANKED;
void player_clear(void);
u8 player_fire_delay(u8 base) BANKED;

#endif
