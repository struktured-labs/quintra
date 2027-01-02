#pragma bank 15
#include <stddef.h>
#include "game/boss_projectile.h"
#include "game/boss_pace.h"
#include "game/run_state.h"
#include "game/hexa_boss.h"
#include "game/projectile.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"
#include "render/large_boss.h"
#include "audio/sfx.h"

static const i8 sine[32] = {
    0,3,6,9,11,13,15,16,16,16,15,13,11,9,6,3,
    0,-3,-6,-9,-11,-13,-15,-16,-16,-16,-15,-13,-11,-9,-6,-3
};
// The same, at BOSS_SHOT_PACE (#1997): a shot's step each pass. The wave's
// offsets still use sine.
static const i8 bp_pace[32] = {
    BOSS_PACED(0),BOSS_PACED(3),BOSS_PACED(6),BOSS_PACED(9),BOSS_PACED(11),BOSS_PACED(13),BOSS_PACED(15),BOSS_PACED(16),BOSS_PACED(16),BOSS_PACED(16),BOSS_PACED(15),BOSS_PACED(13),BOSS_PACED(11),BOSS_PACED(9),BOSS_PACED(6),BOSS_PACED(3),
    0,-BOSS_PACED(3),-BOSS_PACED(6),-BOSS_PACED(9),-BOSS_PACED(11),-BOSS_PACED(13),-BOSS_PACED(15),-BOSS_PACED(16),-BOSS_PACED(16),-BOSS_PACED(16),-BOSS_PACED(15),-BOSS_PACED(13),-BOSS_PACED(11),-BOSS_PACED(9),-BOSS_PACED(6),-BOSS_PACED(3)
};
static const i8 bp_golem[32] = {
    BOSS_GOLEM_PACED(0),BOSS_GOLEM_PACED(3),BOSS_GOLEM_PACED(6),BOSS_GOLEM_PACED(9),BOSS_GOLEM_PACED(11),BOSS_GOLEM_PACED(13),BOSS_GOLEM_PACED(15),BOSS_GOLEM_PACED(16),BOSS_GOLEM_PACED(16),BOSS_GOLEM_PACED(16),BOSS_GOLEM_PACED(15),BOSS_GOLEM_PACED(13),BOSS_GOLEM_PACED(11),BOSS_GOLEM_PACED(9),BOSS_GOLEM_PACED(6),BOSS_GOLEM_PACED(3),
    0,-BOSS_GOLEM_PACED(3),-BOSS_GOLEM_PACED(6),-BOSS_GOLEM_PACED(9),-BOSS_GOLEM_PACED(11),-BOSS_GOLEM_PACED(13),-BOSS_GOLEM_PACED(15),-BOSS_GOLEM_PACED(16),-BOSS_GOLEM_PACED(16),-BOSS_GOLEM_PACED(16),-BOSS_GOLEM_PACED(15),-BOSS_GOLEM_PACED(13),-BOSS_GOLEM_PACED(11),-BOSS_GOLEM_PACED(9),-BOSS_GOLEM_PACED(6),-BOSS_GOLEM_PACED(3)
};
/* floor(sine[angle] * radius / 16), preserving signed shift rounding. */
static const i8 spiral_offset[25][32] = {
    {0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0},
    {0,0,0,0,0,0,0,1,1,1,0,0,0,0,0,0,0,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1},
    {0,0,0,1,1,1,1,2,2,2,1,1,1,1,0,0,0,-1,-1,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-1,-1},
    {0,0,1,1,2,2,2,3,3,3,2,2,2,1,1,0,0,-1,-2,-2,-3,-3,-3,-3,-3,-3,-3,-3,-3,-2,-2,-1},
    {0,0,1,2,2,3,3,4,4,4,3,3,2,2,1,0,0,-1,-2,-3,-3,-4,-4,-4,-4,-4,-4,-4,-3,-3,-2,-1},
    {0,0,1,2,3,4,4,5,5,5,4,4,3,2,1,0,0,-1,-2,-3,-4,-5,-5,-5,-5,-5,-5,-5,-4,-3,-2,-1},
    {0,1,2,3,4,4,5,6,6,6,5,4,4,3,2,1,0,-2,-3,-4,-5,-5,-6,-6,-6,-6,-6,-5,-5,-4,-3,-2},
    {0,1,2,3,4,5,6,7,7,7,6,5,4,3,2,1,0,-2,-3,-4,-5,-6,-7,-7,-7,-7,-7,-6,-5,-4,-3,-2},
    {0,1,3,4,5,6,7,8,8,8,7,6,5,4,3,1,0,-2,-3,-5,-6,-7,-8,-8,-8,-8,-8,-7,-6,-5,-3,-2},
    {0,1,3,5,6,7,8,9,9,9,8,7,6,5,3,1,0,-2,-4,-6,-7,-8,-9,-9,-9,-9,-9,-8,-7,-6,-4,-2},
    {0,1,3,5,6,8,9,10,10,10,9,8,6,5,3,1,0,-2,-4,-6,-7,-9,-10,-10,-10,-10,-10,-9,-7,-6,-4,-2},
    {0,2,4,6,7,8,10,11,11,11,10,8,7,6,4,2,0,-3,-5,-7,-8,-9,-11,-11,-11,-11,-11,-9,-8,-7,-5,-3},
    {0,2,4,6,8,9,11,12,12,12,11,9,8,6,4,2,0,-3,-5,-7,-9,-10,-12,-12,-12,-12,-12,-10,-9,-7,-5,-3},
    {0,2,4,7,8,10,12,13,13,13,12,10,8,7,4,2,0,-3,-5,-8,-9,-11,-13,-13,-13,-13,-13,-11,-9,-8,-5,-3},
    {0,2,5,7,9,11,13,14,14,14,13,11,9,7,5,2,0,-3,-6,-8,-10,-12,-14,-14,-14,-14,-14,-12,-10,-8,-6,-3},
    {0,2,5,8,10,12,14,15,15,15,14,12,10,8,5,2,0,-3,-6,-9,-11,-13,-15,-15,-15,-15,-15,-13,-11,-9,-6,-3},
    {0,3,6,9,11,13,15,16,16,16,15,13,11,9,6,3,0,-3,-6,-9,-11,-13,-15,-16,-16,-16,-15,-13,-11,-9,-6,-3},
    {0,3,6,9,11,13,15,17,17,17,15,13,11,9,6,3,0,-4,-7,-10,-12,-14,-16,-17,-17,-17,-16,-14,-12,-10,-7,-4},
    {0,3,6,10,12,14,16,18,18,18,16,14,12,10,6,3,0,-4,-7,-11,-13,-15,-17,-18,-18,-18,-17,-15,-13,-11,-7,-4},
    {0,3,7,10,13,15,17,19,19,19,17,15,13,10,7,3,0,-4,-8,-11,-14,-16,-18,-19,-19,-19,-18,-16,-14,-11,-8,-4},
    {0,3,7,11,13,16,18,20,20,20,18,16,13,11,7,3,0,-4,-8,-12,-14,-17,-19,-20,-20,-20,-19,-17,-14,-12,-8,-4},
    {0,3,7,11,14,17,19,21,21,21,19,17,14,11,7,3,0,-4,-8,-12,-15,-18,-20,-21,-21,-21,-20,-18,-15,-12,-8,-4},
    {0,4,8,12,15,17,20,22,22,22,20,17,15,12,8,4,0,-5,-9,-13,-16,-18,-21,-22,-22,-22,-21,-18,-16,-13,-9,-5},
    {0,4,8,12,15,18,21,23,23,23,21,18,15,12,8,4,0,-5,-9,-13,-16,-19,-22,-23,-23,-23,-22,-19,-16,-13,-9,-5},
    {0,4,9,13,16,19,22,24,24,24,22,19,16,13,9,4,0,-5,-9,-14,-17,-20,-23,-24,-24,-24,-23,-20,-17,-14,-9,-5},
};
static const u8 shapes[7] = { 0,1,2,1,4,3,1 };
static const u8 sprite_cost[5] = { 1,1,4,2,4 };
static const u8 shape_tile[5] = { 208,209,210,214,216 };
static const u8 shape_hitbox[5] = { 0x44,0x77,0xEE,0xE6,0xEE };
static const u8 pattern_palette[7] = { 4,5,3,3,5,4,4 };

