#pragma bank 56   /* pinned: banks 1-31 are full, and main filled 50 */
// Keywright Hall. See keyhall_room.h for the room's contract.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/keyhall_room.h"
#include "game/pack_alpha.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/projectile.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/tiles.h"
#include "content.h"
#include "generated/enemies.h"

extern u8 new_monsters_in_room;

keyhall_state_t keyhall;
// Cells the beam lights now (bit per cell). WRAM, beside the state.
static u8 beam_mask[9];

#define K (&keyhall)
#define PUSH_HOLD   10          // frames of contact before a shove (room.c)
#define DOOR_HOLD   8           // frames pressing a door before it opens
#define FIRE_EVERY  120         // frames between spout shots (alternating)
#define PLAY_STEP   28          // frames per note of the played phrase
#define PLAY_LIT    20          // of which the plate stays lit
#define LIGHT_NEED  60          // frames of steady light for the Moon key
#define BEAM_EVERY  4           // frames between beam re-traces

// KEYHALL-LAYOUT-BEGIN (parsed by scripts/test_keyhall_room.py)
// One char per 2x2 cell. 'E' entry  '.' floor  '#' wall  'b' bell plate
// '1'..'4' note plates (pitch 0..3)  'p' Heart stand  'W' sun window
// (shines west)  'c' mirror crate (turns the beam: west to south, south to
// west, east to north, north to east)  'a' amber barrier  'z' azure
// barrier  'o' orb  'H' Heart door  'h' Heart cache door  '$' its cache
// 'S' Star door  's' Star stand  'O' obelisk  'k' Moon stand  'M' Moon
// door  'm' Moon cache door  '*' its cache  'V' vault goal. The west wall
// is open beside 'E'. The crate stays in the hub (columns 0-3, rows 0-4).
static const char keyhall_layout[KEYHALL_CH][KEYHALL_CW + 1] = {
    "E...#1.2",
    "..c...p.",
    "....W3.4",
    "b...####",
    ".z..H.o.",
    "#S#h#a#.",
    "..#$#sa.",
    ".O####zo",
    "k.m*#VM.",
};
// KEYHALL-LAYOUT-END

#define HUB_CW 4                // the crate's box: columns 0..3, rows 0..4
#define HUB_CH 5
#define COURT_CX0 5             // the Prism Court: columns 5..7, rows 4..8
#define COURT_CY0 4
// Spouts in the east wall: the gallery's fires west along row 0, the
// court's along row 6.
#define SPOUT_A_CY 0
#define SPOUT_B_CY 6
// The seal pair lands on these court cells.
#define SEAL0_CX 7
#define SEAL0_CY 5
#define SEAL1_CX 7
#define SEAL1_CY 8

static const i8 dir_x[4] = { 0, 1, 0, -1 };
static const i8 dir_y[4] = { -1, 0, 1, 0 };

#define PXC(cx) ((i16)KEYHALL_TX(cx) << 3)
#define PYC(cy) ((i16)KEYHALL_TY(cy) << 3)
#define CELL(cx, cy) ((u8)((cy) * KEYHALL_CW + (cx)))

static char cell_at(u8 cx, u8 cy) {
    if (cx >= KEYHALL_CW || cy >= KEYHALL_CH) return '#';
    return keyhall_layout[cy][cx];
}

static u8 door_bit(char c) {
    if (c == 'H') return KH_DOOR_H;
    if (c == 'S') return KH_DOOR_S;
    if (c == 'h') return KH_DOOR_HC;
    if (c == 'm') return KH_DOOR_MC;
    if (c == 'M') return KH_DOOR_M;
    return 0;
}

static u8 door_key(char c) {
    if (c == 'H' || c == 'h') return KH_HEART;
    if (c == 'S') return KH_STAR;
    return KH_MOON;
}

static u8 door_shut(char c) {
    u8 b = door_bit(c);
    if (!b) return 0;
    if (c == 'H' && (K->flags & KF_SEALED)) return 1;
    return (K->opened & b) ? 0 : 1;
}

static u8 is_crate(u8 cx, u8 cy) {
    return (cx == K->ccx && cy == K->ccy) ? 1 : 0;
}

// Barriers: amber stands while the raised colour is 0, azure while 1.
static u8 barrier_up(char c) {
    if (c == 'a') return K->col == 0 ? 1 : 0;
    if (c == 'z') return K->col == 1 ? 1 : 0;
    return 0;
}

