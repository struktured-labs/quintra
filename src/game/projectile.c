#pragma bank 3
#include <gb/gb.h>
#include <stddef.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/boss_projectile.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/prism_toggle.h"
#include "game/sun_lattice.h"
#include "game/room.h"
#include "game/magic.h"
#include "render/enemy_shot_art.h"
#include "render/tiles.h"
#include "content.h"

// Element bitmask stamped onto the next player shot (1=Fire 2=Ice 4=Lit
// 8=Shadow 16=Poison). Set by the fire code per class/weapon; combat
// doubles damage when it matches the target's weakness.
u8 g_shot_element;
u8 g_player_ricochet;
u8 g_player_attack_traits;

// Keep the reversal out of projectile_update(). SDCC otherwise expands that
// dense per-shot function's stack frame from 16 to 25 bytes and spills
// registers throughout the hostile-bullet hot path, even though hostile shots
// can never ricochet.
static void projectile_ricochet(entity_t *e, i16 px, i16 py) {
    e->x = (ppos_t)(e->x - e->vx);
    e->y = (ppos_t)(e->y - e->vy);
    e->vx = (i8)-e->vx;
    e->vy = (i8)-e->vy;
    // Preserve an independent Convergence chord tag if this rebound came
    // from the A+B volley; only the one-use wall charge is consumed.
    e->ai_data[3] &= (u8)~PROJ_FLAG_RICOCHET;
    fx_spawn(SPR_FX_IMPACT, 0x06, px, py, 8);
    sfx_play(SFX_HIT);
}

u8 g_fang_claw;

// #214: Sauran's Tail Spike is the tank's short, wide sweep, not the same
// 48px poke as Vespine's Stinger. The authored centre spike is joined by
// one spike on each neighbouring diagonal at half damage (rounded up), all
// with the spike's short reach. Uses the existing spike art.
// Called after every A shot; only Sauran's own Tail Spike fans (and
// Corvin's full-health feather hardens, #214 gap 7).
static void fan_trim(u8 shot) {
    if (shot != 0xFF)
        entities[shot].state_timer = (u8)(((u16)entities[shot].state_timer
                                           * 181u + 128u) >> 8);
}

void projectile_tail_fan(u8 shot, u8 dir, u8 dmg) BANKED {
    u8 half, d;
    // #214 gap 7: Wolfkin's full-health reward is the sword beam; the
    // glass cannon's is a harder feather (+1) while his hearts are whole.
    // Lives here, not in room.c, because bank 1 is full. Revert: delete.
    if (shot != 0xFF && player.class_id == 2 && player.hp == player.hp_max)
        entities[shot].damage++;
    if (shot == 0xFF || player.class_id != 1
        || player.starter_weapon != classes[1].starter_weapon) return;
    half = (u8)((u8)(dmg + 1) >> 1);
    // #811: a diagonal spike moves 4 px on both axes, so it outruns a
    // straight one by sqrt 2. Odd dir8 indices are the diagonals: scale
    // their life by 181/256 (~1/sqrt 2) so the fan ends on one 48 px arc.
    if (dir & 1) fan_trim(shot);
    d = (u8)((dir + 1) & 7);
    shot = projectile_spawn_player(dir8_dx[d], dir8_dy[d], half, PROJ_SPIKE);
    if (d & 1) fan_trim(shot);
    d = (u8)((dir + 7) & 7);
    shot = projectile_spawn_player(dir8_dx[d], dir8_dy[d], half, PROJ_SPIKE);
    if (d & 1) fan_trim(shot);
}

