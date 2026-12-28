// ECS-lite — fixed entity table, 32 slots × 28 bytes.
// Lives in WRAM at the address chosen by the linker (eventually $C100
// per the spec). Per-type dispatch via switch in entity_update_all().
#ifndef QUINTRA_GAME_ENTITY_H
#define QUINTRA_GAME_ENTITY_H

#include "core/types.h"

#define MAX_ENTITIES 32

enum {
    ENT_NONE = 0,
    ENT_PROJECTILE,
    ENT_ENEMY,
    ENT_PICKUP,
    ENT_FX,         // visual-only, no collision, decays on state_timer=0
    ENT_TYPE_COUNT,
};

#define EF_ACTIVE      0x01
#define EF_ALIVE       0x02
#define EF_ON_SCREEN   0x04
#define EF_ROOM_BODY   0x08   // #1087: generated with the room (not a wave or split); was the unused EF_DIRTY
#define EF_PLAYER_PROJ 0x10   // player-owned projectile (vs enemy projectile)
#define EF_ELITE       0x20   // elite enemy: boss-glow, 2x HP, sure loot
#define EF_ALPHA       0x40   // one tinted pack leader: tougher + sure loot, normal music

// `ai_data[2]` is unused by Shooter enemies.  Procgen tags the guaranteed
// late-game Dread Bell encounter with this value so combat can distinguish the
// Bellwarden miniboss from ordinary roster Dread Bells without adding another
// entity flag (the flags byte is already gameplay-facing).
#define ENEMY_AUX_BELLWARDEN 0xB1
// Rift Ooze fragments use the otherwise-free crawler aux byte. They roam as
// two fragile bodies, then seek and reform if the player leaves them alive.
#define ENEMY_AUX_OOZE_FRAGMENT 0x4F

// Unkillable Bubble variant. The flags byte is full (EF_RARE=0x80), so this
// lives in ai_data[2] rather than a flag bit. Room-clear, unseal, and
// rooms_cleared must skip entities tagged with this value. Always test
// ai_data[0] == ENEMY_BUBBLE as well: other AI uses ai_data[2] as a timer
// and must not inherit invincibility or drop out of the alive count.
#define ENEMY_AUX_BUBBLE_IMMORTAL 0xB7
#define ENEMY_IS_CLEAR_HAZARD(e) \
    ((e)->ai_data[2] == ENEMY_AUX_BUBBLE_IMMORTAL)
// #316 note crawler: an immortal Bubble that also carries this tag in
// ai_data[5] (unused by the Bubble). Shots pass through it, its contact is
// a fixed heart plus a short DISARM, and it roams by note_crawler_tick.
#define ENEMY_AUX_NOTE_CRAWLER 0xC5
#define ENEMY_IS_NOTE_CRAWLER(e) \
    ((e)->ai_data[0] == ENEMY_BUBBLE \
     && (e)->ai_data[5] == ENEMY_AUX_NOTE_CRAWLER)
// #1298: the Colossus (stage giant) is ENEMY_STONE_SENTINEL with ai_data[3]
// bit 0 set (bit 0 clear is a mini-boss). Ordinary AIs keep their own state
// in ai_data[3] (a heading, a sign, a counter), so the bit alone never names
// a Colossus. Bit first: it fails fast on most bodies.
#define ENEMY_IS_COLOSSUS(e) \
    (((e)->ai_data[3] & 1) && (e)->ai_data[0] == ENEMY_STONE_SENTINEL)
// #226: an unkillable Bubble (note crawlers included). Never a homing,
// chain, or mark target: a spell must not spend itself on it.
#define ENEMY_IS_IMMORTAL_BUBBLE(e) \
    ((e)->ai_data[0] == ENEMY_BUBBLE && ENEMY_IS_CLEAR_HAZARD(e))

