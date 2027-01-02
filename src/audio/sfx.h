// SFX driver — one-shot register-write effects per cowir-sfx's designs.
// Music may borrow CH1/CH4 for harmony and percussion between effects; these
// ownership helpers keep a pickup fanfare or weapon hit from being overwritten.
#ifndef QUINTRA_AUDIO_SFX_H
#define QUINTRA_AUDIO_SFX_H

#include <gb/gb.h>
#include "core/types.h"

enum {
    SFX_FIRE = 0,     // player shot: thin fast zap
    SFX_HIT,          // enemy takes damage: dry crunch
    SFX_DEATH,        // enemy dies: metallic 7-bit buzz falling apart
    SFX_COIN,         // B5 -> E6 two-note classic
    SFX_HEART,        // soft E6 -> glassy upper twinkle
    SFX_DOOR,         // rising whoosh
    SFX_ROAR,         // boss: low 75%-duty growl + slow noise
    SFX_HURT,         // player hurt: harsh 12.5%-duty snap
    SFX_CLEAR,        // room cleared: G5 -> B5 -> E6 rising arpeggio
    SFX_LOWHP,        // danger pulse: single soft high blip
    SFX_TICK,         // boss telegraph: quiet mechanical click
    SFX_WEAK,         // elemental super-effective: bright rising crystal ping
    SFX_PUZZLE,       // landscape secret: long spooky four-note discovery cue
    SFX_DISTRICT,     // crossing a dungeon depth band: low/high wayfinding bell
    SFX_DASH,         // double-tap dodge: short rising wind-cut, never a door
    SFX_SIGIL,        // major dungeon key: six-note, one-second claim fanfare
    SFX_PORTAL,       // descending warp pull, then rising arrival shimmer
    SFX_REFUSE,       // can't take that: dull two-note falling "nuh-uh"
    SFX_WILL,         // Max-Will mastery cap-up: short rising power-up on CH1
    SFX_WILL_TIER,    // retired (#1740: sfx_play_will_bank); keeps the ids below
    SFX_BLOCK,        // a Colossus hit soaked to 0: short metallic clink (#1645)
};
// Who last took CH1, of these: an SFX_* id through sfx_play, or SFX_GUARDIAN.
// Banked voices that must not cut the hurt sound or the low-health blip ask it.
#define SFX_GUARDIAN 0xFE
extern u8 sfx_ch1_cue;

// Banked reward voices keep pickups mechanically legible without bloating the
// resident combat dispatcher or turning every collectible into the coin cue.
enum {
    SFX_REWARD_RELIC = 0,
    SFX_REWARD_MAGIC,
    SFX_REWARD_SIGIL,
    SFX_REWARD_SURGE,
    SFX_REWARD_PURCHASE,
    SFX_REWARD_UNLOCK,
};

// Pickup, puzzle-step and menu voices (#1296, cue_sfx.c). SFX_COIN is for
// money only: everything else that used to borrow it plays one of these.
enum {
    SFX_CUE_HEART_UP = 0,   // Iron Heart / heart container
    SFX_CUE_KEY,            // a key tool (Boomerang, Hookshot, ...)
    SFX_CUE_SECRET,         // a secret relic
    SFX_CUE_STEP,           // a puzzle step (pedestal charge, ferry load)
    SFX_CUE_CONFIRM,        // menu confirm
    SFX_CUE_CANCEL,         // menu cancel / back / close
    SFX_CUE_CURSOR,         // menu cursor move or toggle
};