// WRAM is full: only the flag owns a byte. The counts borrow reach_queue
// scratch, valid only while the flag is set (game/spawn_reach.h).
static u8 room_batch;
#define room_free    (SCRATCH_BOSS_BATCH[0])
#define room_hostile (SCRATCH_BOSS_BATCH[1])
#define room_sprites (SCRATCH_BOSS_BATCH[2])

static void room_count(void) {
    u8 i, fl, free = 0, hostile = 0, sprites = 0;
    // Pointer walk: every spawn of a ring pattern runs this sweep, and
    // indexing re-multiplied i by the 28-byte stride for each field.
    const entity_t *e = entities;
    for (i = MAX_ENTITIES; i; --i, ++e) {
        fl = e->flags;
        if (!(fl & EF_ACTIVE)) free++;
        else if (e->type == ENT_PROJECTILE && !(fl & EF_PLAYER_PROJ)) {
            hostile++;
            sprites += (fl & EF_BOSS_PROJECTILE) ? sprite_cost[e->ai_data[4]] : 1;
        }
    }
    room_free = free; room_hostile = hostile; room_sprites = sprites;
}

void boss_projectile_batch(u8 on) BANKED {
    room_batch = 0;
    if (on) { room_count(); room_batch = 1; }
}

u8 boss_projectile_has_room(u8 cost) BANKED {
    if (!room_batch) room_count();
    return room_free > 6 && room_hostile < 12
        && room_sprites + cost <= (large_boss_index < MAX_ENTITIES ? 10 : 12);
}

