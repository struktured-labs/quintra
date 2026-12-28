#ifndef QUINTRA_BOG_LEECH_H
#define QUINTRA_BOG_LEECH_H
// Bogheart's leeches (#1639): a drained bladder's island raises one in Acts II
// and III, BOG_LEECHES an act at most.
#include <gb/gb.h>
#include "core/types.h"

extern u8 bog_leeches_risen;             // raised this act
void bog_leeches_clear(void) BANKED;
void bog_leech_rise(u8 b) BANKED;        // from bladder b, unless the hero is on it

#endif