u8 projectile_spawn_player(i8 dx, i8 dy, u8 damage, u8 kind) BANKED {
    u8 idx;
    entity_t *e;
    u8 speed, ttl, pierce;
    if (dx == 0 && dy == 0) return 0xFF;

    // Kind shapes the projectile's physics:
    switch (kind) {
        case PROJ_SPIKE:      // melee arc: a short, physical forward stroke
            // Wolfkin is the dedicated melee champion: its claw occupies only
            // adjacent body space. Other spike weapons retain a short lunge.
            // Wolfkin's form is now a contact weapon rather than a tiny
            // sword-shaped shot. Its blade starts at the weapon edge then
            // advances three pixels per frame for eighteen frames: enough reach to
            // strike across a deliberate lane, never enough to read as a
            // ranged bullet. The broad/slash versus narrow/stab choice is
            // shaped by room.c's input handling, not by projectile distance.
            // Fang Claw (A, melee-only): a slow 6-frame arc held at arm
            // length, about 10 px past his body; three bodies per swing.
            // Max/Oath/Convergence spike lanes keep the old thrust.
            if (player.class_id == 0
                && player.starter_weapon == classes[0].starter_weapon) {
                if (g_fang_claw) { speed = 1; ttl = 6; pierce = 3; }
                else { speed = 3; ttl = 18; pierce = 2; }
            }
            else { speed = 4; ttl = 12; pierce = 1; }
            break;
        case PROJ_SHURIKEN:   // pierces 2 enemies
            speed = 3; ttl = 60; pierce = 2; break;
        case PROJ_FLAIL:      // broad physical sweep: mid-range, three targets
            speed = 3; ttl = 17; pierce = 3; break;
        case PROJ_SPEAR:      // narrow, committed long-reach physical thrust
            speed = 4; ttl = 22; pierce = 1; break;
        case PROJ_BUBBLE:     // slow drifting, pierces across one full room
            // 120 ticks kept ~17 rapid-fire bubbles resident and starved the
            // 32-entity pool of Tidal Wave/enemy slots. 80 ticks still travels
            // 160px—the full viewport—without pathological saturation.
            speed = 2; ttl = 80; pierce = 2; break;
        default:              // bullet/bolt baseline
            speed = 3; ttl = 75; pierce = 1; break;
    }

    idx = entity_spawn(ENT_PROJECTILE);
    if (idx == 0xFF) return 0xFF;
    e = &entities[idx];
    e->flags      |= EF_PLAYER_PROJ;
    e->x           = FIX8((i16)player.x + 2);
    e->y           = FIX8((i16)player.y + 2);
    // Wolfkin's sword starts at the visible weapon edge, not in the middle of
    // its fist and not beyond a dead 24px gap. An 8px lead plus eighteen
    // three-pixel thrust beats gives Wolfkin a compact 64px steel lane that
    // can strike both an adjacent body and a retreating target.
    // turning the basic stab into a traveling projectile. Tail Spike and
    // Stinger keep their established projectile origin/range; they share
    // physical arc rendering without silently changing their seeded combat
    // geometry or wall-clearance behaviour.
    if (player.class_id == 0 && kind == PROJ_SPIKE
        && player.starter_weapon == classes[0].starter_weapon) {
        // The claw starts 2 px further out so its tile sample still
        // reaches a wall face one row beyond his own edge.
        u8 lead = g_fang_claw ? 10 : 8;
        e->x = (ppos_t)(e->x + (i16)dx * lead);
        e->y = (ppos_t)(e->y + (i16)dy * lead);
    }
    e->vx          = (i8)((i16)dx * speed);
    e->vy          = (i8)((i16)dy * speed);
    e->sprite_tile = (kind == PROJ_SPEAR) ? SPR_FX_SPEAR
        : (kind == PROJ_SPIKE || kind == PROJ_FLAIL) ? SPR_FX_SWING
        : SPR_BULLET;
    e->palette     = 2;
    e->hp          = pierce;
    e->state_timer = ttl;
    // The Wolfkin blade art occupies its full 8x8 tile. Match the contact
    // box to that visible edge so a diagonal Fang Stab does not appear to
    // touch a small enemy while missing by the old one-pixel square gap.
    // Other projectiles retain their established 7x7 collision geometry.
    e->hitbox      = (player.class_id == 0 && kind == PROJ_SPIKE
        && player.starter_weapon == classes[0].starter_weapon)
        ? (g_fang_claw ? 0xAA : 0x88) : 0x77;
    e->damage      = damage;
    e->ai_data[0]  = 0;              // anim phase
    e->ai_data[1]  = g_shot_element; // element for weakness bonus
    e->ai_data[2]  = (kind == PROJ_SPIKE || kind == PROJ_FLAIL
        || kind == PROJ_SPEAR) ? 1 : 0;
    // Ricochet Rune marks each newly created primary/signature attack with
    // one stone rebound. The marker lives on the projectile, so buying the
    // relic changes all five champions and alternate weapons naturally.
    e->ai_data[3] = g_player_ricochet ? PROJ_FLAG_RICOCHET : 0;
    if (g_player_attack_traits & ATTACK_TRAIT_SPLASH)
        e->ai_data[3] |= PROJ_FLAG_SPLASH;
    projectile_apply_attack_traits(e);
    // A long-lived physical arc used to re-hit one overlapping body on the
    // next collision sweep, so Fang's nominal two-target cleave silently
    // became two full hits on the same enemy. Remember its last body slot;
    // combat still lets the stroke continue into a distinct second target.
    if (player.class_id == 0 && kind == PROJ_SPIKE
        && player.starter_weapon == classes[0].starter_weapon) {
        e->ai_data[5] = 0xFF;
        e->ai_data[6] = PROJ_AUX_WOLFKIN_FANG;
        /* Assign, do not OR: a recycled slot must not keep dir/slash bits. */
        e->ai_data[7] = PROJ_FANG_TRAVEL;
    }
    // The shape belongs to the weapon, not the hero (#508).
    e->ai_data[4] = (kind == PROJ_SHURIKEN) ? PROJ_VIS_HSHOT_STAR
        : (kind == PROJ_BUBBLE) ? PROJ_VIS_HSHOT_BUBBLE : 0;
    // Every spike strike (Wolfkin's blade, Sauran's Tail Spike, Vespine's
    // Stinger) and the spear point their up-right art along the aim (#508):
    // the Tail Spike and Stinger used to point up-right whichever way they
    // flew.
    if (kind == PROJ_SPIKE || kind == PROJ_SPEAR) {
        if (dx < 0) e->ai_data[4] |= PROJ_VIS_FLIP_X;
        if (dy > 0) e->ai_data[4] |= PROJ_VIS_FLIP_Y;
    }
    // physical arc: no shimmer
    fx_spawn(SPR_FX_MUZZLE, 2, (i16)player.x + 2, (i16)player.y + 2, 6);
    if (kind == PROJ_FLAIL || kind == PROJ_SPEAR || kind == PROJ_SPIKE)
        sfx_play_weapon(kind);
    else sfx_play(SFX_FIRE);
    return idx;
}

