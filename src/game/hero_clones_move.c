#pragma bank 57
// Hero Clones (#1743): their per-frame tick, walk and shots (hero_clones.h).
#include <gb/gb.h>
#include "content.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/hero_clones.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/status.h"
#include "game/wolfkin_sword.h"
#include "render/tiles.h"

// One shot along dir at half the hero's own damage. It is a power-up copy
// (PROJ_FLAG_PU_COPY), like a Wingmate's: a Colossus's guard, wards and armour
// and the two-copies-a-volley boss cap all apply. No splash, muzzle flash or
// sound: up to five fire at once.
void hero_clones_fire(u8 i, u8 dir) BANKED {
    const item_def_t *w =
        &items[player.starter_weapon < N_ITEMS ? player.starter_weapon : 0];
    u8 kind = w->p2, idx, dmg, v;
    i8 dx = dir8_dx[dir], dy = dir8_dy[dir];
    entity_t *e;
    dmg = (u8)(w->p1 + (STATUS_PLAYER_ATK_MODIFIED()
        ? status_player_effective_stat(QSTATUS_STAT_ATK) : player.atk));
    dmg = (u8)((dmg + 1) >> 1);
    if (!dmg) dmg = 1;
    if (player.class_id == 0 && kind == PROJ_SPIKE) {
        idx = wolfkin_beam_spawn((i16)hero_clones_x[i] + 4,
            (i16)hero_clones_y[i] + 4, dir, dmg, HERO_CLONES_LIFE_STEEL,
            PROJ_AUX_SWORD_PU);
        if (idx != 0xFF)
            entities[idx].ai_data[3] = PROJ_FLAG_CONVERGENCE | PROJ_FLAG_PU_COPY;
        return;
    }
    idx = entity_spawn(ENT_PROJECTILE);
    if (idx == 0xFF) return;
    e = &entities[idx];
    e->flags |= EF_PLAYER_PROJ;
    e->x = FIX8((i16)hero_clones_x[i] + 4);
    e->y = FIX8((i16)hero_clones_y[i] + 4);
    e->vx = (i8)(dx > 0 ? 3 : dx < 0 ? -3 : 0);
    e->vy = (i8)(dy > 0 ? 3 : dy < 0 ? -3 : 0);
    e->palette = 2;
    e->hp = 1;
    e->hitbox = 0x77;
    e->damage = dmg;
    e->ai_data[1] = g_shot_element;
    e->ai_data[3] = PROJ_FLAG_CONVERGENCE | PROJ_FLAG_PU_COPY;
    e->sprite_tile = SPR_BULLET;
    e->state_timer = HERO_CLONES_LIFE;
    if (kind == PROJ_SPIKE || kind == PROJ_SPEAR || kind == PROJ_FLAIL) {
        // Steel: its own art, pointed along the aim, and a shorter lunge.
        e->sprite_tile = kind == PROJ_SPEAR ? SPR_FX_SPEAR : SPR_FX_SWING;
        e->ai_data[2] = 1;
        e->state_timer = HERO_CLONES_LIFE_STEEL;
        v = 0;
        if (kind != PROJ_FLAIL) {
            if (dx < 0) v = PROJ_VIS_FLIP_X;
            if (dy > 0) v |= PROJ_VIS_FLIP_Y;
        }
    } else v = kind == PROJ_SHURIKEN ? PROJ_VIS_HSHOT_STAR
        : kind == PROJ_BUBBLE ? PROJ_VIS_HSHOT_BUBBLE : 0;
    e->ai_data[4] = v;
}

u8 hero_clones_steel(void) BANKED {
    u8 kind = items[player.starter_weapon < N_ITEMS ? player.starter_weapon : 0].p2;
    return kind == PROJ_SPIKE || kind == PROJ_SPEAR || kind == PROJ_FLAIL;
}

static u8 step(u8 i, i8 dx, i8 dy) {
    i16 x = (i16)hero_clones_x[i] + dx;
    i16 y = (i16)hero_clones_y[i] + dy;
    if (!room_player_position_clear(x, y)) return 0;
    hero_clones_x[i] = (u8)x;
    hero_clones_y[i] = (u8)y;
    return 1;
}

#define STEP(d) ((i8)((d) + (d) + (d)))

u8 hero_clones_tick(void) BANKED {
    static u8 turn;
    u8 i, t = ++hero_clones_clock;
    if (hero_clones_room != magic_room_serial) return 0;
    if (hero_clones_art < HERO_CLONES_ART_TILES) hero_clones_art_step();
    if (!(t & 1) && (i = (u8)((t & 15) >> 1)) < hero_clones_n) hero_clones_think(i);
    // A third of them step each frame, three pixels at a time: one or two
    // wall probes a frame, ~3.6k clocks each.
    if (++turn >= 3) turn = 0;
    for (i = turn; i < hero_clones_n; i += 3) {
        u8 d = hero_clones_dir[i];
        i8 dx, dy;
        if (hero_clones_cool[i]) hero_clones_cool[i]--;
        if (d & HERO_CLONES_STAND) continue;
        dx = STEP(dir8_dx[d]);
        dy = STEP(dir8_dy[d]);
        // A wall is slid along on one axis or the other, then turned from.
        if (step(i, dx, dy)) continue;
        if (t & 1) dx = 0; else dy = 0;
        if (!(d & 1) || !step(i, dx, dy))
            { hero_clones_dir[i] = (u8)((d + 3) & 7); ++hero_clones_skip[i]; }
    }
    return 1;
}
