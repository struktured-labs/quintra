// Register-level GB SFX. Specs by cowir-sfx (intercom msg 2119), encoded
// as NRxx writes. Freq conversion: x = 2048 - 131072/f.

#include <gb/gb.h>

#include "audio/sfx.h"

// Deferred second-stage actions (two-note jingles, decay bumps)
#define PEND_NONE       0
#define PEND_COIN_NOTE2 1
#define PEND_HEART_NOTE2 2
#define PEND_DEATH_BUMP SFX_PEND_DEATH_BUMP
#define PEND_CLEAR_NOTE2 4
#define PEND_CLEAR_NOTE3 5
#define PEND_WEAK_NOTE2  6
#define PEND_PUZZLE_NOTE2 7
#define PEND_PUZZLE_NOTE3 8
#define PEND_PUZZLE_NOTE4 9
#define PEND_DISTRICT_NOTE2 10
#define PEND_SIGIL_NOTE2 11
#define PEND_SIGIL_NOTE3 12
#define PEND_SIGIL_NOTE4 13
#define PEND_SIGIL_NOTE5 14
#define PEND_SIGIL_NOTE6 15
#define PEND_PORTAL_ARRIVE 16
#define PEND_REFUSE_NOTE2 17
#define PEND_PUZZLE_DELAY 18
#define PEND_PUZZLE_BREATH 19
#define PEND_TONE_MISS_NOTE2 20
#define PEND_GEAR_NOTE2 21
#define PEND_GEAR_NOTE3 22

u8 pend_kind;
u8 sfx_tick_env = SFX_TICK_QUIET;      // music_song_start.c
static u8 pend_timer;
u8 sfx_ch1_busy;
u8 sfx_ch4_busy;               // frames CH4 is still claimed
static u8 melody_lock_frames;
u8 melody_lock_priority;
// A full Will meter can fill while a shot, hurt snap, or fanfare still owns
// CH1. Hold the power-up until that voice releases the pulse instead of
// cutting it off; the cue is one-shot and must not be dropped.
u8 sfx_will_pending;
#define will_chime_pending sfx_will_pending
u8 sfx_will_active;
u8 sfx_ch1_cue;

#define MELODY_PRIORITY_NONE   0
#define MELODY_PRIORITY_CLEAR  1
#define MELODY_PRIORITY_SECRET 2
#define MELODY_PRIORITY_MAJOR  SFX_PRIORITY_MAJOR

static u8 melody_priority_for(u8 id) {
    if (id == SFX_PUZZLE) return MELODY_PRIORITY_SECRET;
    if (id == SFX_SIGIL) return MELODY_PRIORITY_MAJOR;
    if (id == SFX_PORTAL) return MELODY_PRIORITY_MAJOR;
    if (id == SFX_CLEAR) return MELODY_PRIORITY_CLEAR;
    return MELODY_PRIORITY_NONE;
}

static void advance_pending_sfx(void);
static void start_puzzle_fanfare(void);
static void start_puzzle_fanfare_breath(void);
static void start_puzzle_fanfare_ch1(void);

static void melody_lock(u8 priority, u8 frames) {
    melody_lock_priority = priority;
    melody_lock_frames = frames;
}

void sfx_claim_channels(u8 ch1_frames, u8 ch4_frames) {
    if (ch1_frames > sfx_ch1_busy) sfx_ch1_busy = ch1_frames;
    if (ch4_frames > sfx_ch4_busy) sfx_ch4_busy = ch4_frames;
}

void sfx_lock_secret(u8 frames) {
    melody_lock(MELODY_PRIORITY_SECRET, frames);
}

u8 sfx_music_ch1_clear(void) { return sfx_ch1_busy == 0; }
u8 sfx_music_ch4_clear(void) { return sfx_ch4_busy == 0; }
u8 sfx_melody_locked(void) { return melody_lock_frames != 0; }

static void ch1(u8 nr10, u8 nr11, u8 nr12, u16 freq) {
    sfx_claim_channels(8, 0);
    NR10_REG = nr10;
    NR11_REG = nr11;
    NR12_REG = nr12;
    NR13_REG = (u8)(freq & 0xFF);
    NR14_REG = (u8)(0x80 | (freq >> 8));
}

static void ch4(u8 nr43, u8 nr42) {
    sfx_claim_channels(0, 8);
    NR42_REG = nr42;
    NR43_REG = nr43;
    NR44_REG = 0x80;
}