// Solid to bodies, shots and the beam (the crate apart).
static u8 cell_solid(u8 cx, u8 cy) {
    char c = cell_at(cx, cy);
    if (c == '#' || c == 'W' || c == 'O') return 1;
    if (c == 'a' || c == 'z') return barrier_up(c);
    return door_shut(c);
}

static u8 note_of(char c) {
    return (c >= '1' && c <= '4') ? (u8)(c - '1') : 0xFF;
}

static u8 order_step(u8 i) {
    return (u8)((K->order >> (i << 1)) & 3);
}

static u8 note_lit(u8 n) {
    u8 i;
    for (i = 0; i < K->prog; ++i)
        if (order_step(i) == n) return 1;
    // The plate the playback is sounding right now.
    if (K->play_i && K->play_t > (u8)(PLAY_STEP - PLAY_LIT)
        && order_step((u8)(K->play_i - 1)) == n) return 1;
    return 0;
}

static u8 on_beam(u8 cx, u8 cy) {
    u8 i = CELL(cx, cy);
    return (beam_mask[i >> 3] & (u8)(1 << (i & 7))) ? 1 : 0;
}

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 tile_attr(u8 t, u8 x, u8 y) {
    u8 a = KEYHALL_ATTR_AT(x, y, t);
    if (a != 0xFF) return a;
    if (t == BGT_WALL || t == BGT_PILLAR || (t >= BGT_BLOCK && t <= BGT_BLOCK_BR))
        return BGPAL_WALL;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    if (t == BGT_DOOR_LOCKED) return BGPAL_CRACK;
    if (t == BGT_CRYSTAL) return BGPAL_CRYSTAL;
    return BGPAL_FLOOR;
}

// The tile a cell shows now. 0 means the crate (a BLOCK quad).
static u8 cell_tile(u8 cx, u8 cy) {
    char c = cell_at(cx, cy);
    if (is_crate(cx, cy)) return 0;
    switch (c) {
    case '#': return BGT_WALL;
    case 'W': case 'O': return BGT_CRYSTAL;
    case 'a': if (barrier_up(c)) return BGT_PILLAR; break;
    case 'z': if (barrier_up(c)) return BGT_CRYSTAL; break;
    case 'H': case 'h': case 'S': case 'M': case 'm':
        if (door_shut(c)) return BGT_DOOR_LOCKED;
        break;
    }
    if (on_beam(cx, cy)) return BGT_PATH;
    switch (c) {
    case 'a': return BGT_RUBBLE;
    case 'z': return BGT_FLOOR3;
    case 'b': return K->play_i ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    case '1': case '2': case '3': case '4':
        return note_lit(note_of(c)) ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    case 'o': return BGT_SWITCH;
    case 'p': case 's': case 'k': return BGT_FLOOR2;
    case 'V': return (run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT)
        ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    }
    return BGT_FLOOR;
}

static void mark(u8 cx, u8 cy) {
    u8 i = CELL(cx, cy);
    K->dirty[i >> 3] |= (u8)(1 << (i & 7));
}

// World arrays now (collision sees the change this frame); VRAM later.
static void cell_write(u8 cx, u8 cy) {
    u8 x = KEYHALL_TX(cx), y = KEYHALL_TY(cy), t = cell_tile(cx, cy);
    if (room_tile_at_px((i16)x << 3, (i16)y << 3) == (t ? t : BGT_BLOCK))
        return;
    if (t) {
        wset(x, y, t); wset((u8)(x + 1), y, t);
        wset(x, (u8)(y + 1), t); wset((u8)(x + 1), (u8)(y + 1), t);
    } else {
        wset(x, y, BGT_BLOCK); wset((u8)(x + 1), y, BGT_BLOCK_TR);
        wset(x, (u8)(y + 1), BGT_BLOCK_BL);
        wset((u8)(x + 1), (u8)(y + 1), BGT_BLOCK_BR);
    }
    mark(cx, cy);
}

static void write_all(void) {
    u8 cx, cy;
    for (cy = 0; cy < KEYHALL_CH; ++cy)
        for (cx = 0; cx < KEYHALL_CW; ++cx) cell_write(cx, cy);
}

static void write_char(char want) {
    u8 cx, cy;
    for (cy = 0; cy < KEYHALL_CH; ++cy)
        for (cx = 0; cx < KEYHALL_CW; ++cx)
            if (keyhall_layout[cy][cx] == want) cell_write(cx, cy);
}

