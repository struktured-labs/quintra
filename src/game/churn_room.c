#pragma bank 38
// The Turret Churn (#997). See churn_room.h for the room's contract. One
// file: layout, painter, entry, reset and the per-frame rules. Bank 38 has
// the room (banks 1-31 are full).

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/churn_room.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/projectile.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/hud.h"
#include "render/tiles.h"

extern u8 new_monsters_in_room;

u8 churn_door;
u8 churn_hp;
u8 churn_tt;
u8 churn_tell;
u8 churn_head;
u8 churn_lock;
u8 churn_pend;
u8 churn_shot;
u8 churn_flips;
static u8 churn_frame;
static u8 churn_on_plate;
static u8 churn_hit_cd;          // frames before the turret can be hurt again

#define WX(lx) ((u8)(CHURN_X0 + (lx)))
#define WY(ly) ((u8)(CHURN_Y0 + (ly)))
#define PX(lx) ((u8)(WX(lx) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))
#define SOLVED() (run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT)

// CHURN-LAYOUT-BEGIN (mirrored by scripts/test_churn_room.py)
// '#' wall  '.' floor  'X' turret slit (wall)  'S' gold door-switch, struck
// only by the turret's bolts  'g' churned side door  'G' prize plate
// 'R' entrance reset plate (a BG switch, #1003)
static const char churn_layout[CHURN_H][CHURN_W + 1] = {
    "#########XX###",
    "#....#.......#",   // nook | wing (the turret fires from row 1)
    "#.GG.#.......#",
    "#....g...SS..#",
    "#....g...SS..#",
    "#....#.......#",
    "######.......#",
    "#.RR.........#",   // hall: reset plate (2,7), pedestal (11,8)
    "#.RR.........#",
    "#............#",
    ".............#",   // entrance rows 10..11 (west wall)
    ".............#",
    "#............#",
    "##############",
};
// CHURN-LAYOUT-END

char churn_cell(u8 lx, u8 ly) BANKED {
    return (lx < CHURN_W && ly < CHURN_H) ? churn_layout[ly][lx] : '#';
}

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 want(char c) {
    switch (c) {
        case '.': return BGT_FLOOR;
        case 'X': return BGT_ARROW_TRAP;
        case 'S': return BGT_SWITCH_PRESSED;
        case 'R': return BGT_SWITCH;
        case 'g': return churn_door ? BGT_FLOOR : BGT_DOOR_LOCKED;
        case 'G': return SOLVED() ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    }
    return BGT_WALL;
}

static u8 attr_of(u8 t) {
    if (t == BGT_DOOR_LOCKED) return BGPAL_CRACK;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    if (t == BGT_WALL || t == BGT_ARROW_TRAP) return BGPAL_WALL;
    return BGPAL_FLOOR;
}

// Turn puzzle state into tiles. Live: only cells that changed, with VRAM.
static void paint(u8 live) {
    u8 x, y, t, attr;
    for (y = 0; y < CHURN_H; ++y)
        for (x = 0; x < CHURN_W; ++x) {
            t = want(churn_layout[y][x]);
            if (!live) { wset(WX(x), WY(y), t); continue; }
            if (room_tile_at_px((i16)(WX(x) << 3), (i16)(WY(y) << 3)) == t)
                continue;
            wset(WX(x), WY(y), t);
            attr = attr_of(t);
            wait_vbl_done();
            VBK_REG = 0;
            set_bkg_tiles(ROOM_BG_MAP_X(WX(x)), ROOM_BG_MAP_Y(WY(y)), 1, 1, &t);
            VBK_REG = 1;
            set_bkg_tiles(ROOM_BG_MAP_X(WX(x)), ROOM_BG_MAP_Y(WY(y)), 1, 1,
                &attr);
            VBK_REG = 0;
        }
}

static void kill_bolt(void) {
    entity_t *e;
    if (churn_shot == 0xFF) return;
    e = &entities[churn_shot];
    if ((e->flags & EF_ACTIVE) && e->type == ENT_PROJECTILE
        && !(e->flags & EF_PLAYER_PROJ)) entity_kill(churn_shot);
    churn_shot = 0xFF;
}

static void restore(void) {
    kill_bolt();
    churn_door = 0;
    churn_hp = CHURN_TURRET_HP;
    churn_tt = 60;
    churn_tell = 0;
    churn_head = 1;
    churn_lock = 0;
    churn_pend = 0;
    churn_on_plate = 0;
    churn_hit_cd = 0;
    rime_charge = 0;
    room_freeze_beats = 0;
}