// One shimmer frame for an ordinary player shot. A hero shape (#508) draws
// from VRAM bank 1 while it is loaded; a Basilisk room (or one arriving
// mid-flight) gets the shared bullet, and the bank bit follows the tile
// every frame. Locals and one store per field: SDCC spilled each field
// pointer to the stack when this was written inline.
static void projectile_player_frame(entity_t *e) {
    u8 ph = (u8)(e->ai_data[0] + 1);
    u8 vis = e->ai_data[4];
    u8 pal = (u8)(e->palette & (u8)~0x08u);
    u8 t = (ph & 0x02) ? SPR_BULLET_B : SPR_BULLET;
    e->ai_data[0] = ph;
    if ((vis & (PROJ_VIS_HSHOT_STAR | PROJ_VIS_HSHOT_BUBBLE)) && HSHOT_ON()) {
        t = (u8)(((vis & PROJ_VIS_HSHOT_STAR) ? HSHOT_STAR : HSHOT_BUBBLE)
            + ((ph >> 1) & 1u));
        pal |= 0x08u;
    }
    e->sprite_tile = t;
    e->palette = pal;
}

// Keep relic-only pointer work out of the dense hostile-bullet stack frame.
// SDCC eagerly materializes struct offsets used later in a function, even
// across a player-only branch; isolating this cold path preserves the shipped
// twelve-shot update cost while ordinary player shots still animate locally.
static u8 projectile_update_player(entity_t *e, u8 idx) {
    if (e->ai_data[6] == PROJ_AUX_SPLASH
        || (e->ai_data[3] & PROJ_FLAG_FRACTAL)) {
        projectile_update_relic(e);
        if (!(e->flags & EF_ACTIVE)) return 0;
    }
    if (e->ai_data[6] == PROJ_AUX_BOOMERANG) {
        projectile_update_boomerang(e, idx);
        if (!(e->flags & EF_ACTIVE)) return 0;
    }

    // Ordinary player bullets shimmer; melee arcs and beams stay solid.
    // Spells animate their own art (magic.c). Sword beams keep their
    // bank-1 tile; a missed physical flag used to retile them as SPR_BULLET
    // and draw blank/garbage VRAM (#211).
    if (e->ai_data[2] == 0 && !(e->ai_data[3] & PROJ_FLAG_BEAM)
        && e->ai_data[6] != PROJ_AUX_SWORD_BEAM
        && e->ai_data[6] != PROJ_AUX_SWORD_PU
        && !MAGIC_IS_SHOT(e)) {
        projectile_player_frame(e);
    }
    return 1;
}

