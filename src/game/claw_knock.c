#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
//
// #447: Claw Sword segments are parented to the hero and never travel
// (vx = vy = 0; only Sword Dive sets a leg direction), so a blade hit used to
// carry no knockback at all. A blade hit now knocks the body straight away
// from the hero's centre, which is the stab's aim and the spin's outward
// edge. The MAX Whirlwind keeps bodies in its ring for its once-per-
// revolution re-hit, so its blades still do not push. Kept out of
// combat_shot_hit.c because bank 16 is at its emergency floor.
#include <gb/gb.h>
#include "core/types.h"
#include "game/claw_knock.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/claw_forms.h"
#include "game/hexa_boss.h"
#include "game/rare_enemy.h"
#include "game/status.h"
#include "render/large_boss.h"
#include "enemies.h"

#define REAP_MAX_NEAR 18

static u8 claw_axis(i16 d) {
    return (d > 2) ? 2 : (d < -2) ? 0 : 1;
}

// Colossi, Wardens and champions, the Reaper, the Bellwarden, large and
// Hexa bosses, elites, alphas and rares: the bodies magic.c calls heavy.
static u8 claw_heavy(const entity_t *e) {
    u8 eid = e->ai_data[0];
    if (e->flags & (EF_ELITE | EF_ALPHA | EF_RARE)) return 1;
    if (eid == ENEMY_STONE_SENTINEL || eid == ENEMY_STAGE_REAPER) return 1;
    if (e->ai_data[2] == ENEMY_AUX_BELLWARDEN) return 1;
    if ((u8)(e - entities) == large_boss_index || hexa_boss_active) return 1;
    return 0;
}

// #210 slice 3: a MAX blade (Sword Dive, Whirlwind) carries the form only
// while the Claw Sword is worn. The MAX is the champion's, so after a weapon
// swap it stays the plain Fangclaw MAX.
static u8 claw_max_form(const entity_t *shot) {
    return (u8)(!(shot->ai_data[7] & SWORD_MAX_BLADE)
        || player_has_claw_sword());
}

u8 claw_knock_dir(const entity_t *shot, const entity_t *ej) BANKED {
    u8 ax, ay, reap;
    i16 dx, dy;
    if (shot->ai_data[6] != PROJ_AUX_WOLFKIN_FANG)
        return CLAW_KNOCK_NONE;
    reap = (u8)((shot->ai_data[7] & 0x80) && CLAW_FORM() == CLAW_REAP
        && !claw_heavy(ej));
    dx = (i16)(FIX8_TO_INT(ej->x) + (ej->hitbox >> 5) - (player.x + 8));
    dy = (i16)(FIX8_TO_INT(ej->y) + ((ej->hitbox & 0x0F) >> 1)
        - (player.y + 8));
    // MAX blades do not push: the Whirlwind keeps bodies in its ring for
    // the once-per-revolution re-hit. A Reapclaw Whirlwind drags them in
    // instead (slice 3), which keeps them under the blade as well. It has
    // no i-frames, so the drag stops REAP_MAX_NEAR px from his centre: the
    // inner blade piece still cuts there, and the body is not hauled onto
    // him for a contact hit.
    if (shot->ai_data[7] & SWORD_MAX_BLADE) {
        if (!reap || !player_has_claw_sword()) return CLAW_KNOCK_NONE;
        if (dx > -REAP_MAX_NEAR && dx < REAP_MAX_NEAR
            && dy > -REAP_MAX_NEAR && dy < REAP_MAX_NEAR)
            return CLAW_KNOCK_NONE;
    }
    ax = claw_axis(dx);
    ay = claw_axis(dy);
    // Reapclaw (#210): a spin hit drags a small body in toward the hero
    // instead of pushing it out. Contact only: no latch, no self-move, so
    // it is not the Hookshot. Stabs still push.
    if (reap) {
        ax = (u8)(2 - ax);
        ay = (u8)(2 - ay);
    }
    return (u8)(ax | (ay << 2));
}

// The shots a form reaches: the blade's stab and spin segments, the
// full-heart flick (the sword beam, #210 slice 2) and, while the Claw Sword
// is worn, the MAX blades (Sword Dive and Whirlwind, slice 3). Not the
// travelling Fang lanes (Will wave, Howl, Moonfang).
static u8 claw_form_shot(const entity_t *shot) {
    if (shot->ai_data[6] == PROJ_AUX_SWORD_BEAM) return 1;
    return (u8)(PROJ_IS_WOLFKIN_BLADE(shot) && claw_max_form(shot));
}

// #210 slice 4: a blade, flick or MAX hit of Rendclaw, Shardclaw or
// Reapclaw pops the form's own tile (window tile 14) instead of the shared
// impact. Fangclaw keeps the impact.
u8 claw_form_pop(const entity_t *shot) BANKED {
    return (u8)(CLAW_FORM() != CLAW_FANG && claw_form_shot(shot));
}

// #210: returning "owns" for heavy bodies as well skipped the
// proc where Rendclaw applies nothing, so a Rendclaw boss hit carried no
// status at all; its boss clears fell to 30/72 vs 39-40 for the other forms.
u8 claw_rend_status(const entity_t *shot, u8 enemy_idx) BANKED {
    if (!claw_form_shot(shot) || CLAW_FORM() != CLAW_REND) return 0;
    return claw_heavy(&entities[enemy_idx]) ? CLAW_REND_HEAVY : CLAW_REND_OWNS;
}

// Blade segments, the flick and the MAX blades (claw_form_shot): the
// travelling Fang lanes are authored, capped volleys with their own riders.
// Rendclaw bleeds ordinary bodies (never a boss-class one, and never over
// a status the hero's magic already put there); 48 frames of Bleed is at
// most 2 HP (status.c: 1 HP per 24 frames moved). A hit on a body already
// bleeding only tops up the timer: re-applying would zero the moved-frame
// counter and a steady flurry would never let it tick. Shardclaw bites
// heavy bodies for +1, before every damage cap.
u8 claw_form_hit(const entity_t *shot, u8 enemy_idx, u8 dmg) BANKED {
    const entity_t *ej = &entities[enemy_idx];
    u8 form;
    if (!claw_form_shot(shot)) return dmg;
    form = CLAW_FORM();
    if (form == CLAW_REND && !claw_heavy(ej)) {
        if (enemy_status_kind[enemy_idx] == QSTATUS_NONE)
            status_enemy_apply(enemy_idx, QSTATUS_BLEED, 48);
        else if (enemy_status_kind[enemy_idx] == QSTATUS_BLEED
            && enemy_status_ticks[enemy_idx] < 48)
            enemy_status_ticks[enemy_idx] = 48;
    } else if (form == CLAW_SHARD && claw_heavy(ej)) {
        dmg++;
    }
    return dmg;
}

// #544: a MAX Whirlwind blade (wolfkin_max.c). Its cuts and kills never
// freeze the world: the whirlwind is one continuous turn.
u8 claw_is_whirlwind(const entity_t *shot) BANKED {
    return (u8)(shot->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
        && (shot->ai_data[7] & (SWORD_MAX_BLADE | 0x80))
            == (SWORD_MAX_BLADE | 0x80));
}
