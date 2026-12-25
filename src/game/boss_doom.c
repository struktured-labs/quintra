#pragma bank 50   /* pinned: banks 1-31 are full, and autobank squeezes 7 and 9 */
// The Doom Strike (#1577). See boss_doom.h and
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/combat.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"

// SCRATCH_DOOM (reach_queue 614..638). A u16 queue: index bytes by hand.
#define D            SCRATCH_DOOM
#define D_STATE      (D[0])
#define D_T          (D[1])       // ticks left in the omen or the recovery
#define D_LEN        (D[2])       // this omen's length
#define D_N          (D[3])       // safe rectangles
#define D_RECT(i)    (D + 4 + ((i) << 2))   // tx, ty, w, h; 4..15
#define D_CUR        (D[16])      // the cell job's cursor: rect<<6 | y<<3 | x
#define D_FLASH      (D[17])      // strike flash ticks left
#define D_PAL        ((u16 *)(D + 18))      // 18..25: the floor's 4 colours
#define D_FLAGS      (D[26])      // bit 0 saved, bits 1-2 job, bits 3-4 step
#define D_BYTES      27           // 614..640: byte 641 is the drift lanes'

// D_PAL holds the room's own floor colours.
#define D_SAVED      (D_FLAGS & 1)
#define SET_SAVED(v) (D_FLAGS = (u8)((D_FLAGS & 0xFE) | ((v) ? 1 : 0)))
// The cell job: safe cells painted, or the floor put back, a few a tick so a
// big safe area never stalls a frame.
#define JOB_NONE     0
#define JOB_PAINT    1
#define JOB_RESTORE  2
#define D_JOB        ((u8)((D_FLAGS >> 1) & 3))
#define SET_JOB(j)   (D_FLAGS = (u8)((D_FLAGS & 0xF9) | ((j) << 1)))
// 0..3: how amber the floor is now.
#define D_STEP       ((u8)((D_FLAGS >> 3) & 3))
#define SET_STEP(s)  (D_FLAGS = (u8)((D_FLAGS & 0xE7) | ((s) << 3)))
#define JOB_CELLS    12           // cells a tick

#define EASY RUN_IS_EASY()
#define AMBER_R 31u
#define AMBER_G 18u
#define AMBER_B 3u
// The safe cells borrow the crystal slot: a cool colour no Colossus arena
// floor uses, and loaded in every boss room.
#define SAFE_PAL BGPAL_CRYSTAL

static u8 hero_tx(void) { return (u8)((u8)(player.x + 8) >> 3); }
static u8 hero_ty(void) { return (u8)((u8)(player.y + 12) >> 3); }

static u8 in_rect(u8 i, u8 x, u8 y) {
    const u8 *r = D_RECT(i);
    return (u8)(x - r[0]) < r[2] && (u8)(y - r[1]) < r[3];
}

u8 boss_doom_hero_safe(void) BANKED {
    u8 i, x = hero_tx(), y = hero_ty();
    for (i = 0; i < D_N; ++i)
        if (in_rect(i, x, y)) return 1;
    return 0;
}

u8 boss_doom_live(void) BANKED { return D_STATE == DOOM_OMEN; }
u8 boss_doom_left(void) BANKED { return D_STATE == DOOM_OMEN ? D_T : 0; }

void boss_doom_reset(void) BANKED {
    u8 i;
    for (i = 0; i < D_BYTES; ++i) D[i] = 0;
}

void boss_doom_safe(u8 tx, u8 ty, u8 w, u8 h) BANKED {
    u8 *r;
    if (D_N >= DOOM_SAFE_MAX || !w || !h) return;
    if (w > DOOM_SAFE_SIDE) w = DOOM_SAFE_SIDE;   // the job cursor's 3 bits
    if (h > DOOM_SAFE_SIDE) h = DOOM_SAFE_SIDE;
    r = D_RECT(D_N);
    r[0] = tx; r[1] = ty; r[2] = w; r[3] = h;
    D_N++;
}

// ------------------------------------------------------------ palettes

