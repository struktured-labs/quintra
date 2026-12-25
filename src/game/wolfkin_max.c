#pragma bank 55   /* off bank 32 for headroom (#1682) */

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/loop.h"
#include "input/input.h"
#include "game/picsean_vortex.h"
#include "game/room.h"
#include "game/will_levels.h"
#include "game/will_maxfx.h"
#include "game/wolfkin_max.h"
#include "game/wolfkin_sword.h"
#include "game/wolfkin_wave.h"
#include "render/tiles.h"
#include "content.h"

// Wolfkin full-Will MAX: Sword Dive (d-pad + A) and Whirlwind (A alone).
// Spec: docs/superpowers/specs/2026-12-03-wolfkin-max-dive-spin.md (#438)

u8 wolfkin_max_mode;
i8 wolfkin_max_leg_dx, wolfkin_max_leg_dy;
i16 wolfkin_max_origin_x, wolfkin_max_origin_y;
u16 wolfkin_max_spin_ticks;

static u8 blade[4];

// Blade shapes match wolfkin_sword.c: stab 4 cardinal / 3 diagonal pieces,
// spin 3 pieces plus the trailing arc.
static u8 blade_spawn(u8 dir, u8 spin, u8 dmg) {
    u8 n, i, j, free = 0;
    n = (spin || !(dir & 1)) ? 4 : 3;
    for (j = 0; j < MAX_ENTITIES; ++j)
        if (!(entities[j].flags & EF_ACTIVE)) ++free;
    for (i = 0; i < 4; ++i) blade[i] = 0xFF;
    if (free < n) return 0;
    // The MAX belongs to the champion, not the held weapon: load the blade
    // art even after a weapon swap (reserved bank-1 OBJ 144..159).
    wolfkin_sword_tiles_load();
    wolfkin_sword_latch_reset();
    sword_vane_n = 0;
    for (i = 0; i < n; ++i) blade[i] = wolfkin_sword_spawn_max(dir, spin, i, dmg);
    return n;
}
// WRAM is at its stack floor (check_rom_layout.py): a dive and a whirlwind
// never run at once, so their state shares two bytes. The dive's aim is
// wolfkin_max_leg_dx/dy on the way out (negated on the way back).
static union {
    // travelled px, counted from the reach a lower mastery level leaves out
    // (#1682), so every level turns at the full reach. #543: the cardinal
    // facing at the cast, plus DIVE_GUARDED. The return leg faces the other
    // way and landing restores it.
    struct { u8 travelled, facing; } dive;
    // #544: the phase in video frames (2 per heading, 16 per turn), so
    // the blade keeps real time when the room loop lags a frame.
    struct { u8 clock, phase; } spin;
} mx;
#define travelled   (mx.dive.travelled)
#define dive_facing (mx.dive.facing)
#define DIVE_GUARDED 0x80     // L1: a frontal guard, no i-frames
#define spin_clock  (mx.spin.clock)
#define spin_phase  (mx.spin.phase)

u8 room_step_ok(i16 x, i16 y) BANKED;
u8 room_input_dir8(u8 keys, u8 facing) BANKED;

#define PAD_MASK (J_LEFT | J_RIGHT | J_UP | J_DOWN)

// room_tick masks only A/B (talk and shop latches), never the pad, so the
// frame's input_keys (attract demos included) decides dive vs whirlwind.
u8 wolfkin_max_pad_neutral(void) BANKED {
    return (u8)!(input_keys & PAD_MASK);
}

// Our segment and still the same blade: a room change clears the table and
// may hand the slot to something else, which must never be touched.
static u8 blade_ok(u8 s) {
    entity_t *e;
    if (s == 0xFF) return 0;
    e = &entities[s];
    return (e->flags & (EF_ACTIVE | EF_PLAYER_PROJ)) == (EF_ACTIVE | EF_PLAYER_PROJ)
        && e->type == ENT_PROJECTILE
        && e->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
        && (e->ai_data[7] & SWORD_MAX_BLADE);
}

// Keep the blade alive another few ticks. Returns how many segments remain.
static u8 blade_hold(void) {
    u8 i, n = 0;
    for (i = 0; i < 4; ++i) {
        if (!blade_ok(blade[i])) {
            blade[i] = 0xFF;
            continue;
        }
        entities[blade[i]].state_timer = 8;
        entities[blade[i]].hp = 200;
        ++n;
    }
    return n;
}

