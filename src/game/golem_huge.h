#ifndef QUINTRA_GOLEM_HUGE_H
#define QUINTRA_GOLEM_HUGE_H
// Huge Golem (#1306): a background-tile torso with two sprite fists.
// Spec: docs/superpowers/specs/2026-12-15-huge-golem.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/spawn_reach.h"
#include "render/golem_huge_gen.h"
#include "render/large_boss.h"
#include "game/procgen.h"

#define GOLEM_SKIN 6

// Torso placement in the 28x17 arena (room_tilemap columns 0..19).
#define GH_X0   ((28 - GH_W) / 2)
#define GH_Y0   1
#define GH_PX_X ((i16)GH_X0 * 8)
#define GH_PX_Y ((i16)GH_Y0 * 8)
#define GH_PX_W ((i16)GH_W * 8)
#define GH_PX_H ((i16)GH_H * 8)
#define GH_CORE_X (GH_PX_X + (GH_PX_W >> 1) - 16)   // the core's 32x32 top-left
#define GH_CORE_Y (GH_PX_Y + (GH_PX_H >> 1) - 20)

// Fist state in borrowed scratch (spawn_reach.h bytes 646..666), rebuilt by
// golem_huge_spawn. Per fist: ground x/y (world px, the 16x16 top-left),
// height above the ground, state, timer.
#define GH_FIST_BYTES 5
#define gh_fist(i)    (SCRATCH_GOLEM + (i) * GH_FIST_BYTES)
#define GH_FX 0
#define GH_FY 1
#define GH_FH 2
#define GH_FS 3
#define GH_FT 4
#define gh_glow         (SCRATCH_GOLEM[19])   // shared clock (Golem and Hydra)
// #1583: the Sun Golem's walk (signed tiles from its plinth, GH_X0) and its
// cracked torso (Act IV). Rebuilt by golem_huge_spawn; the box (gh_box_x)
// and the wreck follow the walk.
#define gh_walk         (SCRATCH_GOLEM[10])
#define gh_cracked      (SCRATCH_GOLEM[11])
#define gh_fists_loaded (SCRATCH_GOLEM[20])   // OBJ tiles up (Golem and Hydra)

// How high a tracking fist hangs over its mark (px).
#define GH_RISE   24
// #1879: the hero is up beside the statue's body, above any row a fist can
// cross: a sweep would slide over his own chest, so the fists slam there.
#define GH_HERO_BESIDE() ((u8)player.y < 54)

// Fist states.
#define GH_REST   0
#define GH_TRACK  1
#define GH_DROP   2
#define GH_LANDED 3
#define GH_RETURN 4
#define GH_SWEEP  5     // GH_FT > 0: holding still, harmless (#1874)

// A fist hurts for its first frames on the ground (GH_HURT_LANDED of
// GH_LANDED_TICKS) and while it slides.
#define GH_LANDED_TICKS 36
#define GH_HURT_LANDED  6

// A huge boss's BG body (the Golem's statue, the Hydra's coil) is a wall
// to the hero while its boss lives. After the kill it is scenery, drawn as
// its wreck (#1443, boss_wreck.c), so the reward at the core is in reach. gh_statue is raised by the arena draw that
// found the boss, kept by a redraw of that same arena, and lowered by any
// other room draw; the magic value guards against another borrower's
// leftovers. The stamp records the skin and the body's box (in tiles).
#define gh_statue       (SCRATCH_GOLEM[12])
#define GH_STATUE_UP    0xA5
#define gh_statue_room  (SCRATCH_GOLEM[13])   // run_state.room_counter of its arena
#define gh_statue_skin  (SCRATCH_GOLEM[14])
#define gh_box_x        (SCRATCH_GOLEM[15])   // tiles
#define gh_box_y        (SCRATCH_GOLEM[16])
#define gh_box_w        (SCRATCH_GOLEM[17])
#define gh_box_h        (SCRATCH_GOLEM[18])
#define HYDRA_SKIN      7
// #1445: the huge bosses with a BG body: Golem, Hydra, Harkstone (skin 0,
// harkstone.h) and the Frost Wyrm (skin 3, frost_wyrm.h, #1505). Only ever
// tested on the large boss's own skin. 10 is Solmar's (duel.h): no BG body, but
// his shots go the same way.
#define HUGE_BG_SKIN(s) ((s) == 10 || (s) == 6 || (s) == 7 || (s) == 0 || (s) == 3 || (s) == 4)
// gh_statue is tested first: it is one byte compare on the hero's step path,
// which test_arena_frame_time pins in every other arena.
#define GOLEM_STATUE_STANDS() (gh_statue == GH_STATUE_UP \
    && procgen_current_room_is_boss && large_boss_index < MAX_ENTITIES \
    && (entities[large_boss_index].flags & EF_ACTIVE) \
    && entities[large_boss_index].ai_data[2] == gh_statue_skin)
// 1 if a hero at (x, y) would stand in the standing statue. The feet box is
// the x+2..x+13, y+8..y+15 the tile probes use. Callers on the hero's step
// path test GOLEM_STATUE_FLAG first and keep the box in an out-of-line
// helper: inlined, SDCC hoists the box arithmetic above the flag test and
// every step pays for it (test_arena_frame_time, Wolfkin +0.007 a pass).
#define GOLEM_STATUE_FLAG() (gh_statue == GH_STATUE_UP)
#define GOLEM_STATUE_BOX(x, y) (GOLEM_STATUE_STANDS() \
    && (x) + 13 >= (i16)gh_box_x * 8 \
    && (x) + 2 < (i16)(gh_box_x + gh_box_w) * 8 \
    && (y) + 15 >= (i16)gh_box_y * 8 \
    && (y) + 8 < (i16)(gh_box_y + gh_box_h) * 8)

// procgen: place the core on the sun-heart, reset the fists.
void golem_huge_spawn(entity_t *core) BANKED;
// room_draw_tilemap, every room: in a live huge boss's arena (or the same
// arena after the kill) draw its BG body (the Hydra's via hydra_huge_stamp)
// and raise or lower the statue flag.
void golem_huge_stamp(void) BANKED;
// large_boss.c, for a huge Golem: the fists' contact test and their draw
// (8 OBJ from oam; returns the next free slot).
u8 golem_huge_contact(void) BANKED;
u8 golem_huge_draw(u8 oam) BANKED;
// The skin of a live huge BG-body boss core in the entity table, tagged
// with 0x80 (Harkstone is skin 0), else 0.
u8 golem_huge_find(void) BANKED;
// boss_tick, every update: pin the core to the sun-heart and move the fists.
// While `busy` (a signature or the phase stagger) a resting fist does not
// start an attack.
void golem_huge_tick(entity_t *core, u8 busy) BANKED;
// #1583, Act IV: crack the torso (its eyes burn red), and step it one tile
// (d -1 or 1): the floor comes back behind it, the box, core and fists
// follow, and a hero where it lands is pushed out.
void golem_huge_crack(void) BANKED;
void golem_huge_step(i8 d) BANKED;

#endif