// A short C5, G5, C6 lift for a permanent gear milestone. Leave
// major story fanfares alone and let the music keep its noise channel.
void sfx_play_gear(void) {
    if (melody_lock_frames && melody_lock_priority == MELODY_PRIORITY_MAJOR) return;
    sfx_will_active = 0;
    ch1(0, 0x80, 0x92, 1798);
    pend_kind = PEND_GEAR_NOTE2;
    pend_timer = 6;
    sfx_claim_channels(28, 0);
    melody_lock(MELODY_PRIORITY_SECRET, 28);
}

void sfx_play(u8 id) {
    u8 priority = melody_priority_for(id);
    // The Will chime is lower priority than anything already using the
    // harmony pulse or a scheduled figure. Defer rather than replace: combat
    // voices and the discovery/clear/victory-length fanfares keep the channel.
    if (id == SFX_WILL && (melody_lock_frames || pend_kind != PEND_NONE
            || sfx_ch1_busy > 2)) {
        will_chime_pending = 1;
        return;
    }
    // A pushed-block reward can be collected on the same frame its passage
    // opens. Do not let that coin/heart/equip voice replace the remaining
    // scheduled discovery notes. A true secret may still supersede the
    // shorter room-clear figure.
    if (melody_lock_frames && priority < melody_lock_priority) return;
    // A shot or pickup that actually takes CH1 ends a power-up in progress so
    // a later scheduled note does not talk over it. SFX_HIT and SFX_DEATH are
    // CH4 only and leave it alone.
    if (id != SFX_WILL && (u8)(id - SFX_HIT) > 1) sfx_will_active = 0;
    if ((u8)(id - SFX_HIT) > 1 && id != SFX_TICK) sfx_ch1_cue = id;
    switch (id) {
        case SFX_FIRE:
            // CH1 duty 25%, 1150Hz, sweep down (1,3), env (12,down,1)
            ch1(0x1B, 0x40, 0xC1, 1934);
            break;
        case SFX_HIT:
            // noise 15-bit, mid clock s=4 r=2, env (12,down,1) ~70ms
            ch4(0x42, 0xC1);
            break;
        case SFX_DEATH:
            // noise 7-bit s=3 r=1, env (13,down,3); clock bump at +200ms
            ch4(0x39, 0xD3);
            pend_kind = PEND_DEATH_BUMP;
            pend_timer = 12;
            sfx_claim_channels(0, 18);
            break;
        case SFX_COIN:
            // CH1 no sweep, duty 50%, B5 then E6, env (13,down,2)
            ch1(0x00, 0x80, 0xD2, 1915);
            pend_kind = PEND_COIN_NOTE2;
            pend_timer = 3;
            sfx_claim_channels(12, 0);
            break;
        case SFX_HEART:
            // A soft high twinkle, deliberately an octave above the short
            // B5->E6 currency chirp: E6 blooms into a glassy upper sparkle.
            ch1(0x00, 0x40, 0x93, 1949);
            pend_kind = PEND_HEART_NOTE2;
            pend_timer = 4;
            sfx_claim_channels(13, 0);
            break;
        case SFX_DOOR:
            // 280Hz sweep UP (2,2), duty 50%, env (10,down,4)
            ch1(0x22, 0x80, 0xA4, 1580);
            break;
        case SFX_PORTAL:
            ch1(0x2B, 0x80, 0xB2, 1900);
            ch4(0x37, 0x63);
            pend_kind = PEND_PORTAL_ARRIVE;
            pend_timer = 8;
            sfx_claim_channels(24, 12);
            melody_lock(MELODY_PRIORITY_MAJOR, 24);
            break;
        case SFX_ROAR:
            // CH1 duty 75%, 100Hz, slow sweep down (7,1), env (15,down,6)
            ch1(0x79, 0xC0, 0xF6, 737);
            // + noise 7-bit low clock s=5 r=6, env (14,down,5)
            ch4(0x5E, 0xE5);
            break;
        case SFX_HURT:
            // duty 12.5%, 500Hz, sweep down (1,4), env (14,down,1)
            ch1(0x1C, 0x00, 0xE1, 1786);
            break;
        case SFX_CLEAR:
            // Zelda-secret rising arpeggio: G5 -> B5 -> E6, duty 50%,
            // env (12,down,3). Notes 2/3 chained via the pend system.
            ch1(0x00, 0x80, 0xC3, 1881);
            pend_kind = PEND_CLEAR_NOTE2;
            pend_timer = 5;
            sfx_claim_channels(18, 0);
            melody_lock(MELODY_PRIORITY_CLEAR, 18);
            break;
        case SFX_LOWHP:
            // Soft, short C7 blip — quiet env (6,down,2) so it reads as
            // a heartbeat under combat, not an alarm over it.
            // No louder, as it is high already: the song steps back for it
            // (music_duck_for, room.c).
            ch1(0x00, 0x80, 0x62, 1985);
            break;
        case SFX_TICK:
            // Metallic click (noise 15-bit, fast clock) — the boss cocking
            // the hammer, and many small things. Quiet, but twice as loud
            // over a boss's song, where a small speaker lost it.
            ch4(0x24, sfx_tick_env);
            break;
        case SFX_WEAK:
            // "Super effective" — bright crystal ping, duty 50%, high C7,
            // env (11,down,1) short & sparkly, then a higher note chained.
            ch1(0x00, 0x80, 0xB1, 1985);
            pend_kind = PEND_WEAK_NOTE2;
            pend_timer = 2;
            sfx_claim_channels(11, 0);
            break;
        case SFX_PUZZLE:
            start_puzzle_fanfare();
            break;
        case SFX_DISTRICT:
            // A restrained threshold bell: low A4 establishes distance,
            // then D5 answers after the room seam. It is shorter and calmer
            // than the puzzle fanfare, so crossing a district never sounds
            // like the player solved or collected something.
            ch1(0x00, 0x80, 0x94, 1750);
            pend_kind = PEND_DISTRICT_NOTE2;
            pend_timer = 8;
            sfx_claim_channels(18, 0);
            break;
        case SFX_DASH:
            // A quick rising wind-cut: bright sweep plus a soft narrow-noise
            // scrape. Unlike SFX_DOOR it stops immediately, so repeated combat
            // dodges feel athletic instead of sounding like room transitions.
            ch1(0x24, 0x40, 0xA1, 1874);
            ch4(0x27, 0x72);
            sfx_claim_channels(9, 7);
            break;
        case SFX_SIGIL:
            // A required dungeon key deserves its own uninterrupted event,
            // not the half-second forged ping shared by random stat relics.
            // C4 -> G4 -> C5 -> E5 -> G5 -> C6 rises for a full second while
            // a low crystalline breath gives the first beat physical weight.
            ch4(0x55, 0x73);
            ch1(0x00, 0xC0, 0xC5, 1547);             // C4
            pend_kind = PEND_SIGIL_NOTE2;
            pend_timer = 10;
            sfx_claim_channels(70, 16);
            melody_lock(MELODY_PRIORITY_MAJOR, 70);
            break;
        case SFX_REFUSE:
            // "Nuh-uh": a dull 25%-duty A4 then a quick drop to E4 (a fourth
            // down), no sweep, mid-quiet envelopes. Falling and hollow where
            // SFX_WEAK rises bright on 50% duty, and tonal where hits are
            // noise. ~0.2 s of CH1 only, so music keeps CH2/CH3/CH4.
            ch1(0x00, 0x40, 0x91, 1750);              // A4, env (9,down,1)
            pend_kind = PEND_REFUSE_NOTE2;
            pend_timer = 5;
            sfx_claim_channels(14, 0);
            break;
        case SFX_BLOCK:
            // #1645: a hit the Colossus share cut to nothing: a shield
            // taking it. A soft G5 on a 25% pulse, no sweep, over a dull
            // low noise thud, about a tenth of a second. Lower than the
            // Kiln/Cinder armour clink (a rejected shot, ~3.3 kHz), with
            // no second note (SFX_WEAK) and no falling snap (SFX_HURT).
            ch1(0x00, 0x40, 0x71, 1881);
            ch4(0x61, 0x51);
            break;
        case SFX_WILL:
            // Rising power-up on the harmony pulse. The figure itself lives
            // in the banked reward voice. No melody lock, so the next combat
            // voice replaces it, and CH2/CH3/CH4 stay with music and hits.
            will_chime_pending = 0;
            sfx_play_will();
            break;
        default:
            break;
    }
}

