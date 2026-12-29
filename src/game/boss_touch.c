#pragma bank 60   /* pinned: banks 1-31 are full (CLAUDE.md); lane 4's bank */
// Touching a boss (#1828). See boss_touch.h.
//
// "The bosses' body damage should hit way harder" (Carmelo, Dec 25). A touch
// used to be half a hit, cut by DEF, then by the stage's share: five seconds
// against Duskharrow cost nothing, and three bodies had no touch at all.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "game/boss_floor.h"
#include "game/boss_touch.h"
#include "game/bogheart.h"
#include "game/briar_crown.h"
#include "game/curse.h"
#include "game/enemy_ai.h"
#include "game/fight_relief.h"
#include "game/frost_wyrm.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/hexa_boss.h"
#include "game/kiln_pack.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/sun_golem.h"
#include "input/input.h"
#include "render/reaper_anim.h"
#include "render/tiles.h"

// ------------------------------------------------------------ the numbers

// Half-hearts, by fight: stages 1 to 9, then Hexa Dragmar. A floor after DEF
// and every other cut. Two hearts on most bosses, one on Easy (#1997: "if you
// take damage from touching a boss, that should be pretty painful"). #1828 set
// one heart, and half for Briar Crown, the Kiln King and the Blood Hydra.
// Harkstone's sweeping body costs one and a half: at two hearts average players
// with a strong build won 4 fights of 10 where they had won 7.
#define BOSS_TOUCH_SWEEPS 3
// Briar Crown and the Kiln King one heart, still double #1828's half: their
// bodies fill the arena, and at one and a half they won 0 and 1 fights of 10
// (strong build, seeds 9201-9202) where main won 8 and 4.
#define BOSS_TOUCH_WIDE 2
#ifndef BOSS_TOUCH_NORMAL
#define BOSS_TOUCH_NORMAL { BOSS_TOUCH_SWEEPS, BOSS_TOUCH_WIDE, BOSS_TOUCH_WIDE,  4, 4, 4,  4, 4, 4,  4 }
#endif
#ifndef BOSS_TOUCH_EASY
#define BOSS_TOUCH_EASY   { 2, 2, 2,  2, 2, 2,  2, 2, 2,  2 }
#endif
// On Normal, above a plain touch: a body strike (the Golem's fused slam), and
// a signature attack (Rimeweaver's fangs, #1756: two hearts).
#define BOSS_STRIKE_EXTRA    1
#define BOSS_SIGNATURE_EXTRA 2
// Passes without another hit: time to walk 60 px away.
#define BOSS_TOUCH_IFRAMES      60
// Ticks after a body shuts (or lands) before it hurts: a hero who was in
// close, striking it open, has time to step off.
#define BOSS_TOUCH_ARM          48
#define BOSS_TOUCH_IFRAMES_EASY 180

static const u8 cost_normal[10] = BOSS_TOUCH_NORMAL;
static const u8 cost_easy[10] = BOSS_TOUCH_EASY;

u8 boss_touch_cost(u8 touch) BANKED {
    // The descent meets the nine again, in order.
    u8 k = hexa_boss_active ? 9 : (u8)(run_state.bosses_beaten % 9);
    if (RUN_IS_EASY()) return cost_easy[k];
    k = cost_normal[k];
    if (touch == TOUCH_STRIKE) k += BOSS_STRIKE_EXTRA;
    if (touch == TOUCH_SIGNATURE) k += BOSS_SIGNATURE_EXTRA;
    if (player_status_kind == QSTATUS_BRITTLE) ++k;
    return (u8)(k + curse_incoming_bonus());
}

// A graze (a landing the cracks warned of, a Kilnback): half a touch.
static u8 graze(void) {
    u8 k = (u8)(boss_touch_cost(TOUCH_BODY) >> 1);
    return k ? k : 1;
}

// Never all of a full life at once (#1997): a hero at full health keeps half a
// heart, whatever the touch costs. Then the throw and the safety time.
static u8 spared(u8 taken) {
    if (player.hp == player.hp_max && taken >= player.hp) return (u8)(player.hp - 1);
    return taken;
}