void sfx_play(u8 id);
void sfx_play_gear(void);
void sfx_play_cue(u8 kind) BANKED;
// A correct step of a walk-sequence secret (#2092): the music tiles' note
// for degree `step` (sfx_play_rune) with a bright CH4 sparkle over it.
void sfx_play_step(u8 step) BANKED;
// An item pickup: SFX_CUE_HEART_UP, SFX_CUE_KEY, else the relic voice.
void sfx_play_item(u8 item_index) BANKED;
// Banked, low-frequency variants keep weapon/equipment identity out of the
// precious always-mapped audio dispatcher.
void sfx_play_weapon(u8 projectile_kind) BANKED;
void sfx_play_boomerang(u8 caught) BANKED;
void sfx_play_equip(void) BANKED;
void sfx_play_reward(u8 kind) BANKED;
// Mastery cap-up. Banked so the resident dispatcher stays a few bytes.
void sfx_play_will(void) BANKED;
// A Will tier banked (#1740): takes CH1 at once, over music and shots; a
// fanfare finishes first.
void sfx_play_will_bank(void) BANKED;
// The magic pickup (reward_sfx.c calls it): two notes in the same slot.
void sfx_play_magic(void) BANKED;
extern u8 sfx_will_pending;
#define SFX_PEND_DEATH_BUMP 3
void sfx_tick_will(void) BANKED;
extern u8 sfx_will_active;
// #1744 (powerup_juice.c): the random power-up chime. It shares the Will
// figure's per-frame slot: sfx_will_active says which of the two is playing.
#define SFX_ACTIVE_POWERUP 2
// #1998 (body_sfx.c): a boss's body hits the hero. Its grit, two frames on,
// takes the same slot.
#define SFX_ACTIVE_BODY 3
void sfx_boss_body(void) BANKED;
void sfx_tick_body(void) BANKED;
void sfx_play_powerup(void) BANKED;
void sfx_tick_powerup(void) BANKED;
// The scheduled-note slot (0 = empty) and the running figure's priority.
#define SFX_PRIORITY_MAJOR 3
extern u8 pend_kind;
extern u8 melody_lock_priority;
// Ordered floor runes answer with one of five stable major-pentatonic pitches.
void sfx_play_rune(u8 step);
// Short call-and-response echo (env 0xF2, 24-frame claim).
void sfx_play_rune_echo(u8 step) BANKED;
// Final accepted note: env 0xF7, 56-frame claim, and in the same call
// arms the ducked delayed puzzle fanfare (40f pitch, CH4 breath, 8f, CH1).
void sfx_play_rune_final(u8 step) BANKED;
// The Tone Path's wrong shove (#1013): a sour F5-E5 pair, 24-frame claim.
void sfx_play_tone_miss(void) BANKED;
// A long low rasp that sags: the wrong tune on a Push Seal's gold (#1770).
void sfx_play_buzz(void) BANKED;
// #1657 (sfx_impact.c): a shot a Colossus's armour turns (a ricochet), and
// a hit that lands on one (an impact). They must never sound alike.
// The stone guardians (sfx_guardian.c, #1977, #1978): Glarestone's lock and
// zap, Cragmortar's falling bell and the boom where its ball lands.
#define SENTRY_ZAP_FRAMES  18
#define SENTRY_BELL_FRAMES 34
#define SENTRY_BOOM_FRAMES 40
void sfx_guardian_lock(void) BANKED;
void sfx_guardian_zap(void) BANKED;
void sfx_guardian_lob(void) BANKED;
void sfx_guardian_boom(void) BANKED;
void sfx_play_armour(void) BANKED;
void sfx_play_boss_hit(void) BANKED;
void sfx_play_clang(void) BANKED;       // blades meet (#1915)
void sfx_arm_tone_miss_note2(void);
// Sequence puzzles call this instead of sfx_play(SFX_PUZZLE) so the last
// floor note is audible before the fanfare takes CH1. Gameplay is not delayed.
// Prefer sfx_play_rune_final() at a solve; this remains the delay arm.
void sfx_play_puzzle_after_note(void);
void sfx_tick(void);      // per-frame: second notes / mid-sound bumps
void sfx_claim_channels(u8 ch1_frames, u8 ch4_frames);
extern u8 sfx_ch1_busy;      // frames CH1 is still claimed
extern u8 sfx_ch4_busy;      // and CH4
void sfx_lock_secret(u8 frames);
// Long discovery/clear figures own the effect bus until their scheduled
// notes resolve. Banked pickup and weapon voices use this to avoid replacing
// a fanfare halfway through its melody.
u8 sfx_melody_locked(void);
u8 sfx_music_ch1_clear(void);
u8 sfx_music_ch4_clear(void);

#endif
