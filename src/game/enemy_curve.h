#ifndef QUINTRA_ENEMY_CURVE_H
#define QUINTRA_ENEMY_CURVE_H

#include <gb/gb.h>
#include "core/types.h"

// Stage HP ramp for an ordinary room or director body (#1268).
u8 enemy_curve_hp(u8 hp) BANKED;
// A director wave body: the ramp, then its depth bonus, saturating.
u8 enemy_curve_wave_hp(u8 hp, u8 bonus) BANKED;
// HP for a body rethemed from species HP was_hp to species HP to_hp.
u8 enemy_curve_retheme_hp(u8 hp, u8 was_hp, u8 to_hp) BANKED;
// An ordinary room body's HP: the stage ramp, then the depth curve
// (+1, +1 per two bosses, +1 on Normal stage 1, +1 outside a skirmish).
void enemy_curve_room_body(u8 idx) BANKED;
// An elite target's HP: x2 on Normal, x1.5 on Easy, saturating.
void enemy_curve_elite_hp(u8 idx) BANKED;
// Half-hearts added to a hostile hit after DEF on Normal (#1268).
u8 enemy_curve_hit_bonus(void) BANKED;
// A Charger's wind-up ticks: telegraph_ticks, plus ORC_LATE_WINDUP for an
// Orc while the late hit floor applies (#1660).
u8 enemy_curve_windup(u8 id, u8 ticks) BANKED;

// Elite and alpha bodies double HP; past the ramp that can exceed a u8.
// An alpha pack leader (procgen.c): tinted, double HP, +1 damage.
void enemy_curve_make_alpha(u8 idx) BANKED;
// The merchant's third ware (#1268): the class relic in every
// SHOP_RELIC_EVERY-th dungeon, else a Chart, or a Surge when the tactical
// shelf (`tactical`) already shows a Chart. Its price.
u8 enemy_curve_shop_slot(u8 tactical) BANKED;
u8 enemy_curve_shop_price(u8 ware) BANKED;
#define ENEMY_HP_DOUBLE(hp) ((u8)((hp) >= 128 ? 255 : (u8)((hp) << 1)))

#endif