// Bank 16. Bank 3 cannot hold this beside the shot scan and the 256-byte floor.
void projectile_update_hostile(entity_t *e, u8 idx) BANKED;

// #1166: the common player shot in SM83. SDCC spent ~4.3k clocks a shot
// a frame on the i16 move and the open-floor test below (the stage-4
// arena's long passes are the hero's own shots).
typedef char pshot_layout[(offsetof(entity_t, x) == 3
    && offsetof(entity_t, y) == 7 && offsetof(entity_t, vx) == 10
    && offsetof(entity_t, vy) == 11 && offsetof(entity_t, ai_data) == 17
    && sizeof(ppos_t) == 2 && BGT_WALL == 2 && BGT_FLOOR3 == 20
    && PROJ_AUX_BOOMERANG == 0xF4 && PROJ_FLAG_RICOCHET == 0x02
    && ROOM_W == 20 && ROOM_VIEW_W_PX == 160 && ROOM_VIEW_H_PX == 136)
    ? 1 : -1];

// e->x += e->vx; e->y += e->vy (sign-extended, as the i16 C sums).
static void pshot_move(entity_t *e) __naked {
    (void)e;
    __asm
        ld  hl, #10
        add hl, de
        ld  a, (hl+)
        ld  b, a                ; vx
        ld  c, (hl)             ; vy
        ld  hl, #3
        add hl, de
        ld  a, b
        add a, (hl)
        ld  (hl+), a
        ld  a, #0
        adc a, (hl)
        bit 7, b
        jr  z, 32001$
        dec a
    32001$:
        ld  (hl), a
        ld  hl, #7
        add hl, de
        ld  a, c
        add a, (hl)
        ld  (hl+), a
        ld  a, #0
        adc a, (hl)
        bit 7, c
        jr  z, 32002$
        dec a
    32002$:
        ld  (hl), a
        ret
    __endasm;
}

// The inert-tile head of the tile test in projectile_update_one, on the
// byte grid (x and y in 0..251). The C below ends in the same 8 px edge
// despawn for every tile but the ones it acts on, so a shot that is not a
// boomerang or a ricochet, over any other tile, needs only that despawn.
// The acted-on tiles: BGT_WALL 2, PILLAR 21, CRYSTAL 22, WALL_CRACK 24,
// SPIKES 31, POT 32, SWITCH 33, TREE 39, WALL_BOMB 71, NOTE_0..NOTE_LIT_4
// 111..120. The tile is the C's: the raw tilemap byte on the 20x17 grid,
// and room_tile_at_px's open floor past column 19 of a Colossus arena
// (rows 1..15, columns below 27, at most 136 px tall). 0 = alive, 1 = kill
// at the edge, 2 = anything else, which the C below runs whole.
typedef char pshot_tiles[(BGT_PILLAR == 21 && BGT_CRYSTAL == 22
    && BGT_WALL_CRACK == 24 && BGT_SPIKES == 31 && BGT_POT == 32
    && BGT_SWITCH == 33 && BGT_TREE == 39 && BGT_WALL_BOMB == 71
    && BGT_NOTE_0 == 111 && BGT_NOTE_LIT_4 == 120 && BGT_FLOOR == 1
    && ROOM_COLOSSUS_W_TILES == 28) ? 1 : -1];

