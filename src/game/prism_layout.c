#pragma bank 16   /* moved off bank 55: #1730 and #1729 together overflowed it by 1477 bytes */
// The Prism Toggle chambers (#1728): their rooms, switches and gate wiring.
//
// This file is the single source of truth. The Rust mirror
// (tools/crates/quintra-procgen/src/prism_toggle.rs) parses it between the
// PRISM-TEMPLATES markers and proves, for every chamber and its mirror
// image, that it is solvable with base movement and melee, that its only
// shortest solution is its stage band's (tier 0, Stage 1: 1-2; tier 1,
// Stages 2-3: 1-2-1; tier 2, Stages 4-6: 1-2-1-3; tier 3, Stages 7-9:
// 1-2-3-2-1), that no solution needs fewer return trips, and that no room
// and gate state is a dead end even when shots or bombs flip switches from
// range. scripts/test_pilot_puzzles.py checks the depth for every hero's own
// strike, diagonal shots included.
//
// Legend: '#' wall, '.' floor, 'a'..'e' gate, '1'..'3' switch, 'G' goal seal.
// The wide court around the chamber is cleared to an open ring that touches
// every doorway; a gap in the chamber's border makes a hall part of the ring.

#include <gb/gb.h>

#include "core/types.h"
#include "game/prism_toggle.h"

// PRISM-TEMPLATES-BEGIN
#define PRISM_TEMPLATE_COUNT 11
static const char prism_templates[PRISM_TEMPLATE_COUNT][PRISM_H][PRISM_W + 1] = {
    /* tier 0 : 1 opens the way in; 2 shuts it and opens the seal */
    {
        "############",
        "a....#......",
        "a....#......",
        "#..2.#.....#",
        "#....#.....#",
        "#bb######..#",
        "1....#.....#",
        "#....#.....#",
        "#.GG.#.....#",
        "#.GG.#.....#",
        "############",
    },
    /* tier 0 : the way on stands open until you go for it */
    {
        "############",
        ".....#.....a",
        ".....#.....a",
        "#....#..2..#",
        "#....#.....#",
        "#..######bb#",
        "#....#.....1",
        "#....#.....#",
        "#....#..GG.#",
        "#....#..GG.#",
        "############",
    },
    /* tier 1 : in for 2, back out to 1, in again */
    {
        "############",
        ".....#.....a",
        ".....#.....a",
        "#....#..2..#",
        "#....#.....#",
        "#########bb#",
        "#....#.....1",
        "#....#.....#",
        "#.GG.c.....#",
        "#.GG.c.....#",
        "############",
    },
    /* tier 1 : 1 shuts both ways on */
    {
        "############",
        "#....b.....a",
        "#....b.....a",
        "#....#..2..#",
        "1....#.....#",
        "#cc#########",
        "#....#.....#",
        "#....#.....#",
        "#.GG.#......",
        "#.GG.#......",
        "############",
    },
    /* tier 1 : the first one, turned about */
    {
        "############",
        "#....c.....#",
        "#....c.....#",
        "#....#..GG.#",
        "1....#..GG.#",
        "#bb#########",
        "#....#.....#",
        "#..2.#.....#",
        "a....#......",
        "a....#......",
        "############",
    },
    /* tier 2 : 1 takes away what 2 gave */
    {
        "############",
        "#....b.....a",
        "#....b.....a",
        "#....#..2..#",
        "1....#.....#",
        "#cc#########",
        "#....#.....#",
        "#..3.#.....#",
        "#....d..GG.#",
        "#....d..GG.#",
        "############",
    },
    /* tier 2 : 3 is worth nothing while 1 stands */
    {
        "############",
        "#....d.....#",
        "#....d.....#",
        "#.GG.#..3..#",
        "#.GG.#.....#",
        "#########cc#",
        "#....#.....1",
        "#..2.#.....#",
        "a....b.....#",
        "a....b.....#",
        "############",
    },
    /* tier 2 : the near hall answers to 1 and 3 */
    {
        "############",
        "a....c.....b",
        "a....c.....b",
        "#..2.#..3..#",
        "#....#.....#",
        "1###########",
        "#....#.....#",
        "#....#.....#",
        "d.GG.#......",
        "d.GG.#......",
        "############",
    },
    /* tier 3 : down through 2 to 3 and all the way back up */
    {
        "############",
        "a....b.....d",
        "a....b.....d",
        "#.2..#..3..#",
        "#....#....##",
        "#cc########1",
        "#....#.....#",
        "#....#.....#",
        "#.GG.#......",
        "#.GG.#......",
        "############",
    },
    /* tier 3 : the same climb from below */
    {
        "############",
        "#....#......",
        "#....#......",
        "#.GG.#.....#",
        "#.GG.#.....#",
        "#cc########1",
        "#....#....##",
        "#.2..#..3..#",
        "a....b.....d",
        "a....b.....d",
        "############",
    },
    /* tier 3 : the climb on its side */
    {
        "############",
        "d....#......",
        "d....#......",
        "#.3..#.....#",
        "##...#.....#",
        "1##bb#######",
        "##...#.....#",
        "#.2..#.....#",
        "a....c..GG.#",
        "a....c..GG.#",
        "############",
    },
};
static const u8 prism_template_tier[PRISM_TEMPLATE_COUNT] = { 0, 0, 1, 1, 1, 2, 2, 2, 3, 3, 3 };
// The switches (bit 0: '1', bit 1: '2', bit 2: '3') that flip gate a, b, c,
// d, e. Two bits: the gate is coupled. 0: the chamber has no such gate.
static const u8 prism_gate_sw[PRISM_TEMPLATE_COUNT][PRISM_GATES] = {
    { 0x03, 0x02, 0x00, 0x00, 0x00 },
    { 0x01, 0x03, 0x00, 0x00, 0x00 },
    { 0x01, 0x02, 0x03, 0x00, 0x00 },
    { 0x01, 0x03, 0x01, 0x00, 0x00 },
    { 0x01, 0x02, 0x03, 0x00, 0x00 },
    { 0x05, 0x03, 0x01, 0x04, 0x00 },
    { 0x05, 0x06, 0x05, 0x04, 0x00 },
    { 0x05, 0x04, 0x02, 0x04, 0x00 },
    { 0x01, 0x03, 0x01, 0x04, 0x00 },
    { 0x01, 0x03, 0x01, 0x04, 0x00 },
    { 0x01, 0x03, 0x01, 0x04, 0x00 },
};
// Gates raised on arrival (bit 0: gate a).
static const u8 prism_gate_up[PRISM_TEMPLATE_COUNT] = {
    0x03, 0x01, 0x07, 0x01, 0x07, 0x09, 0x0B, 0x0D, 0x09, 0x09, 0x09,
};
// PRISM-TEMPLATES-END

