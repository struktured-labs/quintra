#!/usr/bin/env python3
"""The balance bot follows a Push Seal's marked route.

A pebbled 2x2 square (BGT_FLOOR3) marks the turn, and a shove off that route
rewinds the crate (push_seal.c). The bot used to take the horizontal leg
first: on a vertical-first seal every shove was rewound until its 15 s stall
timer swapped the legs (22 tries here instead of 6).

Runs the bot's own puzzle_controller_step under lupa against a model of the
seal, both route orders and all four directions of each leg.
"""
import sys
from pathlib import Path

from lupa import LuaRuntime

BOT = (Path(__file__).resolve().parent / "quintra_balance_bot.lua").read_text()
KEYS = {0x10: (1, 0), 0x20: (-1, 0), 0x40: (0, -1), 0x80: (0, 1)}
TM, KIND, LOCKED, SX, SY = 0xD000, 0xC001, 0xC002, 0xC003, 0xC004


def bot():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
        DEBUG, PL, TM = false, 0xC100, {TM}
        PUZZLE_KIND, PUZZLE_LOCKED, SOCKET_X, SOCKET_Y = {KIND}, {LOCKED}, {SX}, {SY}
        MEM, emu = {{}}, {{}}
        function emu:read8(a) return MEM[a] or 0 end
        function body_goal_step(px, py, gx, gy) goal_x, goal_y = gx, gy; return 0 end
    """)
    a = BOT.index("function puzzle_controller_step(")
    b = BOT.index("    elseif kind == 2 and locked ~= 0 then", a)
    lua.execute(BOT[a:b] + "    end\nend\n")
    return lua


def solve(vertical_first, start, socket):
    """Shoves the bot needs, or None if it is still going after 60 tries."""
    lua = bot()
    g = lua.globals()
    mem = g.MEM
    (x, y), (sx, sy) = start, socket
    elbow = (x, sy) if vertical_first else (sx, y)
    mem[KIND], mem[LOCKED], mem[SX], mem[SY] = 1, 1, sx, sy
    for shoves in range(60):
        for ty in range(17):
            for tx in range(20):
                t = 20 if 0 <= tx - elbow[0] < 2 and 0 <= ty - elbow[1] < 2 else 1
                mem[TM + ty * 20 + tx] = t
        for i in range(4):
            mem[TM + (y + (i >> 1)) * 20 + x + (i & 1)] = 25 + i
        frame = shoves * 60
        g.puzzle_controller_step(3, 0, 0, frame)            # names its stance
        key = g.puzzle_controller_step(3, g.goal_x, g.goal_y, frame + 30)
        if key not in KEYS:
            continue        # it changed its mind about the stance
        dx, dy = KEYS[key]
        horizontal = (y == sy) if vertical_first else (x != sx)
        nx, ny = x + dx, y + dy
        wrong = abs(nx - sx) >= abs(x - sx) if horizontal else abs(ny - sy) >= abs(y - sy)
        x, y = start if wrong else (nx, ny)
        if (x, y) == socket:
            return shoves + 1
    return None


def main():
    for vertical_first in (False, True):
        for dx in (-3, -2, 2, 3):
            for dy in (-3, -2, 2, 3):
                got = solve(vertical_first, (9 - dx, 8 - dy), (9, 8))
                assert got == abs(dx) + abs(dy), (
                    f"vertical_first={vertical_first} legs {dx},{dy}: {got} shoves")
    print("[bot-push-route] PASS 32 seals solved in the fewest shoves, both route orders")
    return 0


if __name__ == "__main__":
    sys.exit(main())
