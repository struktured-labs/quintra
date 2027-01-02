#ifndef GAME_HUNT_THREAT_H
#define GAME_HUNT_THREAT_H

#include "game/entity.h"

// #2070, hunt_threat.c: the trap dasher's mortal dash and its lane tell.
u8 hunt_dash_aim(entity_t *e) BANKED;
void hunt_dash_tell(entity_t *e) BANKED;
void hunt_dash_strike(entity_t *e) BANKED;

#endif