// Mix a colour toward amber by step/4.
static u16 amber(u16 c, u8 step) {
    u16 r = c & 31, g = (c >> 5) & 31, b = (c >> 10) & 31;
    u8 k = (u8)(4 - step);
    r = (u16)((r * k + AMBER_R * step) >> 2);
    g = (u16)((g * k + AMBER_G * step) >> 2);
    b = (u16)((b * k + AMBER_B * step) >> 2);
    return (u16)(r | (g << 5) | (b << 10));
}

// The danger floor throbs (#1737): every 32 ticks it snaps to its amber and
// sinks into red, deeper with each step. Under two snaps a second: this one
// is the whole screen. The safe cells' breath is the opposite: no snap, cool.
static u16 sink(u16 c, u8 h) {
    u8 r = (u8)c & 31, g = (u8)(c >> 5) & 31, b = (u8)(c >> 10) & 31;
    u8 k = (u8)(32 - h);
    // Red burns up while green and blue fall away: a dark arena's floor glows
    // like a coal instead of going out.
    r = (u8)(r + (u8)(((u16)(u8)(31 - r) * h) >> 5));
    return (u16)(r | ((u16)(((u16)g * k) >> 5) << 5)
        | ((u16)(((u16)b * k) >> 5) << 10));
}

void boss_pal_step(u8 slot, const u16 *c) BANKED {
    u8 before = palette_bg_pending_commit;
    palette_bg_defer = 1;
    palette_bg_load(slot, c);
    palette_bg_defer = 0;
    // Passes another load still owes stay owed.
    if (palette_bg_pending_commit) palette_bg_pending_commit = before ? before : 1;
}

static void floor_load(u8 step, u8 white) {
    u16 c[4];
    u8 k, h = (u8)((u8)(D_LEN - D_T) >> 2) & 7;
    h = (u8)(h * step);                  // 0..21 of 32
    for (k = 0; k < 4; ++k) {
        c[k] = white ? 0x7FFF : step ? amber(D_PAL[k], step) : D_PAL[k];
        // Colour 3 holds still: floor_ours reads it.
        if (h && !white && k < 3) c[k] = sink(c[k], h);
    }
    boss_pal_step(BGPAL_FLOOR, c);
}

static void floor_save(void) {
    u8 k;
    for (k = 0; k < 4; ++k) D_PAL[k] = palette_bg_shadow[BGPAL_FLOOR][k];
    SET_SAVED(1);
}

// 1 while the floor still wears what this module last loaded.
static u8 floor_ours(void) {
    u16 c = palette_bg_shadow[BGPAL_FLOOR][3];
    return D_FLASH ? c == 0x7FFF : c == amber(D_PAL[3], D_STEP);
}

// The floor's own light back. If something relit it since (a room draw, the
// end of a Will wash), that is newer than D_PAL, which may hold the wash:
// leave it (#1720).
static void floor_restore(void) {
    if (D_SAVED && floor_ours()) floor_load(0, 0);
    SET_SAVED(0);
}

// The room draw (or a Will wash) relit the floor: take its colours again.
static void floor_check(void) {
    if (floor_ours()) return;
    floor_save();
    floor_load(D_STEP, D_FLASH != 0);
}

// ------------------------------------------------------------ safe cells

// The safe cells' calm, the same cool blue in every stage (an Ember stage's
// own crystal colour is orange, which reads as lava). BG palette 2 is the
// stage's crystal slot; room_reload_crystal_palette gives it back.
//
// Through the omen they breathe (#1737): cyan to soft white and back, a small
// even step every 8 ticks, a breath a second. No blink and no hue change, so
// it invites where the amber warns. Colour 3 holds still: a room draw that
// took the slot shows there (boss_doom_tick).
#define CALM_LEVELS 5
#define CALM_TOP    BGR555(24, 31, 31)
static const u16 calm[CALM_LEVELS][4] = {
    { BGR555(3,  8, 12), BGR555( 6, 15, 20), BGR555(12, 23, 28), CALM_TOP },
    { BGR555(3,  9, 13), BGR555( 8, 17, 21), BGR555(14, 25, 29), CALM_TOP },
    { BGR555(4, 10, 14), BGR555( 9, 18, 23), BGR555(17, 26, 29), CALM_TOP },
    { BGR555(5, 10, 14), BGR555(11, 20, 24), BGR555(19, 28, 30), CALM_TOP },
    { BGR555(5, 11, 15), BGR555(13, 22, 26), BGR555(21, 29, 30), CALM_TOP }
};

