#pragma bank 32
#include "game/colossus_guard.h"
#include "game/loop.h"

// Colossus guard (#323). A stage Colossus spends guard credit for damage:
// each point costs COLOSSUS_GUARD_COST frames of credit, credit refills one
// per frame up to two capped hits. A hit it cannot pay for clinks off, so
// sustained damage tops out near 60/7 = 8.6 HP a second. Steady hitters
// under that rate are untouched; multi-shot bursts no longer fold a
// Colossus in a few seconds. Only one Colossus lives at a time.
#define COLOSSUS_GUARD_COST 7
#define COLOSSUS_GUARD_MAX 42
static u16 colossus_guard_at;
static u8 colossus_guard_credit;

u8 colossus_guard_refuses(u8 dmg) BANKED {
    u16 elapsed = loop_frame_counter - colossus_guard_at;
    u8 cost = (u8)(dmg * COLOSSUS_GUARD_COST);
    colossus_guard_at = loop_frame_counter;
    if (elapsed > COLOSSUS_GUARD_MAX
        || (u8)(colossus_guard_credit + elapsed) > COLOSSUS_GUARD_MAX)
        colossus_guard_credit = COLOSSUS_GUARD_MAX;
    else colossus_guard_credit += (u8)elapsed;
    if (colossus_guard_credit < cost) return 1;
    colossus_guard_credit -= cost;
    return 0;
}
