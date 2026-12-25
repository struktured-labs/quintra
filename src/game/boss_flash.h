#ifndef GAME_BOSS_FLASH_H
#define GAME_BOSS_FLASH_H

#include "core/types.h"

// #1738: the Colossus hit flash. When a Colossus loses HP, whatever took it
// (a shot, a blade, a poison tick), its body goes white for two frames, back
// for two, and again: eight frames. Sprite bodies, background bodies and the
// bodies made of both flash the same way.
//
// The white goes to palette RAM only. The shadows (palette_bg_shadow,
// palette_obj_shadow) keep the body's real colours, so the flash can never be
// saved as the room's (#1720), and any restore, the veil's included, puts the
// real ones back. The bodies that reload their colours every few frames skip
// that while it runs. Hits that follow each other closely get
// one white each, never a strobe.
//
// ai_data[7] stays the attack tells' counter. The draws skip its hit blink
// while this flash runs.
#define BOSS_FLASH_FRAMES 8

extern u8 boss_flash_t;      // frames left, 0 none
extern u8 boss_flash_rest;   // frames since the last one still count, 0 none

// boss_bar_track: entity idx, the tracked Colossus, just lost HP.
void boss_flash_start(u8 idx) BANKED;
// boss_bar_track, every room frame while either is set.
void boss_flash_tick(void) BANKED;
// Put the real colours back now: the room exits, the hero or the boss falls.
void boss_flash_off(void) BANKED;
// combat_shot_hit.c: the burst where a hit lands on a Colossus.
void boss_hit_burst(i16 x, i16 y) BANKED;

#endif