// The pocket owns every hostile in this room: procgen's pack and its shots
// are cleared on entry, so the turret is the only threat.
static void sweep(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_ENEMY
            || (e->type == ENT_PROJECTILE && !(e->flags & EF_PLAYER_PROJ))) {
            entity_kill(i);
            continue;
        }
        // Anything procgen left where the pocket now stands is set down on
        // the open trail beside the entrance instead of inside a wall.
        if (e->type == ENT_PICKUP
            && e->x + 8 >= (i16)((CHURN_X0 - 4) * 8)
            && e->y + 8 >= (i16)(CHURN_Y0 * 8)) {
            e->x = 72;
            e->y = (i16)(PY(CHURN_ENTRY_Y) - (i16)(i << 1));
        }
    }
}

u8 churn_prepare(void) BANKED {
    u8 x, y;
    if (!procgen_current_room_is_large || room_world_width < ROOM_WIDE_W_PX
        || room_world_height < ROOM_WIDE_H_PX) return 0;
    churn_shot = 0xFF;
    sweep();
    // A plain skirmish cell: no wave, hold or return ambush adds bodies.
    room_encounter_kind = ENCOUNTER_SKIRMISH;
    room_return_echo_kind = 0;
    restore();
    paint(0);
    // An always-open apron west of the entrance, then a two-tile corridor
    // on the entrance rows back to the central trail (x 9..10).
    for (y = (u8)(CHURN_ENTRY_Y - 1); y <= (u8)(CHURN_ENTRY_Y + 2); ++y)
        for (x = (u8)(CHURN_X0 - 4); x < CHURN_X0; ++x)
            wset(x, WY(y), BGT_FLOOR);
    for (y = CHURN_ENTRY_Y; y <= (u8)(CHURN_ENTRY_Y + 1); ++y)
        for (x = 11; x < (u8)(CHURN_X0 - 4); ++x)
            wset(x, WY(y), BGT_FLOOR);
    churn_flips = 0;
    churn_frame = 0;
    rime_jagger_hold = 0;
    rime_resets = 0;
    rime_live = 4;
    new_monsters_in_room = 1;
    return 1;
}

