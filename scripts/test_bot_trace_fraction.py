#!/usr/bin/env python3
"""The mGBA bot's observation trace takes a bullet-kit shot (#1766).

A kit shot flies at a fraction of a pixel. The trace printed its speed with
%d, which raises in Lua 5.4: every traced run that met one died at once with
"no CSV row" (#1794's contracts). This lifts observe_trace and
quintra_kit_velocity out of the bot and gives them one, under lupa's 5.4.

  uv run --with lupa python scripts/test_bot_trace_fraction.py
"""
from pathlib import Path

from lupa.lua54 import LuaRuntime

BOT = (Path(__file__).resolve().parent / "quintra_balance_bot.lua").read_text()


def chunk(start):
    a = BOT.index(start)
    return BOT[a:BOT.index("\nend\n", a) + 5]


def main():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""
        mem = {[0x17] = 0xD1, [1] = 0x81, [5] = 0x40, [9] = 0x80}
        emu = {read8 = function(_, a) return mem[a] or 0 end}
        OBS_TRACE_OUT, obs_rows = "x", {}
    """)
    lua.execute(chunk("function quintra_kit_velocity("))
    lua.execute(chunk("function observe_trace("))
    lua.execute("""
        kx, ky = quintra_kit_velocity(0, -3, 1)
        shot = {x = 40, y = 50, vx = kx, vy = ky, d = 12, hit_in = 3}
        function quintra_nearest_hostile_projectile() return shot end
        observe_trace(8, 1, 0, 0, 60, 70, 10, 10, 4, 4, nil, shot, 1, 9, 2, 0, 0, 0)
    """)
    g = lua.globals()
    assert (g.kx, g.ky) == (-2.75, 1.5), (g.kx, g.ky)
    row = g.obs_rows[1].split(",")
    assert len(row) == 33 and all(v.lstrip("-").isdigit() for v in row), row
    assert row[20:22] == ["-3", "1"] and row[24:26] == ["-3", "1"], row
    print("[bot-trace-fraction] PASS a 2.75 px shot is traced in whole pixels")


if __name__ == "__main__":
    main()
