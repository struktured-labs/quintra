#ifndef QUINTRA_BULLET_KIT_H
#define QUINTRA_BULLET_KIT_H
// The shared bullet kit (#1766): fast needles, shards, stars, diamonds,
// blades and bolts, slow orbs that burst, and carriers that fire on the way.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
//
// A kit bullet is an entity like any hostile shot, so wards, mirrors, Aegis
// and the Soul Link treat it as a boss shot. It costs far less: kit_tick
// moves them all in one assembly pass and stamps each as a boss spiral that
// has had its turn, which entity_update.c skips. Rooms under 256 px only.
//
// The cartridge had no bank with room for all of it (the rooms' files share
// 59 since #1798 made space):
//   24 bullet_kit.c       one bullet: styles, velocity
//   42 bullet_move.c      the pass that flies them, and what they turn into
//    9 bullet_room.c      room, tiles and aim
//   26 bullet_ring.c      rings and fans
//   23 bullet_patterns.c  streams, and Duskharrow's volleys
//   13 bullet_curtain.c   the bosses' curtains, by act
//   36 bullet_unfurl.c    the same, in the air
//   59 bullet_stage.c     the dungeon rooms, stage by stage
//   59 bullet_joins.c     which of their shots bring company
//   59 bullet_aimed.c     and which were aimed
//   59 bullet_volley.c    the room volley
//   59 bullet_caster.c    and who throws it
//   38 render/bullet_kit_art.c
//    6 bullet_bat.c       the pearl: the swing that bats it
//   36 bullet_pearl.c     its tiles
//   39 bullet_strike.c    what a bat does to it
//    6 bullet_return.c    its flight home
//   68 bullet_home.c      and what it does to a boss's guard
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define KIT_MARKER 0xD1u         // ai_data[6]

// Styles (entity.state).
#define KIT_NEEDLE  0u           // 2.25 px a frame, points along its path
#define KIT_BOLT    1u           // 2, crackles
#define KIT_SHARD   2u           // 1.5, a crescent
#define KIT_BLADE   3u           // 1.5, turns
#define KIT_DIAMOND 4u           // 1.25, pulses
#define KIT_STAR    5u           // 1, spins
#define KIT_ORB     6u           // 0.6, 16x16: bursts into shards
#define KIT_CARRIER 7u           // 0.6, 16x16: aimed needles, then a ring
#define KIT_PEARL   8u           // 1, 16x16: the hero can bat it back
#define KIT_STYLES  9u
// With a ring's style: every other bullet at 3/4 speed (a petal burst).
#define KIT_PETAL   0x80u

// Live hostile shots at most, and the slots always left to everything else.
#define KIT_CAP      18u
#define KIT_CAP_EASY 12u
#define KIT_CAP_HEXA 24u        // her body is background: the OBJs are free (#1765)
// The Unnamer (#1910): of the 40 OBJ the hero takes 4, the boss bar 4 and his
// 4x4 body 16 (no blank cell to spare), leaving 16 for shots, sparks and two
// Void Halos. At 18, 5-7% of his shots' frames after the Refusal had no OBJ:
// bullets nobody could see. finale_volley sets kit_cap_room; a new room
// clears it (entity_init_room).
#define KIT_CAP_UNNAMER 14u
extern u8 kit_cap_room;          // 0: the usual cap
#define KIT_SPARE     6u

// A pearl on its way back (ai_data[6]): the hero's shot, flown by kit_bat_tick.
#define KIT_BATTED      0xD2u
#define KIT_BAT_DAMAGE  10u      // to whatever it hits, past a Colossus's cap
#define KIT_BAT_REACH      14u   // px between centres on each axis
#define KIT_BAT_REACH_EASY 20u
#define KIT_BAT_SWING       8u   // passes an A press can still catch a pearl
#define KIT_BAT_REST       20u   // passes from one swing to the next

extern u8 kit_live;              // kit bullets after the last pass
extern u8 kit_damage;            // what the next bullets deal

// Every update pass, before the first shot moves (entity_update_from).
void kit_tick(void) BANKED;
// Can this room show the kit? Loads its tiles on the first yes.
u8 kit_ready(void) BANKED;
// One bullet from its centre, if there is room for it; angle 0 north,
// clockwise, 32 a turn.
void kit_shot(u8 x, u8 y, u8 angle, u8 style) BANKED;
// One more bullet fits under the caps.
u8 kit_room(void) BANKED;
// While a pearl or its return is out (kit_pearls): the swing, the flight back.
extern u8 kit_pearls;
void kit_bat_tick(void) BANKED;
void kit_bat_fly(u8 i) BANKED;
// Send pearl i back now (the swing, or Thorn Mirror).
void kit_bat(u8 i) BANKED;
void kit_pearl_art(void) BANKED;
// Batted shot i reaches enemy `boss`, before any armour is asked: a boss it can
// break opens itself. 0: it lands (KIT_BAT_DAMAGE); 1: sent back, i is spent.
u8 kit_bat_home(u8 i, u8 boss) BANKED;
// 16 headings toward the hero, as an angle.
u8 kit_aim(u8 x, u8 y) BANKED;
void kit_load_art(void) BANKED;

// ---- patterns ----
// n bullets, `step` apart. A closed ring (n * step >= 32) leaves a gap round
// `angle`: KIT_GAP bullets each side of it, one more on Easy. A fan centres
// on `angle`.
#define KIT_GAP 1u
void kit_ring(u8 x, u8 y, u8 angle, u8 step, u8 n, u8 style) BANKED;
// A stream from (x, y) as kit_stream_tick finds it: every `period` ticks
// `arms` bullets, evenly round the turn, `turn` further on each time. KIT_WEAVE
// turns back every eight: two arms make a double helix. KIT_AIMED aims each.
typedef struct { u8 left, period, t, angle, turn, arms, style; } kit_stream_t;
#define KIT_WEAVE 0x40u          // with style
#define KIT_AIMED 0x20u
extern kit_stream_t kit_stream;
void kit_stream_tick(u8 x, u8 y) BANKED;

// A boss's curtain (bullet_curtain.c): beat `beat` of table row `row`, from
// (ct_x, ct_y) toward ct_a. The boss calls the tick while CURTAIN_LIVE(), and
// CURTAIN_STOP() when its omen, act or life ends.
extern u8 ct_x, ct_y, ct_a, ct_ring, ct_style;
#define CURTAIN_HARK 0u          // + act
#define CURTAIN_BOG  4u
#define CURTAIN_LIVE() (kit_stream.left | ct_ring)
#define CURTAIN_STOP() (kit_stream.left = ct_ring = 0)
void kit_curtain(u8 row, u8 beat) BANKED;
void kit_curtain_tick(void) BANKED;
// Duskharrow's volley (enemy_boss_volley.c): fires and returns its pause.
u8 kit_dusk_volley(entity_t *e) BANKED;
// Enemy `actor` just fired slot idx in a dungeon room: the stage's extra
// bullets, if it is one of the room's ordinary monsters (bullet_stage.c).
void kit_echo(u8 idx, u8 actor) BANKED;
// Every 32 draws (room_draw_overlays): the room volley (bullet_volley.c).
void kit_volley(void) BANKED;
extern u8 kit_caster, kit_wait, kit_clock;
u8 kit_casts(u8 i) BANKED;
u8 kit_pick(void) BANKED;
u8 kit_own(u8 actor) BANKED;                 // may this monster, in this room?
u8 kit_joins(u8 actor) BANKED;               // and its shot, once a pass?
u8 kit_aimed(const entity_t *e) BANKED;      // will this shot pass the hero?

#endif