u8 boss_touch_taken(u8 taken, u8 touch) BANKED {
    u8 cost;
    // The descent keeps the full price for a graze too (#1823).
    if (touch == TOUCH_GRAZE && run_state.bosses_beaten >= BOSSES_TO_WIN) touch = TOUCH_BODY;
    cost = touch == TOUCH_GRAZE ? graze() : boss_touch_cost(touch);
    if (RUN_IS_EASY() || touch == TOUCH_GRAZE) return spared(cost);
    if (run_state.bosses_beaten == HYDRA_SKIN) return spared(cost);   // a bite is no more
    // Half a hit, as before, where that is more.
    taken = (u8)((taken + 1) >> 1);
    return spared(taken > cost ? taken : cost);
}

u8 boss_touch_iframes(void) BANKED {
    return RUN_IS_EASY() ? BOSS_TOUCH_IFRAMES_EASY : BOSS_TOUCH_IFRAMES;
}

u8 boss_touch_hurt(u8 touch) BANKED {
    u8 taken;
    if (player.iframes || player.shield_timer) return 0;
    taken = spared(touch == TOUCH_GRAZE ? graze() : boss_touch_cost(touch));
    player.hp = player.hp > taken ? (u8)(player.hp - taken) : 0;
    player.iframes = boss_touch_iframes();
    if (fight_hurt_feedback(taken, SFX_HURT)) boss_touch_felt();
    return 1;
}

// Every hit of a boss's body comes here, whoever dealt it (#1998): its own
// heavy sound over the ordinary hurt one, and a harder shake. Never a flash.
void boss_touch_felt(void) BANKED {
    sfx_boss_body();
    room_shake(2, 10);
}

// ------------------------------------------------------------ the throw

void bane_brute_apply_knockback(i8 kx, i8 ky) BANKED;    // enemy_new_ai.c

// Good ground to land on: not a hazard, whatever else is there. In Briar's
// arena, neither another strand of the hedge nor live thorn (one mistake, two
// hits).
static u8 landed_well(void) {
    u8 tx = (u8)((u8)(player.x + 8) >> 3), ty = (u8)((u8)(player.y + 12) >> 3);
    u8 t = room_tile_at_px(player.x + 8, player.y + 12);
    if (serpent_tail_active && serpent_bad_landing()) return 0;
    return !boss_floor_at(0, tx, ty) && t != BGT_SPIKES;
}

// The Bane Brute's shove (18 px, a pixel at a time through collision, never
// out of a door), away from the body first; if a wall or a burning floor is
// there, to a side; then back the other way. A throw that gets nowhere good
// is taken back, so the hero never lands in a wall (#1825) or a fire.
void boss_touch_throw(i16 cx, i16 cy) BANKED {
    i16 dx = (i16)player.x + 8 - cx, dy = (i16)player.y + 12 - cy;
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    u8 px = (u8)player.x, py = (u8)player.y, way, bx = px, by = py;
    i8 sx = dx < 0 ? -1 : 1, sy = dy < 0 ? -1 : 1, fx, fy;
    for (way = 0; way < 4; ++way) {
        // 0 the long way out, 1 the short one, 2 and 3 their opposites
        u8 across = way & 1;
        if ((ax > ay) ^ across) { fx = sx; fy = 0; }
        else { fx = 0; fy = sy; }
        if (way & 2) { fx = (i8)-fx; fy = (i8)-fy; }
        bane_brute_apply_knockback(fx, fy);
        if ((u8)((u8)player.x - px + 9) >= 19 || (u8)((u8)player.y - py + 9) >= 19) {
            if (landed_well()) return;
        } else if (landed_well()) {         // short, but the best so far
            bx = (u8)player.x;
            by = (u8)player.y;
        }
        player.x = px;
        player.y = py;
    }
    player.x = bx;
    player.y = by;
}

void boss_touch_throw_from(const entity_t *e) BANKED {
    if (GOLEM_STATUE_FLAG() && gh_box_w)
        boss_touch_throw((i16)(gh_box_x * 8) + (i16)(gh_box_w * 4),
                         (i16)(gh_box_y * 8) + (i16)(gh_box_h * 4));
    else boss_touch_throw(e->x + 12, e->y + 12);
}

u8 boss_touch_at(i16 cx, i16 cy, u8 touch) BANKED {
    if (!boss_touch_hurt(touch)) return 0;
    if (touch != TOUCH_GRAZE) boss_touch_throw(cx, cy);
    return 1;
}

