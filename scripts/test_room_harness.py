#!/usr/bin/env python3
"""Pins room_harness.py scoring and the pilot's harness hooks (#203).

No emulator: scores hand-written observation traces, checks the paired
verdict, and confirms the pilot still declares the two harness switches.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import room_harness as rh  # noqa: E402

HEADER = ("# quintra-observation-trace-v5\n# frame,room,world_mode,world_screen,"
          "px,py,hp,hp_max\n")


def trace(rows: list[tuple[int, int, int]]) -> str:
    """rows: (frame, room, hp); world/screen 0, padding columns zero."""
    out = HEADER
    for frame, room, hp in rows:
        out += f"{frame},{room},0,0,10,10,{hp},8,0,0\n"
    return out


def score(rows, budget=5400, end=None):
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as d:
        p = Path(d) / "t.obs.csv"
        p.write_text(trace(rows))
        return rh.score_trace(p, budget, end)


def main() -> int:
    (ROOT / "tmp").mkdir(exist_ok=True)
    fails = 0

    def check(name, got, want):
        nonlocal fails
        if got != want:
            print(f"FAIL {name}: got {got}, want {want}")
            fails += 1
        else:
            print(f"ok   {name}")

    ex = score([(0, 8, 7), (8, 8, 6), (16, 8, 6), (24, 8, 4), (900, 9, 4)])
    check("exit counts hits and hp lost before the door",
          ex, {"outcome": "exit", "frames": 900, "hits": 2, "hp_lost": 3, "hp_start": 7})
    # Hits taken in the next room are not this room's.
    ex2 = score([(0, 8, 7), (900, 9, 7), (908, 9, 1)])
    check("next room's hits ignored", ex2["hits"], 0)
    de = score([(0, 8, 2), (40, 8, 1), (48, 8, 0)])
    check("death", (de["outcome"], de["hits"], de["hp_lost"]), ("death", 2, 2))
    to = score([(0, 8, 5), (5000, 8, 5)], budget=5400)
    check("timeout", (to["outcome"], to["frames"]), ("timeout", 5400))

    # The pilot stops before writing the frame it left the room (or died) on;
    # its trial CSV row settles which.
    st = score([(0, 8, 5), (8, 8, 4)], end=(700, 4))
    check("STOP_ON_EXIT end is an exit", (st["outcome"], st["frames"], st["hits"]),
          ("exit", 700, 1))
    sd = score([(0, 8, 5), (8, 8, 2)], end=(60, 0))
    check("trial min_hp 0 is a death", (sd["outcome"], sd["hits"], sd["hp_lost"]),
          ("death", 2, 5))
    sb = score([(0, 8, 5)], budget=5400, end=(5400, 5))
    check("full budget is a timeout", sb["outcome"], "timeout")

    a = {"outcome": "exit", "frames": 900, "hp_lost": 3}
    check("exit beats death", rh.better({"outcome": "death"}, a), 1)
    check("fewer hp lost wins", rh.better(a, dict(a, hp_lost=1)), 1)
    check("faster exit wins on equal hp", rh.better(a, dict(a, frames=800)), 1)
    check("identical replays tie", rh.better(a, dict(a)), 0)
    d = {"outcome": "death", "frames": 900, "hp_lost": 6}
    check("a later death beats an earlier one", rh.better(d, dict(d, frames=1200)), 1)
    check("A ahead reads -1", rh.better(dict(a, hp_lost=0), a), -1)

    bot = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
    for flag in ("QUINTRA_BOT_ROOM_STATES", "QUINTRA_BOT_STOP_ON_EXIT"):
        check(f"pilot declares {flag}", flag in bot, True)
    if fails:
        print(f"{fails} failure(s)")
        return 1
    print("room harness scoring: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