// Up to three changed cells per vblank, read back from the world arrays
// before the wait so the vblank only copies.
static void paint_step(void) {
    u8 i, n = 0, k, any = 0;
    u8 tt[3][4], aa[3][4], mx[3], my[3];
    for (i = 0; i < 9; ++i) any |= K->dirty[i];
    if (!any) return;
    for (i = 0; i < KEYHALL_CELLS && n < 3; ++i) {
        u8 x, y, tx, ty;
        if (!(K->dirty[i >> 3] & (u8)(1 << (i & 7)))) continue;
        K->dirty[i >> 3] &= (u8)~(1 << (i & 7));
        x = KEYHALL_TX(i % KEYHALL_CW);
        y = KEYHALL_TY(i / KEYHALL_CW);
        for (k = 0; k < 4; ++k) {
            tx = (u8)(x + (k & 1));
            ty = (u8)(y + (k >> 1));
            tt[n][k] = room_tile_at_px((i16)tx << 3, (i16)ty << 3);
            aa[n][k] = tile_attr(tt[n][k], tx, ty);
        }
        mx[n] = ROOM_BG_MAP_X(x);
        my[n] = ROOM_BG_MAP_Y(y);
        n++;
    }
    wait_vbl_done();
    for (i = 0; i < n; ++i) {
        VBK_REG = 0;
        set_bkg_tiles(mx[i], my[i], 2, 2, tt[i]);
        VBK_REG = 1;
        set_bkg_tiles(mx[i], my[i], 2, 2, aa[i]);
    }
    VBK_REG = 0;
}

// ---- bodies and shots ----

// The hero's body box (x+2..x+13, y+8..y+15) against a cell.
static u8 body_on(u8 cx, u8 cy) {
    i16 x0 = player.x + 2, y0 = player.y + 8;
    i16 bx = PXC(cx), by = PYC(cy);
    if (x0 + 12 <= bx || x0 >= bx + 16) return 0;
    if (y0 + 8 <= by || y0 >= by + 16) return 0;
    return 1;
}

// Any live enemy whose centre sits in the cell.
static u8 enemy_on(u8 cx, u8 cy) {
    u8 i;
    i16 bx = PXC(cx), by = PYC(cy);
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->x + 8 >= bx && e->x + 8 < bx + 16
            && e->y + 8 >= by && e->y + 8 < by + 16) return 1;
    }
    return 0;
}

// The cell under a world point, or 0xFF outside the grid.
static u8 cell_of(i16 px, i16 py) {
    i16 lx = px - PXC(0), ly = py - PYC(0);
    u8 cx, cy;
    if (lx < 0 || ly < 0) return 0xFF;
    cx = (u8)(lx >> 4);
    cy = (u8)(ly >> 4);
    if (cx >= KEYHALL_CW || cy >= KEYHALL_CH) return 0xFF;
    return CELL(cx, cy);
}

static u8 foot_cell(void) {
    return cell_of(player.x + 8, player.y + 12);
}

static void refuse(void) {
    K->refusals++;
    K->cool = 20;
    sfx_play(SFX_REFUSE);
}

// Monsters swept off a cell that turned solid wait in the courtyard lane
// west of the pocket (row 8..9), spread over eight tiles.
static void sweep_enemies(void) {
    u8 i, c;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        c = cell_of(e->x + 8, e->y + 8);
        if (c == 0xFF) continue;
        if (!cell_solid((u8)(c % KEYHALL_CW), (u8)(c / KEYHALL_CW))
            && !is_crate((u8)(c % KEYHALL_CW), (u8)(c / KEYHALL_CW))) continue;
        e->x = (i16)((u8)(2 + (i & 7)) << 3);
        e->y = (i16)((u8)(8 + ((i >> 3) & 1)) << 3);
    }
}

// ---- the beam ----

// Trace from the sun window west. Fills beam_mask with the lit cells and
// returns the cell that stopped it (the obelisk when it is lit).
static u8 beam_trace(void) {
    u8 cx = KH_W_CX, cy = KH_W_CY, d = 3, n;
    for (n = 0; n < 9; ++n) beam_mask[n] = 0;
    for (n = 0; n < 32; ++n) {
        u8 i;
        cx = (u8)(cx + dir_x[d]);
        cy = (u8)(cy + dir_y[d]);
        i = CELL(cx, cy);
        if (cx >= KEYHALL_CW || cy >= KEYHALL_CH) return 0xFF;
        if (is_crate(cx, cy)) {
            // '/' mirror: north <-> east, south <-> west.
            d = (u8)(d ^ 1);
            continue;
        }
        if (cell_solid(cx, cy) || enemy_on(cx, cy)) return i;
        beam_mask[i >> 3] |= (u8)(1 << (i & 7));
    }
    return 0xFF;
}