u8 boss_pace;
static const i8 *bp_table = sine;

u8 boss_projectile_spawn(i16 x, i16 y, u8 angle, u8 pattern,
                        u8 generation, u8 damage) BANKED {
    u8 i, shape;
    entity_t *e;
    boss_pace = BOSS_PACE();
    bp_table = boss_pace == 1u ? bp_pace : boss_pace ? bp_golem : sine;
    if (pattern > BOSS_SHOT_LANE) return 0xFF;
    shape = shapes[pattern];
    if (!procgen_current_room_is_boss) shape = BOSS_SHAPE_PELLET;
    if (!boss_projectile_has_room(sprite_cost[shape])) return 0xFF;
    i = entity_spawn(ENT_PROJECTILE);
    if (i == 0xFF) return i;
    if (room_batch) {   // the sweep's view of this new hostile shot
        room_free--; room_hostile++; room_sprites += sprite_cost[shape];
    }
    e = &entities[i];
    e->flags |= EF_BOSS_PROJECTILE;
    e->hitbox = shape_hitbox[shape];
    e->x = x - ((e->hitbox >> 4) >> 1);
    e->y = y - ((e->hitbox & 15) >> 1);
    e->x_pad = (u8)e->x; e->y_pad = (u8)e->y;
    e->hp = 1; e->damage = damage;
    e->state_timer = 150;
    e->sprite_tile = procgen_current_room_is_boss ? shape_tile[shape] : SPR_BULLET_B;
    e->palette = pattern_palette[pattern];
    if (pattern == BOSS_SHOT_ARC && generation == 1) e->palette = 3;
    e->ai_data[0] = angle & 31;
    e->ai_data[1] = pattern;
    e->ai_data[2] = generation > 2 ? 2 : generation;
    e->ai_data[3] = 0;
    e->ai_data[4] = shape;
    e->ai_data[6] = BOSS_SHOT_MARKER;
    e->ai_data[7] = entity_anim_counter;
    return i;
}

u8 boss_projectile_vector(i16 x, i16 y, i8 vx, i8 vy, u8 damage,
                          u8 pattern, u8 generation) BANKED {
    u8 ax=vx<0 ? -vx : vx, ay=vy<0 ? -vy : vy;
    u8 angle, slot, speed=ax>ay ? ax : ay;
    if (!speed) return 0xFF;
    if (!ax) angle=0;
    else if (!ay) angle=8;
    else if (ax>ay) angle=6;
    else if (ay>ax) angle=2;
    else angle=4;
    if (vy>0) angle=16-angle;
    if (vx<0) angle=(32-angle)&31;
    slot=boss_projectile_spawn(x,y,angle,pattern,generation,damage);
    if (slot!=0xFF) entities[slot].state=speed>3 ? 3 : speed;
    return slot;
}

