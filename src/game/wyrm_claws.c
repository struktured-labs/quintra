#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// Rimeweaver's claws and the beats of his second phase (#1904): see wyrm_claws.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/frost_wyrm.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/wyrm_claws.h"
#include "render/tiles.h"

#include "game/wyrm_claws_gen.h"

#define EASY RUN_IS_EASY()
#define LONG(t) (EASY ? (u8)((t) + ((t) >> 1)) : (u8)(t))
#define CLAW_TILE SPR_BOSS_BIG   // his eyes keep the slot's last two (frost_wyrm.c)
#define CLAW_FLASH 0x05          // the gold of an open head's bar, OBJ bank 0
#define CLAW_Y_MAX 72            // they stay above row 11
#define STEP 3                   // px a tick toward their place, each axis

u8 wy_claw_x[2], wy_claw_y[2];
u8 wy_claws;
u8 wy_beat_kind;
static u8 orbit;                 // 0..127, half a tick each
static u8 held;                  // bit k: claw k stands still and flashes
static u8 bow;                   // both under his mouth
static u8 beats;                 // begun this fight
static u8 guard;                 // the tick a claw began to guard an open head

static u8 mouth_x(void) { return wy_sunk ? (u8)(wy_eye_x + 11) : (u8)(wy_tx * 8 + 40); }
static u8 mouth_y(void) { return wy_sunk ? (u8)(wy_eye_y + 8) : (u8)(wy_ty * 8 + 48); }

// Far enough from the hero's centre to start a shot.
static u8 is_far(u8 x, u8 y) {
    return (u8)((u8)player.x + 8 + WY_BEAT_FAR - x) > 2 * WY_BEAT_FAR
        || (u8)((u8)player.y + 12 + WY_BEAT_FAR - y) > 2 * WY_BEAT_FAR;
}

static u8 toward(u8 at, u8 to) {
    if (at < to) return (u8)(to - at) > STEP ? (u8)(at + STEP) : to;
    return (u8)(at - to) > STEP ? (u8)(at - STEP) : to;
}

void wyrm_claws_tick(void) BANKED {
    u8 k, a, x, y, cx, cy;
    if (wy_act < 2 || wy_dead) { wy_claws = held = bow = 0; return; }
    cx = mouth_x();
    cy = (u8)(mouth_y() - 10);           // the oval's middle: his chin
    if (!wy_claws) {
        // Torn off where the limbs ended.
        wy_claws = 1;
        beats = 0;
        orbit = 14;                      // apart in height while he cracks
        set_sprite_data(CLAW_TILE, 4, claw_tiles);
        wy_claw_x[0] = (u8)(cx + 48);
        wy_claw_x[1] = cx > 72 ? (u8)(cx - 64) : 8;
        wy_claw_y[0] = wy_claw_y[1] = (u8)(cy - 8);
    }
    if (!held && !bow) orbit += wy_act >= 3 ? 1 : (wy_t & 1);
    for (k = 0; k < 2; ++k) {
        if (held & (u8)(1u << k)) continue;
        if (bow) {
            x = k ? (u8)(cx - 28) : (u8)(cx + 12);
            y = k ? (u8)(cy + 14) : (u8)(cy - 6);    // one higher: both show
        } else {
            i16 v;
            a = (u8)(orbit + (k << 6)) & 127u;
            v = (i16)cx - 8 + claw_ox[a];
            x = v < 8 ? 8 : v > 200 ? 200 : (u8)v;
            y = (u8)(cy - 8 + claw_oy[a]);
        }
        if (y > CLAW_Y_MAX) y = CLAW_Y_MAX;
        wy_claw_x[k] = toward(wy_claw_x[k], x);
        wy_claw_y[k] = toward(wy_claw_y[k], y);
    }
}

// Side by side the claws take turns on screen (wyrm_claws_draw).
static u8 level(void) {
    return (u8)(wy_claw_y[0] - wy_claw_y[1] + 15) < 31;
}

u8 wyrm_claws_draw(u8 oam, u8 palette) BANKED {
    u8 k, c, p, turns_on;
    i16 x, y;
    if (!wy_claws) return oam;
    // Side by side they would take four sprites of a line: one a frame then.
    turns_on = level();
    for (k = 0; k < 2; ++k) {
        if (turns_on && (entity_anim_counter & 1) == k) continue;
        p = palette;
        if ((bow || (held & (u8)(1u << k))) && (entity_anim_counter & 4)) p = CLAW_FLASH;
        if (k) p |= S_FLIPX;
        for (c = 0; c < 4; ++c) {
            x = (i16)wy_claw_x[k] - room_camera_x + 8 + ((c & 1) ? 8 : 0);
            y = (i16)wy_claw_y[k] - room_camera_y + 16 + ((c & 2) ? 8 : 0);
            if (x <= 0 || x >= 168 || y <= 0 || y >= 160) continue;
            set_sprite_tile(oam, (u8)(CLAW_TILE + (k ? c ^ 1 : c)));
            set_sprite_prop(oam, p);
            move_sprite(oam, (u8)x, (u8)y);
            ++oam;
        }
    }
    return oam;
}

// ------------------------------------------------------------ the beats

// By act (III, IV): the spiral's stream (left, period, t, angle, turn, arms,
// style). Two arms; a hero walks round with the gap between them.
static const kit_stream_t spirals[2] = {
    { 7, 6, 1, 0, 2, 2, KIT_STAR },
    { 7, 6, 1, 0, 2, 2, KIT_BLADE },
};
static const u8 turns[2][4] = {
    { BEAT_LANCES, BEAT_CORE, BEAT_SPIRAL, BEAT_SHARD },
    { BEAT_SPIRAL, BEAT_LANCES, BEAT_CORE, BEAT_SHARD },
};
// Ticks after the first shot until he goes on.
static const u8 rests[4] = { 66, 44, 56, 64 };
#define BEAT_WAIT 32u            // ticks he looks for one to throw
static u8 from;                  // what throws it: a claw, or his mouth
#define MOUTH 2u

