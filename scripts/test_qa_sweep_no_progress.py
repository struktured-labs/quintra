#!/usr/bin/env python3
"""qa_sweep's no_progress detector does not count Colossus-fight frames (#980).

An arena fight that ran past 4000 frames was flagged no_progress a few
frames after the kill: the stage 1, 2 and 4 sanctuary states of a Normal
sweep reported a hero "loitering" over the boss's drops, though it left
for the Riftwild within ~200-450 frames. This drives no_progress_count over
a 4300-frame fight and a later real stall. No emulator.

usage: python3 scripts/test_qa_sweep_no_progress.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402


def run(frames):
    """Mirror run_task: +1 per room frame, then no_progress_count; return
    the frame indices where the detector fires."""
    count, fired = 0, []
    for i, giant in enumerate(frames):
        count = qa_sweep.no_progress_count(count + 1, giant)
        if count == qa_sweep.NO_PROGRESS_FRAMES:
            fired.append(i)
    return fired


def main():
    limit = qa_sweep.NO_PROGRESS_FRAMES
    results = []
    fight_then_leave = [True] * 4300 + [False] * 300
    results.append(("a 4300-frame fight, then a prompt exit, is not flagged",
                    not run(fight_then_leave)))
    fight_then_stall = [True] * 4300 + [False] * (limit + 10)
    results.append(("a real stall after the fight is flagged, counted from the kill",
                    run(fight_then_stall) == [4300 + limit - 1]))
    plain = [False] * (limit + 10)
    results.append(("a room without a giant is flagged at the limit as before",
                    run(plain) == [limit - 1]))
    src = (ROOT / "scripts/qa_sweep.py").read_text()
    results.append(("run_task feeds the detector through no_progress_count",
                    "room_still = no_progress_count(room_still, giant)" in src))
    for label, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {label}")
    ok = all(ok for _, ok in results)
    print(f"[qa-sweep-no-progress] {'PASS' if ok else 'FAIL'} "
          f"{sum(ok for _, ok in results)}/{len(results)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