// The breath comes from the omen's own clock, so it picks up where it was
// after the Pack. The write is left to the VBlank heal: a real CGB drops
// colours written while a line is drawn (#1713).
static void calm_load(void) {
    u8 k = (u8)((u8)(D_LEN - D_T) >> 3) & 7;
    if (k >= CALM_LEVELS) k = (u8)(8 - k);
    boss_pal_step(SAFE_PAL, calm[k]);
}

/* Direct map writes with the usual non-busy STAT wait (cinder_big.c's):
   a whole safe rectangle lands in one frame, with no wait_vbl_done each. */
static void vram_poke(u8 bank, u8 x, u8 y, u8 v) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        *p = v;
        VBK_REG = 0;
    }
}

static u8 vram_peek(u8 bank, u8 x, u8 y) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    u8 v;
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        v = *p;
        VBK_REG = 0;
    }
    return v;
}

// One cell of the job: paint recolours what is drawn there (a boss's own
// tiles on a safe cell, its pillars, keep their picture); restore puts the
// room's own cell back.
static void cell(u8 job, u8 cx, u8 cy) {
    u8 t, a;
    if (job == JOB_PAINT) {
        a = vram_peek(1, cx, cy);
        vram_poke(1, cx, cy, (u8)((a & 0xF8) | SAFE_PAL));
        return;
    }
    room_floor_cell(cx, cy, &t, &a);
    vram_poke(0, cx, cy, t);
    vram_poke(1, cx, cy, a);
}

// Run the cell job for up to `budget` cells (0: to the end).
static void job_step(u8 budget) {
    u8 job = D_JOB;
    while (job != JOB_NONE) {
        u8 ri = (u8)(D_CUR >> 6), y = (u8)((D_CUR >> 3) & 7), x = (u8)(D_CUR & 7);
        const u8 *r;
        if (ri >= D_N) { SET_JOB(JOB_NONE); return; }
        r = D_RECT(ri);
        cell(job, (u8)(r[0] + x), (u8)(r[1] + y));
        if (++x >= r[2]) {
            x = 0;
            if (++y >= r[3]) { y = 0; ri++; }
        }
        D_CUR = (u8)((ri << 6) | (y << 3) | x);
        if (budget && !--budget) return;
    }
}

static void job_start(u8 job) {
    SET_JOB(job);
    D_CUR = 0;
}

// ------------------------------------------------------------ the strike

static void strike(void) {
    // A dodge-dash in flight carries the hero through the strike.
    u8 hp = player.hp;
    if (room_dash_timer) { sfx_play(SFX_WEAK); return; }
    if (player.shield_timer) {
        // A ward takes the edge off: an ordinary 2, and the ward breaks.
        player.shield_timer = 0;
        hp = hp > 2 ? (u8)(hp - 2) : 0;
    } else {
        hp = hp > 2 ? 2 : 0;           // one heart; on one heart, the fall
    }
    // Easy never kills: a hero on one heart or less keeps what they had.
    if (EASY && !hp) hp = player.hp > 2 ? 2 : player.hp;
    player.hp = hp;                    // 0: room.c gives Phoenix its chance
    player.iframes = 60;
    g_hitstop = 6;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

// Done: any cells still to restore go back now, then the floor colours.
static void finish(void) {
    if (D_JOB == JOB_PAINT) job_start(JOB_RESTORE);
    if (D_JOB == JOB_RESTORE) job_step(0);
    floor_restore();
    if (D_STATE != DOOM_IDLE) room_reload_crystal_palette();
    D_STATE = DOOM_IDLE;
    D_N = 0;
    D_FLASH = 0;
    D_FLAGS = 0;
}

void boss_doom_begin(void) BANKED {
    boss_doom_begin_len(DOOM_OMEN_TICKS);
}

void boss_doom_begin_len(u8 ticks) BANKED {
    u8 i;
    if (!procgen_current_room_is_boss) return;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_PROJECTILE && !(entities[i].flags & EF_PLAYER_PROJ))
            entity_kill(i);
    if (ticks < DOOM_OMEN_TICKS) ticks = DOOM_OMEN_TICKS;
    if (EASY) {
        u16 l = (u16)ticks + (u16)ticks * 2u / 5u;
        ticks = l > 255u ? 255u : (u8)l;
    }
    D_LEN = ticks;
    D_T = D_LEN;
    D_FLAGS = 0;
    SET_STEP(1);
    D_FLASH = 0;
    D_STATE = DOOM_OMEN;
    floor_save();
    floor_load(1, 0);
    calm_load();
    job_start(JOB_PAINT);
    job_step(JOB_CELLS);
    hud_show_word(NW_DOOM);
    sfx_play(SFX_TICK);
}

