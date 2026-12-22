#!/usr/bin/env python3
"""#1511: the balance bot's Harkstone policy, checked against harkstone.c.

Lifts the policy (hark_pose_free through hark_keys) out of
scripts/quintra_balance_bot.lua and runs it under lupa on a model of the
224x136 arena: open floor inside a one-tile wall, each well's 48 px statue
box solid. It checks the geometry the policy relies on against harkstone.c's
own rules, restated here:

1. Every firing pose is outside every statue box (crush) and off every Floor
   Ripple arm cell of every well (rip_cell, rip_touch tests the feet box),
   and the strike from it crosses the target well's box (box_hit).
2. hark_goal_well names the well of the next breath landing. The model steps
   the wells in turn and counts hk_beat per landing (HK_BREATH_EVERY_EASY
   and HK_BREATH_EVERY, read from harkstone.h: 2 and 3 since #1657; the
   core opens on beat 0), as a quiet stone does.
3. hark_keys presses A only while hk_window is open, and in the window at
   the pose it strikes on alternate frames toward the stone.
4. hark_walk reaches every well's pose from a spread of start poses without
   ever entering a statue box.
Control: with QUINTRA_BOT_HARK=0 hark_keys hands the fight back (nil).
"""
from __future__ import annotations

import re
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()

# harkstone.c / harkstone_gen.h
ANCHOR = [(24, 48), (96, 32), (176, 72)]
WELL_T = [(2, 5), (11, 3), (21, 8)]
HK_W = HK_H = 6
BODY = HK_W * 8
RIP_REACH = 5
ARENA_W, ARENA_H = 224, 136
KEY_A, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 1, 16, 32, 64, 128

# The RAM the policy reads, at made-up addresses.
WELL, WINDOW, BEAT, DEAD = 0x10, 0x11, 0x12, 0x13


def chunk(start, end):
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


def boxes():
    return [(tx * 8, ty * 8) for tx, ty in WELL_T]


def in_box(x, y):
    """harkstone.c crush(): the statue box holds this pose."""
    return any(not (x + 13 < bx or x + 2 >= bx + BODY or y + 15 < by or y + 8 >= by + BODY)
               for bx, by in boxes())


def wall(x, y):
    """room.c tests the feet box (x+2..x+13, y+8..y+15) against the walls."""
    return x + 2 < 8 or y + 8 < 8 or x + 13 >= ARENA_W - 8 or y + 15 >= ARENA_H - 8


def rip_cells():
    """rip_cell() for every well, radius and arm (walls and wells skipped)."""
    cells = set()
    for w, (tx, ty) in enumerate(WELL_T):
        for r in range(1, RIP_REACH + 1):
            for k in range(8):
                half = k & 1
                arm = k >> 1
                if arm == 0:
                    x, y = tx + 2 + half, ty - r
                elif arm == 1:
                    x, y = tx + 2 + half, ty + HK_H - 1 + r
                elif arm == 2:
                    x, y = tx - r, ty + 2 + half
                else:
                    x, y = tx + HK_W - 1 + r, ty + 2 + half
                if x < 1 or y < 1 or y > 15 or x >= ARENA_W // 8 - 1:
                    continue
                if any(0 <= x - wx < HK_W and 0 <= y - wy < HK_H for wx, wy in WELL_T):
                    continue
                cells.add((w, x, y))
    return cells


def on_ripple(px, py, cells):
    """rip_touch(): the feet box against a spike cell."""
    return [(w, x, y) for w, x, y in cells
            if px + 13 >= x * 8 and px + 2 < x * 8 + 8
            and py + 15 >= y * 8 and py + 8 < y * 8 + 8]