u8 boss_touch_walks_into(i16 cx, i16 cy) BANKED {
    i16 dx = (i16)player.x + 8 - cx, dy = (i16)player.y + 12 - cy;
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    // The longer way alone: a hero who runs along a body is not walking in.
    if (ax >= ay && (input_keys & (dx < 0 ? J_RIGHT : J_LEFT))) return ax != 0;
    return ay >= ax && ay && (input_keys & (dy < 0 ? J_DOWN : J_UP));
}

void boss_touch_pack(u8 count) BANKED {
    u8 px = (u8)(player.x + 8), py = (u8)(player.y + 12), i;
    if (player.iframes || player.shield_timer) return;
    // The vent lies open among them, and the close heroes strike it there: as
    // on every boss, no body hurts then, nor until they could step off.
    if (!boss_touch_armed(CINDER_PACK_RESTS())) return;
    for (i = 0; i < count; ++i) {
        u8 x = cinder_pack_x[i], y = cinder_pack_y[i];
        if (px < (u8)(x + 1) || px >= (u8)(x + 15)
            || py < (u8)(y + 4) || py >= (u8)(y + 18)) continue;
        // Off a drill's marked charge nothing warns of them, and they walk over
        // whoever stands there (91 of 125 touches traced): only a hero who
        // walks into one pays.
        if (!(cinder_pattern >= KP_WALL && (u8)(cinder_timer - 36) < 84)
            && !boss_touch_walks_into(x + 8, y + 11)) continue;
        // Half a heart, not the King's own full one: at a heart each the pack
        // left the skilled pilot no win on stage 3 (#1828).
        // #1753: one still walking to its place (no tell yet), or standing by
        // while the vent is open (the close heroes' way in), does not throw.
        if (boss_touch_hurt(TOUCH_GRAZE) && (u8)(cinder_timer - 36) < 84)
            boss_touch_throw(x + 8, y + 8);
        return;
    }
}

// ------------------------------------------------------------ sprite bodies

// Per skin: the drawn body from the core's corner, x, width, y, height (px).
// Duskharrow without the scythe and the torn hem, The Unnamer's trunk. Never
// past the pilot's box for a giant (run_pyboy_checkpoints.void_body_touch).
static const u8 sprite_skin[3]   = { 1, 5, 8 };
static const u8 sprite_box[3][4] = {
    { 3, 26, 4, 17 }, { 7, 20, 2, 26 }, { 2, 30, 4, 22 }
};

u16 boss_open_at;

u8 boss_sprite_slot = 255;

u8 boss_touch_armed(u8 open) BANKED {
    BOSS_LIES_OPEN(open);
    return (u16)(sys_time - boss_open_at) >= BOSS_TOUCH_ARM;
}

// Ticks after a jump of The Unnamer's (it makes one every 36) before it hurts:
// an average player takes 21 to see where it came down.
#define UNNAMER_LANDED 24

// How far the hero walks between two contact tests, and a pixel over.
#define WALKED_IN 3

static u8 sprite_hit(const entity_t *e) {
    const u8 *b = sprite_box[0];
    i16 x = player.x - e->x, y = player.y - e->y;
    u8 k;
    for (k = 0; k < 3; ++k, b += 4) {
        if (sprite_skin[k] != e->ai_data[2]) continue;
        if (!boss_touch_armed(sprite_skin[k] == 1 && br_bloom)) return TOUCH_NONE;
        // Folding away or a wisp: nothing there to run into.
        if (sprite_skin[k] == 5 && reaper_loaded >= REAPER_POSE_FOLD) return TOUCH_NONE;
        // The hero's 6x6 middle, x + 5 and y + 9 (entity.c's contact box).
        x += 11 - b[0];
        y += 15 - b[2];
        if (x <= 0 || x >= (i16)(b[1] + 6) || y <= 0 || y >= (i16)(b[3] + 6))
            return TOUCH_NONE;
        // Briar's crown crawls the whole arena, over whoever stands there. As
        // with a wall of a body that slides up: the hero is thrown clear for
        // nothing, unless they walked into it or it lunged (#1857: a hero pays
        // for walking into a boss, not for being walked over; #1997 tried a
        // graze here and the crown won 0 fights of 10). It comes 8 px at a
        // time: a hero who walked in was outside it a step ago.
        if (input_keys & J_RIGHT) x -= WALKED_IN;
        if (input_keys & J_LEFT) x += WALKED_IN;
        if (input_keys & J_DOWN) y -= WALKED_IN;
        if (input_keys & J_UP) y += WALKED_IN;
        if (sprite_skin[k] == 1 && e->state != BRIAR_ST_DASH
            && x > 0 && x < (i16)(b[1] + 6) && y > 0 && y < (i16)(b[3] + 6)) {
            boss_touch_throw(e->x + 16, e->y + 12);
            return TOUCH_NONE;
        }
        return TOUCH_BODY;
    }
    return TOUCH_NONE;
}