void prism_layout_load(u32 seed, u8 bosses_beaten, u8 *gate_sw) BANKED {
    u8 tier = (bosses_beaten == 0) ? 0 : (bosses_beaten <= 2) ? 1
        : (bosses_beaten <= 5) ? 2 : 3;
    u8 ids[PRISM_TEMPLATE_COUNT];
    u8 count = 0, i, x, y, pick;
    for (i = 0; i < PRISM_TEMPLATE_COUNT; ++i)
        if (prism_template_tier[i] == tier) ids[count++] = i;
    pick = ids[(u8)(seed >> 8) % count];
    prism_mirror = (seed & 0x10) ? 1 : 0;
    prism_raised = prism_gate_up[pick];
    for (i = 0; i < PRISM_SWITCHES; ++i) prism_flips[i] = 0;
    for (x = 0; x < PRISM_GATES; ++x) {
        u8 sw = prism_gate_sw[pick][x];
        gate_sw[x] = sw;
        for (i = 0; i < PRISM_SWITCHES; ++i)
            if (sw & (u8)(1 << i)) prism_flips[i] |= (u8)(1 << x);
    }
    for (y = 0; y < PRISM_H; ++y)
        for (x = 0; x < PRISM_W; ++x)
            prism_class[y][x] = (u8)prism_templates[pick][y]
                [prism_mirror ? (PRISM_W - 1 - x) : x];
}