typedef struct {
    u8     type;
    u8     flags;
    // Signed pixel positions. One leading/trailing compatibility byte per
    // axis preserves the historical 28-byte WRAM/debug layout (integer bytes
    // remain at +3/+7) while hot gameplay uses cheap 16-bit arithmetic.
    u8     x_frac;
    ppos_t x;
    u8     x_pad;
    u8     y_frac;
    ppos_t y;
    u8     y_pad;
    i8     vx, vy;           // per-tick velocity delta (pixels, scaled)
    u8     sprite_tile;
    u8     palette;          // CGB OBJ palette index 0-7
    u8     hp;               // or projectile pierce count
    u8     state;
    u8     state_timer;
    u8     ai_data[8];       // per-type scratch (enemy_id, etc.)
    u8     hitbox;           // 4-bit w, 4-bit h
    u8     damage;
    u8     oam_slot;         // OAM index (1..32; 0 reserved for player)
} entity_t;
// entity_t remains 28 bytes so emulator instrumentation stays compatible.
typedef char entity_layout_must_remain_28_bytes[(sizeof(entity_t) == 28) ? 1 : -1];

extern entity_t entities[MAX_ENTITIES];
extern u8 entity_enemy_count;
// Set when a pickup is spawned or observed during this combat pass.
// combat_resolve clears it, then skips the pickup scan if it stays clear.
extern u8 entity_pickup_pending;
extern u8 pickup_list_ok;
extern u8 entity_anim_counter;
extern u8 entity_update_pass;
// Streams the current two-frame enemy beat into OBJ VRAM (enemy_anim_gen.c).
void enemy_anim_tick(void) BANKED;
// Uploads one enemy type's current beat now, for a body spawned between
// beats (#503). enemy_spawn calls it for the specialists (35+).
void enemy_anim_prime(u8 eid) BANKED;

// 8-direction movement deltas (px scaled per dir index)
extern const i8 dir8_dx[8];
extern const i8 dir8_dy[8];

// Clear the room entity table and place the player at the reciprocal door.
void entity_init_room(void) BANKED;
u8   entity_spawn(u8 type);        // returns idx, or 0xFF if no free slot
void entity_kill(u8 idx);
void entity_update_all(void);
void entity_draw_all(void);
// Cold two-axis OAM projection used by every scrolling field.
void entity_draw_all_world(void) BANKED;
// 3x3 and 4x4 colossus bodies. Direct shadow-OAM writes, plus the
// bank-1 pose for Crystal, the Sun Golem, and the Void Lord. Kept out of home.
u8 colossus_oam_draw(u8 oam, u8 sx, u8 sy, u8 tile, u8 pal, u8 side,
    const entity_t *e, u8 hide) BANKED;
// Mark only enemies inside the current scrolling camera sector as awake.
void entity_refresh_world_visibility(void) BANKED;
// #1255: recompute one body's EF_ON_SCREEN now (after a teleport).
void entity_refresh_visibility_of(entity_t *e) BANKED;

// AABB test: returns 1 if hitboxes overlap. Hitbox interpreted as
// 4-bit w in high nibble, 4-bit h in low nibble; box anchored at (x,y).
// Exclusive end of the OAM window generic entities may write this frame.
extern u8 entity_oam_high;   // the first cell the last build left free
extern u8 entity_oam_cap;
// #1990: shots stop short of entity_oam_cap by the cells last pass's on-screen
// enemies took, so in a crowded frame bodies keep their cells and the shots
// share what is left (an enemy that died leaves its cells idle one frame).
extern u8 entity_shot_cap;
extern u8 entity_enemy_cells;   // cells this pass's on-screen enemies asked for
// The cap outside Cinder Rex's fight: 40, or PEND_OAM_LO (34) while a
// pendulum blade owns 34..39 (trap_hazards.h). Set on room build, so the
// per-frame cost is one load where a literal 40 was (#1375).
extern u8 entity_oam_top;
u8   aabb_overlap_ee(const entity_t *a, const entity_t *b);
u8   aabb_overlap_player(const entity_t *e);        // small center HURTBOX
u8   aabb_overlap_player_wide(const entity_t *e) BANKED;   // full visible body (pickups)

// FX: visual-only entity (no collision, decays on state_timer=0).
// sprite_tile is the OBJ tile slot; ttl is frames until despawn.
u8   fx_spawn(u8 sprite_tile, u8 palette, i16 px, i16 py, u8 ttl);
// Count of inactive entity slots (fast register-only scan).
u8   entity_free_slots(void);
// The next active entity of a type from slot i, or 0xFF (#1226).
u8   entity_next_of_type_far(u8 i, u8 type) BANKED;

#endif
