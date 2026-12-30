#pragma bank 71
#include "game/boss_hearts.h"
#include "game/hexa_boss.h"
#include "game/run_state.h"

u8 boss_hearts_used;

static u8 live(void) {
    return boss_hearts_used != BOSS_HEARTS_OFF
        && (run_state_is_boss_room() || hexa_boss_active);
}

u8 boss_hearts_fight(void) BANKED {
    return live();
}

void boss_hearts_reset(void) BANKED {
    boss_hearts_used = 0;
}

u8 boss_heart_capped(void) BANKED {
    return live()
        && boss_hearts_used >= (RUN_IS_EASY() ? BOSS_HEARTS_EASY : BOSS_HEARTS_NORMAL);
}

void boss_heart_used(void) BANKED {
    if (live()) boss_hearts_used++;
}

void boss_heart_refund(void) BANKED {
    if (live() && boss_hearts_used) boss_hearts_used--;
}
