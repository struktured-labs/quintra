#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "game/companion.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/boss_bar.h"
#include "game/entity_draw_run.h"
extern u8 new_monsters_in_room;
extern u8 confusion_swirl_live;
extern u8 vault_hand_holding;
void new_monsters_draw(void) BANKED;
#include "game/player.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"
#include "game/enemy_ai.h"
#include "game/fold_depth.h"
#include "game/fold_bloom.h"
#include "game/procgen.h"
#include "game/fold_laser.h"
#include "game/cinder_big.h"
#include "game/pickup.h"
#include "game/powerup.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/blind_hide.h"
#include "game/rare_enemy.h"
#include "render/tiles.h"
#include "render/large_boss.h"
#include "game/hexa_boss.h"
#include "content.h"
#include "game/oam_cap.h"
#include "game/oam_guard.h"

void facet_ram_draw(entity_t *e, u8 oam, u8 bx, u8 by, u8 pal) BANKED;

entity_t entities[MAX_ENTITIES];
// Maintained alongside the fixed table so an empty post-combat field does not
// keep paying the banked camera-sector scan while its last bullets expire.
u8 entity_enemy_count;
u8 entity_pickup_pending;
// Visibility is a camera-sector concern, not an animation concern. A sentinel
// forces the first wide-field population scan; subsequent scans happen only
// after the camera crosses a 16px sector boundary.
static u8 visibility_sector_x;
static u8 visibility_sector_y;

// Free-running counter driving the enemy waddle: for half its cycle the enemy
// sprite is X-flipped (OAM attr bit 5), reading as a 2-frame idle/walk motion
// with no extra tile art.
u8 entity_anim_counter;
// Highest OAM cursor used by the previous entity draw. Only slots that became
// unused need parking; rewriting every remaining hardware sprite each frame
// wastes a large share of the Riftwild video budget.
u8 entity_oam_high;

void entity_update_from(u8 start) BANKED;

// 8-direction deltas: 0=N, 1=NE, 2=E, 3=SE, 4=S, 5=SW, 6=W, 7=NW
const i8 dir8_dx[8] = {  0, +1, +1, +1,  0, -1, -1, -1 };
const i8 dir8_dy[8] = { -1, -1,  0, +1, +1, +1,  0, -1 };

// Tiny leaf scans: SDCC keeps these loops entirely in registers (~60
// clocks a probe). Folded into entity_spawn's body, the same scan spilled
// every step to the stack and cost ~9k clocks when the table was nearly full.
static u8 entity_find_free(void) {
    u8 i = 0;
    const u8 *f = &entities[0].flags;
    do {
        if (!(*f & EF_ACTIVE)) return i;
        f += sizeof(entity_t);
    } while (++i < MAX_ENTITIES);
    return 0xFF;
}

u8 entity_free_slots(void) {
    u8 n = 0, i = MAX_ENTITIES;
    const u8 *f = &entities[0].flags;
    do {
        if (!(*f & EF_ACTIVE)) n++;
        f += sizeof(entity_t);
    } while (--i);
    return n;
}

u8 entity_spawn(u8 type) {
    u8 i = entity_find_free();
    entity_t *slot;
    if (i == 0xFF) return 0xFF;
    slot = &entities[i];
    memset(slot, 0, sizeof(entity_t));
    enemy_status_kind[i] = QSTATUS_NONE;
    slot->type    = type;
    slot->flags   = EF_ACTIVE | EF_ALIVE;
    if (type == ENT_PICKUP) entity_pickup_pending = 1;
    if (type == ENT_ENEMY) {
        // Compact-room bodies are visible immediately. Wide fields
        // run the forced first camera-sector refresh below and clear
        // only the distant bodies; teleport limbo also clears this
        // same authoritative render/collision flag.
        slot->flags |= EF_ON_SCREEN;
        if (entity_enemy_count == 0) {
            visibility_sector_x = 0xFF;
            visibility_sector_y = 0xFF;
        }
        entity_enemy_count++;
    }
    // OAM slots 0-3 reserved for player metasprite; entities use 4+
    slot->oam_slot = (u8)(4 + i);
    return i;
}

