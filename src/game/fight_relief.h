#ifndef QUINTRA_GAME_FIGHT_RELIEF_H
#define QUINTRA_GAME_FIGHT_RELIEF_H
// #579 fight relief, kept in a roomy bank so the hot combat and status banks
// only pay for a far call.
#include <gb/gb.h>
#include "core/types.h"

// i-frames granted when Stop ends (runs out or a hit shatters it).
#define STOP_END_IFRAMES 60
// Cinder Rex on Normal costs this percent of its raw hits.
#define REX_NORMAL_HIT_PCT 85

// A thawing hero gets STOP_END_IFRAMES to move before the next hit.
void fight_stop_thaw(void) BANKED;
// Damage the hero takes during the Cinder Rex fight on Normal, scaled to
// REX_NORMAL_HIT_PCT with a carried remainder (so 1-damage hits are cut
// too, on average). Every other fight and Easy return `taken` unchanged.
u8 fight_rex_soak(u8 taken) BANKED;
#endif
