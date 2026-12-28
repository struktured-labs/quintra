#!/usr/bin/env python3
"""The balance bot bats a pearl back (#1910, QuintraPearl in the bot).

Runs the bot's own function under lupa with a stub cart, a pearl flying at the
hero as the kit moves it, against bullet_bat.c's own rule: a new press of A
swings for KIT_BAT_SWING passes and then rests until KIT_BAT_REST; a pearl
goes back when its centre is within KIT_BAT_REACH of the hero's on both axes.

  * at all the speeds The Unnamer throws, from eight sides, whatever the plan
    was holding, the pearl is batted before it touches the hero;
  * with none near, or one flying away, or one already batted, the plan's own
    keys pass through untouched.

usage: uv run --with lupa python scripts/test_bot_pearl.py
"""
import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KIT = (ROOT / "src/game/bullet_kit.h").read_text()
C = {n: int(v) for n, v in re.findall(r"#define (KIT_BAT_\w+) +(\d+)u", KIT)}
KEY_A, KEY_B, KEY_RIGHT = 1, 2, 16
EN = 0xC100
HERO = (100, 80)
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def bot(mem):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().read = lambda a: mem.get(a, 0)
    lua.execute("emu = {}; function emu:read8(a) return read(a) end; EN = 0xC100; KEY_A = 1")
    start = BOT.index("QuintraPearl = {held = 0}")
    lua.execute(BOT[start:BOT.index("-- Keep raw hostile-projectile context", start)])
    return lua.globals().QuintraPearl.filter


def pearl(mem, x, y, vx, vy, flags=0x87, marker=0xD1):
    e = EN + 5 * 28
    mem.update({e: 1, e + 1: flags, e + 3: int(x) & 255, e + 7: int(y) & 255,
                e + 10: int(vx // 1) & 255, e + 11: int(vy // 1) & 255, e + 15: 8, e + 23: marker})


def fly(speed, side, plan):
    mem = {}
    keys = bot(mem)
    dx, dy = side
    x, y = HERO[0] + dx * 80, HERO[1] + 4 + dy * 80
    swing = rest = last = 0
    for n in range(200):
        x -= dx * speed
        y -= dy * speed
        pearl(mem, x, y, -dx * speed, -dy * speed)
        k = keys(HERO[0], HERO[1], plan(n))
        if rest:
            rest -= 1
        elif k & KEY_A and not last & KEY_A and not k & KEY_B:
            rest, swing = C["KIT_BAT_REST"], C["KIT_BAT_SWING"]
        last = k
        gap = max(abs(x - HERO[0]), abs(y - 4 - HERO[1]))
        if gap <= C["KIT_BAT_REACH"] and swing:
            return True
        if gap <= 4:
            return False
        swing = max(0, swing - 1)
    return False


def main():
    sides = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
    plans = {"holding A": lambda n: KEY_A, "mashing A": lambda n: KEY_A if n % 8 < 4 else 0,
             "walking with B": lambda n: KEY_RIGHT + KEY_B}
    for name, plan in plans.items():
        for speed in (1.0, 1.5, 2.0):
            missed = [s for s in sides if not fly(speed, s, plan)]
            check(not missed, f"{name}, {speed} px a frame: batted from every side {missed}")
    mem = {}
    keys = bot(mem)
    check(keys(*HERO, 0x11) == 0x11, "no pearl: the plan's keys")
    pearl(mem, HERO[0] + 80, HERO[1], -1, 0)
    check(keys(*HERO, 0x11) == 0x11, "one far off: the plan's keys")
    pearl(mem, HERO[0] + 30, HERO[1], 1, 0)
    check(keys(*HERO, 0x11) == 0x11, "one flying away: the plan's keys")
    pearl(mem, HERO[0] + 20, HERO[1], -1, 0, flags=0x97, marker=0xD2)
    check(keys(*HERO, 0x11) == 0x11, "one already batted: the plan's keys")
    print(f"[bot-pearl] FAIL {len(FAILS)}" if FAILS else "[bot-pearl] PASS the bot bats every pearl")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