u8 boss_touch_sprite(const entity_t *e) BANKED {
    // The Unnamer comes down anywhere, unannounced, also right before a hero
    // on the run: time to see it and stop (its timer starts at each jump).
    if (e->ai_data[2] == 8 && e->state_timer < UNNAMER_LANDED) return TOUCH_NONE;
    return sprite_hit(e);
}

void boss_touch_landed(const entity_t *e) BANKED {
    if (!sprite_hit(e)) return;
    // #1872: 30 ticks of safety alone only put the bill off. A hero who stood
    // there paid the full heart when they ran out, six ticks before the next
    // jump (57 of 99 touches, traced). They keep them, to walk on.
    if (player.iframes < 30) player.iframes = 30;
    boss_touch_throw(e->x + 17, e->y + 15);
}

// ------------------------------------------------------------ solid bodies

// The first and last drawn column of each row: a body blocks as a box, but
// its empty corners never hurt.
static const u8 wyrm_span[6] = { 0x27, 0x18, 0x18, 0x09, 0x09, 0x18 };
static const u8 bog_span[7]  = { 0x27, 0x18, 0x08, 0x18, 0x18, 0x27, 0x36 };
static const u8 golem_span[8] = { 0x25, 0x25, 0x07, 0x07, 0x07, 0x07, 0x16, 0x16 };

u8 boss_touch_solid(u8 skin) BANKED {
    const u8 *span;
    u8 open;
    i16 l, r, t, b, x0, x1, y0, y1;
    u8 row, last, c0, c1;
    if (!GOLEM_STATUE_FLAG() || !gh_box_w) return TOUCH_NONE;
    if (skin == WYRM_SKIN) {
        open = wy_open || wy_sunk || wy_dead || wy_mode == WM_DOOM;
        span = wyrm_span;
    } else if (skin == BOG_SKIN) {
        open = bog_open || bog_dead || bog_doom;
        span = bog_span;
    } else {
        open = sg_open || sg_fuse || sg_mode;
        span = golem_span;
    }
    if (!boss_touch_armed(open)) return TOUCH_NONE;
    l = (i16)(gh_box_x * 8);
    r = l + (i16)(gh_box_w * 8);
    t = (i16)(gh_box_y * 8);
    b = t + (i16)(gh_box_h * 8);
    // The feet box that collides, grown by the pixel it is held off by.
    x0 = player.x + 1;
    x1 = player.x + 14;
    y0 = player.y + 7;
    y1 = player.y + 16;
    if (x1 < l || x0 >= r || y1 < t || y0 >= b) return TOUCH_NONE;
    // Corner to corner is not a touch.
    if ((x1 == l || x0 == r - 1) && (y1 == t || y0 == b - 1)) return TOUCH_NONE;
    c0 = x0 <= l ? 0 : (u8)((x0 - l) >> 3);
    c1 = x1 >= r ? (u8)(gh_box_w - 1) : (u8)((x1 - l) >> 3);
    row = y0 <= t ? 0 : (u8)((y0 - t) >> 3);
    last = y1 >= b ? (u8)(gh_box_h - 1) : (u8)((y1 - t) >> 3);
    for (; row <= last; ++row)
        if (c1 >= (span[row] >> 4) && c0 <= (span[row] & 15)) return TOUCH_BODY;
    return TOUCH_NONE;
}

void boss_touch_arrived(u8 skin) BANKED {
    if (boss_touch_solid(skin)) boss_touch_throw_from(&entities[0]);
}