// The light goes out now; the cells come back over the next few ticks
// (boss_doom_tick keeps running the job through a short recovery).
void boss_doom_cancel(void) BANKED {
    if (D_STATE == DOOM_IDLE) { if (!D_JOB) D_N = 0; return; }
    floor_restore();
    D_FLASH = 0;
    if (D_STATE == DOOM_OMEN) {
        job_start(JOB_RESTORE);
        D_STATE = DOOM_RECOVER;
        D_T = DOOM_CANCEL_TICKS;
    }
}

void boss_doom_cancel_now(void) BANKED {
    if (D_STATE == DOOM_IDLE && !D_JOB) { D_N = 0; return; }
    finish();
}

void boss_doom_repaint(void) BANKED {
    if (D_STATE != DOOM_OMEN) return;
    SET_SAVED(0);
    floor_save();
    floor_load(D_STEP, 0);
    calm_load();
    job_start(JOB_PAINT);
    job_step(0);
}

static void flash_tick(void) {
    if (D_FLASH == 1) floor_restore();       // while the flash is still "ours"
    if (D_FLASH) --D_FLASH;
}

// A Stop or a Slow is holding the boss this update: only the white flash
// runs on, or the arena stays blank for as long as the boss is held (#1720).
void boss_doom_held(void) BANKED {
    if (procgen_current_room_is_boss && D_STATE == DOOM_RECOVER) flash_tick();
}

u8 boss_doom_tick(void) BANKED {
    u8 third;
    if (D_STATE == DOOM_IDLE) return DOOM_IDLE;
    if (D_JOB) job_step(JOB_CELLS);
    if (D_STATE == DOOM_RECOVER) {
        flash_tick();
        if (!--D_T) finish();
        return D_STATE;
    }
    floor_check();
    // The next step of the breath, or a room draw took the slot.
    if (!((u8)(D_LEN - D_T) & 7) || palette_bg_shadow[SAFE_PAL][3] != CALM_TOP)
        calm_load();
    third = (u8)(D_LEN / 3);
    // Three steps toward amber, a tick on each: the skull count-down.
    if (D_T == (u8)(third * 2) || D_T == third) {
        SET_STEP(D_STEP + 1);
        floor_load(D_STEP, 0);
        sfx_play(SFX_TICK);
    } else {
        if (!((u8)(D_LEN - D_T) & 3)) floor_load(D_STEP, 0);   // the throb
        if (D_T < third && !(D_T & 7))
            sfx_play(SFX_TICK);         // the last third ticks faster
    }
    if (--D_T) return DOOM_OMEN;
    // The strike.
    {
        u8 safe = boss_doom_hero_safe();
        job_start(JOB_RESTORE);          // over the recovery's first ticks
        D_FLASH = DOOM_FLASH_TICKS;
        floor_load(0, 1);
        room_shake(3, 20);
        D_STATE = DOOM_RECOVER;
        D_T = DOOM_RECOVER_TICKS;
        if (safe) return DOOM_SPARED;
        strike();
        return DOOM_STRUCK;
    }
}
