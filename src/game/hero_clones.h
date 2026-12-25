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

extern u8 hero_clones_n;                        // live clones, 0 = none
extern u8 hero_clones_x[HERO_CLONES_MAX], hero_clones_y[HERO_CLONES_MAX];
extern u8 hero_clones_dir[HERO_CLONES_MAX];     // heading, dir8_dx/dy index
extern u8 hero_clones_cool[HERO_CLONES_MAX];    // steps (3 frames) until it may fire
extern u8 hero_clones_room;                     // magic_room_serial they are in
extern u8 hero_clones_clock;

void hero_clones_begin(void) BANKED;   // collected: 3..5 copies round the hero
void hero_clones_end(void) BANKED;     // poof (silent once the room changed)
void hero_clones_think(u8 i) BANKED;   // pick a heading, maybe shoot
void hero_clones_fire(u8 i, u8 dir) BANKED;
u8   hero_clones_tick(void) BANKED;    // 0: the hero left their room
void hero_clones_draw(void) BANKED;    // room_draw_overlays, first
#endif
