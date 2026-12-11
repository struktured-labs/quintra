#!/usr/bin/env python3
"""balance_rush.py --continue survives a timeout, and --heroes picks (#812).

Live ROM, one rush driven by balance_rush.run_rush with --fight-frames 240,
so the pilot cannot finish any Colossus and every fight times out:

  * the rush keeps going after a timeout rewind: fights 0, 1, 2, ... in
    order, not one row and stop (before #812 the rewind left the fight
    clock at --fight-frames, so the next tick ended the run);
  * each loss row keeps the frame it was lost on (240), not the frames of
    the finisher beat that followed the rewind;
  * --heroes: the run is the picked hero (sauran, not the seed's draw),
    tagged picked.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import balance_rush as R  # noqa: E402

FIGHT = 240
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def main() -> int:
    rows = R.run_rush(dict(rom=str(R.ROOT / "rom/working/quintra.gbc"), skill="bot",
                           policy="first", seed=1, fight_frames=FIGHT, finisher=False,
                           max_frames=6000, hero="sauran", **{"continue": True}))
    fights = [r["fight"] for r in rows]
    print("rows:", [(r["fight"], r["outcome"], r["frames"], r["hero"]) for r in rows])
    check(len(rows) == 10, f"the rush goes on after each timeout rewind: all ten fights ({len(rows)})")
    check(fights == list(range(len(fights))), f"fights in order with none repeated: {fights}")
    check(all(r["outcome"] == "timeout" for r in rows),
          f"a {FIGHT}-frame fight is a timeout: {[r['outcome'] for r in rows]}")
    check(all(r["frames"] == FIGHT for r in rows),
          f"each loss keeps its own frame count: {[r['frames'] for r in rows]}")
    check(all(r["hero"] == "sauran" and r["picked"] == 1 for r in rows),
          f"--heroes picks Sauran: {[(r['hero'], r['picked']) for r in rows]}")
    if FAIL:
        print(f"[rush-continue] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print(f"[rush-continue] PASS {len(rows)} timed-out fights in a row, each kept at "
          f"{FIGHT} frames; the picked hero rushes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