static void start_puzzle_fanfare_ch1(void) {
    ch1(0x00, 0xC0, 0xA4, 1602);              // D4
    pend_kind = PEND_PUZZLE_NOTE2;
    pend_timer = 12;
    sfx_claim_channels(45, 10);
}

static void start_puzzle_fanfare_breath(void) {
    // Stone-deep noise first, so the last plate can keep CH1 a little longer.
    ch4(0x5D, 0x84);
    sfx_claim_channels(0, 10);
    pend_kind = PEND_PUZZLE_BREATH;
    pend_timer = 8;
}

static void start_puzzle_fanfare(void) {
    // Immediate landscape-secret path: breath and D4 together.
    start_puzzle_fanfare_breath();
    start_puzzle_fanfare_ch1();
    melody_lock(MELODY_PRIORITY_SECRET, 45);
}

// The Tone Path's miss (#1013): F5 then a falling E5 10 frames later.
void sfx_arm_tone_miss_note2(void) {
    pend_kind = PEND_TONE_MISS_NOTE2;
    pend_timer = 10;
}

void sfx_play_puzzle_after_note(void) {
    // The final rune already owns CH1. Hold the pitch 40 frames, then the
    // fanfare starts on CH4 for 8 frames before taking CH1, so the last
    // note stays audible as the jingle begins.
    pend_kind = PEND_PUZZLE_DELAY;
    pend_timer = 40;
    sfx_claim_channels(40, 0);
    melody_lock(MELODY_PRIORITY_SECRET, 93);
}

