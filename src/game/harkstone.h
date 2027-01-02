#ifndef QUINTRA_HARKSTONE_H
#define QUINTRA_HARKSTONE_H
// Harkstone (#1445): the stage-1 Crystal Colossus as a 48x48 BG-tile stone
// that jumps among three wells. Spec:
// docs/superpowers/specs/2026-12-16-harkstone-overhaul.md
//
// The core entity (ENEMY_STONE_SENTINEL, skin 0) owns HP, the bar, phases,
// the volley and the Prism Lance. It keeps the well-jump timing of
// enemy_boss_motion.c case 0 (96 ticks, the tick at 18, the 34-tick punish
// window) and is pinned to its well's anchor; the stone is drawn around it
// on BG tiles and streamed row by row when it jumps.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "render/harkstone_gen.h"
#include "game/golem_huge.h"
#include "game/procgen.h"
#include "game/boss_arena.h"

#define HARK_SKIN 0

// 1 while this boss room's huge body is Harkstone's (golem_huge_stamp raised
// it). Skin 0 is also every giant's default, so Harkstone's paths are taken
// only when this holds: a skin-0 giant anywhere else keeps the old OBJ-box
// rules (test_colossus_flag's court Colossus), and a part body (#1301) hosted
// on the stage-1 anchor owns its own rules (test_boss_arena_body).
#define HK_LIVE() (procgen_current_room_is_boss && gh_statue == GH_STATUE_UP \
    && gh_statue_skin == HARK_SKIN && !ARENA_BODY)

// The three wells: the core's anchor (the old 32x32 top-left, kept from the
// original jump table) and the body's top-left tile, 8 px up and left.
#define HK_WELLS 3
#define HK_ANCHOR_X { 24, 96, 176 }
#define HK_ANCHOR_Y { 48, 32, 72 }
#define HK_WELL_TX  { 2, 11, 21 }
#define HK_WELL_TY  { 5, 3, 8 }
#define HK_WELL_LAST_TY 8     // the last of HK_WELL_TY
// Act II on: the tuning pylons (2x2 tiles at HK_PYLON_TX/TY).
#define HK_PYLONS 3
#define HK_PYLON_TX { 8, 13, 18 }
#define HK_PYLON_TY { 12, 11, 5 }
#define PYLON_DOWN   0
#define PYLON_UP     1
#define PYLON_TUNED  2
#define PYLON_REGROW 3          // + landings left (3, 4: two to go)
#define HK_BODY_PX (HK_W * 8)

// hk_shot's answers, as hydra_huge_shot's: 0 a miss, 1 a hit on the open
// core, HK_SHOT_ARMOUR the closed stone caught it (combat spends it through
// hydra_huge_coil_hit: a tick and a spark, no damage).
#define HK_SHOT_ARMOUR 2

// The windows the stone opens: the punish window after a landing, and the
// long window after a quiet landing. #1657 (Carmelo, beta125: "I can't land
// a hit on the first colossus where is this alleged weak point"): they were
// 34 and 50 ticks (0.57 / 0.83 s) on one landing in 7, about 6% of the
// fight. A window is now long enough to see the stone crack open, move and
// land a volley (1.5 / 1.8 s); a breath landing holds the stone in its well
// HK_BREATH_HOLD ticks longer than the motion's 96, so the window fits.
#define HK_PUNISH_TICKS 90
#define HK_QUIET_TICKS  110
#define HK_BREATH_HOLD  24
// Easy's windows (half again as long) stop here: inside the 96 + 24 hold.
#define HK_EASY_WINDOW_MAX 112
// The window's last ticks blink the glow: it is about to shut.
#define HK_CLOSE_WARN   24

