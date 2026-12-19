#ifndef QUINTRA_GAME_KILN_BAR_H
#define QUINTRA_GAME_KILN_BAR_H
// The Kiln King's boss bar v2 pieces (#1580), banked apart from kiln.c
// (bank 52 is nearly full): Kiln Eruption (its Doom Strike), Brick Fall and
// the Cinderlings. kiln.c owns the fight; these read its exported state.
// Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define KB_ISLAND 3              // a slag island's side (tiles)
#define KB_LAYOUTS 3
#define KB_DOOM_OMEN 180         // Easy x1.4 (boss_doom_begin_len)
#define KB_BRICK_W 5             // one Brick Fall slab (tiles), 2 tall
#define KB_BRICK_WARN 48
#define KB_BRICK_LIVE 90
#define KB_ADDS 2                // Cinderlings alive at once
#define KB_ADD_EVERY 128         // frames between Cinderling hops
#define KB_RELIGHT 96            // a Cinderling relights its pool

extern u8 kb_force;              // tests: 1 the next idle cycle erupts;
                                 // 0xFF: no eruption, bricks or adds
extern u8 kb_layout;             // the island layout the last omen used
extern u8 kb_dooms;              // eruptions this act

// A fight starts (kiln_start): no doom, no patches, no adds.
void kiln_bar_start(void) BANKED;
// The act changed: any omen stops, patches go, the adds go.
void kiln_bar_act(void) BANKED;
// The idle cycle ended with beat stokes so far this act: erupt now?
u8 kiln_bar_doom_due(u8 beat) BANKED;
// Kiln Eruption's omen: pools and adds cleared, three slag islands away
// from the body are safe.
void kiln_bar_doom_begin(void) BANKED;
// Every kiln tick: the doom, the patches, the adds. Returns boss_doom_tick.
u8 kiln_bar_tick(void) BANKED;
// All three chimneys choked during the omen: the eruption is smothered
// (no strike) and the kiln loses a tenth of its health.
void kiln_bar_smother(entity_t *e) BANKED;
// Act IV: three brick slabs fall in a sweep across the hero's row.
void kiln_bar_brick_fall(void) BANKED;
void kiln_bar_repaint(void) BANKED;
// The kill: everything back at once.
void kiln_bar_off(void) BANKED;
// The room left: forget it all (no VRAM).
void kiln_bar_forget(void) BANKED;

#endif