// Re-trace; repaint only the cells whose light changed.
static void beam_update(void) {
    u8 old[9], i, cx, cy, end;
    for (i = 0; i < 9; ++i) old[i] = beam_mask[i];
    end = beam_trace();
    K->beam_end = end;
    for (i = 0; i < KEYHALL_CELLS; ++i) {
        if (!((old[i >> 3] ^ beam_mask[i >> 3]) & (u8)(1 << (i & 7)))) continue;
        cx = (u8)(i % KEYHALL_CW);
        cy = (u8)(i / KEYHALL_CW);
        cell_write(cx, cy);
    }
    if (end == CELL(KH_O_CX, KH_O_CY)) {
        if (!(K->flags & KF_LIT)) {
            K->flags |= KF_LIT;
            K->lit_t = 0;
            mark(KH_O_CX, KH_O_CY);         // attribute only: gold
        }
    } else if (K->flags & KF_LIT) {
        K->flags &= (u8)~KF_LIT;
        K->lit_t = 0;
        mark(KH_O_CX, KH_O_CY);
    }
}

// ---- colour ----

// Any barrier of colour c (0 amber 'a', 1 azure 'z') under the hero or
// the crate. The new colour waits until the hero steps off.
static u8 blocked_raise(u8 c) {
    u8 cx, cy;
    char want = c ? 'z' : 'a';
    for (cy = 0; cy < KEYHALL_CH; ++cy)
        for (cx = 0; cx < KEYHALL_CW; ++cx)
            if (keyhall_layout[cy][cx] == want && body_on(cx, cy)) return 1;
    return 0;
}

static void apply_colour(void) {
    if (K->want == 0xFF || blocked_raise(K->want)) return;
    K->col = K->want;
    K->want = 0xFF;
    write_char('a');
    write_char('z');
    sweep_enemies();
    beam_update();
    K->moves++;
}

static void toggle_colour(void) {
    K->want = (u8)((K->want == 0xFF ? K->col : K->want) ^ 1);
    sfx_play(SFX_WEAK);
    room_shake(1, 6);
    apply_colour();
}

// ---- the phrase ----

static void notes_repaint(void) {
    write_char('1'); write_char('2'); write_char('3'); write_char('4');
}

static void phrase_start(void) {
    K->flags |= KF_HEARD;
    K->prog = 0;
    K->play_i = 1;
    K->play_t = PLAY_STEP;
    sfx_play_rune(order_step(0));
    notes_repaint();
    write_char('b');
}

static void phrase_tick(void) {
    if (!K->play_i) return;
    if (--K->play_t == (u8)(PLAY_STEP - PLAY_LIT)) notes_repaint();
    if (K->play_t) return;
    if (K->play_i >= 4) {
        K->play_i = 0;
        notes_repaint();
        write_char('b');
        return;
    }
    K->play_i++;
    K->play_t = PLAY_STEP;
    sfx_play_rune(order_step((u8)(K->play_i - 1)));
    notes_repaint();
}

static void earn_heart(void) {
    if (!(K->held & KH_HEART) && !(K->peds & KH_HEART)
        && (K->opened & (KH_DOOR_H | KH_DOOR_HC)) != (KH_DOOR_H | KH_DOOR_HC)) {
        K->peds |= KH_HEART;
        sfx_play_cue(SFX_CUE_STEP);
    }
}

// A note rang: from the hero's step, a player shot or any monster's shot.
static void note_ring(u8 n) {
    if (K->play_i || !(K->flags & KF_HEARD) || note_lit(n)) return;
    if (order_step(K->prog) != n) {
        if (K->prog) {
            K->prog = 0;
            notes_repaint();
        }
        sfx_play_tone_miss();
        return;
    }
    K->prog++;
    K->moves++;
    if (K->prog == 4) {
        sfx_play_rune_final(n);
        K->prog = 0;
        earn_heart();
    } else sfx_play_rune(n);
    notes_repaint();
}

// ---- fixtures under the hero's feet and under shots ----

static void arrive(u8 i) {
    u8 cx = (u8)(i % KEYHALL_CW), cy = (u8)(i / KEYHALL_CW);
    char c = cell_at(cx, cy);
    u8 n = note_of(c);
    if (n != 0xFF) { note_ring(n); return; }
    if (c == 'o') { toggle_colour(); return; }
    if (c == 'b') { if (!K->play_i) phrase_start(); return; }
}

