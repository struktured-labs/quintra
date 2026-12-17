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


def run(frames, hits=()):
    """Mirror run_task: +1 per room frame, then no_progress_count; return
    the frame indices where the detector fires. ``hits`` are the frames on
    which the room's total hostile HP falls (a hit or a kill)."""
    count, fired, hits = 0, [], set(hits)
    for i, giant in enumerate(frames):
        hurt = i in hits
        count = qa_sweep.no_progress_count(count + 1, giant, hurt)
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
    # #1037: ten Fold Stars, a hit every 500 frames for 5000 frames.
    hits = range(499, 5000, 500)
    results.append(("a long fight that keeps landing hits is not flagged",
                    not run([False] * 5000, hits)))
    results.append(("a fight whose hits stop is flagged, counted from the last",
                    run([False] * (5000 + limit), hits) == [4999 + limit]))
    src = (ROOT / "scripts/qa_sweep.py").read_text()
    results.append(("run_task feeds the detector through no_progress_count",
                    "room_still = no_progress_count(room_still, giant, hurt)" in src
                    and "hurt = progress_step(hp_low, live, moved is not None)" in src))
    low: dict = {}
    star = {"slot": 1, "hp": 20}
    leech = {"slot": 2, "hp": 8}
    qa_sweep.progress_step(low, [star, leech], True)
    seq = []
    for hp in (20, 18, 18, 19, 20, 18, 17):            # regrows, then a new low
        star["hp"] = hp
        seq.append(qa_sweep.progress_step(low, [star, leech], False))
    results.append(("a hit counts only when it takes a body below its lowest",
                    seq == [False, True, False, False, False, False, True]))
    results.append(("a kill counts", qa_sweep.progress_step(low, [star], False)))
    results.append(("a new room is not progress",
                    not qa_sweep.progress_step(low, [{"slot": 5, "hp": 1}], True)))
    # #1487: the stage-7 golem reads 50 on its spawn frame, then 230 once the
    # Colossus init runs. The spawn read must not become its low.
    low = {}
    golem = {"slot": 0, "hp": 50}
    qa_sweep.progress_step(low, [golem], True)
    seq = []
    for hp in (230, 230, 228, 228, 226):
        golem["hp"] = hp
        seq.append(qa_sweep.progress_step(low, [golem], False))
    results.append(("a body's spawn-frame HP is not its low: the golem's hits count",
                    seq == [False, False, True, False, True]))
    low = {}
    qa_sweep.progress_step(low, [], True)
    seq = []
    for hp in (50, 230, 228):                          # spawns mid-room
        golem["hp"] = hp
        seq.append(qa_sweep.progress_step(low, [golem], False))
    results.append(("a body that spawns mid-room settles the same way",
                    seq == [False, False, True]))
    for label, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {label}")
    ok = all(ok for _, ok in results)
    print(f"[qa-sweep-no-progress] {'PASS' if ok else 'FAIL'} "
          f"{sum(ok for _, ok in results)}/{len(results)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