def bot(mem, hark="1", easy=True):
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.read8 = lambda a: mem.get(int(a), 0)
    lua.execute("emu = { read8 = function(_, a) return read8(a) end }")
    g.QUINTRA_ARENA_W, g.QUINTRA_ARENA_H = ARENA_W, ARENA_H
    g.KEY_A, g.KEY_RIGHT, g.KEY_LEFT, g.KEY_UP, g.KEY_DOWN = (
        KEY_A, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN)
    lua.execute("CARD_DX, CARD_DY = {0, 1, 0, -1}, {-1, 0, 1, 0}")
    lua.execute("CARD_KEYS = {KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}")
    g.EASY = easy
    g.py_wall = lambda x, y: wall(int(x), int(y))
    g.py_box = lambda x, y: in_box(int(x), int(y))
    lua.execute("""
        function pixel_feet_blocked(x, y) return py_wall(x, y) and 1 or 0 end
        function pixel_body_obstacles(x, y) return 0 end
        function can_step(px, py, key)
            local nx, ny = px, py
            if key == KEY_RIGHT then nx = nx + 1
            elseif key == KEY_LEFT then nx = nx - 1
            elseif key == KEY_DOWN then ny = ny + 1
            elseif key == KEY_UP then ny = ny - 1 end
            return not py_wall(nx, ny) and not py_box(nx, ny)
        end
    """)
    lua.execute("os = { getenv = function(name) return ({"
                f"QUINTRA_HK_WELL_ADDR = '{WELL}', QUINTRA_HK_WINDOW_ADDR = '{WINDOW}',"
                f"QUINTRA_HK_BEAT_ADDR = '{BEAT}', QUINTRA_HK_DEAD_ADDR = '{DEAD}',"
                f"QUINTRA_BOT_HARK = '{hark}'"
                "})[name] end }")
    lua.execute(chunk("HK_WELL_ADDR = tonumber", "function quintra_giant_combat_keys("))
    return lua, g


def check_poses(g):
    cells = rip_cells()
    free = 0
    for k in range(3):
        bx, by = boxes()[k]
        for p in g.hark_poses(k + 1).values():
            x, y, aim = int(p[1]), int(p[2]), int(p[3])
            if not g.hark_pose_free(x, y) or g.hark_on_ripple(x, y):
                continue
            free += 1
            assert not in_box(x, y), f"well {k} pose ({x},{y}) is inside a statue box"
            hit = on_ripple(x, y, cells)
            assert not hit, f"well {k} pose ({x},{y}) stands on Ripple cells {hit}"
            # The strike lane, as the hero's 8 px centre band, must cross
            # box_hit's x range (bx+2, bx+46) or its y range (by, by+48).
            if aim in (KEY_UP, KEY_DOWN):
                assert x + 12 > bx + 2 and x + 4 < bx + BODY - 2, (k, x, y)
                assert (aim == KEY_UP) == (y > by), (k, x, y, "aims away")
            else:
                assert y + 12 > by and y + 4 < by + BODY, (k, x, y)
                assert (aim == KEY_LEFT) == (x > bx), (k, x, y, "aims away")
        assert any(g.hark_pose_free(int(p[1]), int(p[2])) and not g.hark_on_ripple(int(p[1]), int(p[2]))
                   for p in g.hark_poses(k + 1).values()), f"well {k}: no safe pose"
    return free


def check_goal(lua, g, mem, period):
    """A quiet stone: wells in turn, beat per landing, open on beat 0."""
    w, beat = 0, 0
    landings = []
    for _ in range(3 * period + 3):
        w = (w + 1) % 3
        beat = (beat + 1) % period
        landings.append((w, beat))
    for i, (w, beat) in enumerate(landings[:-period]):
        mem[BEAT] = beat
        nxt = next(lw for lw, lb in landings[i + 1:] if lb == 0)
        if beat == 0:
            assert g.hark_goal_well(w, True) == w, "open: stand at the open well"
        got = g.hark_goal_well(w, False)
        assert got == nxt, f"landing {i} at well {w} beat {beat}: goal {got}, next breath at {nxt}"