void churn_reset(void) BANKED {
    restore();
    // Puzzle state only: HP, MP and run-long Pack charges are untouched.
    player.x = (i16)PX(1);
    player.y = (i16)(PY(CHURN_ENTRY_Y) - 4);
    if (player.iframes < 45) player.iframes = 45;
    rime_resets++;
    churn_on_plate = 1;
    paint(1);
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

// Hero hurtbox (x+5..x+10, y+9..y+14) against a box.
static u8 hero_hits(u8 bx, u8 by, u8 w, u8 h) {
    i16 hx = (i16)player.x + 5, hy = (i16)player.y + 9;
    if (hx + 6 <= (i16)bx || hx >= (i16)bx + w) return 0;
    if (hy + 6 <= (i16)by || hy >= (i16)by + h) return 0;
    return 1;
}

static void door_flip(void) {
    // A shut never lands on the hero: it waits until the doorway is clear.
    if (churn_door && hero_hits(PX(CHURN_DOOR_X), PY(CHURN_DOOR_Y), 8, 16))
        return;
    churn_pend = 0;
    churn_door ^= 1;
    churn_flips++;
    churn_lock = RUN_IS_EASY() ? 80 : 64;
    paint(1);
    sfx_play(churn_door ? SFX_DOOR : SFX_TICK);
}

static void fire(void) {
    u8 actor = status_enemy_actor;
    kill_bolt();
    // Not any enemy's shot: no status quirks ride on it.
    status_enemy_actor = 0xFF;
    if (churn_head)
        churn_shot = projectile_spawn_enemy((i16)PX(CHURN_TUR_X) + 5,
            (i16)PY(1), 0, 1, 1);
    else
        churn_shot = projectile_spawn_enemy((i16)PX(CHURN_TUR_X) - 8,
            (i16)PY(1) + 4, -1, 0, 1);
    status_enemy_actor = actor;
    sfx_play(SFX_FIRE);
}

static void turret_step(void) {
    u8 i, r;
    entity_t *e;
    if (!churn_hp) return;
    if (churn_hit_cd) churn_hit_cd--;
    // Player shots in the muzzle (the two cells under the slit) hurt it.
    // One attack is one hit (#1009): a claw combo or a bubble volley puts
    // several shots there at once, so after a hit the turret shrugs off
    // the rest for CHURN_HIT_CD frames, like an enemy's hit-flash. Every
    // shot that reaches the muzzle is still spent.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        e = &entities[i];
        if ((e->flags & (EF_ACTIVE | EF_PLAYER_PROJ))
            != (EF_ACTIVE | EF_PLAYER_PROJ) || e->type != ENT_PROJECTILE)
            continue;
        if (e->x + 6 <= (i16)PX(CHURN_TUR_X)
            || e->x >= (i16)PX(CHURN_TUR_X + 2)
            || e->y >= (i16)PY(3)) continue;
        entity_kill(i);
        if (churn_hit_cd) continue;
        churn_hit_cd = CHURN_HIT_CD;
        sfx_play(SFX_HIT);
        if (--churn_hp == 0) {
            // Destroyed: its bolts stop, and the door opens for good.
            kill_bolt();
            churn_tell = 0;
            churn_pend = 0;
            if (!churn_door) {
                churn_door = 1;
                churn_flips++;
                paint(1);
            }
            sfx_play(SFX_DEATH);
            room_shake(1, 12);
            return;
        }
    }
    // The live bolt landing on the gold switch flips the side door.
    if (churn_shot != 0xFF) {
        e = &entities[churn_shot];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PROJECTILE
            || (e->flags & EF_PLAYER_PROJ)) churn_shot = 0xFF;
        else if (e->x + 6 > (i16)PX(CHURN_SW_X)
            && e->x < (i16)PX(CHURN_SW_X + 2)
            && e->y + 6 > (i16)PY(CHURN_SW_Y)
            && e->y < (i16)PY(CHURN_SW_Y + 2)) {
            kill_bolt();
            churn_pend = 1;
        }
    }
    if (room_freeze_beats) return;          // a freeze holds the cadence
    if (churn_lock) { churn_lock--; return; }
    if (churn_tell) {
        if (!--churn_tell) fire();
        return;
    }
    if (--churn_tt) return;
    // 70% aimed: south (onto the switch) when the hero is below the
    // muzzle, west across the wing when level with it; 30% either way.
    r = rng_next_u8();
    if (r < 179)
        churn_head = (player.y + 12 >= (i16)PY(3)) ? 1 : 0;
    else churn_head = r & 1;
    churn_tell = RUN_IS_EASY() ? 32 : 24;
    churn_tt = (u8)((RUN_IS_EASY() ? 104 : 80) + (rng_next_u8() & 31));
    sfx_play(SFX_TICK);
}

static void solve(void) {
    run_state.dungeon_puzzles |= RUN_RIME_SOLVED_BIT;
    paint(1);
    sfx_play(SFX_PUZZLE);
    room_shake(1, 18);
    // Same reward as a mandatory puzzle: one physical Pack tool charge.
    // #1264: a puzzle's reward stays until the hero leaves the room.
    pickup_mark_persistent(pickup_spawn_item((u8)(22 + ((u8)run_state.run_seed + rime_cell) % 3),
        player.x, player.y));
}

void churn_tick(void) BANKED {
    u8 lx, ly, inside, on_plate;
    new_monsters_in_room = 1;
    churn_frame++;
    if (room_freeze_beats && !(churn_frame & 3)) room_freeze_beats--;

    lx = (u8)((u8)((player.x + 8) >> 3) - CHURN_X0);
    ly = (u8)((u8)((player.y + 12) >> 3) - CHURN_Y0);
    inside = (lx < CHURN_W && ly < CHURN_H) ? 1 : 0;

    // The reset plate answers the step onto it, never standing still.
    on_plate = (inside && (u8)(lx - CHURN_PLATE_X) < 2
        && (u8)(ly - CHURN_PLATE_Y) < 2) ? 1 : 0;
    if (on_plate && !churn_on_plate) {
        churn_reset();
        return;
    }
    churn_on_plate = on_plate;

    if (inside && !rime_charge && !room_freeze_beats
        && hero_hits(PX(CHURN_PED_X), PY(CHURN_PED_Y), 16, 16)) {
        rime_charge = 1;
        sfx_play_cue(SFX_CUE_STEP);
        // The freeze is one of three ways through (churn_room.h): the door
        // also opens by timing it or by silencing the turret. Say so, so
        // the pedestal does not read as the required tool (#1265).
        hud_show_word(NW_PIPES);
        hud_show_word(NW_OPTION);
    }

    if (inside && ly == CHURN_GOAL_Y && (u8)(lx - CHURN_GOAL_X) < 2
        && !SOLVED()) solve();

    turret_step();
    if (churn_pend) door_flip();
}
