#ifndef QUINTRA_GAME_NOTE_CRAWLER_H
#define QUINTRA_GAME_NOTE_CRAWLER_H

#include "core/types.h"
#include "game/entity.h"

// #316 note crawlers: contact always costs one heart (DEF does not soak it)
// and locks A for 6 status ticks (~45 frames; ticks fall every 8 frames).
#define NOTE_CRAWLER_DAMAGE       2
#define NOTE_CRAWLER_DISARM_TICKS 6

u8 note_crawler_notes_open(void) BANKED;
u8 note_crawler_count_for_stage(u8 bosses_beaten) BANKED;
void note_crawler_tick(entity_t *e, u8 idx) BANKED;
void note_crawler_room_prepare(void) BANKED;

#endif