// The hearing (spec §4): a 0..3 meter. Every third clank, each dodge-dash
// and each spell is a step; 192 quiet ticks take one off. A full meter turns
// the next jump toward the hero and fires the Echo on landing; a landing at
// 0 opens the long window. The landing well's floor cracks HK_CRACK_TICKS
// before.
#define HK_NOISE_MAX        3
#define HK_CLANKS_PER_NOISE 3
#define HK_NOISE_DECAY      192
// Playtest tuning (#1445 §10): one winning average-tier attempt lasts
// minutes, not seconds. Every Harkstone hit is 1.
#define HK_HIT 1
// The campaign stone's HP (#1657: 255). The shut stone now costs a whole
// half-heart on every face (harkstone_contact), and 255 on top of that left
// the average tier 1 win in 30 (spec, "Contact costs a half-heart").
#ifndef HK_HP_NORMAL
// #1823: 170 until the landing could be walked out of (HK_CRACK_TICKS); that
// took the average tier from 42 to 51 wins of 80, and 190 brought it to 43.
#define HK_HP_NORMAL 190
#endif
// Easy keeps 19% (36 HP; #1657 had 38, and 22% of 170 was 37). #1657 gives Easy about four
// times the open time (one landing in 2, windows half again as long), and
// test_harkstone_easy_holds wants the whole Easy fight inside the 3600-frame
// stall cap (12 holds fell in 1,384-2,586 frames at 30 HP).
#define HK_EASY_HP_PCT 19u
// #1766: ticks from a guard landing to its curtain (harkstone_curtain).
#define HK_CURTAIN 30
// Neither is a multiple of the three wells, so the open well and the Lance's
// well move round.
#define HK_LANCE_EVERY 4
// One landing in 4 on Normal (#1657: 3; first 7). At 3 the stone, which
// steps its three wells in turn, opened at the same well every time.
#define HK_BREATH_EVERY 4
// Easy opens one landing in two (was 5), and its windows last half again as long:
// at one in seven the mGBA Wolfkin pilot (test_wolfkin_boss_policy) spent
// 5,028 frames in the Choir at 1 HP a window, and a music-only ROM change
// was enough to push it past the contract's stall limit.
#define HK_BREATH_EVERY_EASY 2
// #1642: Boss Rush opens the stone on more landings. At one in seven a
// player who has not learned the window sees most shots clank off and the
// bar barely move ("invincible"). The campaign keeps HK_BREATH_EVERY.
// One in 3, with RUSH_HARKSTONE_PCT (fight_relief.c): Boss Rush fight 1 at
// the average tier (40 fights, --seed-base 1) left the boss a median 3 HP
// of 54 (was 26, with 30 of 40 timed out); one in 4 left 4 HP but timed
// out 9. Fresh seeds (--seed-base 101): 4 HP left (was 21, 28 timed out).
#ifndef HK_BREATH_EVERY_RUSH
#define HK_BREATH_EVERY_RUSH 3
#endif
// #1823: long enough to walk out of on sight. An average player starts to
// move 21 ticks after the cracks show, and the longest way off a landing spot
// takes the slowest hero about 34 (test_harkstone_crack_warning). At 36 the
// landing was 40% of the health lost in this fight.
#define HK_CRACK_TICKS      56

// Boss bar v2 (#1578). Prism Cataclysm, the Doom Strike: from the act's
// HK_DOOM_LANDING-th landing in Acts II-IV (Act IV: twice), at the first
// landing in the centre well with at least two pylons standing, the stone
// drinks the light for HK_DOOM_OMEN ticks. Only the two empty wells, deep in
// the rock, stay dark: the slowest hero reaches one from anywhere in 96 px.
// Tuning every standing pylon during the omen turns the light back into the
// stone: no strike, the pylons burst, the stone takes a tenth of its HP and
// staggers open, as a refracted Lance.
#define HK_DOOM_LANDING 3
#define HK_DOOM_WELL    1         // the centre well
#define HK_DOOM_SETTLE  12        // ticks after the landing: the stone stands
#define HK_DOOM_OMEN    180       // the stage-1 lesson: longer than the rest
#define HK_DOOM_OPEN    68        // the stone's window after the strike
// Geode Rain: every other landing in Acts II-IV, crystals fall on the hero
// and two more cells (boss_floor BF_COMET: shadow, impact 2, rubble).
#define HK_GEODE_WARN   48
#define HK_GEODE_LIVE   90

extern u8 hk_well;           // the well whose body is drawn (0xFF none)
extern u8 hk_window;         // ticks the core stays open
extern u8 hk_dead;           // 1 after the kill: the wreck stands
extern u8 hk_noise;          // the hearing meter, 0..HK_NOISE_MAX
extern u8 hk_dark;           // Act IV: the room palettes are dimmed
extern u8 hk_choir;          // Act III's Choir: 0 off, 1 the stunner, 2 live
extern u8 hk_pylon[3];       // PYLON_* (harkstone.c)

// procgen: reset the stone for a new fight (the core already sits at well B).
void harkstone_spawn(entity_t *core) BANKED;
// The core's volley (enemy_boss_volley.c), on a guard landing.
void harkstone_curtain(entity_t *core) BANKED;
// golem_huge_stamp, in Harkstone's arena (live or just won): upload the
// stone's (or the wreck's) tiles and palettes and draw it at its well.
void harkstone_stamp(void) BANKED;
// boss_phase_tick, every update: pin the core, stream a jump's rows, open and
// close the core, pulse the palettes.
void harkstone_tick(entity_t *core, u8 busy) BANKED;
// large_boss.c: a player shot's answer (above), the hero's contact with
// the closed stone, and the OBJ parts. The landing crush is separate.
u8 harkstone_shot(const entity_t *shot) BANKED;
u8 harkstone_contact(void) BANKED;
u8 harkstone_draw(u8 oam) BANKED;
// One step of noise (and its chime), from the stone's own senses.
void harkstone_noise(void) BANKED;
// combat_defeat_enemy, on the kill: the stone cracks into its wreck.
void harkstone_fall(void) BANKED;
// 1 if slot j is Harkstone's core and the stone is shut: a hero spell
// (magic.c hit_body) clanks off it like a shot does.
u8 harkstone_shut(u8 j) BANKED;

#endif
