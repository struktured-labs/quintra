#!/usr/bin/env python3
"""The PyBoy pilot solves real Trial puzzle rooms on the cart (#1061, #1068).

Before pilot_puzzles.py the pilot had no puzzle logic: it pushed on a locked
Trial room's shut doors, or chased a penned inmate, for the rest of a QA
task. Three of the reported rooms, replayed from the same starts qa_sweep
uses (the pilot alone drives; no WRAM writes after the start):

  rime-0BADF00D   Verdant room 33, a mirrored Prism Toggle beside the Rime
                  chamber (lane 6's #1068 repro, Easy)
  s1-entry rune   Corvin, stage 1, seed 0xDEC13001: room 13's falling Rune
                  phrase (the pilot guesses rising, learns from a dark plate)
  s2-entry prism  Corvin, stage 2, seed 0xDEC13001: room 30's Prism Toggle,
                  where the hero's own strike defers a barrier under it

Each case passes when the room's puzzle unlocks while the hero is inside it.
Room 33 has a time limit as well: the old pilot's stray shots open it at
frame ~2360 by luck, and the solver opens it at ~1020.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_puzzle_rooms.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
from qa_sweep import rime_start, seed_run  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import controller_action  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = ROOT / "tmp/stage-states"
DEC13001 = 0xDEC13001
CASES = (
    # name, start, room, puzzle kind, frame limit
    ("rime-0BADF00D prism", ("rime", 0x0BADF00D, "easy"), 33, pp.PUZZLE_PRISM, 1600),
    ("s1-entry rune", ("state", "quintra-stage-01-entry-corvin.pyboy", DEC13001),
     13, pp.PUZZLE_RUNE, 4500),
    ("s2-entry prism", ("state", "quintra-stage-02-entry-corvin.pyboy", DEC13001),
     30, pp.PUZZLE_PRISM, 4500),
)


def play(start, room: int, kind: int, limit: int) -> tuple[bool, str]:
    env = QuintraPyBoyEnv(ROM)
    try:
        if start[0] == "rime":
            with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as scratch:
                state = rime_start({"kind": "rime", "seed": start[1],
                                    "difficulty": start[2]},
                                   Path(scratch))
                env.load_state(state, require_manifest=False)
        else:
            env.load_state(STATES / start[1])
            seed_run(env.pb.memory, env.addrs["_run_state"], start[2])
        seen_locked = False
        for frame in range(limit):
            obs = env.observe()
            puzzle = obs.get("puzzle") or {}
            if obs.get("room") == room and puzzle.get("kind") == kind:
                if puzzle.get("locked"):
                    seen_locked = True
                elif seen_locked:
                    return True, f"solved at frame {frame}"
            env._set_action(controller_action(obs, frame))
            env.pb.tick()
        return False, (f"room {room} still locked after {limit} frames"
                       if seen_locked else f"never reached room {room} locked")
    finally:
        env.pb.stop(save=False)


def main() -> int:
    failed = 0
    for name, start, room, kind, limit in CASES:
        ok, detail = play(start, room, kind, limit)
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
        failed += not ok
    print(f"[pilot-puzzle-rooms] {'PASS' if not failed else f'FAIL {failed}'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
