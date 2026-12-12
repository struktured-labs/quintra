#!/usr/bin/env python3
"""The balance bot gives up on a sleeper it cannot get closer to (#962).

A streamed (off-camera) body sleeps until the camera reaches it, so the bot
walks at it to wake it. Nothing watched that walk: in run-two room 7 Sauran
dithered between x=102 and x=120 for 5,000 frames toward a sleeping Blue
Crawler at (208, 200), alternating RIGHT+A and DOWN, until the budget ran out.

sleeper_stalled() tracks the closest the hero has come to the chosen
sleeper. With no step closer in SLEEPER_PROGRESS_FRAMES the main loop
strands the sleeper for the room (unreachable_targets), the same way it
strands an awake target with no reachable lane, and the bot fights or
routes on. This drives the real Lua function under lupa. No ROM.

  uv run --with lupa python scripts/test_bot_sleeper_progress.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def runtime():
    lua = LuaRuntime(unpack_returned_tuples=True)
    a = BOT.index("SLEEPER_PROGRESS_FRAMES = ")
    b = BOT.index("\nend\n", BOT.index("function sleeper_stalled", a)) + 5
    lua.execute(BOT[a:b])
    return lua


def target(lua, slot=4, x=208, y=200):
    return lua.table_from({"slot": slot, "x": x, "y": y})


def walk(lua, t, poses, start=0):
    """Feed (px, py) one per frame; return the first frame that stalls."""
    g = lua.globals()
    for f, (px, py) in enumerate(poses, start):
        if g.sleeper_stalled(t, px, py, f):
            return f
    return None


def main() -> int:
    lua = runtime()
    limit = lua.globals().SLEEPER_PROGRESS_FRAMES
    check(limit == 600, f"SLEEPER_PROGRESS_FRAMES defaults to 600 (got {limit})")

    # The room-7 dither: x 102..120 at y 120, never closer than 106 px.
    dither = [(102 + (f % 19), 120) for f in range(2000)]
    t = target(lua)
    hit = walk(lua, t, dither)
    check(hit is not None and limit <= hit <= limit + 20,
          f"an 18 px dither toward a sleeper strands it after ~{limit} frames (at {hit})")

    # A real approach, even a slow one (1 px every 4 frames), never stalls.
    lua = runtime()
    t = target(lua)
    slow = [(100 + f // 4, 120) for f in range(4 * (208 - 100))]
    check(walk(lua, t, slow) is None, "a slow but steady approach is never stranded")

    # Progress resets the clock: 500 frames stuck, a 10 px step, 500 more.
    lua = runtime()
    t = target(lua)
    poses = [(110, 120)] * 500 + [(120, 120)] + [(120, 120)] * 500
    check(walk(lua, t, poses) is None, "a step closer restarts the 600-frame clock")

    # Already within the 8-tile approach (a Reaper blinking between casts,
    # 15 px away): never stranded, however long it reads asleep.
    lua = runtime()
    t = target(lua, x=80, y=13)
    check(walk(lua, t, [(83, 25)] * 2000) is None,
          "a sleeper already within 64 px is never stranded (escort holds 5, 7)")

    # Frames spent on other (awake) targets do not count: 400 frames on the
    # sleeper, a 300-frame fight elsewhere, 400 more is no 600-frame stall.
    lua = runtime()
    t = target(lua)
    g = lua.globals()
    hit = walk(lua, t, [(110, 120)] * 400)
    hit = hit or walk(lua, t, [(110, 120)] * 400, start=700)
    check(hit is None, "a fight with another body in between restarts the watch")

    # The room-7 dither reached this branch only every few frames: gaps
    # shorter than SLEEPER_WATCH_GAP still count toward the stall.
    lua = runtime()
    t = target(lua)
    g = lua.globals()
    hit = None
    for f in range(0, 2000, 7):
        if g.sleeper_stalled(t, 102 + f % 19, 120, f):
            hit = f
            break
    check(hit is not None and hit <= limit + 19 * 7,
          f"a dither seen every 7 frames still strands after ~{limit} (at {hit})")

    # A new target slot starts its own clock.
    lua = runtime()
    g = lua.globals()
    walk(lua, target(lua, slot=4), [(110, 120)] * 590)
    check(walk(lua, target(lua, slot=7), [(110, 120)] * 100, start=590) is None,
          "switching sleepers resets the watch")

    # Wiring: the main loop strands a stalled sleeper before walking at it,
    # and a room change resets the watch.
    check(re.search(r"if target\.asleep and sleeper_stalled\(target, px, py, frames\) then\s*"
                    r"unreachable_targets\[target\.slot\]", BOT) is not None,
          "a stalled sleeper is added to unreachable_targets")
    check(re.search(r"unreachable_targets = \{\}\s*sleeper_watch = \{slot=-1", BOT) is not None,
          "the room-entry reset clears the sleeper watch")

    print(f"[bot-sleeper-progress] {'FAIL' if failures else 'PASS'} ({len(failures)} failures)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