void sfx_play_rune(u8 step) {
    // C5, D5, E5, G5, B5: stable degrees of a bright major-pentatonic
    // scale. Puzzle order may traverse them upward or downward; a physical
    // floor note keeps the same pitch when correct, wrong, or already lit.
    static const u16 notes[5] = { 1798, 1825, 1849, 1881, 1915 };
    // A floor note is player input, not incidental pickup noise. It must
    // answer even just after the room-clear figure or the audible scale clue
    // disappears at exactly the moment the champion begins the puzzle.
    if (step > 4) step = 4;
    pend_kind = PEND_NONE;
    sfx_will_active = 0;
    // Near-max attack, period-3 decay: the plate rings ~40 frames, long
    // enough to learn the pitch, short enough that a walk to the next
    // plate retriggers cleanly instead of stacking a muddy chord. Music
    // stays off CH1 until the envelope is nearly silent.
    ch1(0x00, 0x80, 0xF3, notes[step]);
    sfx_claim_channels(40, 0);
}


void sfx_tick(void) {
    if (sfx_ch1_busy) sfx_ch1_busy--;
    if (sfx_ch4_busy) sfx_ch4_busy--;
    if (melody_lock_frames) {
        melody_lock_frames--;
        if (!melody_lock_frames) melody_lock_priority = MELODY_PRIORITY_NONE;
    }
    // First: the only note that can be pending beside a Will figure is the
    // death bump, on CH4.
    if (sfx_will_active) sfx_tick_will();
    if (pend_kind != PEND_NONE) {
        if (--pend_timer) return;
        advance_pending_sfx();
        return;
    }
    if (sfx_will_active) return;
    // A deferred full-Will power-up starts only once the pulse and the
    // scheduled-note slot are both free.
    if (will_chime_pending && !melody_lock_frames && sfx_ch1_busy <= 2)
        sfx_play(SFX_WILL);
}