static u8 pshot_probe(entity_t *e) __naked {
    (void)e;
    __asm
        ld  hl, #4
        add hl, de
        ld  a, (hl-)            ; x high
        or  a, a
        jp  nz, 32092$
        ld  a, (hl)
        cp  a, #252
        jp  nc, 32092$
        ld  b, a                ; b = px
        ld  hl, #8
        add hl, de
        ld  a, (hl-)            ; y high
        or  a, a
        jp  nz, 32092$
        ld  a, (hl)
        cp  a, #252
        jp  nc, 32092$
        ld  c, a                ; c = py
        ld  a, (_room_world_height)
        dec a
        ld  h, a                ; rh - 1
        ld  a, c
        add a, #4               ; sy = py + 4, at most rh - 1
        cp  a, h
        jr  c, 32011$
        ld  a, h
    32011$:
        cp  a, #136
        jp  nc, 32092$
        srl a
        srl a
        srl a
        ld  l, a                ; l = ty (< 17)
        ld  a, (_room_world_width)
        dec a
        ld  h, a                ; rw - 1
        ld  a, b
        add a, #4               ; sx = px + 4, at most rw - 1
        cp  a, h
        jr  c, 32010$
        ld  a, h
    32010$:
        srl a
        srl a
        srl a                   ; a = tx
        cp  a, #20
        jr  nc, 32020$          ; past column 19
        push de
        ld  e, a                ; e = tx
        ld  a, l
        ld  d, a
        add a, a
        add a, a
        add a, d                ; 5 ty (< 85)
        ld  l, a
        ld  h, #0
        add hl, hl
        add hl, hl              ; 20 ty
        ld  d, #0
        add hl, de              ; + tx
        ld  de, #_room_tilemap
        add hl, de
        ld  a, (hl)             ; t, raw as the C reads it
        pop de
        cp  a, #2
        jr  z, 32092$
        cp  a, #21
        jr  c, 32030$           ; 0..20 but the wall
        cp  a, #23
        jr  c, 32092$           ; pillar, crystal
        cp  a, #24
        jr  z, 32092$           ; cracked wall
        cp  a, #31
        jr  c, 32030$
        cp  a, #34
        jr  c, 32092$           ; spikes, pot, switch
        cp  a, #39
        jr  z, 32092$           ; tree
        cp  a, #71
        jr  z, 32092$           ; bomb wall
        cp  a, #111
        jr  c, 32030$
        cp  a, #121
        jr  c, 32092$           ; note plates
        jr  32030$
    32020$:                     ; a = tx >= 20, l = ty
        cp  a, #27
        jr  nc, 32092$
        ld  a, l
        dec a
        cp  a, #15
        jr  nc, 32092$          ; row 0 or 16
        ld  a, (_room_world_height)
        cp  a, #137
        jr  nc, 32092$          ; taller than 136
        ld  a, (_room_world_width)
        cp  a, #161
        jr  c, 32092$           ; not wider than 160
    32030$:                     ; an inert tile
        ld  hl, #23
        add hl, de
        ld  a, (hl)             ; ai_data[6]
        cp  a, #0xF4
        jr  z, 32092$           ; a boomerang
        ld  hl, #20
        add hl, de
        bit 1, (hl)             ; ai_data[3] & PROJ_FLAG_RICOCHET
        jr  nz, 32092$
        ld  a, b                ; px < 8 || px > rw - 8
        cp  a, #8
        jr  c, 32091$
        ld  a, (_room_world_width)
        sub a, #8
        jr  c, 32091$
        cp  a, b
        jr  c, 32091$
        ld  a, c                ; py < 8 || py > rh - 8
        cp  a, #8
        jr  c, 32091$
        ld  a, (_room_world_height)
        sub a, #8
        jr  c, 32091$
        cp  a, c
        jr  c, 32091$
        xor a, a
        ret
    32091$:
        ld  a, #1
        ret
    32092$:
        ld  a, #2
        ret
    __endasm;
}

