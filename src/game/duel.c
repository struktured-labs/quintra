#pragma bank 72   /* pinned: banks 1-63 are full (CLAUDE.md) */
// The Solmar duel (#1915). See duel.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/duel.h"

u8 duel_pending;