// Shots crossing a fixture cell: a player shot rings a note or the bell,
// or strikes an orb, and is spent; a monster's shot rings a note.
static void shots_step(void) {
    u8 i, c, n;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        char ch;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PROJECTILE) continue;
        c = cell_of(e->x + 4, e->y + 4);
        if (c == 0xFF) continue;
        ch = cell_at((u8)(c % KEYHALL_CW), (u8)(c / KEYHALL_CW));
        n = note_of(ch);
        if (!(e->flags & EF_PLAYER_PROJ)) {
            if (n != 0xFF) note_ring(n);
            continue;
        }
        if (n != 0xFF) note_ring(n);
        else if (ch == 'o') {
            if (K->cool) continue;
            toggle_colour();
            K->cool = 12;
        } else if (ch == 'b') {
            if (K->play_i) continue;
            phrase_start();
        } else continue;
        entity_kill(i);
    }
}

// ---- the crate and the doors: pressing into a solid cell ----

// The cell a d-pad press runs into, by room.c's leading-edge probes (1 px
// past the collision box, both cross-axis corners); 0xFF none.
static u8 probe(u8 *dir) {
    u8 k = joypad() & (J_UP | J_DOWN | J_LEFT | J_RIGHT);
    i16 x = player.x, y = player.y;
    u8 a = 0xFF, b = 0xFF;
    if (k == J_LEFT) { *dir = 3; a = cell_of(x + 1, y + 9); b = cell_of(x + 1, y + 14); }
    else if (k == J_RIGHT) { *dir = 1; a = cell_of(x + 14, y + 9); b = cell_of(x + 14, y + 14); }
    else if (k == J_UP) { *dir = 0; a = cell_of(x + 3, y - 1); b = cell_of(x + 12, y - 1); }
    else if (k == J_DOWN) { *dir = 2; a = cell_of(x + 3, y + 16); b = cell_of(x + 12, y + 16); }
    else return 0xFF;
    // Both corners on the same cell, or one on the crate (it is pushed by
    // either corner, as room.c's own crate is).
    if (a != 0xFF && is_crate((u8)(a % KEYHALL_CW), (u8)(a / KEYHALL_CW))) return a;
    if (b != 0xFF && is_crate((u8)(b % KEYHALL_CW), (u8)(b / KEYHALL_CW))) return b;
    return (a == b) ? a : 0xFF;
}

static u8 crate_may_enter(u8 cx, u8 cy) {
    char c = cell_at(cx, cy);
    if (cx >= HUB_CW || cy >= HUB_CH) return 0;
    if (c != '.' && c != 'c') return 0;
    return (enemy_on(cx, cy) || body_on(cx, cy)) ? 0 : 1;
}

static void cache_pay(char c) {
    u8 cx, cy, k;
    if (c == 'h') {
        if (K->flags & KF_PAID_H) return;
        K->flags |= KF_PAID_H;
        cx = KH_HC_CX; cy = (u8)(KH_HC_CY + 1);
        for (k = 0; k < 3; ++k)
            pickup_spawn(PICKUP_COIN_5, FIX8(PXC(cx) + (i16)(k << 2)),
                FIX8(PYC(cy) + 4));
    } else if (c == 'm') {
        if (K->flags & KF_PAID_M) return;
        K->flags |= KF_PAID_M;
        cx = (u8)(KH_MC_CX + 1); cy = KH_MC_CY;
        pickup_spawn(PICKUP_HEART_HALF, FIX8(PXC(cx)), FIX8(PYC(cy) + 4));
        pickup_spawn(PICKUP_HEART_HALF, FIX8(PXC(cx) + 8), FIX8(PYC(cy) + 4));
        pickup_spawn(PICKUP_MP, FIX8(PXC(cx) + 4), FIX8(PYC(cy)));
    }
}