void projectile_update_one(entity_t *e, u8 idx) {
    // Cache flags for the dense bullet path. SDCC otherwise reloads this
    // struct byte for each material check below; twelve simultaneous hostile
    // shots are enough for those redundant reads to cost a video frame.
    u8 flags = e->flags;
    if (flags & EF_BOSS_PROJECTILE) {
        boss_projectile_update(e, idx);
        return;
    }
    if ((flags & EF_PLAYER_PROJ) && e->ai_data[6] >= PROJ_AUX_HOOKSHOT) {
        if (e->ai_data[6] == PROJ_AUX_HOOKSHOT) projectile_update_hookshot(e,idx);
        // The Mirror tool turned a 16x16 odd shot: it has no player-owned
        // mover, so the reflection shatters it.
        else if (e->ai_data[6] == PROJ_AUX_ODD_SHOT) entity_kill(idx);
        else secondary_heavy_update(e,idx);
        return;
    }
    // #1166: a stab segment its lead already updated this pass
    // (wolfkin_sword.c stab_group): its turn is done.
    if ((flags & EF_PLAYER_PROJ) && e->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
        && (e->ai_data[7] & SWORD_GROUPED)) {
        e->ai_data[7] &= (u8)~SWORD_GROUPED;
        return;
    }
    if (e->state_timer == 0) { entity_kill(idx); return; }
    e->state_timer--;
    if ((flags & EF_PLAYER_PROJ) && PROJ_IS_WOLFKIN_BLADE(e)) {
        /* Parented longsword: re-anchor without a traveling wall despawn.
         * Crystal / pot / vane touches live in wolfkin_sword_update.
         * Will wave / Howl / Moonfang spikes keep the FANG aux but are
         * marked PROJ_FANG_TRAVEL so they keep moving and keep their art. */
        wolfkin_sword_update(e);
        return;
    }

    if (!(flags & EF_PLAYER_PROJ)) {
        projectile_update_hostile(e, idx);
        return;
    }

    pshot_move(e);   // e->x += e->vx; e->y += e->vy

    // Area bursts are born during combat resolution, after this updater has
    // already passed. Arm them here on the following frame so their collision
    // sweep never depends on the parent's current table index.
    // Hostile shots returned above; this tail is player fire only.
    if (!projectile_update_player(e, idx)) return;

    {
        // #1166: an inert tile on the byte grid ends here (pshot_probe).
        u8 r = pshot_probe(e);
        if (r == 0) return;
        if (r == 1) { entity_kill(idx); return; }
    }
    {
        i16 px = FIX8_TO_INT(e->x);
        i16 py = FIX8_TO_INT(e->y);
        // Sample the tile FIRST (clamped into bounds) so a shot that reaches
        // a north/west border tile still triggers the crack — the old order
        // despawned on the OOB guard before ever testing the wall, making
        // ~half of all cracked walls unshootable.
        i16 sx = px + 4, sy = py + 4;
        u8 t;
        // Player fire samples the border before despawning so a shot that
        // reaches a north/west cracked wall can still open it.
        if (sx < 0) sx = 0;
        else if (sx > (i16)(room_world_width - 1))
            sx = room_world_width - 1;
        if (sy < 0) sy = 0;
        else if (sy > (i16)(room_world_height - 1))
            sy = room_world_height - 1;
        // sx/sy are clamped to the room above, so this is exactly the
        // in-bounds branch of room_tile_at_px().  Keep the hot projectile
        // path in this bank instead of paying a banked helper call for every
        // hostile bullet every frame.
        // A one-screen room guarantees every clamped sample belongs to the
        // compact tilemap. Avoid two signed 16-bit comparisons per hostile
        // bullet; wide courts retain the exact streamed-coordinate test.
        t = (room_world_width == ROOM_VIEW_W_PX
                || (sx < ROOM_VIEW_W_PX && sy < ROOM_VIEW_H_PX))
            ? room_tilemap[(u8)(sy >> 3)][(u8)(sx >> 3)]
            : room_tile_at_px(sx, sy);

        // Open floor skips the solid, crack, crystal, and pot tails. The
        // edge despawn below still runs. Boomerangs and ricochets keep the
        // full tail because they react to the border itself.
        if (t <= BGT_FLOOR3 && t != BGT_WALL
            && e->ai_data[6] != PROJ_AUX_BOOMERANG
            && !(e->ai_data[3] & PROJ_FLAG_RICOCHET)) {
            if (px < 8 || px > (i16)(room_world_width - 8)
                || py < 8 || py > (i16)(room_world_height - 8)) {
                entity_kill(idx);
            }
            return;
        }
        if (e->ai_data[6] == PROJ_AUX_BOOMERANG) {
                // Interior obstacles (pillars, pots, crystals, trees, cracks)
                // no longer bounce the disk. True room walls and the court
                // bounds still turn it around so the return stays sane.
                if (!e->state) {
                    u8 at_wall = (u8)(t == BGT_WALL || px < 8
                        || px > (i16)(room_world_width - 8)
                        || py < 8 || py > (i16)(room_world_height - 8));
                    if (at_wall || t == BGT_PILLAR || t == BGT_CRYSTAL)
                        prism_shot_tile(t, (u8)(sx >> 3), (u8)(sy >> 3));
                    if (at_wall) {
                        e->x = (ppos_t)(e->x - e->vx);
                        e->y = (ppos_t)(e->y - e->vy);
                        e->state = 1;
                    }
                }
                return;
            }
            // Note plates: Aether Lattice switches (lightning throws them).
            if ((t == BGT_TREE || t == BGT_SPIKES || t == BGT_SWITCH
                 || (u8)(t - BGT_NOTE_0) <= (u8)(BGT_NOTE_LIT_4 - BGT_NOTE_0))
                && room_elemental_tile((u8)(sx >> 3), (u8)(sy >> 3),
                    e->ai_data[1])) {
                fx_spawn(SPR_FX_IMPACT, 6, px, py, 10);
                entity_kill(idx);
                return;
            }
            if (t == BGT_WALL
                && puzzle_try_hidden_shot((u8)(sx >> 3), (u8)(sy >> 3))) {
                fx_spawn(SPR_FX_IMPACT, 2, px, py, 10);
                entity_kill(idx);
                return;
            }
            // Any player strike turns a Sun Lattice Helio Vane.
            if (t == BGT_PILLAR && room_puzzle_kind == PUZZLE_SUN_LATTICE
                && sun_lattice_strike((u8)(sx >> 3), (u8)(sy >> 3))) {
                fx_spawn(SPR_FX_IMPACT, 2, px, py, 8);
                entity_kill(idx);
                return;
            }
            if (t == BGT_WALL_CRACK) {
                room_open_secret((u8)(sx >> 3), (u8)(sy >> 3));
                fx_spawn(SPR_FX_IMPACT, 2, px, py, 8);
                entity_kill(idx);
                return;
            }
            // Crystals shatter under PLAYER fire (mana nodes); they still
            // block enemy shots, so they double as destructible cover.
            if (t == BGT_CRYSTAL) {
                // A Prism Toggle orb flips the chamber instead of shattering.
                prism_shot_tile(BGT_CRYSTAL, (u8)(sx >> 3), (u8)(sy >> 3));
                room_break_crystal((u8)(sx >> 3), (u8)(sy >> 3));
                fx_spawn(SPR_FX_IMPACT, 2, px, py, 8);
                entity_kill(idx);
                return;
            }
            if (t == BGT_POT) {
                room_break_pot((u8)(sx >> 3), (u8)(sy >> 3));
                fx_spawn(SPR_FX_IMPACT, 2, px, py, 8);
                entity_kill(idx);
                return;
            }
            // Keep the relic branch inside the existing player-projectile
            // split. Hostile bullet-hell shots are the dense hot path and
            // must not pay another ownership test every frame.
            if ((e->ai_data[3] & PROJ_FLAG_RICOCHET)
                && (t == BGT_WALL || t == BGT_WALL_BOMB || t == BGT_PILLAR)) {
                // Back out before reversing both axes: a clean one-use
                // pinball return without trapping a diagonal scrape.
                projectile_ricochet(e, px, py);
                return;
            }
        if (t == BGT_WALL || t == BGT_PILLAR || t == BGT_TREE || t == BGT_CRYSTAL
            || t == BGT_WALL_CRACK || t == BGT_WALL_BOMB || t == BGT_POT) {
            fx_spawn(SPR_FX_IMPACT, 2, px, py, 4);
            entity_kill(idx);
            return;
        }
        // Off-screen / past the room edge: despawn
        if ((flags & EF_PLAYER_PROJ)
            && (px < 8 || px > (i16)(room_world_width - 8)
                || py < 8 || py > (i16)(room_world_height - 8))) {
            entity_kill(idx);
            return;
        }
    }
}