static const u8 solid_tiles[128] = {
    0,0,1,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,1,1,0,1,0,0,0,0,0,0,0,
    1,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
};

/* #923: the straight-line step, the arena bounds and the in-grid wall test
   for every boss shot, in SM83. Byte-for-byte the C they replace (kept
   below as blocked() for shots whose box leaves the 20x17 grid): the same
   sine step, signed >>4 split, int bounds compares and tile scan. Each
   leaf returns 0 = alive, 1 = kill, 2 = run edges_c(): a position outside
   0..255 (where the C int sums can wrap) or a box past the 20x17 grid. */
typedef char bp_asm_layout[(offsetof(entity_t, x_frac) == 2
    && offsetof(entity_t, x) == 3 && offsetof(entity_t, y_frac) == 6
    && offsetof(entity_t, y) == 7 && offsetof(entity_t, vx) == 10
    && offsetof(entity_t, vy) == 11 && offsetof(entity_t, state) == 15
    && offsetof(entity_t, hitbox) == 25 && sizeof(ppos_t) == 2
    && ROOM_W == 20 && ROOM_H == 17 && ROOM_COLOSSUS_W_PX == 224
    && ROOM_COLOSSUS_W_TILES == 28) ? 1 : -1];

static u8 bp_x, bp_y, bp_rows;

static u8 bp_edges(entity_t *e) __naked {
    (void)e;
    __asm
        ld  hl, #4
        add hl, de
        ld  a, (hl-)            ; x hi: off the byte range, C keeps its int quirks
        or  a, a
        jp  nz, 21091$
        ld  a, (hl)
        cp  a, #8
        jp  c, 21090$
        ld  (_bp_x), a
        ld  hl, #8
        add hl, de
        ld  a, (hl-)            ; y hi
        or  a, a
        jp  nz, 21091$
        ld  a, (hl)
        cp  a, #8
        jp  c, 21090$
        ld  (_bp_y), a
        ld  hl, #25
        add hl, de
        ld  a, (hl)             ; hitbox
        ld  b, a
        and a, #15
        ld  c, a                ; c = height
        ld  a, b
        swap a
        and a, #15
        ld  b, a                ; b = width
        ld  a, (_room_world_width)
        sub a, #8
        jp  c, 21090$           ; int rw-8 < 0 <= x+width
        ld  d, a
        ld  a, (_bp_x)
        add a, b
        jp  c, 21090$
        ld  e, a
        ld  a, d
        cp  a, e
        jp  c, 21090$           ; x+width > rw-8
        ld  a, (_room_world_height)
        sub a, #8
        jp  c, 21090$
        ld  d, a
        ld  a, (_bp_y)
        add a, c
        jp  c, 21090$
        ld  e, a                ; e = y+height
        ld  a, d
        cp  a, e
        jp  c, 21090$
        ld  a, e                ; bottom = (y+height-1)>>3
        dec a
        srl a
        srl a
        srl a
        cp  a, #17
        jr  nc, 21091$
        ld  d, a
        ld  a, (_bp_y)
        srl a
        srl a
        srl a
        ld  e, a                ; e = top
        ld  a, d
        sub a, e
        jr  c, 21089$           ; no rows
        inc a
        ld  (_bp_rows), a
        ld  a, (_bp_x)          ; right = (x+width-1)>>3
        add a, b
        dec a
        srl a
        srl a
        srl a
        cp  a, #20
        jr  c, 21092$
        ; #1075: past column 19 in a room of at most 224x136 (a Colossus
        ; arena) every tile a box inside the bounds above can touch is
        ; floor (room_tile_at_wide: rows 0/16 and column 27 are walls, and
        ; the bounds already kill a box on them), so scan only columns up
        ; to 19 instead of paying edges_c's far call per tile.
        ld  a, (_room_world_height)
        cp  a, #137            ; ROOM_VIEW_H_PX + 1
        jr  nc, 21091$
        ld  a, (_room_world_width)
        cp  a, #225            ; ROOM_COLOSSUS_W_PX + 1
        jr  nc, 21091$
        ld  a, #19             ; ROOM_W - 1
    21092$:
        ld  d, a
        ld  a, (_bp_x)
        srl a
        srl a
        srl a
        ld  b, a                ; b = left
        ld  a, d
        sub a, b
        jr  c, 21089$           ; no columns
        inc a
        ld  c, a                ; c = columns
        ld  l, e                ; hl = room_tilemap + top*20 + left
        ld  h, #0
        add hl, hl
        add hl, hl
        ld  d, h
        ld  e, l
        add hl, hl
        add hl, hl
        add hl, de
        ld  e, b
        ld  d, #0
        add hl, de
        ld  de, #_room_tilemap
        add hl, de
        ld  d, h
        ld  e, l
    21080$:
        push de
        ld  b, c
    21081$:
        ld  a, (de)
        inc de
        and a, #0x7F
        add a, #<(_solid_tiles)
        ld  l, a
        ld  a, #>(_solid_tiles)
        adc a, #0
        ld  h, a
        ld  a, (hl)
        or  a, a
        jr  nz, 21088$
        dec b
        jr  nz, 21081$
        pop de
        ld  hl, #20
        add hl, de
        ld  d, h
        ld  e, l
        ld  hl, #_bp_rows
        dec (hl)
        jr  nz, 21080$
    21089$:
        xor a, a
        ret
    21088$:
        pop de
    21090$:
        ld  a, #1
        ret
    21091$:
        ld  a, #2
        ret
    __endasm;
}

