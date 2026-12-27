#pragma bank 67   /* pinned: autobank packs into the first bank with room and ignores its floor */
// Boss Rush rallies (late fights only, rush only). See rush_escalate.h and
// the "Late Boss Rush plan" page for the design.
//
// At 2/3 and 1/3 HP the boss roars (frozen, about 40 frames), enemy shots
// clear, and minions of its stage rise at warned corner sites. A ward goes
// up: player shots clink on the boss and its HP cannot fall below the rally
// threshold. The ward drops when the rally's own minions are dead, or after
// 480 frames, so no hero is ever locked out.
//
// A rally never starts during a Doom Strike (boss_doom.h): the omen is the
// only thing to read, and a roar would freeze it. It waits for the Doom's
// recovery to end. A Doom that comes due under a ward takes the ward down
// (#1712): the omen's own answer, tearing health away, must stay open. The
// rally's minions leave with it, and the rally counts as fought.
//
// The arena closers that shipped with #1130 (Fang Strike, a Rush Solar Grid,
// Unmaking) are gone: Briar Crown, the Sun Golem and the Unnamer have their
// own (boss bar v2, #1576), which run in the Rush too, and two at once could
// burn every safe square.

#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "content.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/rush_escalate.h"
#include "game/spawn_reach.h"
#include "game/golem_huge.h"
#include "game/hydra_huge.h"
#include "render/tiles.h"

// The whole state (rush_escalate.h). The fight's first tick (esc_tick)
// clears it.
u8 rush_esc_state[RUSH_ESC_BYTES];
// [0] rush_ward_slot1, [7..9] rush_minion_slot1: rush_escalate.h
#define esc_rallies     (rush_esc_state[1])  // bit0: 2/3 rally done, bit1: 1/3 rally done
#define esc_ward_hp     (rush_esc_state[2])  // HP floor while the ward is up
#define esc_ward_timer  (rush_esc_state[3])  // ward life in 2-frame steps
#define esc_roar        (rush_esc_state[4])  // roar frames left (boss frozen)
#define esc_sites       (rush_esc_state[5])  // corner bit mask of the minion sites
#define esc_clock       (rush_esc_state[6])  // the shimmer's and the ward timer's beat

#define STAGE_VOID    8u

// The stage's own minions. 0 = no rallies (Harkstone, Cinder Rex).
static const u8 minion_of[9] = {
    0, ENEMY_ROPE, 0, ENEMY_FROST_LANCER, ENEMY_BOG_TOAD,
    ENEMY_SHADE, ENEMY_SUNWHEEL, ENEMY_FLUTTERBAT, ENEMY_VOID_HALO,
};
// Corner sites inside the current view (the arena is wider than the
// screen), so the warning glow and the minions are seen where they rise.
static i16 site_x(u8 i) { return (i16)room_camera_x + ((i & 1) ? 128 : 16); }
static i16 site_y(u8 i) { return (i16)room_camera_y + ((i & 2) ? 96 : 24); }

static void clear_enemy_shots(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_PROJECTILE && !(entities[i].flags & EF_PLAYER_PROJ))
            entity_kill(i);
}

// The rally's own minions still standing. By slot, not by kind: the Frost
// Wyrm's and the Unnamer's own adds share a rally's kind. A dead minion's
// slot is forgotten at once: this runs before the boss's own tick, so an add
// that takes the slot later is not counted. In a Doom they leave instead, so
// the ward falls (#1712).
static u8 minions_alive(u8 id) {
    u8 k, s, n = 0;
    entity_t *m;
    for (k = 0; k < RUSH_MINIONS; ++k) {
        s = rush_minion_slot1[k];
        if (!s) continue;
        m = entities + (u8)(s - 1);
        if (m->type == ENT_ENEMY && (m->flags & EF_ACTIVE) && m->ai_data[0] == id) {
            if (!SCRATCH_DOOM[0]) { n++; continue; }
            entity_kill((u8)(s - 1));
        }
        rush_minion_slot1[k] = 0;
    }
    return n;
}

