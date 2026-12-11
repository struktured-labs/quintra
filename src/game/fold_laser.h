#ifndef QUINTRA_FOLD_LASER_H
#define QUINTRA_FOLD_LASER_H

#include "core/types.h"
#include "game/entity.h"

// Fold Star laser (#263 slices 6-7), fired in the contracted phase.
// plan:  at the start of a contraction. Returns its length in frames when
//        this contraction carries a laser, 0 when it does not.
// tick:  one contracted frame; left is the phase clock (ai_data[1]),
//        counting down. Returns 1 while the
//        core must hold still (tell, beam, fade, clear).
// room_busy: another Fold Star is firing, so this one must not bloom now.
u8 fold_laser_plan(entity_t *e) BANKED;
u8 fold_laser_tick(entity_t *e, u8 left) BANKED;
u8 fold_laser_room_busy(entity_t *self) BANKED;
// abort: the star dies while firing; every lane goes back to the room tile.
void fold_laser_abort(entity_t *e) BANKED;

#endif