/* angle in A, e in DE: dx/dy from bp_pace[], state 1 halves and state 3 adds
   half, then each axis does delta = frac + d; v = (i8)(delta >> 4);
   frac = delta & 15; pos += v, and the edges run on the new position. */
static u8 bp_move(u8 angle, entity_t *e) __naked {
    (void)angle; (void)e;
    __asm
        ld  c, a
        ld  hl, #_bp_table      ; #1997: main's, an eighth or a quarter faster
        ld  a, (hl+)
        ld  h, (hl)
        ld  l, a
        ld  a, c
        add a, l
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        ld  b, (hl)             ; b = dx
        ld  a, c
        add a, #8
        and a, #31
        ld  hl, #_bp_table
        ld  c, a                ; b holds dx; c is free until dy
        ld  a, (hl+)
        ld  h, (hl)
        ld  l, a
        ld  a, c
        add a, l
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        xor a, a
        sub a, (hl)
        ld  c, a                ; c = dy
        ld  hl, #15
        add hl, de
        ld  a, (hl)             ; state
        dec a
        jr  nz, 21101$
        sra b
        sra c
        jr  21103$
    21101$:
        sub a, #2
        jr  nz, 21103$
        ld  a, b
        sra a
        add a, b
        ld  b, a
        ld  a, c
        sra a
        add a, c
        ld  c, a
    21103$:
        push de
        ld  hl, #2
        add hl, de
        ld  a, b
        call 21110$             ; x axis: a = vx, hl = &x hi
        ld  b, a
        inc hl
        inc hl
        ld  a, c
        call 21110$             ; y axis
        ld  c, a
        inc hl
        inc hl
        ld  (hl), b             ; vx
        inc hl
        ld  (hl), c             ; vy
        pop de
        jp  _bp_edges
    21110$:                     ; a = d, hl = &frac
        ld  e, #0
        bit 7, a
        jr  z, 21111$
        dec e
    21111$:
        add a, (hl)
        ld  d, a                ; delta low
        ld  a, e
        adc a, #0               ; delta high
        swap a
        and a, #0xF0
        ld  e, a
        ld  a, d
        swap a
        and a, #0x0F
        or  a, e
        ld  e, a                ; v
        ld  a, d
        and a, #15
        ld  (hl+), a            ; frac
        ld  d, #0
        bit 7, e
        jr  z, 21112$
        dec d
    21112$:
        ld  a, e
        add a, (hl)
        ld  (hl+), a
        ld  a, d
        adc a, (hl)
        ld  (hl), a
        ld  a, e
        ret
    __endasm;
}

// A tile a boss shot dies on (#2083: the Doom harassment starts its lane on
// the last open tile, so a walled shelter still sees it coming).
u8 boss_shot_solid(u8 tile) BANKED { return solid_tiles[tile & 0x7F]; }

