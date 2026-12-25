#ifndef QUINTRA_BRIAR_SNAKE_H
#define QUINTRA_BRIAR_SNAKE_H
// Briar Crown as a game of Snake (#1726). briar_crown.c owns the fight;
// briar_snake.c (bank 16) owns the body: food and growth, the wall the tail
// makes, speed bursts and the elastic neck; briar_coil.c (bank 9) the ring it
// runs, the snag mark and the cue cells; briar_fx.c (bank 21) owns its
// sparks, sounds, animated tiles and the snakelets.
//
// The loop: the crown hunts food you can see. A meal goes down the body as a
// bulge, and when it reaches the tip the tail grows. A long tail turns to
// thorn and is a wall: the hero cannot walk through it. An attack spends
// length, a popped bud cuts it off, and only another meal gives it back.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// FX tiles draw in colour 1, obsidian in the boss ramp: sparks use the coin's
// gold instead.
#define BR_FX_PAL     5
#define BR_MEAL_OPEN  12        // segments a meal grows, the opening's four
#define BR_MEAL        6        // ...and every meal after
#define BR_WALL_LEN   26        // this many live segments make a wall
#define BR_SPENT_TO   34        // an attack cycle spends the tail down to this

extern u8 br_food_x, br_food_y;    // the food's centre (px), x 0 = none
extern u8 br_grow;                 // segments still to grow
extern u8 br_gulp;                 // the meal's bulge: its segment, 0 none
extern u8 br_wall;                 // 1 while the live tail stops the hero
extern u8 br_burst_t;              // a speed burst: ticks left, windup first
extern u8 br_stretch;              // neck segments pulled thin (pass through)
extern u8 br_snag_seg, br_snag_x, br_snag_y;   // the coil a lunge will hit
extern u8 br_lit_end;              // the burn's lit tail: its last segment

#define BR_BURST_WIND 12
#define BR_BURST_RUN  22

void briar_snake_reset(void) BANKED;
// Every crown tick, after the acts.
void briar_snake_tick(entity_t *e) BANKED;
// Steps the crown takes this tick (0 while it winds up a burst).
u8 briar_snake_steps(entity_t *e) BANKED;
// The crown reached its food.
void briar_snake_eat(entity_t *e, u8 n) BANKED;
// The trail moved on by one segment.
void briar_snake_shift(void) BANKED;
// The constrict: it runs a ring of tail round the hero. 1 when it is done.
u8 briar_snake_coil(entity_t *e) BANKED;
// An attack is over: 1 if it has been shut long enough to be winded.
u8 briar_wind(entity_t *e) BANKED;
// The hedge withered from a segment: the twigs crumble after a beat.
void briar_snake_cut(void) BANKED;
// The attack is over: the tail has spent its length.
void briar_snake_spend(void) BANKED;
// Throw the hero clear of segment seg (serpent_tail_contact, #1751).
void briar_fling(u8 seg) BANKED;
// room_step.c: 1 if the wall stops a hero step to (x, y).
u8 briar_wall_blocks(i16 x, i16 y) BANKED;

// While the lunge lane is marked: look down it for the coil the dash will
// hit and light that stretch of briar. No mark, no snag.
#define SNAG_BEHIND 12          // segments behind the crown to snag
void briar_snag_scan_start(void) BANKED;
void briar_snag_scan(entity_t *e, u8 dir) BANKED;
void briar_snag_unmark(void) BANKED;

// Cue cells for serpent_body_draw: which hedge cells show a special tile.
#define BR_CUES 18
extern u8 br_cue_n, br_cue_x[BR_CUES], br_cue_y[BR_CUES], br_cue_tile[BR_CUES];
void briar_cues_build(void) BANKED;

// serpent_body.c (bank 15): the hedge's plates, thorn (1) or vine (0).
void serpent_body_harden(u8 hard) BANKED;

// ---- briar_fx.c
enum {
    BRS_BUD1 = 0, BRS_BUD2, BRS_POP, BRS_IGNITE, BRS_SNAG, BRS_ARMED,
    BRS_GULP, BRS_HARD, BRS_SOFT, BRS_BURST, BRS_BUMP, BRS_WINDED
};
void briar_sound(u8 id) BANKED;
// The burn front's crackle, higher as segment `seg` nears the crown.
void briar_crackle(u8 seg) BANKED;
// n sparks (4, 8) flying out of (x, y).
void briar_sparks(u8 x, u8 y, u8 n, u8 tile, u8 pal) BANKED;
// The crown springs open: the one look every trigger ends in.
void briar_open_fx(entity_t *e) BANKED;
void briar_fx_load(void) BANKED;
// Animated tiles, the food sprite and the snakelets.
void briar_fx_tick(entity_t *e) BANKED;
void briar_snakelets_clear(void) BANKED;

#define SPR_BRIAR_SNAKELET 79   // bank-0 slot shared by per-stage adds
#define SPR_BRIAR_FOOD    140   // 140..141, OBJ bank 1 (the jaw is 128..139)
#define BR_SNAKELETS 3          // Easy 2
#endif
