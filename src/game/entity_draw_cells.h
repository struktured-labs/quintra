// #1990: an on-screen enemy reached by the entity OAM pass gives back the n
// cells kept for it, so the shots after it in the walk may use them. Static:
// each includer of entity_draw_core.h (entity.c, entity_world_draw.c) keeps
// one copy in its own bank. Include at file scope.
#ifndef QUINTRA_ENTITY_DRAW_CELLS_H
#define QUINTRA_ENTITY_DRAW_CELLS_H
#include "game/entity.h"

static void enemy_cells(u8 n) {
    entity_enemy_cells += n;
    n += entity_shot_cap;
    entity_shot_cap = n > entity_oam_cap ? entity_oam_cap : n;
}
#endif