/* #1226: x and y are the shot's position after edges_c's bounds check,
   which keeps x + width and y + height below the world's 8-px border, so
   they fit a u8 and the box's tile edges need no i16 arithmetic. */
static u8 blocked(u8 x, u8 y, u8 hitbox) {
    u8 left=x>>3, top=y>>3;
    u8 right=(u8)(x+(hitbox>>4)-1)>>3;
    u8 bottom=(u8)(y+(hitbox&15)-1)>>3;
    u8 tile;
    for (y=top;y<=bottom;++y) {
        if (y<ROOM_H && right<ROOM_W) {
            const u8 *cell=&room_tilemap[y][left];
            for (x=left;x<=right;++x)
                if (solid_tiles[(*cell++)&0x7F]) return 1;
        } else {
            for (x=left;x<=right;++x) {
                tile=room_tile_at_px((i16)x<<3,(i16)y<<3);
                if (solid_tiles[tile]) return 1;
            }
        }
    }
    return 0;
}

static u8 edges_c(entity_t *e) {
    u8 hitbox = e->hitbox, width = hitbox >> 4, height = hitbox & 15;
    i16 x = e->x, y = e->y;
    if (x < 8 || y < 8 || x + width > room_world_width - 8
        || y + height > room_world_height - 8) return 1;
    // #1300 step 4: Hexa's 31x31 sanctum is floor inside its border, so a
    // shot there needs no tile scan; off the 20x17 grid each cell of it was
    // a far call (room_tile_at_wide), a sixth of a phase-2 frame.
    if (hexa_boss_active) return 0;
    return blocked((u8)x, (u8)y, hitbox);
}

static void split_projectile(entity_t *e,u8 idx) {
    static const u8 child_pattern[3] = { BOSS_SHOT_ARC, BOSS_SHOT_ARC, BOSS_SHOT_WAVE };
    i16 x=e->x+((e->hitbox>>4)>>1), y=e->y+((e->hitbox&15)>>1);
    u8 damage=e->damage, generation=e->ai_data[2]-1;
    u8 payload=e->ai_data[5], child, pattern=e->ai_data[1];
    u8 next=child_pattern[e->ai_data[2]], spread=5, angle=e->ai_data[0];
    if (pattern==BOSS_SHOT_SPIRAL) next=BOSS_SHOT_RETURN;
    else if (pattern==BOSS_SHOT_RETURN) next=BOSS_SHOT_BOLT;
    else if (pattern==BOSS_SHOT_BOLT) { next=BOSS_SHOT_ARC; spread=8; }
    else if (pattern==BOSS_SHOT_ARC) { next=BOSS_SHOT_WAVE; spread=3; }
    entity_kill(idx);
    child=boss_projectile_spawn(x,y,(u8)(angle+spread),next,generation,damage);
    if (child!=0xFF) entities[child].ai_data[5]=payload;
    child=boss_projectile_spawn(x,y,(u8)(angle-spread),next,generation,damage);
    if (child!=0xFF) entities[child].ai_data[5]=payload;
    sfx_play(SFX_TICK);
}

static u8 return_motion(entity_t *e,u8 idx,u8 age,u8 angle) {
    u8 tile;
    i16 forward,side;
    if (age >= 32 && age < 40) {
        e->palette = (age & 2) ? 4 : 5;
        return 0;
    }
    if (age >= 40) age -= 8;
    if (age >= 64) {
        e->x=e->x_pad; e->y=e->y_pad;
        if (age > 64) entity_kill(idx);
        return 0;
    }
    e->palette = 5;
    tile = age >> 1;
    forward = ((16-sine[(tile+8)&31])*3) >> 1;
    side = (sine[tile]*3) >> 2;
    e->x = (i16)e->x_pad + ((sine[angle]*forward + sine[(angle+8)&31]*side) >> 4);
    e->y = (i16)e->y_pad + ((-sine[(angle+8)&31]*forward + sine[angle]*side) >> 4);
    return 1;
}