static void blade_drop(void) {
    u8 i;
    for (i = 0; i < 4; ++i) {
        if (blade_ok(blade[i])) entity_kill(blade[i]);
        blade[i] = 0xFF;
    }
}

// Player facing (S, E, N, W = 0..3) for dir8 `dir` rounded clockwise to a
// cardinal: quarter c = 0 N, 1 E, 2 S, 3 W, and N/S swap places.
static u8 dir_face(u8 dir) {
    u8 c = (u8)(((dir + 1) >> 1) & 3);
    return (c & 1) ? c : (u8)(c ^ 2);
}

// The aim the whirlwind was cast with, kept by every piece (ai_data[7]).
static u8 spin_aim(void) {
    u8 i;
    for (i = 0; i < 4; ++i)
        if (blade_ok(blade[i])) return (u8)(entities[blade[i]].ai_data[7] & 7);
    return 0xFF;
}

// Each piece's age is the shared phase (17..32 maps onto one revolution in
// wolfkin_sword.c's loop_age), so all four always draw one heading. The
// body turns with the blade (#544 playtest: a blade circling a hero who
// kept facing east read as stepped, not as a spin): each quarter turn shows
// that facing's walk view, so the 8 blade notches and 4 body views turn
// together like a classic spin attack. The body is drawn before this tick,
// so on screen it faces each cardinal as the blade crosses it and holds
// that view through the following diagonal.
static void spin_pose(void) {
    u8 i, aim = spin_aim();
    for (i = 0; i < 4; ++i)
        if (blade_ok(blade[i]))
            entities[blade[i]].ai_data[0] = (u8)(17 + (spin_phase & 15));
    if (aim != 0xFF)
        player.facing = dir_face((u8)(aim + ((spin_phase & 15) >> 1)));
}

// A dive ending (or replaced) gives back the facing it took at the cast.
static void dive_unface(void) {
    if (wolfkin_max_mode == WOLFKIN_MAX_OUT
        || wolfkin_max_mode == WOLFKIN_MAX_BACK)
        player.facing = (u8)(dive_facing & 3);
}

static void finish(void) {
    // A whirlwind gives back the facing it was cast with (the blade's aim,
    // so read it before the drop).
    if (wolfkin_max_mode == WOLFKIN_MAX_SPIN) {
        u8 aim = spin_aim();
        if (aim != 0xFF) player.facing = dir_face(aim);
    }
    blade_drop();
    dive_unface();
    if (wolfkin_max_mode == WOLFKIN_MAX_SPIN) {
        // The lock of the level that was cast, stashed by begin_spin.
        picsean_vortex_ready_at = (u16)(picsean_vortex_ready_at + loop_frame_counter);
        picsean_vortex_slow_charge = 1;
    }
    else if (dive_facing & DIVE_GUARDED) wolfkin_wave_guard_ticks = 0;
    // The dive's own i-frames (held at 3) end on landing; a larger grant
    // earned mid-dive (Convergence, an Oath) is left to run out.
    else if (player.iframes <= 3) player.iframes = 0;
    wolfkin_max_mode = WOLFKIN_MAX_IDLE;
    wolfkin_max_leg_dx = wolfkin_max_leg_dy = 0;
    player.fire_cooldown = WOLFKIN_MAX_RECOVERY;
}

void wolfkin_max_cancel(void) BANKED { finish(); }

u8 wolfkin_max_begin_spin(u8 damage) BANKED {
    u8 dmg = (u8)(damage + 2);
    if (dmg < WOLFKIN_SPIN_DMG_MIN) dmg = WOLFKIN_SPIN_DMG_MIN;
    if (dmg > WOLFKIN_SPIN_DMG_MAX) dmg = WOLFKIN_SPIN_DMG_MAX;
    dive_unface();
    if (wolfkin_max_mode) blade_drop();
    if (!blade_spawn(room_input_dir8(0, player.facing), 1, dmg)) return 0;
    wolfkin_max_mode = WOLFKIN_MAX_SPIN;
    // Latched before this cast's XP, or a kill mid-spin, can raise the level.
    wolfkin_max_spin_ticks = will_levels_spin_ticks();
    picsean_vortex_slow_charge = 0;
    picsean_vortex_ready_at = will_levels_recast_frames();
    will_levels_on_max_cast();
    spin_clock = loop_pass_vbl;
    spin_phase = 0;
    spin_pose();
    room_shake(1, 8);
    sfx_play_weapon(PROJ_SPIKE);
    return 1;
}

