#!/usr/bin/env python3
"""#1192: placing a mini-boss and its escorts no longer stalls the room entry.

spawn_reachable_enemy picks the nearest reachable 2x2 cell clear of every
live enemy. It used to test all 32 entity slots at each of the room's 224
cells, indexing the entity struct and converting its fixed-point position
every time: lane3's frame-overrun probe caught a stage-5 court's mini-boss
room holding the old room on screen for an 84-frame pass. It now gathers the
enemy origins once per call.

qa_sweep's pilot plays quintra-stage-05-court-sauran into that room. Each
call's scan is timed from its entry to its enemy_spawn call, in scanlines:
a Sentinel and two escorts must be placed, each scan within MAX_LINES
(main: 1970, 2014, 2080 lines; with the gathered origins and row pointers:
317, 360, 406).

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_spawn_reachable_scan.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import controller_action  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
STATE = ROOT / "tmp/stage-states/quintra-stage-05-court-sauran.pyboy"
# The pilot reaches the mini-boss room at about frame 850 without fault
# lines and 1100 with one live in the court before it (#1382: two hits and
# their knockback), so the walk gets room to spare; the scan limits below
# are what this test measures.
FRAMES = 2000
# The walk is one pilot run, and a frame's difference can cost it a fight on
# the way. Later starts are other runs; the first that gets there is timed.
STARTS = (0, 1, 3, 7, 13, 29)
WARDEN_BOON_BIT = 1 << 3   # run_state.h RUN_WARDEN_BOON_BIT, in run_state.dungeon_puzzles (+27)
MAX_LINES = 600            # ~4 frames; main took ~1,970-2,080 lines a call, this ~320-410


def sym(name: str) -> int:
    found = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not found:
        raise SystemExit(f"missing symbol {name}")
    return int(found.group(1), 16)


def main() -> int:
    if not STATE.exists():
        print(f"[spawn-reachable-scan] FAIL missing {STATE.relative_to(ROOT)}: run make all")
        return 1
    scan, spawn = sym("_spawn_reachable_enemy"), sym("_enemy_spawn")
    env = QuintraPyBoyEnv(ROM)
    env._held = 0
    pb, mem = env.pb, env.pb.memory
    clock = {"frame": 0}
    calls: list[int] = []
    pending: list[int] = []

    def now() -> int:
        return clock["frame"] * 154 + mem[0xFF44]

    def on_scan(_ctx):
        pending.append(now())

    def on_spawn(_ctx):
        if pending:
            calls.append(now() - pending.pop())

    pb.hook_register(scan >> 16, scan & 0xFFFF, on_scan, None)
    pb.hook_register(spawn >> 16, spawn & 0xFFFF, on_spawn, None)

    def walk(wait: int) -> None:
        """The pilot's walk from the checkpoint, begun `wait` frames later."""
        env.load_state(STATE)
        env._held = 0
        pb.tick(wait, render=False, sound=False)
        # The court checkpoint starts with room 91's Warden already beaten
        # (dungeon_puzzles bit 3). Since #1516 a beaten Warden's cell stays
        # empty, so clear the bit: this test times the placement scans of a
        # live Warden and its escorts, not the beaten-Warden rule.
        mem[sym("_run_state") + 27] &= ~WARDEN_BOON_BIT & 0xFF
        scr = env.addrs["_loop_current_screen"]
        for frame in range(FRAMES):
            if mem[scr] == 5:
                env._set_action(controller_action(env.observe(), frame))
            else:
                env._set_action(0)
            pb.tick(1, render=False, sound=False)
            clock["frame"] += 1
            if len(calls) >= 3:
                break

    tried = 0
    try:
        for wait in STARTS:
            calls.clear()
            pending.clear()
            tried += 1
            walk(wait)
            if len(calls) >= 3:
                break
    finally:
        pb.stop(save=False)
    print(f"  {len(calls)} scans, scanlines each {calls} (start {tried} of {len(STARTS)})")
    fails = []
    if len(calls) < 3:
        fails.append(f"only {len(calls)} placements: no start reaches the "
                     "stage-5 mini-boss room")
    slow = [c for c in calls if c > MAX_LINES]
    if slow:
        fails.append(f"{len(slow)} scans took more than {MAX_LINES} lines: {slow}")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[spawn-reachable-scan] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
