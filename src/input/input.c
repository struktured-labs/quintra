#include <gb/gb.h>

#include "input/input.h"
#include "game/attract.h"
#include "game/loop.h"

u8 input_keys;
u8 input_prev;
u8 input_pressed;
u8 input_released;

void input_init(void) {
    input_keys = input_prev = input_pressed = input_released = 0;
}

void input_poll(void) {
    input_prev    = input_keys;
    input_keys    = joypad();
    input_pressed  = input_keys & ~input_prev;
    input_released = input_prev & ~input_keys;
    if (attract_demo) {
        if (attract_demo_frame() == SCREEN_SELF) return;
    } else if (input_keys == (J_START | J_SELECT | J_A | J_B)) {
        // Consume the physical chord before the title can see A or B.
        waitpadup();
        input_init();
    } else return;
    loop_switch(SCREEN_TITLE);
}
