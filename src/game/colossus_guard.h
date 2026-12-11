#ifndef QUINTRA_COLOSSUS_GUARD_H
#define QUINTRA_COLOSSUS_GUARD_H
#include <gb/gb.h>
#include "core/types.h"
// 1 when a stage Colossus has no guard credit left for `dmg` (#323).
u8 colossus_guard_refuses(u8 dmg) BANKED;
#endif