static void press_step(void) {
    u8 d = 0, i, cx, cy, nx, ny;
    char c;
    i = probe(&d);
    if (i == 0xFF) {
        if (K->push_t > 2) K->push_t -= 2;
        else { K->push_t = 0; K->push_dir = 0xFF; }
        return;
    }
    cx = (u8)(i % KEYHALL_CW);
    cy = (u8)(i / KEYHALL_CW);
    c = cell_at(cx, cy);
    if (!is_crate(cx, cy) && !door_shut(c)) {
        K->push_t = 0; K->push_dir = 0xFF;
        return;
    }
    if (d != K->push_dir) { K->push_dir = d; K->push_t = 0; }
    if (++K->push_t < (is_crate(cx, cy) ? PUSH_HOLD : DOOR_HOLD)) return;
    K->push_t = 0;
    K->push_dir = 0xFF;
    if (!is_crate(cx, cy)) {
        // A door: open it with its key; a sealed Heart door stays shut.
        u8 key = door_key(c);
        if ((c == 'H' && (K->flags & KF_SEALED)) || !(K->held & key)) {
            if (!K->cool) refuse();
            return;
        }
        K->held &= (u8)~key;
        K->opened |= door_bit(c);
        cell_write(cx, cy);
        beam_update();
        cache_pay(c);
        sfx_play(SFX_DOOR);
        room_shake(1, 8);
        K->moves++;
        return;
    }
    nx = (u8)(cx + dir_x[d]);
    ny = (u8)(cy + dir_y[d]);
    if (!crate_may_enter(nx, ny)) {
        if (!K->cool) refuse();
        return;
    }
    K->ccx = nx;
    K->ccy = ny;
    cell_write(cx, cy);
    cell_write(nx, ny);
    beam_update();
    K->moves++;
    sfx_play(SFX_TICK);
}

// ---- keys on their stands ----

static void stands_step(void) {
    static const u8 sx[3] = { KH_P_CX, KH_S_CX, KH_K_CX };
    static const u8 sy[3] = { KH_P_CY, KH_S_CY, KH_K_CY };
    u8 k, bit;
    for (k = 0; k < 3; ++k) {
        bit = (u8)(1 << k);
        if (!(K->peds & bit) || (K->held & bit)) continue;
        if (!body_on(sx[k], sy[k])) continue;
        K->peds &= (u8)~bit;
        K->held |= bit;
        K->moves++;
        sfx_play_cue(SFX_CUE_KEY);
    }
}

// The Moon key waits for a steady second of light.
static void light_step(void) {
    if (!(K->flags & KF_LIT)) return;
    if (K->lit_t < LIGHT_NEED) { K->lit_t++; return; }
    if (!(K->held & KH_MOON) && !(K->peds & KH_MOON)
        && (K->opened & (KH_DOOR_M | KH_DOOR_MC)) != (KH_DOOR_M | KH_DOOR_MC)) {
        K->peds |= KH_MOON;
        sfx_play_cue(SFX_CUE_STEP);
    }
}

// ---- the court's seal ----

static u8 seal_spawn(u8 cx, u8 cy) {
    u8 k, id = 0xFF, idx;
    for (k = 0; k < 6; ++k) {
        u8 pick = dungeon_director_pick_stage_enemy(run_state.bosses_beaten);
        if (pick < ENEMY_LEYBEAM && pick != ENEMY_RIFT_CANTOR
            && pick != ENEMY_RIFT_WARDEN && pick != ENEMY_VAULT_HAND
            && pick != ENEMY_DREAD_BELL && pick != ENEMY_VEIL_MAGUS
            && pick != ENEMY_BANE_BRUTE && pick != ENEMY_RUNE_LANTERN) {
            id = pick;
            break;
        }
    }
    if (id == 0xFF) return 0xFF;
    idx = enemy_spawn(id, KEYHALL_TX(cx), KEYHALL_TY(cy));
    if (idx != 0xFF)
        (void)fx_spawn(SPR_FX_IMPACT, 0x06, PXC(cx), PYC(cy), 18);
    return idx;
}

static u8 seal_alive(u8 k) {
    u8 i = K->seal[k];
    entity_t *e;
    if (i == 0xFF) return 0;
    e = &entities[i];
    return ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY) ? 1 : 0;
}

static void seal_step(u8 f) {
    if (K->flags & KF_SEALED) {
        if (seal_alive(0) || seal_alive(1)) return;
        K->flags &= (u8)~KF_SEALED;
        write_char('H');
        sfx_play(SFX_CLEAR);
        return;
    }
    if (K->flags & KF_SEAL_RUN) return;
    if (f == 0xFF || (u8)(f % KEYHALL_CW) < COURT_CX0
        || (u8)(f / KEYHALL_CW) < COURT_CY0) return;
    if (body_on(KH_H_CX, KH_H_CY)) return;
    K->flags |= KF_SEAL_RUN;
    K->seal[0] = seal_spawn(SEAL0_CX, SEAL0_CY);
    K->seal[1] = seal_spawn(SEAL1_CX, SEAL1_CY);
    if (K->seal[0] == 0xFF && K->seal[1] == 0xFF) return;
    K->flags |= KF_SEALED;
    write_char('H');
    beam_update();
    sfx_play(SFX_ROAR);
    room_shake(1, 12);
}

