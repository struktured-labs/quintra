#!/usr/bin/env python3
"""The balance bot follows a Push Seal's long route (#2065).

A Push Seal's route is one of push_seal.c's shapes, mirrored, from the start
and shape byte the cart keeps in rune_order. The bot reads them (and the
shape table from push_seal.c itself) and shoves along the route.

Runs the bot's own puzzle_controller_step under lupa against a model of the
seal (push_seal.c's rules): a shove onto the route's next tile plays its
note; reaching the gold early puts the crate back. Every one of the 64
routes (16 shapes, four mirrors) must be solved in exactly its own shoves,
and a crate knocked one tile off its route must be brought back and solved.
"""
import sys
from pathlib import Path

from lupa import LuaRuntime

import quintra_push_seal as qps

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEYS = {0x10: (1, 0), 0x20: (-1, 0), 0x40: (0, -1), 0x80: (0, 1)}
TM, KIND, LOCKED, SX, SY, ROUTE = 0xD000, 0xC001, 0xC002, 0xC003, 0xC004, 0xC010


def bot():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
        DEBUG, PL, TM = false, 0xC100, {TM}
        PUZZLE_KIND, PUZZLE_LOCKED, SOCKET_X, SOCKET_Y = {KIND}, {LOCKED}, {SX}, {SY}
        PUSH_ROUTE, PUSH_SEAL_C = {ROUTE}, "{ROOT / 'src/game/push_seal.c'}"
        MEM, emu = {{}}, {{}}
        function emu:read8(a) return MEM[a] or 0 end
        function body_goal_step(px, py, gx, gy) goal_x, goal_y = gx, gy; return 0 end
    """)
    a = BOT.index("push_seal_shapes = nil")
    b = BOT.index("    elseif kind == 2 and locked ~= 0 then", a)
    lua.execute(BOT[a:b] + "    end\nend\n")
    return lua


def solve(shape, mx, my, knock=None):
    """Shoves the bot needs, or None if it is still going after 80 tries."""
    start, ways, tiles = qps.route(shape, mx, my)
    lua = bot()
    g = lua.globals()
    mem = g.MEM
    gold = tiles[-1]
    mem[KIND], mem[LOCKED], mem[SX], mem[SY] = 1, 1, gold[0], gold[1]
    mem[ROUTE], mem[ROUTE + 1] = start
    mem[ROUTE + 2] = shape | (0x40 if mx else 0) | (0x80 if my else 0)
    x, y = start
    notes = 0
    if knock:                       # off the route before the first shove
        x, y = x + knock[0], y + knock[1]
    for shoves in range(80):
        mem[ROUTE + 4] = notes
        for ty in range(17):
            for tx in range(20):
                mem[TM + ty * 20 + tx] = 1
        for i in range(4):
            mem[TM + (y + (i >> 1)) * 20 + x + (i & 1)] = 25 + i
        frame = shoves * 60
        g.puzzle_controller_step(3, 0, 0, frame)            # names its stance
        key = g.puzzle_controller_step(3, g.goal_x, g.goal_y, frame + 30)
        if key not in KEYS:
            continue
        dx, dy = KEYS[key]
        x, y = x + dx, y + dy
        if (x, y) == tiles[notes]:
            notes += 1
            if notes == len(tiles):
                return shoves + 1
        elif (x, y) == gold:        # the gold with the wrong tune: back
            x, y, notes = start[0], start[1], 0
    return None


def main():
    for shape in range(16):
        for mx in (0, 1):
            for my in (0, 1):
                n = len(qps.route(shape, mx, my)[1])
                got = solve(shape, mx, my)
                assert got == n, f"shape {shape} mirror {mx},{my}: {got} shoves, route {n}"
    # Knocked one tile off its start, the crate is shoved back first.
    for knock in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        n = len(qps.route(0, 0, 0)[1])
        got = solve(0, 0, 0, knock)
        assert got == n + 1, f"knocked {knock}: {got} shoves, want {n + 1}"
    print("[bot-push-route] PASS 64 routes solved in their own shoves; a knocked "
          "crate is brought back")
    return 0


if __name__ == "__main__":
    sys.exit(main())