static u8 from_x(void) { return from == MOUTH ? mouth_x() : (u8)(wy_claw_x[from] + 8); }
static u8 from_y(void) { return from == MOUTH ? mouth_y() : (u8)(wy_claw_y[from] + 8); }

static u8 begun;                 // the tick its tell began, less one

// A claw may throw if the hero is not beside it and can see it flash: the
// arena is wider than the screen.
static u8 may_throw(void) {
    return is_far(from_x(), from_y())
        && (from == MOUTH || (u8)(wy_claw_x[from] - (u8)room_camera_x) <= 144u);
}

// `from`, or the other claw if that one may not; 0 if neither may.
static u8 pick_claw(void) {
    if (may_throw()) return 1;
    from ^= 1u;
    return may_throw();
}

static void lances(void) {
    kit_stream.left = 3;
    kit_stream.period = 10;
    kit_stream.t = kit_stream.arms = 1;
    kit_stream.turn = 0;
    kit_stream.style = KIT_NEEDLE | KIT_AIMED;
}

static void begin_beat(void) {
    u8 k = turns[wy_act - 2][beats & 3u];
    if (EASY && k == BEAT_LANCES) k = BEAT_SHARD;
    // From his mouth, or with the hero close under it from a claw out of their
    // reach: standing at his chin is no shelter. Under the ice the eyes will
    // have drawn back by the first shot.
    from = MOUTH;
    if (k == BEAT_LANCES || !is_far(mouth_x(), wy_sunk ? 44 : mouth_y())) {
        from = beats & 1u;
        if (!pick_claw()) k = BEAT_NONE;
    }
    // Both claws flash for the spiral, so they must both be there to see.
    if (k == BEAT_SPIRAL && from == MOUTH && level()) k = BEAT_NONE;
    if (!kit_ready()) k = BEAT_NONE;
    wy_beat_kind = k;
    held = k == BEAT_NONE ? 0 : from != MOUTH ? (u8)(1u << from) : k == BEAT_SPIRAL ? 3u : 0;
    bow = k == BEAT_CORE && from == MOUTH;
    kit_stream.left = 0;
    if (k != BEAT_NONE) sfx_play(SFX_TICK);
}

static void fire(void) {
    u8 x = from_x(), y = from_y(), a, i;
    if (!may_throw()) return;                   // the hero closed in, or left it behind
    kit_damage = 1;
    a = kit_aim(x, y);
    switch (wy_beat_kind) {
    case BEAT_SPIRAL:
        kit_stream = spirals[wy_act - 2];
        kit_stream.angle = (u8)(a + 8u);        // beside the hero, never at them
        if (beats & 4u) kit_stream.turn = (u8)-kit_stream.turn;
        break;
    case BEAT_LANCES:
        lances();
        break;
    case BEAT_SHARD:
        kit_shot(x, y, a, KIT_ORB);
        break;
    case BEAT_CORE:
        kit_shot(x, y, a, KIT_PEARL);           // first: the cap must not drop it
        for (i = 4; i <= 8; i += 2) {
            kit_shot(x, y, (u8)(a - i), KIT_STAR);
            kit_shot(x, y, (u8)(a + i), KIT_STAR);
        }
        break;
    }
}

u8 wyrm_beat_tick(u8 t) BANKED {
    u8 tell = LONG(WY_BEAT_TELL);
    if (t == 1) {
        ++beats;
        wy_beat_kind = BEAT_NONE;
    }
    // With both claws near the hero he waits for one to swing clear.
    if (wy_beat_kind == BEAT_NONE && t <= BEAT_WAIT) {
        begun = (u8)(t - 1);
        begin_beat();
    }
    t -= begun;
    if (t < tell) {
        if (wy_beat_kind == BEAT_SHARD && from == MOUTH && !(t & 7))
            fx_spawn(SPR_SHIELD_AURA, 5, (i16)mouth_x() - 12 + (i16)(rng_next_u8() & 15),
                     (i16)mouth_y() + (i16)(rng_next_u8() & 7), 8);
        return wy_beat_kind == BEAT_NONE && begun + 1 >= BEAT_WAIT;
    }
    if (t == tell) fire();
    kit_damage = 1;
    kit_stream_tick(from_x(), from_y());
    if (!kit_stream.left) held = bow = 0;
    if ((u8)(t - tell) < rests[wy_beat_kind]) return 0;
    held = bow = 0;
    return 1;
}

// His head hangs open: a claw guards it (#1904), or the hero stood there and
// struck for free. Once a window it stops, flashes for the usual tell and throws
// three lances down one line. Not on Easy, nor in the short window of a batted
// core: that is the hero's reward.
#define GUARD_AT 16u
void wyrm_guard_tick(u8 t) BANKED {
    if (EASY || wy_act < 2) return;
    if (t == 1) guard = 0;
    if (!guard) {
        if (t < GUARD_AT || t > GUARD_AT + 24u || wy_open < 60u || !kit_ready()) return;
        from = beats & 1u;
        if (!pick_claw()) return;
        guard = t;
        kit_stream.left = 0;
        held = (u8)(1u << from);
        sfx_play(SFX_TICK);
        return;
    }
    t -= guard;
    if (t > WY_BEAT_TELL + 24u) return;
    if (t == WY_BEAT_TELL && may_throw()) lances();
    if (t < WY_BEAT_TELL) return;
    kit_damage = 1;
    kit_stream_tick(from_x(), from_y());
    if (!kit_stream.left) held = 0;
}