void entity_kill(u8 idx) {
    if (idx >= MAX_ENTITIES) return;
    /* Only the grabbing Hand (PHASE 3, ai_data[2]) owns the hold flag.
       Post-spawn caps the species at one, but don't drop a live grab if
       some other path ever frees a non-grabbing Hand in the same room. */
    if (entities[idx].type == ENT_ENEMY) {
        if (entities[idx].ai_data[0] == ENEMY_VAULT_HAND
            && entities[idx].ai_data[2] == 3)
            vault_hand_holding = 0;
        /* A Fold Star can die while it fires (#263) or blooms (#1290).
           Shots bounce off a bloom, but room mechanics (a ford's current,
           a churn, the crux) remove bodies whatever their phase: put its
           lanes and tendril cells back to the room's tiles. */
        if (entities[idx].ai_data[0] == ENEMY_FOLD_STAR
            && (entities[idx].ai_data[5] & (FOLD_LASING | FOLD_BLOOMING)))
            fold_star_kill_cleanup(&entities[idx]);
        if (entity_enemy_count)
            entity_enemy_count--;
    }
    enemy_status_kind[idx] = QSTATUS_NONE;
    entities[idx].flags &= (u8)~(EF_ACTIVE | EF_ALIVE);
    entities[idx].type   = ENT_NONE;
    /* No OAM write here (#699). oam_slot is the spawn slot (4 + idx), not
       where the rotating allocator last drew this body, so parking it hid
       a cell of whatever body held that slot: a boss, a Hexa limb quad. A
       VBlank landing between the kill and the next draw showed the hole.
       The next draw (entity_draw_all*) repacks OAM and parks every slot the
       previous frame used past its new end, so the dead body vanishes there,
       in the same build as everything else. */
}

u8 aabb_overlap_ee(const entity_t *a, const entity_t *b) {
    i16 ax = a->x;
    i16 bx = b->x;
    u8 ah = a->hitbox;
    u8 bh = b->hitbox;
    if ((i16)(ax + (u8)(ah >> 4)) <= bx) return 0;
    if ((i16)(bx + (u8)(bh >> 4)) <= ax) return 0;
    ax = a->y;
    bx = b->y;
    if ((i16)(ax + (u8)(ah & 0x0F)) <= bx) return 0;
    if ((i16)(bx + (u8)(bh & 0x0F)) <= ax) return 0;
    return 1;
}

// HURTBOX: small box at the body's center of mass (x+5..x+10,
// y+9..y+14). Bullet-hell fairness: the 16x16 body is generous to look
// at, stingy to hit — standard shmup design.
u8 aabb_overlap_player(const entity_t *e) {
    i16 p = (i16)player.x + 5;
    i16 ex = e->x;
    u8 hb;
    if (p + 6 <= ex) return 0;
    hb = e->hitbox;
    if (ex + (i16)(hb >> 4) <= p) return 0;
    p = (i16)player.y + 9;
    ex = e->y;
    if (p + 6 <= ex) return 0;
    if (ex + (i16)(hb & 0x0F) <= p) return 0;
    return 1;
}

// PICKUP box: the complete visible 16x16 champion sprite. Loot is harmless,
// so collection should follow what the player sees rather than the smaller
// feet box used for terrain. In particular, an orb beside a wall can overlap
// the hero's head/shoulder while their feet cannot move any closer; requiring
// feet contact there makes a visibly touched item feel unreachable.
// Home-bank half of the adaptive dispatcher. Projectile/FX-free rooms stay
// here for the complete scan; the first projectile or effect transfers only
// the unprocessed suffix to bank 3, where both updates are direct calls.
void entity_update_nonprojectile(u8 idx) {
    entity_t *e=&entities[idx];
    switch (e->type) {
        case ENT_ENEMY:
            if ((room_world_width <= ROOM_VIEW_W_PX
                    && room_world_height <= ROOM_VIEW_H_PX)
                // A Colossus owns the complete scrolling arena. Its pattern
                // cannot freeze merely because a blink, weave, or player
                // camera move puts its body beyond the current viewport.
                || (e->ai_data[3] & 1)
                // A Shade deliberately clears EF_ON_SCREEN while vanished;
                // its hidden return timer must still reach materialization.
                || (e->ai_data[0] == ENEMY_SHADE
                    && e->ai_data[2] != 0)
                // So does a vanished Veil Magus (phase 2): only its own tick
                // brings it back, and a still camera never re-flags it (#777).
                // Its rare off-screen teleport (bit 5, #1279) ticks too, so
                // the next teleport always brings it back into view.
                || (e->ai_data[0] == ENEMY_VEIL_MAGUS
                    && ((e->ai_data[2] & 3) == 2 || (e->ai_data[2] & 0x20)))
                // A Vault Hand hides off-camera between drops and surfaces
                // on the hero by its own timer. Gated here, a wide room
                // ticked it once per camera sector: hidden for good (#940).
                || e->ai_data[0] == ENEMY_VAULT_HAND
                || (e->flags & EF_ON_SCREEN)) {
                if (enemy_status_kind[idx] == QSTATUS_NONE) {
                    status_enemy_actor = idx;
                    enemy_update(e, idx);
                    status_enemy_actor = 0xFF;
                } else status_update_enemy_condition(idx);
            }
            break;
        case ENT_PICKUP:
            if (e->ai_data[0] == PICKUP_COMPANION) {
                // The follower owns deliberate two-frame animation beats.
                // Dispatch it directly instead of paying pickup-bank then
                // companion-bank trampolines every video frame.
                if (!(entity_anim_counter & 1))
                    companion_update(e, idx);
            } else {
                pickup_update(e, idx);
            }
            break;
        default:
            break;
    }
}