/* The common tick in SM83: timer and once-per-frame guards, age, the ARC
   turn and WAVE wobble, then bp_move(). Returns 0 alive, 1 kill, 2 run
   edges_c(), or 3 before touching anything for a RETURN shot or one
   entering its split, which bp_update_c() then runs from the top.
   #1075: a SPIRAL shot with no split left moves here too (21220$), the
   same table cells as bp_update_c's spiral; every stage-4 arena shot is
   one, and the C path cost ~3k clocks a shot a frame. */
typedef char bp_fast_layout[(offsetof(entity_t, state_timer) == 16
    && offsetof(entity_t, ai_data) == 17 && BOSS_SHOT_ARC == 0
    && BOSS_SHOT_WAVE == 1 && BOSS_SHOT_SPIRAL == 3
    && BOSS_SHOT_RETURN == 4 && offsetof(entity_t, x) == 3
    && offsetof(entity_t, x_pad) == 5 && offsetof(entity_t, y) == 7
    && offsetof(entity_t, y_pad) == 9 && sizeof(ppos_t) == 2) ? 1 : -1];

static u8 bp_fast(entity_t *e) __naked {
    (void)e;
    __asm
        ld  hl, #16
        add hl, de
        ld  a, (hl)             ; state_timer
        or  a, a
        jr  z, 21201$
        ld  hl, #24
        add hl, de
        ld  a, (_entity_anim_counter)
        cp  a, (hl)             ; ai_data[7]: already ticked this frame
        jr  z, 21200$
        ld  b, a
        ld  hl, #18
        add hl, de
        ld  a, (hl+)            ; pattern
        cp  a, #3
        jp  z, 21220$
        cp  a, #4
        jr  z, 21203$
        ld  c, a
        ld  a, (hl+)            ; ai_data[2]: splits
        or  a, a
        jr  z, 21210$
        ld  a, (hl)
        inc a
        cp  a, #40
        jr  nc, 21203$          ; split phase
    21210$:
        ld  hl, #24
        add hl, de
        ld  (hl), b             ; ai_data[7] = entity_anim_counter
        ld  hl, #16
        add hl, de
        dec (hl)                ; state_timer--
        ld  hl, #20
        add hl, de
        inc (hl)
        ld  b, (hl)             ; b = age
        ld  hl, #17
        add hl, de              ; hl = &ai_data[0]
        ld  a, c
        or  a, a
        jr  nz, 21211$          ; ARC turns every 4th tick before 72
        ld  a, b
        cp  a, #72
        jr  nc, 21211$
        and a, #3
        jr  nz, 21211$
        ld  a, (hl)
        inc a
        and a, #31
        ld  (hl), a
    21211$:
        ld  a, c
        dec a
        ld  a, (hl)             ; angle
        jp  nz, _bp_move
        ld  c, a                ; WAVE: angle + (sine[(age>>1)&31] >> 2)
        ld  a, b
        srl a
        and a, #31
        ld  hl, #_sine
        add a, l
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        ld  a, (hl)
        sra a
        sra a
        add a, c
        and a, #31
        jp  _bp_move
    21200$:
        xor a, a
        ret
    21201$:
        ld  a, #1
        ret
    21203$:
        ld  a, #3
        ret
    21220$:                     ; SPIRAL (#1075); hl = &ai_data[2]
        ld  a, (hl)
        or  a, a
        jr  nz, 21203$          ; a split left: bp_update_c
        ld  hl, #24
        add hl, de
        ld  (hl), b             ; ai_data[7] = entity_anim_counter
        ld  hl, #16
        add hl, de
        dec (hl)                ; state_timer--
        ld  hl, #20
        add hl, de
        inc (hl)
        ld  a, (hl)             ; age
        ; #1166: the spiral is a function of age >> 2 and row 0 is all
        ; zeros, so x and y change only at age 1 (onto the pads) and when
        ; age reaches a multiple of 4. Place and wall-test only then; on
        ; the other ticks both would rewrite the same position.
        ld  c, a
        and a, #3
        jr  z, 21224$
        dec c
        jr  z, 21225$
        xor a, a
        ret
    21225$:
        inc c
    21224$:
        ld  a, c
        srl a
        srl a
        ld  c, a                ; c = age >> 2
        ld  hl, #17
        add hl, de
        add a, (hl)
        and a, #31
        ld  b, a                ; b = angle = (ai_data[0] + (age >> 2)) & 31
        ld  a, c
        cp  a, #25
        jr  c, 21221$
        ld  a, #24              ; forward = min(age >> 2, 24)
    21221$:
        ld  l, a                ; hl = spiral_offset[forward]
        ld  h, #0
        add hl, hl
        add hl, hl
        add hl, hl
        add hl, hl
        add hl, hl
        ld  a, l
        add a, #<_spiral_offset
        ld  l, a
        ld  a, h
        adc a, #>_spiral_offset
        ld  h, a
        push hl
        ld  a, b
        add a, l
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        ld  c, (hl)             ; c = row[angle]
        pop hl
        ld  a, b
        add a, #8
        and a, #31
        add a, l
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        ld  b, (hl)             ; b = row[(angle + 8) & 31]
        ld  hl, #5
        add hl, de
        ld  a, (hl)             ; x = x_pad + (i8)c
        add a, c
        dec hl
        dec hl
        ld  (hl+), a
        ld  a, #0
        adc a, #0
        bit 7, c
        jr  z, 21222$
        dec a
    21222$:
        ld  (hl), a
        ld  hl, #9
        add hl, de
        ld  a, (hl)             ; y = y_pad - (i8)b
        sub a, b
        dec hl
        dec hl
        ld  (hl+), a
        sbc a, a
        bit 7, b
        jr  z, 21223$
        inc a
    21223$:
        ld  (hl), a
        jp  _bp_edges
    __endasm;
}

static void bp_update_c(entity_t *e, u8 idx) {
    u8 age, angle, pattern, split_age, edge, forward;
    if (!e->state_timer) { entity_kill(idx); return; }
    // A child born later in the table must not receive an extra update.
    if (e->ai_data[7] == entity_anim_counter) return;
    e->ai_data[7] = entity_anim_counter;
    e->state_timer--;
    age = ++e->ai_data[3];
    pattern = e->ai_data[1];
    split_age = pattern == BOSS_SHOT_RETURN ? 72 : 40;
    if (e->ai_data[2] && age >= split_age) {
        if (pattern == BOSS_SHOT_RETURN) { e->x=e->x_pad; e->y=e->y_pad; }
        if (age < split_age + 16) {
            e->palette = (age & 4) ? (pattern_palette[pattern] == 4 ? 3 : 4) : pattern_palette[pattern];
            if (e->ai_data[4] == BOSS_SHAPE_SEED)
                e->sprite_tile = (age & 4) ? 220 : 210;
            else if (e->ai_data[4] == BOSS_SHAPE_ORB)
                e->sprite_tile = (age & 4) ? SPR_FX_IMPACT : 209;
            return;
        } else {
            split_projectile(e,idx);
            return;
        }
    }
    if (pattern == BOSS_SHOT_ARC && age < 72 && !(age & 3))
        e->ai_data[0] = (e->ai_data[0] + 1) & 31;
    angle = e->ai_data[0];
    if (pattern == BOSS_SHOT_WAVE)
        angle = (angle + (sine[(age >> 1) & 31] >> 2)) & 31;
    if (pattern == BOSS_SHOT_SPIRAL) {
        // #1075: a u8 row index and one row pointer; the i16 index made
        // SDCC multiply twice per shot per frame. Same table cells.
        const i8 *row;
        forward = age >> 2;
        if (forward > 24) forward = 24;
        row = spiral_offset[forward];
        angle = (angle + (age >> 2)) & 31;
        e->x = (i16)e->x_pad + row[angle];
        e->y = (i16)e->y_pad - row[(angle+8)&31];
        edge = bp_edges(e);
    } else if (pattern == BOSS_SHOT_RETURN) {
        if (!return_motion(e,idx,age,angle)) return;
        edge = bp_edges(e);
    } else {
        edge = bp_move(angle, e);
    }
    if (edge == 1 || (edge == 2 && edges_c(e))) entity_kill(idx);
}

void boss_projectile_update(entity_t *e, u8 idx) BANKED {
    u8 r = bp_fast(e);
    if (r == 3) bp_update_c(e, idx);
    else if (r == 1 || (r == 2 && edges_c(e))) entity_kill(idx);
}
