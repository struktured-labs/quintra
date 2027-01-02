#pragma bank 68   /* a fresh bank of the 2 MiB half (#1899) */
// A boss's floor attack: its wind-up and its strike. See floor_sfx.h.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "audio/music_fx.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/magic.h"
#include "game/player.h"

extern u8 sfx_will_active;

// Eight low steps of A minor pentatonic, A2 (110 Hz) to D4 (294 Hz).
#define STEPS 8
static const u16 step_freq[STEPS] = {
    857, 1046, 1155, 1253, 1379, 1452, 1547, 1602
};
#define THUMP_FREQ 1452      // A3, swept down

u8 sfx_floor_left;           // frames of the wind-up to come (0 none)
u8 sfx_floor_hold;           // frames the last strike still sounds
static u8 floor_len;         // the wind-up's whole length
static u8 floor_big;
static u8 floor_next;        // frames to the next pulse
static u8 floor_n;           // small: pulses played
static u8 floor_room;        // the room it is for: a fight left in mid-attack

// Full volume, and the song at half while they run (music_duck_for): they are
// too low for a small speaker, which keeps a fifth of them, and louder is the
// cure that leaves their pitch alone.
static void pulse(u8 step, u8 env) {
    u16 f = step_freq[step];
    sfx_claim_channels(5, 0);
    NR10_REG = 0;
    NR11_REG = 0x80;
    NR12_REG = env;
    NR13_REG = (u8)(f & 0xFF);
    NR14_REG = (u8)(0x80 | (f >> 8));
}

// Another sound's note is on CH1, or about to be.
static u8 ch1_taken(u8 frames) {
    return sfx_ch1_busy > frames || sfx_will_active || sfx_melody_locked();
}

void sfx_floor_wind(void) BANKED {
    if (floor_room != magic_room_serial) sfx_floor_left = 0;
    if (sfx_floor_left) return;          // the same attack, or under a big one
    floor_room = magic_room_serial;
    floor_big = 0;
    floor_n = 0;
    floor_next = 1;
    sfx_floor_left = FLOOR_SMALL_FRAMES;
}

void sfx_floor_wind_big(u8 ticks) BANKED {
    floor_room = magic_room_serial;
    floor_big = 1;
    floor_len = ticks;
    floor_next = 20;                     // after the boss's own roar
    sfx_floor_left = ticks;
}

void sfx_floor_stop(void) BANKED {
    sfx_floor_left = 0;
}

void sfx_floor_tick(void) BANKED {
    u8 step;
    if (!player.hp || floor_room != magic_room_serial) {
        sfx_floor_left = sfx_floor_hold = 0;
        return;
    }
    if (sfx_floor_hold) --sfx_floor_hold;
    if (!sfx_floor_left) return;
    if (floor_next) --floor_next;
    if (!floor_next && !ch1_taken(2)) {
        if (!floor_big) {
            if (floor_n < 3) pulse((u8)(3 + floor_n++), 0xF1);
            floor_next = 6;
            music_duck_for(14);
        } else {
            // How far the warning has run, in eighths.
            step = (u8)(((u16)(u8)(floor_len - sfx_floor_left) << 3) / floor_len);
            if (step >= STEPS) step = STEPS - 1;
            floor_next = (u8)(sfx_floor_left >> 3);
            if (floor_next > 18) floor_next = 18;
            if (floor_next < 8) floor_next = 8;
            // The quick ones ring shorter, or they run into one drone.
            pulse(step, floor_next > 12 ? 0xF2 : 0xF1);
            music_duck_for(floor_next + 6);
        }
    } else if (!floor_next && !floor_big && floor_n < 3) {
        return;                          // a pulse is owed: the end waits too
    }
    --sfx_floor_left;
}

static void strike(u8 big) {
    sfx_floor_left = 0;
    floor_room = magic_room_serial;
    if (sfx_melody_locked()) return;
    if (big) music_duck_for(48);         // as long as it rings
    sfx_floor_hold = big ? FLOOR_BIG_HOLD : FLOOR_SMALL_HOLD;
    // The boom: low 15-bit noise. Its claim ends before the ring does, so the
    // drums and the heartbeat are back within half a second.
    sfx_claim_channels(0, sfx_floor_hold);
    NR41_REG = 0;
    // Never period 2: that is the low-health heartbeat's (music_fx.c).
    NR42_REG = big ? 0xF4 : 0xD1;
    NR43_REG = big ? 0x65 : 0x56;
    NR44_REG = 0x80;
    // The thump. A shot gives way to it (it claims 8 frames); a cue that holds
    // the channel for longer keeps it.
    if (ch1_taken(8)) return;
    sfx_claim_channels(big ? 14 : 8, 0);
    NR10_REG = big ? 0x2B : 0x1B;
    NR11_REG = 0x80;
    NR12_REG = big ? 0xD2 : 0xA1;
    NR13_REG = (u8)(THUMP_FREQ & 0xFF);
    NR14_REG = (u8)(0x80 | (THUMP_FREQ >> 8));
}

void sfx_floor_strike(void) BANKED {
    if (sfx_floor_hold || (floor_big && sfx_floor_left)) return;
    strike(0);
}

void sfx_floor_strike_big(void) BANKED {
    strike(1);
}
