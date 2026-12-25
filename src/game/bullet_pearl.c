#pragma bank 56   /* pinned: see bullet_kit.h for the kit's banks */
// The pearl (#1766, bullet_bat.c): its two pictures, 16x16, and the bat.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "game/bullet_kit.h"
#include "game/combat.h"
#include "render/tiles.h"

// OBJ VRAM bank 1, tiles 0..7: the water ride's, which no arena has.
static const u8 pearl_art[128] = {
    // wide ring
    //   ......1111......
    //   ....11111111....
    //   ..111333333111..
    //   ..1133....3311..
    //   .1133......3311.
    //   .133..1111..331.
    //   113..133331..311
    //   113..133331..311
    //   113..133331..311
    //   113..133331..311
    //   .133..1111..331.
    //   .1133......3311.
    //   ..1133....3311..
    //   ..111333333111..
    //   ....11111111....
    //   ......1111......
    0x03, 0x00, 0x0F, 0x00, 0x3F, 0x07, 0x3C, 0x0C, 0x78, 0x18, 0x73, 0x30, 0xE7, 0x23, 0xE7, 0x23,
    0xC0, 0x00, 0xF0, 0x00, 0xFC, 0xE0, 0x3C, 0x30, 0x1E, 0x18, 0xCE, 0x0C, 0xE7, 0xC4, 0xE7, 0xC4,
    0xE7, 0x23, 0xE7, 0x23, 0x73, 0x30, 0x78, 0x18, 0x3C, 0x0C, 0x3F, 0x07, 0x0F, 0x00, 0x03, 0x00,
    0xE7, 0xC4, 0xE7, 0xC4, 0xCE, 0x0C, 0x1E, 0x18, 0x3C, 0x30, 0xFC, 0xE0, 0xF0, 0x00, 0xC0, 0x00,
    // closed ring, four sparks
    //   .......33.......
    //   .......11.......
    //   ....11111111....
    //   ...1133333311...
    //   ..1133....3311..
    //   ..133......331..
    //   ..13..3333..31..
    //   3113..3333..3113
    //   3113..3333..3113
    //   ..13..3333..31..
    //   ..133......331..
    //   ..1133....3311..
    //   ...1133333311...
    //   ....11111111....
    //   .......11.......
    //   .......33.......
    0x01, 0x01, 0x01, 0x00, 0x0F, 0x00, 0x1F, 0x07, 0x3C, 0x0C, 0x38, 0x18, 0x33, 0x13, 0xF3, 0x93,
    0x80, 0x80, 0x80, 0x00, 0xF0, 0x00, 0xF8, 0xE0, 0x3C, 0x30, 0x1C, 0x18, 0xCC, 0xC8, 0xCF, 0xC9,
    0xF3, 0x93, 0x33, 0x13, 0x38, 0x18, 0x3C, 0x0C, 0x1F, 0x07, 0x0F, 0x00, 0x01, 0x00, 0x01, 0x01,
    0xCF, 0xC9, 0xCC, 0xC8, 0x1C, 0x18, 0x3C, 0x30, 0xF8, 0xE0, 0xF0, 0x00, 0x80, 0x00, 0x80, 0x80,
};

void kit_pearl_art(void) BANKED {
    VBK_REG = 1;
    set_sprite_data(0, 8, pearl_art);
    VBK_REG = 0;
}

// Send pearl i back.
void kit_bat(u8 i) BANKED {
    entity_t *e = entities;
    u8 k, to = 0;
    // Its mark: the Colossus, else the last enemy up. (large_boss_index is not
    // set for a boss drawn from sprites.)
    for (k = 0; k < MAX_ENTITIES; ++k, ++e)
        if (e->type == ENT_ENEMY) {
            to = k;
            if (e->ai_data[3] & 1u) break;
        }
    e = &entities[i];
    e->ai_data[0] = to;
    e->flags |= EF_PLAYER_PROJ;
    e->ai_data[6] = KIT_BATTED;
    e->vx = e->vy = 0;           // bullet_return.c flies it
    e->ai_data[3] = 0;           // no PROJ_FLAG
    e->ai_data[1] = 3;           // a skipped boss spiral still; no weakness counts
    e->damage = KIT_BAT_DAMAGE;
    e->state_timer = 90;
    e->palette = 0x0D;           // gold: it is the hero's now
    kit_pearls = 8;
    fx_spawn(SPR_FX_IMPACT, 5, (i16)e->x + 4, (i16)e->y + 4, 8);
    if (g_hitstop < 3) g_hitstop = 3;
    sfx_play(SFX_WEAK);
}
