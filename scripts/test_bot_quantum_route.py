#!/usr/bin/env python3
"""The bot's exact route moves the way the cart does (#1316).

room.c moves the hero floor(move_acc / 5) one-pixel steps a frame and stops
at the first blocked pixel. At SPD 10 that is exactly 2 px every frame, so
walking never changes the hero's parity; only a stop against scenery does.
The balance bot's exact_body_goal_step searched 1-px moves. In a stage-7
rune room it routed through a lane at an odd y that a 2-px mover can only
enter by stopping against a wall: from 84 the route said UP and the hero
landed on 82, from 82 it said DOWN and it landed on 84, for 6,400 frames
(the Wolfkin boss contract's "live-combat stall").

This test runs the bot's own exact_body_goal_step under lupa on a stub map:
a 1-px lane at odd y=51, and a notch east of it whose ceiling stops a
rising hero on y=51. A stub cart moves the hero like room.c (2 steps a
frame, stop at the first blocked pixel). The bot must cross the lane and
reach the goal; the control, the old 1-px search, ping-pongs at the lane
mouth and never does. A third arm checks SPD 7 (no fixed quantum) still
uses the 1-px search and arrives on an open map.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
PL, RS = 0xC400, 0xC600
W, H = 160, 136
LANE_Y = 51
START = (101, 52)
GOAL = (11, 51)
QUANTUM_LINE = re.compile(r"    local quantum = [^\n]*\n")


def blocked(x, y, walls):
    """The hero's top-left position collides (the stub cart's whole rule)."""
    if x < 0 or y < 0 or x > W - 16 or y > H - 16:
        return True
    if walls and 25 <= x <= 100 and y != LANE_Y:
        return True   # the 1-px lane
    if walls and 108 <= x <= 113 and y < LANE_Y:
        return True   # the notch whose ceiling stops a rising hero on y=51
    return False


def harness(spd, walls=True, old_search=False):
    chunk = BOT[BOT.index("function exact_body_goal_step"):
                BOT.index("function body_goal_step")]
    assert len(QUANTUM_LINE.findall(chunk)) == 1, "quantum line moved"
    if old_search:
        chunk = QUANTUM_LINE.sub("    local quantum = 1\n", chunk)
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.blocked_px = lambda x, y: blocked(int(x), int(y), walls)
    mem = {PL + 7: spd}
    g.read8 = lambda a: mem.get(int(a), 0)
    lua.execute(f"""
        KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = {KEY_RIGHT}, {KEY_LEFT}, {KEY_UP}, {KEY_DOWN}
        CARD_DX, CARD_DY = {{0, 1, 0, -1}}, {{-1, 0, 1, 0}}
        CARD_KEYS = {{KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}}
        QUINTRA_ARENA_W, QUINTRA_ARENA_H = {W}, {H}
        PL, RS, DEBUG = {PL}, {RS}, false
        FIXTURE_STEP_MARGIN = 2
        emu = {{ read8 = function(_, a) return read8(a) end }}
        body_goal_pixel_routes, body_goal_pixel_route_count = {{}}, 0
        body_goal_quantum_misses = {{}}
        function puzzle_kind_now() return 0 end
        function body_on_spike(_, _) return false end
        -- The route field compares the terrain; this map never changes.
        KILN_ON = 0
        function tile_at_px(_, _) return 1 end
        function walkable(_) return true end
        function pixel_full_body_obstacle(_, _) return false end
        function can_step(px, py, key)
            local nx, ny = px, py
            if key == KEY_RIGHT then nx = nx + 1
            elseif key == KEY_LEFT then nx = nx - 1
            elseif key == KEY_DOWN then ny = ny + 1
            elseif key == KEY_UP then ny = ny - 1 end
            return not blocked_px(nx, ny)
        end
    """)
    lua.execute(chunk)
    return g


def drive(g, spd, walls=True, budget=600):
    """Feed the route's keys to a room.c-style mover; return frames or None."""
    x, y = START
    acc = 0
    for frame in range(budget):
        if abs(x - GOAL[0]) <= 1 and abs(y - GOAL[1]) <= 1:
            return frame
        key = g.exact_body_goal_step(x, y, GOAL[0], GOAL[1])
        if key is None or key == 0:
            return None
        dx = {KEY_RIGHT: 1, KEY_LEFT: -1}.get(int(key), 0)
        dy = {KEY_DOWN: 1, KEY_UP: -1}.get(int(key), 0)
        acc += spd
        steps, acc = acc // 5, acc % 5
        for _ in range(steps):
            if blocked(x + dx, y + dy, walls):
                break
            x, y = x + dx, y + dy
    return None


def main():
    assert all(not blocked(x, LANE_Y, True) for x in range(25, 101)), "lane closed"
    assert blocked(START[0] - 1, START[1], True), "start must face the wall"
    fixed = drive(harness(10), 10)
    assert fixed is not None, "SPD 10: the bot never crossed the 1-px lane"
    old = drive(harness(10, old_search=True), 10)
    assert old is None, (
        f"control: the old 1-px search crossed the lane in {old} frames, "
        "so this map no longer reproduces #1316")
    slow = drive(harness(7, walls=False), 7)
    assert slow is not None, "SPD 7 on an open map: the 1-px search never arrived"
    print(f"[bot-quantum-route] SPD 10 crossed the odd-row lane in {fixed} frames; "
          f"the old 1-px search ping-pongs (control); SPD 7 arrives in {slow}")


if __name__ == "__main__":
    sys.exit(main())
