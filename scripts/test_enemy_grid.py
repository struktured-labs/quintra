#!/usr/bin/env python3
"""enemy_grid_clear answers as the nine-point step check did (#1843).

Compiles src/game/enemy_grid.c for the host next to the lookups it replaced,
cut from src/game/room_world.c (room_tile_at_wide, room_tile_walkable, and the C
that room_tile_at_px's assembly quotes), and asks both about every place a body
can stand, for each hitbox class, on random maps in every kind of room: compact,
a Colossus arena, a wide, a tall and a wide and tall world. Also: the table is the predicate for
all 128 tiles, the hero's quick yes (room_step.c,
room_collision.c) is all twelve samples walkable, and enemy_try_step still sends every body but the Flutterbat here.

Run: python3 scripts/test_enemy_grid.py
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_tmp import tmp_root  # noqa: E402

WORLD = (ROOT / "src/game/room_world.c").read_text()
STEP = (ROOT / "src/game/enemy_ai.c").read_text()

GB_H = """
#include <stdint.h>
#define BANKED
#define NONBANKED
#define __naked
"""

MAIN = r"""
#include <stdio.h>
#include <stdlib.h>
#include "game/enemy_grid.c"
u8 room_tilemap[ROOM_H][ROOM_W];
u8 room_world_extension[ROOM_H][ROOM_WIDE_EXT_TILES];
u8 room_world_bottom[ROOM_WIDE_BOTTOM_ROWS][ROOM_WIDE_W_TILES];
@DECL@
static u8 cleared, rush_active;
static u8 run_state_was_cleared_boss(void) { return cleared; }
@WIDE@
u8 room_tile_at_px(i16 px, i16 py) { u8 tx, ty; @PX@ }
@WALK@
static u8 at(int x, int y) { return room_tile_walkable(room_tile_at_px((i16)x, (i16)y)); }
/* enemy_try_step before #1843 */
static u8 nine(int nx, int ny, int ex, int ey) {
    if (!at(nx + 1, ny + 1) || !at(nx + ex, ny + 1)
        || !at(nx + 1, ny + ey) || !at(nx + ex, ny + ey)) return 0;
    if (ex == 14 && (!at(nx + 8, ny + 1) || !at(nx + 8, ny + ey))) return 0;
    if (ey == 14 && (!at(nx + 1, ny + 8) || !at(nx + ex, ny + 8))) return 0;
    if (ex == 14 && ey == 14 && !at(nx + 8, ny + 8)) return 0;
    return 1;
}
/* room_step.c's twelve samples, each of them plain walkable ground */
static u8 twelve(int nx, int y) {
    static const u8 dx[3] = { 2, 8, 13 }, dy[4] = { 0, 7, 8, 15 };
    int i;
    for (i = 0; i < 12; ++i) if (!at(nx + dx[i % 3], y + dy[i / 3])) return 0;
    return 1;
}
static u8 tile(int solid) {            /* mostly floor, some of everything */
    int r = rand() % 100;
    return (u8)((r >= solid ? BGT_FLOOR : rand() % 128) | (rand() & 1 ? 0x80 : 0));
}
int main(void) {
    static const int world[5][2] = { {160, 136}, {224, 136}, {248, 136}, {248, 248}, {160, 248} };
    long n = 0, open = 0;
    int w, round, x, y, e, t, i;
    for (t = 0; t < 128; ++t)
        if (!!enemy_grid_walk[t] != !!room_tile_walkable((u8)t)) { printf("tile %d\n", t); return 1; }
    for (i = 0; i < 5; ++i) {              /* the hero's whole-body obstacles */
        static const u8 solid[5] = { BGT_PILLAR, BGT_BLOCK, BGT_BLOCK_TR, BGT_BLOCK_BL, BGT_BLOCK_BR };
        if (enemy_grid_walk[solid[i]]) { printf("obstacle %d\n", solid[i]); return 1; }
    }
    for (w = 0; w < 5; ++w)
        for (round = 0; round < 60; ++round) {
            srand(w * 1000 + round);
            cleared = round & 1; rush_active = round >> 1 & 1;
            room_world_width = world[w][0]; room_world_height = world[w][1];
            for (i = 0; i < ROOM_H * ROOM_W; ++i) room_tilemap[0][i] = tile(round % 12 * 4);
            for (i = 0; i < ROOM_H * ROOM_WIDE_EXT_TILES; ++i) room_world_extension[0][i] = tile(round % 12 * 4);
            for (i = 0; i < ROOM_WIDE_BOTTOM_ROWS * ROOM_WIDE_W_TILES; ++i) room_world_bottom[0][i] = tile(round % 12 * 4);
            for (e = 0; e < 4; ++e) {
                int ex = e & 1 ? 14 : 6, ey = e & 2 ? 14 : 6;
                for (y = 8; y + ey < room_world_height; ++y)
                    for (x = 8; x + ex < room_world_width; ++x) {
                        u8 a = nine(x, y, ex, ey), b = enemy_grid_clear((u8)x, (u8)y, (u8)ex, (u8)ey);
                        ++n; open += a;
                        if (!a != !b) { printf("world %d round %d (%d, %d) box %d,%d: nine points %d, cells %d\n",
                                               w, round, x, y, ex, ey, a, b); return 1; }
                    }
            }
            for (y = 0; y <= room_world_height - 16; ++y)
                for (x = 0; x <= room_world_width - 16; ++x) {
                    u8 a = twelve(x, y), b = enemy_grid_clear((u8)(x + 1), (u8)(y - 1), 12, 16);
                    ++n; open += a;
                    if (!a != !b) { printf("world %d round %d hero (%d, %d): twelve points %d, cells %d\n",
                                           w, round, x, y, a, b); return 1; }
                }
        }
    printf("%ld places, %ld open\n", n, open);
    return open < n / 20 || open > n - n / 20;      /* both answers must be asked for */
}
"""


def body(name):
    m = re.search(rf"^(?:static )?u8 {name}\([^)]*\)[^{{]*\{{.*?^\}}", WORLD, re.S | re.M)
    return m.group(0)


def main():
    quoted = WORLD[WORLD.index("//   if (px < 0 || py < 0) return BGT_WALL;"):]
    quoted = quoted[:quoted.index("// sdcccall(1)")]
    px = "\n".join(line[2:] for line in quoted.splitlines())
    room_h = (ROOT / "src/game/room.h").read_text()
    decl = "\n".join(re.sub(r"\bextern\b", "", line) for line in room_h.splitlines()
                     if re.match(r"extern \w+\s+room_world_(width|height)\b", line))
    src = MAIN
    for k, v in (("@WIDE@", body("room_tile_at_wide")), ("@PX@", px), ("@WALK@", body("room_tile_walkable")),
                 ("@DECL@", decl)):
        src = src.replace(k, v)
    with tempfile.TemporaryDirectory(dir=tmp_root()) as d:
        d = Path(d)
        (d / "gb").mkdir()
        (d / "gb/gb.h").write_text(GB_H)
        (d / "gb/cgb.h").write_text("")
        (d / "main.c").write_text(src)
        cc = subprocess.run([os.environ.get("CC", "cc"), "-O1", "-w", "-I", str(d), "-I", str(ROOT / "src"),
                             str(d / "main.c"), "-o", str(d / "t")], capture_output=True, text=True)
        assert cc.returncode == 0, cc.stderr[-2000:]
        run = subprocess.run([str(d / "t")], capture_output=True, text=True)
    assert run.returncode == 0, f"enemy_grid_clear is not the old rule: {run.stdout}"
    step = STEP[STEP.index("u8 enemy_try_step("):]
    step = step[:step.index("\n}\n")]
    assert re.search(r"== ENEMY_FLUTTERBAT\).*\} else if \(!enemy_grid_clear\(\(u8\)nx, \(u8\)ny", step, re.S), (
        "enemy_try_step no longer asks enemy_grid_clear")
    hero = (ROOT / "src/game/room_step.c").read_text()
    assert "if (enemy_grid_clear((u8)(nx + 1), (u8)(y - 1), 12, 16)) return 1;" in hero, (
        "room_player_step_allowed no longer asks enemy_grid_clear for the hero's box")
    clear = (ROOT / "src/game/room_collision.c").read_text()
    assert "if (enemy_grid_clear((u8)(x + 1), (u8)(y - 1), 12, 16)) return 1;" in clear, (
        "room_player_position_clear no longer asks enemy_grid_clear for the hero's box")
    print(f"[enemy-grid] PASS {run.stdout.strip()}: the cells under a body answer as its nine points did")


if __name__ == "__main__":
    main()