void entity_update_all(void) {
    u8 i;
    entity_t *e=entities;
    // Scrolling fields can hold a full district population, but only the
    // current camera cluster spends AI/projectile time. Refresh when either
    // camera axis enters a new 16px sector. This keeps activation responsive
    // while a stationary scene pays no periodic far-call tax.
    if ((room_world_width > ROOM_VIEW_W_PX
            || room_world_height > ROOM_VIEW_H_PX)
        && entity_enemy_count
        && ((room_camera_x >> 4) != visibility_sector_x
            || (room_camera_y >> 4) != visibility_sector_y)) {
        visibility_sector_x = (u8)(room_camera_x >> 4);
        visibility_sector_y = (u8)(room_camera_y >> 4);
        entity_refresh_world_visibility();
        // #1093: no stranded bloom or laser. A Colossus arena never blooms
        // or fires one (fold_bloom_begin, fold_laser_plan), so it skips the
        // far call and keeps its frame timing.
        if (!procgen_current_room_is_boss) fold_star_sleep_sweep();
    }
    for (i = 0; i < MAX_ENTITIES; ++i,++e) {
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_PROJECTILE
            || e->type == ENT_FX) {
            entity_update_from(i);
            return;
        }
        entity_update_nonprojectile(i);
    }
}

u8 fx_spawn(u8 sprite_tile, u8 palette, i16 px, i16 py, u8 ttl) {
    u8 idx = entity_spawn(ENT_FX);
    if (idx == 0xFF) return 0xFF;
    {
        entity_t *e = &entities[idx];
        e->x = FIX8(px);
        e->y = FIX8(py);
        e->sprite_tile = sprite_tile;
        e->palette     = palette;
        e->state_timer = ttl;
        e->hitbox      = 0;
        e->damage      = 0;
    }
    return idx;
}

// 16x16 entities (2x2 tiles): champion-scale civic residents, the mini-boss
// Sentinel, and the bruiser tier
// (orc 4, bomber 6, warlock 8), plus the middle-scale Cinder Maw, Facet Ram,
// and one-per-stage Reaper.
// Their sprite_tile points at a 4-tile block TL,TR,BL,BR. The 32x32 Colossus
// (giant flag) is handled separately.
static u8 enemy_is_big16(const entity_t *e) {
    u8 eid = e->ai_data[0];
    if (e->type == ENT_PICKUP)
        return e->sprite_tile >= SPR_TOWN_RESIDENT_BIG
            && e->sprite_tile < SPR_BIG_ACTOR_END;
    if (e->type != ENT_ENEMY) return 0;
    {
        /* 35..41: the specialists (#502) keep 6x6 hitboxes and draw centred
           on them (2); Vault Hand 37 and Bane Brute 38 (13x13 hitboxes) draw
           from the body's corner (1); the Ley Basilisk's blank core 40 is
           8x8 (0). */
        static const u8 big_rel[7] = { 2, 2, 1, 1, 2, 0, 2 };
        u8 rel = (u8)(eid - ENEMY_VEIL_MAGUS);
        if (rel < 7) return big_rel[rel];
    }
    return (eid == ENEMY_STONE_SENTINEL || eid == ENEMY_ORC || eid == ENEMY_BOMBER || eid == ENEMY_WARLOCK
        || eid == ENEMY_CINDER_MAW || eid == ENEMY_FACET_RAM
        || eid == ENEMY_STAGE_REAPER
        /* Lane-13 odd bodies (enemy_odd.c), bank-1 tiles. */
        || eid >= ENEMY_CINDER_HOPPER);
}

// #1294, see game/blind_hide.h. Per-slot noise: a fixed shuffle, XORed with
// the seed so each Blind picks a different half.
static const u8 blind_noise[32] = {
    0x6B, 0x1E, 0xD4, 0x83, 0x3A, 0xF7, 0x52, 0x09,
    0xC8, 0x95, 0x2F, 0x70, 0xE6, 0x4D, 0xB1, 0x18,
    0x87, 0x5C, 0x23, 0xFA, 0x41, 0x9E, 0x0D, 0xB6,
    0x34, 0xEB, 0x76, 0xA9, 0x12, 0xCF, 0x58, 0x8D,
};

