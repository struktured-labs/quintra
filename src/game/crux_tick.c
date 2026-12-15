#pragma bank 27
// The Ember Crucible (#325): per-frame rules. See crux_room.h.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/crux_room.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "content.h"

extern u8 new_monsters_in_room;
u8 enemy_spawn(u8 enemy_content_id, u8 tile_x, u8 tile_y) BANKED;

static u8 crux_frame;
static char crux_last;          // layout cell under the hero last frame
static u8 crux_on_plate;

#define WX(lx) ((u8)(CRUX_X0 + (lx)))
#define WY(ly) ((u8)(CRUX_Y0 + (ly)))
#define PX(lx) ((u8)(WX(lx) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))
#define LANE_TOP PY(CRUX_LANE_Y)

// Hero hurtbox (x+5..x+10, y+9..y+14) against a 16x16 box.
static u8 hero_on(u8 bx, u8 by) {
    i16 hx = (i16)player.x + 5, hy = (i16)player.y + 9;
    if (hx + 6 <= (i16)bx || hx >= (i16)bx + 16) return 0;
    if (hy + 6 <= (i16)by || hy >= (i16)by + 16) return 0;
    return 1;
}

// pack 1: the hall plate's ambush, in the arena. pack 2: the key trap, in
// the vault. Three bodies each from the Ember Depths roster; gates shut
// until none is left.
static const u8 pack_id[5] = {
    ENEMY_ORC, ENEMY_BOMBER, ENEMY_CINDER_KITE,
    ENEMY_ORC, ENEMY_CINDER_KITE,
};
static const u8 pack_x[5] = { 6, 10, 8, 3, 1 };
static const u8 pack_y[5] = { 1, 1, 3, 4, 6 };

static void start_fight(u8 which) {
    u8 i = (which == 1) ? 0 : 3, end = (which == 1) ? 3 : 5;
    if (crux_done & which) return;
    crux_fight = which;
    crux_gates = (which == 1) ? 3 : 2;
    for (; i < end; ++i)
        enemy_spawn(pack_id[i], WX(pack_x[i]), WY(pack_y[i]));
    crux_paint(1);
    sfx_play(SFX_ROAR);
    room_shake(1, 12);
}

static void toggle(void) {
    crux_phase ^= 1;
    // A crystal never rises through the Jagger: it is set to whichever side
    // of the pen wall most of it already stands on.
    if (crux_phase) {
        if (rime_jx + 8 < PX(CRUX_PEN_X + 1)) {
            if (rime_jx > PX(CRUX_PEN_X - 2)) rime_jx = PX(CRUX_PEN_X - 2);
        } else if (rime_jx < PX(CRUX_PEN_X + 2))
            rime_jx = PX(CRUX_PEN_X + 2);
    }
    crux_paint(1);
    sfx_play(SFX_DOOR);
    room_shake(1, 8);
}

static void jagger_step(u8 inside) {
    u8 lo = PX(1), hi = PX(CRUX_W - 3), target;
    if (rime_jagger_hold) { rime_jagger_hold--; return; }
    // Half the hero's pace: it can be led away and outrun.
    if (room_freeze_beats || (crux_frame & 1)) return;
    if (crux_phase) {
        if (rime_jx < PX(CRUX_PEN_X)) hi = PX(CRUX_PEN_X - 2);
        else lo = PX(CRUX_PEN_X + 2);
    }
    target = PX(CRUX_HOME_X);
    if (inside) target = (player.x < (i16)lo) ? lo
        : (player.x > (i16)hi) ? hi : (u8)player.x;
    if (target < lo) target = lo;
    if (target > hi) target = hi;
    if (rime_jx < target) rime_jx++;
    else if (rime_jx > target) rime_jx--;
}

void crux_tick(void) BANKED {
    u8 lx, ly, inside, on_plate, relic;
    char c;
    new_monsters_in_room = 1;
    crux_frame++;
    if (room_freeze_beats && !(crux_frame & 3)) room_freeze_beats--;

    lx = (u8)((u8)((player.x + 8) >> 3) - CRUX_X0);
    ly = (u8)((u8)((player.y + 12) >> 3) - CRUX_Y0);
    inside = (lx < CRUX_W && ly < CRUX_H) ? 1 : 0;
    c = crux_cell(lx, ly);

    on_plate = (inside && (u8)(lx - CRUX_PLATE_X) < 2
        && (u8)(ly - CRUX_PLATE_Y) < 2) ? 1 : 0;
    if (on_plate && !crux_on_plate) {
        crux_reset();
        crux_on_plate = 1;
        crux_last = '.';
        return;
    }
    crux_on_plate = on_plate;

    // Plates answer the step onto them, never standing still.
    if (c != crux_last) {
        if (c == 'S') toggle();
        else if (c == 'P') start_fight(1);
        else if (c == 'T' && !crux_fight) {
            // Pads are a matched pair: the nook's sends to the vault's.
            if (ly == 3) { player.x = (i16)PX(2); player.y = (i16)PY(5); }
            else { player.x = (i16)PX(14); player.y = (i16)PY(2); }
            if (player.iframes < 30) player.iframes = 30;
            sfx_play(SFX_PORTAL);
        }
    }
    crux_last = c;

    if (inside && !rime_charge && !room_freeze_beats
        && hero_on(PX(CRUX_PED_X), PY(CRUX_PED_Y))) {
        rime_charge = 1;
        sfx_play(SFX_COIN);
    }

    if (!crux_key && hero_on(PX(CRUX_KEY_X), PY(CRUX_KEY_Y))) {
        crux_key = 1;
        sfx_play(SFX_SIGIL);
        start_fight(2);
    }
    if (crux_key == 1 && lx == (u8)(CRUX_DOOR_X - 1)
        && (u8)(ly - CRUX_DOOR_Y) < 2) {
        crux_key = 2;
        run_state.dungeon_puzzles |= RUN_RIME_SOLVED_BIT;
        crux_paint(1);
        sfx_play(SFX_PUZZLE);
        room_shake(1, 18);
        // One Pack tool charge, as a mandatory puzzle pays, and one relic
        // for the two fights. #1264: both stay until the hero leaves the
        // room. Never the Iron Heart (#1276): a seed that would roll it
        // gets Tough Skin.
        pickup_mark_persistent(pickup_spawn_item(
            (u8)(22 + (u8)run_state.run_seed % 3), (i16)PX(15), (i16)PY(15)));
        relic = (u8)(10 + (u8)(run_state.run_seed >> 8) % 10);
        if (relic == ITEM_INDEX_IRON_HEART) relic = 13;
        pickup_mark_persistent(pickup_spawn_item(relic, (i16)PX(15), (i16)PY(17)));
    }

    if (crux_fight && !entity_enemy_count) {
        crux_done |= crux_fight;
        crux_fight = 0;
        crux_gates = 0;
        crux_paint(1);
        sfx_play(SFX_CLEAR);
    }

    // The key rides above the hero once taken; the matching glyph marks
    // its door until the door is open (drawn by the Rime extras pass).
    if (!crux_key) { crux_kx = PX(CRUX_KEY_X) + 4; crux_ky = PY(CRUX_KEY_Y) + 4; }
    else if (crux_key == 1) {
        crux_kx = (u8)(player.x + 4);
        crux_ky = (u8)(player.y - 9);
    } else crux_kx = 0;

    jagger_step(inside);
    rime_jagger_hazards((inside && (i16)player.y + 15 > (i16)LANE_TOP
        && (i16)player.y + 9 < (i16)LANE_TOP + 16) ? 1 : 0);
}