// ---- spouts ----

static void spout_step(void) {
    u8 actor, cy;
    if (--K->fire_t) return;
    K->fire_t = FIRE_EVERY;
    actor = status_enemy_actor;
    status_enemy_actor = 0xFF;      // not any enemy's shot: no status quirks
    K->fire_n ^= 1;
    cy = K->fire_n ? SPOUT_B_CY : SPOUT_A_CY;
    projectile_spawn_enemy((i16)((u8)(KEYHALL_X0 + 2 * KEYHALL_CW) << 3) - 8,
        PYC(cy) + 4, -1, 0, 1);
    status_enemy_actor = actor;
    sfx_play(SFX_FIRE);
}

// ---- state ----

static void restore(void) {
    u8 i, j, s;
    u8 left[4];
    K->col = 0;
    K->want = 0xFF;
    K->ccx = 2;
    K->ccy = 1;
    K->held = 0;
    K->opened = 0;
    K->peds = KH_STAR;
    K->prog = 0;
    K->flags = 0;
    K->play_i = 0;
    K->play_t = 0;
    K->lit_t = 0;
    K->seal[0] = K->seal[1] = 0xFF;
    for (i = 0; i < 9; ++i) K->dirty[i] = 0;
    K->push_dir = 0xFF;
    K->push_t = 0;
    K->cool = 20;
    K->foot = 0xFF;
    K->fire_t = FIRE_EVERY;
    K->fire_n = 0;
    K->last_hp = player.hp;
    // The phrase: one of the 24 orders, by run seed and cell.
    for (i = 0; i < 4; ++i) left[i] = i;
    s = (u8)(((u8)run_state.run_seed ^ (u8)(run_state.run_seed >> 8)
        ^ (u8)(run_state.run_seed >> 16) ^ rime_cell) % 24);
    K->order = 0;
    for (i = 0; i < 4; ++i) {
        u8 f = (u8)(4 - i), pick;
        pick = (u8)(s % f);
        s = (u8)(s / f);
        K->order |= (u8)(left[pick] << (i << 1));
        for (j = pick; j + 1 < f; ++j) left[j] = left[(u8)(j + 1)];
    }
    beam_trace();
    K->beam_end = 0xFF;
    write_all();
}

// Footprint and the apron west of the doorway.
static u8 in_zone(u8 ex, u8 ey) {
    if (ex >= KEYHALL_X0 && ey >= KEYHALL_Y0) return 1;
    return (ex >= (u8)(KEYHALL_X0 - 4) && ey >= (u8)(KEYHALL_TY(0) - 1)
        && ey <= (u8)(KEYHALL_TY(0) + 2)) ? 1 : 0;
}