// entity_draw_run.c compares player_status_kind with a literal 5.
typedef char blind_kind_is_5[(QSTATUS_BLIND == 5) ? 1 : -1];

u8 blind_slot_hidden(u8 slot) {
    const entity_t *e = &entities[slot];
    u8 hs = (u8)(blind_noise[slot & 31] ^ player_status_aux);
    u8 t = (u8)(entity_anim_counter + hs);
    u8 start;
    if (slot == large_boss_index) return 0;
    // Boss-class: a champion, or the Stone Sentinel (Colossus, room-3 and
    // late Wardens) or the Stage Reaper. Not ai_data[3] bit 0: that means
    // "giant" only on a Sentinel, and other AIs use the byte for their own
    // state (a Blue Crawler sets it).
    if ((e->flags & (EF_ELITE | EF_ALPHA | EF_RARE))
        || e->ai_data[0] == ENEMY_STONE_SENTINEL
        || e->ai_data[0] == ENEMY_STAGE_REAPER)
        return (u8)((t & 31) < 3);
    if (!(hs & 1)) return 0;            // the half that stays in view
    // One wink per 64-frame cycle at a start that moves each cycle, so the
    // gap between winks runs 33-95 frames; it lasts 4-7 frames.
    start = (u8)(blind_noise[(u8)((t >> 6) + slot) & 31] & 31);
    return (u8)((u8)((t & 63) - start) >= (u8)(4 + ((hs >> 1) & 3)));
}

// oam_slot is written once at spawn (4 + slot, below 0x80) and read by
// nothing, so its top bit marks "taken off screen by Blind for this pass".
#define BLIND_HID 0x80

void blind_hide_begin(void) {
    u8 slot;
    entity_t *e = entities;
    for (slot = 0; slot < MAX_ENTITIES; ++slot, ++e) {
        if (e->type != ENT_ENEMY
            || (e->flags & (EF_ACTIVE | EF_ON_SCREEN)) != (EF_ACTIVE | EF_ON_SCREEN))
            continue;
        if (!blind_slot_hidden(slot)) continue;
        e->flags &= (u8)~EF_ON_SCREEN;
        e->oam_slot |= BLIND_HID;
    }
}

void blind_hide_end(void) {
    u8 slot;
    entity_t *e = entities;
    for (slot = 0; slot < MAX_ENTITIES; ++slot, ++e) {
        if (!(e->oam_slot & BLIND_HID)) continue;
        e->oam_slot &= (u8)~BLIND_HID;
        e->flags |= EF_ON_SCREEN;
    }
}


#define ENTITY_DRAW_SX(e) \
    ((u8)(FIX8_TO_INT((e)->x) - room_camera_x + 8))
#define ENTITY_DRAW_SY(e) \
    ((u8)(FIX8_TO_INT((e)->y) - room_camera_y + 16))
#include "game/entity_draw_fast.h"
#undef ENTITY_DRAW_SX
#undef ENTITY_DRAW_SY

// Per-frame OAM allocator. Player owns 0-3; entities are laid out from a
// cursor starting at 4 each frame (giant=16 tiles, 16x16=4, else 1), so no
// entity is pinned to a fixed slot — which also fixes the old latent overlap
// between the entity range and the boss overlay block. Logical iteration
// rotates so OAM/scanline overflow becomes fair, GB-authentic flicker rather
// than permanent invisibility; unused slots are parked off-screen.
void entity_draw_all(void) {
    u8 i;
    u8 oam = serpent_tail_active ? 16 : cinder_pack_active ? cinder_oam_end : 4;
    // room_draw guards and caps its own build. The other callers (hit-stop,
    // death beat, Pack resume, Riftwild phase) draw outside it. While a
    // large boss is up, guard this draw too, so a VBlank never shows it half
    // written, and cap it (#1028). Only then: the guard's bank-2 copy costs
    // time on every Riftwild frame, which moved the PyBoy pilot's route
    // there (test_pilot_shuttle_column, #1046).
    u8 own = (OAM_GUARD_BUILDING || large_boss_index == 255) ? 0 : 1;
    if (own) oam_guard_begin();
#define ENTITY_DRAW_RUN
#define ENTITY_DRAW_SX(e) \
    ((u8)(FIX8_TO_INT((e)->x) - room_camera_x + 8))
#define ENTITY_DRAW_SY(e) \
    ((u8)(FIX8_TO_INT((e)->y) - room_camera_y + 16))
#include "game/entity_draw_core.h"
#undef ENTITY_DRAW_RUN
#undef ENTITY_DRAW_SX
#undef ENTITY_DRAW_SY
    if (new_monsters_in_room || player_status_kind == QSTATUS_CONFUSION
        || confusion_swirl_live)
        new_monsters_draw();
    if (own) oam_cap_end();
}
