#pragma bank 39
// The Colossus hit flash and burst (#1738). See boss_flash.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "game/boss_flash.h"
#include "game/bogheart.h"
#include "game/entity.h"
#include "game/frost_wyrm.h"
#include "game/harkstone.h"
#include "game/hexa_boss.h"
#include "game/projectile.h"
#include "game/status.h"
#include "render/palette.h"
#include "render/tiles.h"

u8 boss_flash_t, boss_flash_rest;
static u8 bg_slots, obj_slots;     // palettes the flash holds, bit n = slot n

static i16 glint_x, glint_y;       // where the last blow landed
static u8 glints;                  // still to throw off it

#define REST_FRAMES 6              // between two flashes
#define BODY_BG 0x60               // background bodies own BG 5 and 6

// Six bytes to the palette port 0xFF00 + c, three at a time. A CGB drops a
// palette byte written in STAT mode 3 (#1713). The wait ends in mode 0, 1 or
// at worst the last of mode 0, and mode 2 still takes writes: 80 dots, 20
// cycles at single speed, against 19 from the read to the third byte. With
// the LCD off STAT reads mode 0. The C loop with a wait per byte cost a hit
// a whole frame.
static void burst(const u8 *src, u8 port) __naked {
    (void)src; (void)port;
    __asm
    ld  c, a                        ; port
    ld  h, d
    ld  l, e                        ; src
    ld  b, #2
00401$:
    di
00402$:
    ldh a, (_STAT_REG + 0)
    and a, #2
    jr  nz, 00402$
    ld  a, (hl+)
    ldh (c), a
    ld  a, (hl+)
    ldh (c), a
    ld  a, (hl+)
    ldh (c), a
    ei
    dec b
    jr  nz, 00401$
    ret
    __endasm;
}

static const u8 white[6] = { 0xFF, 0x7F, 0xFF, 0x7F, 0xFF, 0x7F };

// Colours 1..3 of each slot in mask: white, or (lit = 0) the shadow's.
// Colour 0 stays: it is the arena floor under a background body and clear on
// a sprite.
static void put(u8 obj, u8 mask, u8 lit) {
    const u8 *src = (obj ? (const u8 *)palette_obj_shadow
                         : (const u8 *)palette_bg_shadow) + 2;
    u8 index = 0x82;
    for (; mask; mask >>= 1, index += 8, src += 8) {
        if (!(mask & 1)) continue;
        if (obj) rOCPS = index; else rBCPS = index;
        burst(lit ? white : src, obj ? 0x6B : 0x69);
    }
}

static void restore(void) {
    if (palette_veil) {
        // The veil writes BG back from the shadow itself, and OBJ slots
        // marked here (lcd_veil.c).
        palette_obj_veil_dirty |= obj_slots;
        return;
    }
    put(0, bg_slots, 0);
    put(1, obj_slots, 0);
}

static u8 body_bg_slots(const entity_t *e) {
    // Hexa Dragmar's body (BG 5) fills the sanctum: the struck heart alone,
    // which has BG 6 to itself since #1765.
    if (hexa_boss_active) return 0x40;
    switch (e->ai_data[2]) {
        // #2081: in the Choir the echoes are all BG 6 (harkstone.c): the
        // struck stone's armour (BG 5) alone goes white.
        case 0:  return HK_LIVE() ? (hk_choir ? 0x20 : BODY_BG) : 0;
        case 1:  return 0x40;                    // Briar Crown's hedge
        case 3:  return WYRM_LIVE() ? BODY_BG : 0;
        case 4:  return BOG_LIVE() ? BODY_BG : 0;
        case 2: case 6: case 7: return BODY_BG;  // Kiln, Golem, Hydra's coil
        default: return 0;                       // sprites alone
    }
}

void boss_flash_start(u8 idx) BANKED {
    const entity_t *e = &entities[idx];
    // A hit inside a running flash lets it finish, and one straight after it
    // waits: rapid fire must neither hold the body white nor strobe it.
    if (boss_flash_t || boss_flash_rest > REST_FRAMES) return;
    bg_slots = body_bg_slots(e);
    obj_slots = (u8)(1u << (e->palette & 7));
    // An afflicted body is drawn half the time in its status colour.
    if (enemy_status_kind[idx] != QSTATUS_NONE)
        obj_slots |= (u8)(1u << (status_enemy_palette_prop(idx) & 7));
    obj_slots &= (u8)~2u;                        // never the hero's (OBJ 1)
    // A run of hits pulses once a hit, about six times a second at most; a
    // hit on its own gets both whites.
    boss_flash_t = boss_flash_rest ? BOSS_FLASH_FRAMES / 2 : BOSS_FLASH_FRAMES;
}

static void glint(void) {
    u8 right = --glints;
    u8 f = fx_spawn(SPR_FX_IMPACT, 5,
        right ? (i16)(glint_x + 6) : (i16)(glint_x - 6), glint_y, 8);
    if (f == 0xFF) return;
    entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;     // moves by vx, vy
    entities[f].vx = right ? 2 : -2;
    entities[f].vy = -1;
}

void boss_flash_tick(void) BANKED {
    // 8,7 white; 6,5 real; 4,3 white; 2,1 real.
    if (!boss_flash_t) { --boss_flash_rest; return; }
    if (palette_veil) { boss_flash_off(); return; }
    if (boss_flash_t & 1u) {
        if (glints) glint();
    } else if (boss_flash_t & 3u) {
        restore();                         // 6 and 2
    } else {
        put(0, bg_slots, 1);               // 8 and 4
        put(1, obj_slots, 1);
    }
    if (!--boss_flash_t) boss_flash_rest = 2 * REST_FRAMES;
}

void boss_flash_off(void) BANKED {
    if (!boss_flash_t) return;
    boss_flash_t = 0;
    restore();
}

// A gold spark where the blow landed, in place of a small body's plain one,
// and, on the hit that starts a flash, two glints thrown off it. Gold (OBJ 5)
// reads on the white body and off it. The glints leave on later frames: three
// spawns on the hit's own frame made it late in the fuller arenas.
void boss_hit_burst(i16 x, i16 y) BANKED {
    fx_spawn(SPR_FX_IMPACT, 5, x, y, 10);
    if (boss_flash_t) return;
    glint_x = x;
    glint_y = y;
    glints = 2;
}
