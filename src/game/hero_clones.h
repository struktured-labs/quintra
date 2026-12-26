#ifndef QUINTRA_GAME_HERO_CLONES_H
#define QUINTRA_GAME_HERO_CLONES_H
// Hero Clones (#1743): the POWERUP_CLONES body. Three to five spectral copies
// of the hero hunt the room's monsters until the power-up ends or the hero
// leaves the room.
//
// A clone is not an entity: it holds no slot of the 32-entry table, so it can
// never keep an enemy, boss or pickup from spawning, and nothing can hit it.
// Only its shots are entities, and none is fired while the table is busy.
#include <gb/gb.h>
#include "core/types.h"

#define HERO_CLONES_MIN 3
#define HERO_CLONES_MAX 5
// Free entity slots a clone's shot must leave to the room.
#define HERO_CLONES_SHOT_FLOOR 10
// Steps (3 frames each) between a clone's shots: with a think every 16
// frames, every second one.
#define HERO_CLONES_COOL 6
// With this few slots free (eight monsters and a few shots) every fourth one.
// Each shot costs about 1% of the frames there; without shots five clones
// cost less than they did before #1826.
#define HERO_CLONES_COOL_CROWD 17
#define HERO_CLONES_CROWD_FREE 22
// A shot's life in frames, at 3 pixels a frame, and how far that reaches.
#define HERO_CLONES_LIFE 26
#define HERO_CLONES_LIFE_STEEL 14
#define HERO_CLONES_REACH (HERO_CLONES_LIFE * 3)
#define HERO_CLONES_REACH_STEEL (HERO_CLONES_LIFE_STEEL * 3)
// In hero_clones_dir: at its spot, so it does not step.
#define HERO_CLONES_STAND 8

extern u8 hero_clones_n;                        // live clones, 0 = none
extern u8 hero_clones_x[HERO_CLONES_MAX], hero_clones_y[HERO_CLONES_MAX];
extern u8 hero_clones_dir[HERO_CLONES_MAX];     // heading, dir8_dx/dy index, | STAND
extern u8 hero_clones_cool[HERO_CLONES_MAX];    // steps (3 frames) until it may fire
extern u8 hero_clones_room;                     // magic_room_serial they are in
extern u8 hero_clones_clock;
extern u8 hero_clones_skip[HERO_CLONES_MAX];    // walls met: moves on its spot
// The ghost tiles (hero_clones_art.c): how many of the 24 are drawn. Whoever
// loads the hero's own tiles again sets it to 0.
#define HERO_CLONES_ART_TILES 24
extern u8 hero_clones_art;

void hero_clones_begin(void) BANKED;   // collected: 3..5 copies round the hero
void hero_clones_end(void) BANKED;     // poof (silent once the room changed)
void hero_clones_think(u8 i) BANKED;   // pick a heading, maybe shoot
void hero_clones_fire(u8 i, u8 dir) BANKED;
u8   hero_clones_tick(void) BANKED;    // 0: the hero left their room
u8   hero_clones_steel(void) BANKED;   // the hero's A weapon is a blade
// Per stride beat and FACE_*: the ghost pose's first tile, | 1 mirrored.
extern u8 hero_clones_look[2][4];
void hero_clones_art_step(void) BANKED; // two more ghost tiles
void hero_clones_draw(void) BANKED;    // room_draw_overlays, first
#endif