static void rally_start(entity_t *e, u8 bit) {
    u8 near = (u8)((player.x + 8 >= room_camera_x + 80 ? 1 : 0)
        | (player.y + 12 >= room_camera_y + 68 ? 2 : 0));
    esc_rallies |= bit;
    rush_ward_slot1 = (u8)(e - entities) + 1;
    esc_ward_hp = e->hp;
    esc_ward_timer = 240;
    esc_roar = 40;
    // Never the corner the hero is in. The first rally (and every Easy
    // rally) also spares the far corner: two minions from the sides.
    esc_sites = (u8)(0x0F & ~(1 << near));
    if (bit == 1 || RUN_IS_EASY()) esc_sites &= (u8)~(1 << (near ^ 3));
    e->ai_data[7] = 16;
    clear_enemy_shots();
    boss_voice(e->ai_data[2], BOSS_VOICE_PHASE);
    room_shake(2, 24);
}

static void rally_spawn(u8 id) {
    u8 i, idx, k;
    for (k = 0; k < RUSH_MINIONS; ++k) rush_minion_slot1[k] = 0;
    k = 0;
    for (i = 0; i < 4; ++i) {
        if (!(esc_sites & (1 << i))) continue;
        idx = enemy_spawn(id, (u8)(site_x(i) >> 3), (u8)(site_y(i) >> 3));
        if (idx == 0xFF) break;
        rush_minion_slot1[k++] = (u8)(idx + 1);   // at most 3 sites: rally_start
        fx_spawn(SPR_SHIELD_AURA, 5, site_x(i), site_y(i), 24);
    }
}

// The ward: HP floor, shimmer, and its ways down (minions, time, a Doom).
static void ward_tick(entity_t *e, u8 id) {
    static const i8 shim_x[4] = { 12, 28, 12, -4 };
    static const i8 shim_y[4] = { -4, 12, 28, 12 };
    u8 k;
    if (e->hp < esc_ward_hp) e->hp = esc_ward_hp;
    if (!(esc_clock & 7)) {
        k = (u8)((esc_clock >> 3) & 3);
        fx_spawn(SPR_SHIELD_AURA, 3, e->x + shim_x[k], e->y + shim_y[k], 8);
    }
    if (esc_clock & 1) esc_ward_timer--;
    if (minions_alive(id) && esc_ward_timer) return;
    rush_ward_slot1 = 0;
    e->ai_data[7] = 16;
    // SFX_WEAK is also a broken omen's sound: not at the start of one.
    if (!SCRATCH_DOOM[0]) sfx_play(SFX_WEAK);
}

static u8 esc_tick(entity_t *e) {
    u8 stage = e->ai_data[2], id, max, hp = e->hp;
    if (!e->x_frac) {
        // First tick of a fight (boss_phase_tick resets the same way).
        u8 k;
        for (k = 0; k < RUSH_ESC_BYTES; ++k) rush_esc_state[k] = 0;
    }
    if (stage > STAGE_VOID) return 0;
    id = minion_of[stage];
    if (!id) return 0;
    esc_clock++;

    max = e->ai_data[6];
    if (rush_ward_slot1) {
        if (hp < esc_ward_hp) e->hp = esc_ward_hp;
    } else if (!SCRATCH_DOOM[0]) {             // DOOM_IDLE (boss_doom.h)
        // x_frac is the act + 1 (boss_phase.c). The act lines (3/4, 1/2) lie
        // above the rally lines, but one hit can cross both: the act turns
        // first, or its clear-out of old adds would take the rally's.
        if (!(esc_rallies & 1)) {
            if (hp <= (u8)(max - max / 3) && e->x_frac >= 2) rally_start(e, 1);
        } else if (esc_rallies == 1 && hp <= (u8)(max / 3) && e->x_frac >= 3)
            rally_start(e, 2);
    }
    if (!rush_ward_slot1) return 0;
    if (esc_roar) {
        if (!((esc_roar - 1) & 7)) {
            u8 i;
            for (i = 0; i < 4; ++i)
                if (esc_sites & (1 << i))
                    fx_spawn(SPR_SHIELD_AURA, 5, site_x(i), site_y(i), 9);
        }
        if (!--esc_roar) rally_spawn(id);
        return 1;
    }
    ward_tick(e, id);
    return 0;
}

u8 rush_esc_tick(entity_t *e) BANKED {
    if (!(e->ai_data[3] & 1) || !esc_tick(e)) return 0;
    // A rally roar holds the boss: as for the phase stagger, a huge boss's
    // fists rest rather than freeze mid-attack.
    if (e->ai_data[2] == GOLEM_SKIN) golem_huge_tick(e, 1);
    else if (e->ai_data[2] == HYDRA_SKIN) hydra_huge_tick(e, 1);
    return 1;
}