static void advance_pending_sfx(void) {
    switch (pend_kind) {
        case PEND_PORTAL_ARRIVE:
            ch1(0x26, 0x40, 0xA2, 1720);
            break;
        case PEND_TONE_MISS_NOTE2:
            ch1(0x00, 0x80, 0x93, 1849);               // E5, falling
            break;
        case PEND_REFUSE_NOTE2:
            NR12_REG = 0x92;                           // retrigger, env (9,down,2)
            NR13_REG = (u8)(1650 & 0xFF);              // E4
            NR14_REG = (u8)(0x80 | (1650 >> 8));
            break;
        case PEND_COIN_NOTE2:
            NR13_REG = (u8)(1949 & 0xFF);
            NR14_REG = (u8)(0x80 | (1949 >> 8));
            break;
        case PEND_HEART_NOTE2:
            NR12_REG = 0xB4;
            NR13_REG = (u8)(2010 & 0xFF);
            NR14_REG = (u8)(0x80 | (2010 >> 8));
            break;
        case PEND_DEATH_BUMP:
            NR43_REG = 0x69;   // s=6, 7-bit — buzz falls apart as it fades
            break;
        case PEND_GEAR_NOTE2:
            ch1(0, 0x80, 0xA2, 1881);
            pend_kind = PEND_GEAR_NOTE3;
            pend_timer = 6;
            return;
        case PEND_GEAR_NOTE3:
            ch1(0, 0x40, 0xB2, 1923);
            break;
        case PEND_CLEAR_NOTE2:
            NR13_REG = (u8)(1915 & 0xFF);              // B5
            NR14_REG = (u8)(0x80 | (1915 >> 8));
            pend_kind = PEND_CLEAR_NOTE3;              // chain note 3
            pend_timer = 5;
            return;
        case PEND_CLEAR_NOTE3:
            NR12_REG = 0xD4;                           // fresh, longer env
            NR13_REG = (u8)(1949 & 0xFF);              // E6
            NR14_REG = (u8)(0x80 | (1949 >> 8));
            break;
        case PEND_WEAK_NOTE2:
            NR12_REG = 0xA1;                           // brief, bright
            NR13_REG = (u8)(2010 & 0xFF);              // up an octave-ish
            NR14_REG = (u8)(0x80 | (2010 >> 8));
            break;
        case PEND_PUZZLE_DELAY:
            start_puzzle_fanfare_breath();
            return;
        case PEND_PUZZLE_BREATH:
            start_puzzle_fanfare_ch1();
            return;
        case PEND_PUZZLE_NOTE2:
            NR12_REG = 0xA4;
            NR13_REG = (u8)(1673 & 0xFF);              // F4
            NR14_REG = (u8)(0x80 | (1673 >> 8));
            pend_kind = PEND_PUZZLE_NOTE3;
            pend_timer = 12;
            return;
        case PEND_PUZZLE_NOTE3:
            NR12_REG = 0xB4;
            NR13_REG = (u8)(1732 & 0xFF);              // Ab4
            NR14_REG = (u8)(0x80 | (1732 >> 8));
            pend_kind = PEND_PUZZLE_NOTE4;
            pend_timer = 12;
            return;
        case PEND_PUZZLE_NOTE4:
        case PEND_DISTRICT_NOTE2:
            // Both figures resolve to D5; only the puzzle's final envelope
            // is longer and brighter than the threshold bell.
            NR12_REG = (pend_kind == PEND_PUZZLE_NOTE4) ? 0xD6 : 0xB4;
            NR13_REG = (u8)(1825 & 0xFF);              // D5
            NR14_REG = (u8)(0x80 | (1825 >> 8));
            break;
        case PEND_SIGIL_NOTE2:
            NR12_REG = 0xB4;
            NR13_REG = (u8)(1750 & 0xFF);             // G4
            NR14_REG = (u8)(0x80 | (1750 >> 8));
            pend_kind = PEND_SIGIL_NOTE3;
            pend_timer = 10;
            return;
        case PEND_SIGIL_NOTE3:
            NR12_REG = 0xC4;
            NR13_REG = (u8)(1798 & 0xFF);             // C5
            NR14_REG = (u8)(0x80 | (1798 >> 8));
            pend_kind = PEND_SIGIL_NOTE4;
            pend_timer = 10;
            return;
        case PEND_SIGIL_NOTE4:
            NR12_REG = 0xD4;
            NR13_REG = (u8)(1849 & 0xFF);             // E5
            NR14_REG = (u8)(0x80 | (1849 >> 8));
            pend_kind = PEND_SIGIL_NOTE5;
            pend_timer = 10;
            return;
        case PEND_SIGIL_NOTE5:
            NR12_REG = 0xE5;
            NR13_REG = (u8)(1881 & 0xFF);             // G5
            NR14_REG = (u8)(0x80 | (1881 >> 8));
            pend_kind = PEND_SIGIL_NOTE6;
            pend_timer = 10;
            return;
        case PEND_SIGIL_NOTE6:
            NR12_REG = 0xF7;
            NR13_REG = (u8)(1922 & 0xFF);             // C6 resolve
            NR14_REG = (u8)(0x80 | (1922 >> 8));
            break;
    }
    pend_kind = PEND_NONE;
}
