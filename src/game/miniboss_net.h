#ifndef QUINTRA_GAME_MINIBOSS_NET_H
#define QUINTRA_GAME_MINIBOSS_NET_H
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

BANKREF_EXTERN(miniboss_chase)
// A mini-boss's walk toward the hero, round what stands between them.
void miniboss_chase(entity_t *e) BANKED;
#endif