void wolfkin_max_begin_dive(u8 dir, u8 damage) BANKED {
    dir &= 7;
    dive_unface();
    if (wolfkin_max_mode) blade_drop();
    wolfkin_max_leg_dx = dir8_dx[dir];
    wolfkin_max_leg_dy = dir8_dy[dir];
    wolfkin_max_origin_x = (i16)player.x;
    wolfkin_max_origin_y = (i16)player.y;
    dive_facing = player.facing & 3;
    travelled = will_levels_dive_cut((u8)(wolfkin_max_leg_dx && wolfkin_max_leg_dy));
    // The blade is the stab's: the same reach and art, held out for the
    // whole round trip. Without room for it the dive still carries the fan.
    blade_spawn(dir, 0, will_levels_dive_damage((u8)(damage + 6)));
    wolfkin_max_mode = WOLFKIN_MAX_OUT;
    room_dash_timer = 0;
    room_dash_cd = 2;
    if (will_levels_art() == 1) {
        dive_facing |= DIVE_GUARDED;
        wolfkin_wave_guard(dir, WOLFKIN_DIVE_GUARD_FRAMES);
    } else if (player.iframes < 3) player.iframes = 3;
}

// The dive stops short of the door band: room.c leaves the room when the
// body reaches x<=0, y<=0 or the far edge minus 16.
// Nor does it fly onto a rift well: room.c would regenerate the room under
// him mid-dive.
static u8 dive_step_ok(i16 x, i16 y) {
    if (x < 1 || y < 1
        || x > (i16)room_world_width - 17
        || y > (i16)room_world_height - 17) return 0;
    if (room_tile_at_px((i16)(x + 8), (i16)(y + 12)) == BGT_PORTAL) return 0;
    return room_step_ok(x, y);
}

static void dive_turn(void) {
    u8 s;
    i8 aim_dx = wolfkin_max_leg_dx, aim_dy = wolfkin_max_leg_dy;
    i16 cx = (i16)player.x + 8;
    i16 cy = (i16)player.y + 8;
    u8 reach = (aim_dx && aim_dy) ? 14 : 20;
    wolfkin_max_mode = WOLFKIN_MAX_BACK;
    wolfkin_max_leg_dx = (i8)-aim_dx;
    wolfkin_max_leg_dy = (i8)-aim_dy;
    player.facing = (u8)((dive_facing + 2) & 3);
    // #543: the blade turns with him and leads the way home.
    for (s = 0; s < 4; ++s)
        if (blade_ok(blade[s]))
            entities[blade[s]].ai_data[7] = (u8)((entities[blade[s]].ai_data[7] & 0xF8)
                | ((entities[blade[s]].ai_data[7] + 4) & 7));
    // A fresh latch: the return leg cuts each body once more. Each piece
    // also remembers its last body (combat_shot_hit): clear that as well.
    wolfkin_sword_latch_reset();
    for (s = 0; s < 4; ++s)
        if (blade_ok(blade[s])) entities[blade[s]].ai_data[5] = 0xFF;
    will_maxfx_wolfkin_turn((i16)(cx + aim_dx * (i8)reach),
        (i16)(cy + aim_dy * (i8)reach));
}

static i8 toward(i16 v, i16 goal) {
    return (v < goal) ? 1 : (v > goal) ? -1 : 0;
}

