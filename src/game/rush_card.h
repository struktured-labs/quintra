#ifndef QUINTRA_GAME_RUSH_CARD_H
#define QUINTRA_GAME_RUSH_CARD_H

// Boss Rush in-arena title card: a band under the HUD that names each rush
// boss as its arena starts. Shares bark_state (see rush_card.c).
#include <gb/gb.h>
#include "core/types.h"

// Every room_draw (via room_draw_overlays) while rush_active: drives the
// band and holds room_tick (room_paused). Nonzero while the band shows.
u8 rush_card_hold(void) BANKED;

#endif
