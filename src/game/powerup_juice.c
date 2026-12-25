#pragma bank 41   /* pinned: banks 1-31 are full (CLAUDE.md) */

// #1744: the power-up pickup ceremony. One loud chime on CH1, a ring of
// sparks, the icon held over the hero and a two-blink white flash. Every
// random power-up (Capsule, roulette, Surge Spark) shares it, so the grab
// itself always sounds and looks like a reward.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/projectile.h"
#include "game/room.h"
#include "render/tiles.h"

// ---- the chime ----
// C6 E6 G6 C7 G6 C7: a fast arcade run whose last note rings. It plays at
// full envelope volume (15, over a shot's 12 and the coin's 13) and high
// above the CH2 lead, which is what lifts it over the music. CH1 only: the
// lead, the bass and the CH4 drum kit play on, and the music's CH1 harmony
// returns by itself once the claim runs out.
#define CHIME_NOTES 6
#define CHIME_CLAIM 44   // frames music keeps off CH1
#define CHIME_LOCK  26   // frames shots and hits cannot cut the run

static const u8 chime_gap[CHIME_NOTES] = { 3, 3, 3, 4, 3, 0 };
static const u8 chime_env[CHIME_NOTES] = {
    0xF2, 0xF2, 0xF2, 0xF2, 0xD2, 0xF4
};
static const u16 chime_freq[CHIME_NOTES] = {
    1923, 1949, 1964, 1985, 1964, 1985
};

static u8 chime_step;
static u8 chime_timer;

static void chime_emit(void) {
    u16 f = chime_freq[chime_step];
    NR10_REG = 0x00;
    NR11_REG = 0x80;
    NR12_REG = chime_env[chime_step];
    NR13_REG = (u8)(f & 0xFF);
    NR14_REG = (u8)(0x80 | (f >> 8));
    chime_timer = chime_gap[chime_step];
}

void sfx_play_powerup(void) BANKED {
    // A Sigil or portal figure is the bigger event and keeps the bus. The
    // room-clear and secret figures give way: the last kill's drop is often
    // grabbed while the clear arpeggio still plays, and used to be silent.
    if (sfx_melody_locked()
        && melody_lock_priority == SFX_PRIORITY_MAJOR) return;
    pend_kind = 0;       // no late second note of an earlier effect
    sfx_lock_secret(CHIME_LOCK);
    sfx_claim_channels(CHIME_CLAIM, 0);
    sfx_will_active = SFX_ACTIVE_POWERUP;
    chime_step = 0;
    chime_emit();
}

void sfx_tick_powerup(void) BANKED {
    if (--chime_timer) return;
    ++chime_step;
    chime_emit();
    if (chime_step == CHIME_NOTES - 1) sfx_will_active = 0;
}

// ---- the pop ----
#define SPARKS     6
#define FLASH_TICKS 16   // two white blinks (room_gear_flash_tick)

// Outward px per tick. At most two sparks share a row with the hero's two
// OBJs, so the ring stays inside the ten-per-scanline limit.
static const i8 spark_vx[SPARKS] = { -1, 1, -2, 2, -1, 1 };
static const i8 spark_vy[SPARKS] = { -2, -2, 0, 0, 1, 1 };

void powerup_ceremony(u8 tile, u8 palette) BANKED {
    i16 x = (i16)player.x + 4;
    i16 y = (i16)player.y + 4;
    u8 i, n, room_left = 0;
    // The roulette already rang when the face locked.
    if (roulette_lock != 0xFF) sfx_play_powerup();
    // The icon first: it says what was won.
    fx_spawn(tile, palette, x, (i16)(y - 12), 45);
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (!(entities[i].flags & EF_ACTIVE)) room_left++;
    // Shots and spawns come before glitter in a crowded room.
    n = room_left > 12 ? SPARKS : (room_left > 8 ? 2 : 0);
    for (i = 0; i < n; ++i) {
        u8 f = fx_spawn(SPR_FX_IMPACT, (i & 1) ? 0 : 5, x, y, 12);
        if (f == 0xFF) break;
        entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;   // the moving FX path
        entities[f].vx = spark_vx[i];
        entities[f].vy = spark_vy[i];
    }
    // The gear blink's own path: HBlank-safe OBJ 1 writes, and it puts the
    // hero's tier colours back when it ends.
    if (room_gear_flash_ticks < FLASH_TICKS)
        room_gear_flash_ticks = FLASH_TICKS;
}