u8 keyhall_prepare(void) BANKED {
    u8 i, x, y, lost_alpha = 0;
    if (!procgen_current_room_is_large || room_world_width < ROOM_WIDE_W_PX
        || room_world_height < ROOM_WIDE_H_PX) return 0;
    // Decline (ordinary room) if something that must persist sits in the
    // footprint or its apron. Loose coins / hearts / MP are swept.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PICKUP) continue;
        if (in_zone((u8)((e->x + 8) >> 3), (u8)((e->y + 8) >> 3))
            && e->ai_data[0] != PICKUP_HEART_HALF
            && e->ai_data[0] != PICKUP_COIN_1
            && e->ai_data[0] != PICKUP_COIN_5
            && e->ai_data[0] != PICKUP_MP) return 0;
    }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        u8 id;
        if (!(e->flags & EF_ACTIVE)) continue;
        id = e->ai_data[0];
        // Basilisks own bank-1 OBJ tiles the hall's draw pass shares.
        if (e->type == ENT_ENEMY && (id == ENEMY_LEYBEAM
                || id == ENEMY_SUN_BASILISK || id == ENEMY_NOX_BASILISK)) {
            if (e->flags & EF_ALPHA) lost_alpha = 1;
            entity_kill(i);
            continue;
        }
        if (!in_zone((u8)((e->x + 8) >> 3), (u8)((e->y + 8) >> 3))) continue;
        if (e->type == ENT_PICKUP) { entity_kill(i); continue; }
        // Monsters stay in the room: they wait in the courtyard lane.
        if (e->type == ENT_ENEMY) {
            e->x = (i16)((u8)(2 + (i & 7)) << 3);
            e->y = (i16)((u8)(8 + ((i >> 3) & 1)) << 3);
        }
    }
    if (lost_alpha) enemy_pack_promote_heir();
    // Walls: the whole box, then the cells, then the doorway and spouts.
    for (y = KEYHALL_Y0; y < (u8)(KEYHALL_Y0 + 2 + 2 * KEYHALL_CH); ++y)
        for (x = KEYHALL_X0; x < (u8)(KEYHALL_X0 + 2 + 2 * KEYHALL_CW); ++x)
            wset(x, y, BGT_WALL);
    wset(KEYHALL_X0, KEYHALL_TY(0), BGT_FLOOR);
    wset(KEYHALL_X0, (u8)(KEYHALL_TY(0) + 1), BGT_FLOOR);
    wset((u8)(KEYHALL_X0 + 1 + 2 * KEYHALL_CW), KEYHALL_TY(SPOUT_A_CY), BGT_PILLAR);
    wset((u8)(KEYHALL_X0 + 1 + 2 * KEYHALL_CW), KEYHALL_TY(SPOUT_B_CY), BGT_PILLAR);
    // Always-open apron west of the doorway, out to the central trail.
    for (y = (u8)(KEYHALL_TY(0) - 1); y <= (u8)(KEYHALL_TY(0) + 2); ++y)
        for (x = (u8)(KEYHALL_X0 - 4); x < KEYHALL_X0; ++x)
            wset(x, y, BGT_FLOOR);
    restore();
    for (i = 0; i < 9; ++i) K->dirty[i] = 0;   // room_draw paints it all
    K->inside = 0;
    K->resets = K->refusals = K->moves = 0;
    rime_charge = 0;
    room_freeze_beats = 0;
    rime_live = 9;
    new_monsters_in_room = 1;
    return 1;
}

void keyhall_reset(void) BANKED {
    u8 i;
    // The seal pair goes back to the courtyard lane, never away.
    for (i = 0; i < 2; ++i)
        if (seal_alive(i)) {
            entities[K->seal[i]].x = (i16)((u8)(3 + i) << 3);
            entities[K->seal[i]].y = (i16)(8 << 3);
        }
    restore();
    // Puzzle state only: HP, MP and run-long Pack charges are untouched.
    player.x = (i16)((u8)(KEYHALL_X0 - 3) << 3);
    player.y = (i16)(((u8)KEYHALL_TY(0) << 3) - 4);
    if (player.iframes < 45) player.iframes = 45;
    K->last_hp = player.hp;
    K->resets++;
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

static void solve(void) {
    run_state.dungeon_puzzles |= RUN_RIME_SOLVED_BIT;
    write_char('V');
    sfx_play(SFX_PUZZLE);
    room_shake(1, 18);
    // Same reward as a mandatory puzzle: one physical Pack tool charge.
    // #1264: a puzzle's reward stays until the hero leaves the room.
    pickup_mark_persistent(pickup_spawn_item((u8)(22 + ((u8)run_state.run_seed + rime_cell) % 3),
        player.x, player.y));
}

void keyhall_tick(void) BANKED {
    u8 f, fx, fy, inside;
    new_monsters_in_room = 1;
    if (room_freeze_beats) room_freeze_beats = 0;
    if (K->cool) K->cool--;
    paint_step();

    fx = (u8)((player.x + 8) >> 3);
    fy = (u8)((player.y + 12) >> 3);
    inside = (fx >= KEYHALL_X0 && fx < (u8)(KEYHALL_X0 + 2 + 2 * KEYHALL_CW)
        && fy >= KEYHALL_Y0 && fy < (u8)(KEYHALL_Y0 + 2 + 2 * KEYHALL_CH)) ? 1 : 0;
    K->inside = inside;

    // A hit breaks the phrase being walked.
    if (player.hp < K->last_hp && K->prog) {
        K->prog = 0;
        notes_repaint();
        sfx_play_tone_miss();
    }
    K->last_hp = player.hp;

    phrase_tick();
    shots_step();
    if ((entity_anim_counter & (BEAM_EVERY - 1)) == 0) beam_update();
    light_step();
    if (K->want != 0xFF) apply_colour();
    if (!inside) { K->foot = 0xFF; return; }
    spout_step();

    f = foot_cell();
    if (f != K->foot) {
        K->foot = f;
        if (f != 0xFF) arrive(f);
    }
    seal_step(f);
    stands_step();
    press_step();

    if (f == CELL(5, 8)
        && !(run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT)) solve();
}