u8 wolfkin_max_tick(u8 keys) BANKED {
    u8 diag, step, s;
    if (!wolfkin_max_mode || player.class_id) return 0;

    if (wolfkin_max_mode == WOLFKIN_MAX_SPIN) {
        // Release A (FFA), the cap, or a lost blade (room change) ends it.
        if (!(keys & J_A) || !wolfkin_max_spin_ticks || !blade_hold()) {
            finish();
            return 0;
        }
        wolfkin_max_spin_ticks--;
        {
            // #544: advance by the video frames since the last tick, so a
            // loop that takes 2-3 frames in a crowd does not slow the turn,
            // but never past the next heading (each heading is two phase
            // steps), so no heading is skipped and the cut sweeps every
            // direction. #555: the clock is the VBlank count at the start
            // of this loop pass, not sys_time here: how far into the pass
            // the hero updates varies with the crowd, and that jitter alone
            // held a heading 4 frames with no pass over 2 frames.
            u8 now = loop_pass_vbl;
            u8 el = (u8)(now - spin_clock);
            u8 room = (u8)(3 - (spin_phase & 1));
            u8 was = spin_phase;
            spin_clock = now;
            if (el > room) el = room;
            else if (!el) el = 1;
            spin_phase = (u8)(spin_phase + el);
            if ((u8)(was ^ spin_phase) & 0xF0) {
                // One whoosh and one fresh swing latch per revolution. The
                // controller owns the latch, and each piece's last-body
                // memory, so a lost piece cannot freeze it.
                sfx_play_weapon(PROJ_SPIKE);
                wolfkin_sword_latch_reset();
                for (s = 0; s < 4; ++s)
                    if (blade_ok(blade[s])) entities[blade[s]].ai_data[5] = 0xFF;
            }
            spin_pose();
        }
        // Three-quarter pace: room.c added SPD to the step accumulator this
        // tick; take back a quarter (alternating 1/2 at Wolfkin's SPD 6).
        if (keys & PAD_MASK) {
            u8 cut = (u8)((u8)(player.spd + ((u8)loop_frame_counter & 2)) >> 2);
            player.move_acc = (player.move_acc > cut)
                ? (u8)(player.move_acc - cut) : 0;
        }
        player.fire_cooldown = 2;   // ordinary A stays sheathed
        return 0;
    }

    // Sword Dive. Nothing hurts him for the round trip (L1 only guards the
    // aim side); (iframes & 4) == 0 keeps the hurt flicker off while he flies.
    blade_hold();
    if (!(dive_facing & DIVE_GUARDED) && player.iframes < 3) player.iframes = 3;
    player.fire_cooldown = 2;
    room_dash_cd = 2;
    // #543: out facing the aim, home facing the other way (room.c set the
    // facing from the held pad earlier this tick).
    player.facing = (wolfkin_max_mode == WOLFKIN_MAX_BACK)
        ? (u8)((dive_facing + 2) & 3) : (u8)(dive_facing & 3);
    diag = (u8)(wolfkin_max_leg_dx && wolfkin_max_leg_dy);
    step = diag ? WOLFKIN_DIVE_STEP_DIAG : WOLFKIN_DIVE_STEP;
    if (wolfkin_max_mode == WOLFKIN_MAX_OUT) {
        u8 reach = diag ? WOLFKIN_DIVE_REACH_DIAG : WOLFKIN_DIVE_REACH;
        for (s = 0; s < step; ++s) {
            i16 nx = (i16)(player.x + wolfkin_max_leg_dx);
            i16 ny = (i16)(player.y + wolfkin_max_leg_dy);
            if (travelled >= reach || !dive_step_ok(nx, ny)) {
                dive_turn();
                break;
            }
            player.x = (ppos_t)nx;
            player.y = (ppos_t)ny;
            ++travelled;
        }
        if (wolfkin_max_mode == WOLFKIN_MAX_OUT && travelled >= reach)
            dive_turn();
        return 1;
    }
    // Return leg: straight back along the walked path to the exact pixel.
    // The path was walked outbound, but a gate can close on it or the
    // hero can be moved: still check every pixel and land where blocked.
    for (s = 0; s < step; ++s) {
        i16 nx = (i16)(player.x
            + toward((i16)player.x, wolfkin_max_origin_x));
        i16 ny = (i16)(player.y
            + toward((i16)player.y, wolfkin_max_origin_y));
        if (nx == (i16)player.x && ny == (i16)player.y) break;
        if (!dive_step_ok(nx, ny)) break;
        player.x = (ppos_t)nx;
        player.y = (ppos_t)ny;
    }
    if (s < step) {
        finish();
        room_shake(1, 3);
    }
    return 1;
}
