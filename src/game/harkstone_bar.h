#ifndef QUINTRA_HARKSTONE_BAR_H
#define QUINTRA_HARKSTONE_BAR_H
// Harkstone's boss bar v2 pieces (#1578), banked apart from harkstone.c
// (bank 49 is full): Prism Cataclysm's shadows, Geode Rain and the
// Shardlings. harkstone.c owns the fight; these only read its tables.
#include <gb/gb.h>
#include "core/types.h"

// Pylons standing (up or tuned), and tuned.
u8 hk_bar_standing(void) BANKED;
u8 hk_bar_tuned(void) BANKED;
// Prism Cataclysm's safe floor: the two wells the stone is not in (w is
// its well). Untunes tuned pylons and returns their bit mask (harkstone.c
// repaints them).
u8 hk_bar_safe(u8 w) BANKED;
// Geode Rain: crystals on the hero's cell and up to two fair cells.
void hk_bar_geode_rain(void) BANKED;
// Shardlings: two Shard Crabs from the false stones' wells (not real_well).
void hk_bar_shardlings(u8 real_well) BANKED;
// The Shardlings go (a Doom Strike's omen).
void hk_bar_clear_adds(void) BANKED;

#endif