def check_fire(lua, g, mem):
    """A only while the window is open; alternate-frame strikes at the pose."""
    mem.update({WELL: 1, DEAD: 0, BEAT: 0})
    lua.execute("hark_seen_well = nil")
    target = lua.table_from({"x": ANCHOR[1][0], "y": ANCHOR[1][1]})
    pose = min((p for p in g.hark_poses(2).values()
                if g.hark_pose_free(int(p[1]), int(p[2])) and not g.hark_on_ripple(int(p[1]), int(p[2]))),
               key=lambda p: (int(p[1]), int(p[2])))
    x, y, aim = int(pose[1]), int(pose[2]), int(pose[3])
    mem[WINDOW] = 0
    shut = [g.hark_keys(target, x, y, f) for f in range(8)]
    assert all(k is not None and not (k & KEY_A) for k in shut), f"A on the shut stone: {shut}"
    mem[WINDOW] = 30
    lua.execute("hark_seen_well = nil")
    keys = [g.hark_keys(target, x, y, f) for f in range(8)]
    assert keys[0::2] == [KEY_A + aim] * 4 and keys[1::2] == [aim] * 4, keys
    # Another giant (not at a well anchor), or a dead stone: not ours.
    other = lua.table_from({"x": 50, "y": 50})
    assert g.hark_keys(other, x, y, 0) is None
    mem[DEAD] = 1
    assert g.hark_keys(target, x, y, 0) is None
    mem[DEAD] = 0


def check_walk(g):
    starts = [(x, y) for x in range(0, ARENA_W - 16, 12) for y in range(0, ARENA_H - 16, 10)
              if not in_box(x, y) and not wall(x, y)]
    moves = {KEY_RIGHT: (1, 0), KEY_LEFT: (-1, 0), KEY_DOWN: (0, 1), KEY_UP: (0, -1)}
    walked = 0
    for k in range(3):
        for p in g.hark_poses(k + 1).values():
            gx, gy = int(p[1]), int(p[2])
            if not g.hark_pose_free(gx, gy) or g.hark_on_ripple(gx, gy):
                continue
            for sx, sy in starts:
                x, y = sx, sy
                for _ in range(600):
                    key = int(g.hark_walk(x, y, gx, gy))
                    if key == 0:
                        break
                    dx, dy = moves[key]
                    if g.can_step(x, y, key):
                        x, y = x + dx, y + dy
                    assert not in_box(x, y), (k, gx, gy, sx, sy, x, y)
                assert abs(x - gx) <= 1 and abs(y - gy) <= 1, (
                    f"well {k} pose ({gx},{gy}) from ({sx},{sy}) stopped at ({x},{y})")
                walked += 1
    return walked, len(starts)


def main():
    for f in ("scripts/run_balance_bot.sh", "scripts/balance_sweep.py"):
        text = (ROOT / f).read_text()
        for name in ("QUINTRA_HK_WELL_ADDR", "QUINTRA_HK_WINDOW_ADDR",
                     "QUINTRA_HK_BEAT_ADDR", "QUINTRA_HK_DEAD_ADDR"):
            assert name in text, f"{f} must pass {name}"
    mem = {}
    lua, g = bot(mem)
    free = check_poses(g)
    hdr = (ROOT / "src/game/harkstone.h").read_text()
    every = {k: int(re.search(rf"#define {k}\s+(\d+)", hdr).group(1))
             for k in ("HK_BREATH_EVERY_EASY", "HK_BREATH_EVERY")}
    for easy, period in ((True, every["HK_BREATH_EVERY_EASY"]),
                         (False, every["HK_BREATH_EVERY"])):
        elua, eg = bot(mem, easy=easy)
        check_goal(elua, eg, mem, period)
    check_fire(lua, g, mem)
    walked, starts = check_walk(g)
    clua, cg = bot(mem, hark="0")
    mem.update({WELL: 1, DEAD: 0, WINDOW: 30})
    target = clua.table_from({"x": ANCHOR[1][0], "y": ANCHOR[1][1]})
    assert cg.hark_keys(target, 100, 100, 0) is None, "QUINTRA_BOT_HARK=0 must hand back"
    print(f"[bot-harkstone] PASS: {free} free firing poses clear of the statue boxes and "
          f"every Ripple arm; next-breath well right on Easy and Normal; A only while "
          f"open; {walked} walks from {starts} starts reach their pose")


if __name__ == "__main__":
    main()
