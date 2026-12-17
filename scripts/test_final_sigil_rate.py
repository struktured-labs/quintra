#!/usr/bin/env python3
"""#1485: test_final_sigil_controller.sh's win-rate judgment, on recorded holds.

The contract plays holds 0-11 of the stage-9 Easy entry and needs at least
nine to finish all nine bosses inside 60k frames; a hold list given in
QUINTRA_FINAL_SIGIL_HOLDS (a repro) needs every listed hold to win. Playing
takes minutes, so this feeds the script recorded CSVs through
QUINTRA_FINAL_SIGIL_CSV and checks the verdict only:

  real     #1454's merge with main (92a35d69b), holds 0-11 on rbm-train-2:
           hold 0 lost to a Void Halo in room 204, the other 11 won. The
           pinned set 0 7 9 17 failed CI on it; the rate passes.
  edges    9 wins passes; 8 fails; a missing row counts as a loss; a win at
           or past the 60k frame budget is a loss; bosses 8 with victory set
           is a loss; no rows at all fails.
  repro    QUINTRA_FINAL_SIGIL_HOLDS="0 7" with hold 0 lost fails, and
           "7 9" with both won passes.

    uv run python scripts/test_final_sigil_rate.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_tmp import tmp_path  # noqa: E402

SCRIPT = ROOT / "scripts/test_final_sigil_controller.sh"
HEADER = ("hold,run,class,seed,frames,max_room,bosses,min_hp,death_source,"
          "victory,death_room")
# Holds 0-11 of #1454's merge (92a35d69b): hold, frames, bosses, death
# source, victory, death room.
REAL = [(0, 12613, 8, 31, 0, 204)] + [
    (h, f, 9, 255, 1, 255) for h, f in (
        (1, 35578), (2, 31480), (3, 32065), (4, 31094), (5, 30790), (6, 30901),
        (7, 30765), (8, 30168), (9, 32661), (10, 31129), (11, 32030))]


def row(hold, frames, bosses, source, victory, room) -> str:
    return f"{hold},1,3,0,{frames},{room},{bosses},1,{source},{victory},{room}"


def won(hold, frames=31000):
    return (hold, frames, 9, 255, 1, 255)


def lost(hold):
    return (hold, 20000, 8, 31, 0, 204)


def verdict(name, rows, holds=None) -> tuple[int, str]:
    csv = tmp_path("final-sigil-rate") / f"{name}.csv"
    csv.parent.mkdir(parents=True, exist_ok=True)
    csv.write_text("\n".join([HEADER] + [row(*r) for r in rows]) + "\n")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("QUINTRA_FINAL_SIGIL")}
    env["QUINTRA_FINAL_SIGIL_CSV"] = str(csv)
    if holds is not None:
        env["QUINTRA_FINAL_SIGIL_HOLDS"] = holds
    p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


CASES = [
    # name, rows, holds env, expect pass
    ("real-1454-merge", REAL, None, True),
    ("all-won", [won(h) for h in range(12)], None, True),
    ("nine-won", [lost(h) if h < 3 else won(h) for h in range(12)], None, True),
    ("eight-won", [lost(h) if h < 4 else won(h) for h in range(12)], None, False),
    ("missing-row-is-a-loss",
     [lost(h) if h < 3 else won(h) for h in range(11)], None, False),
    ("budget-is-a-loss",
     [won(h, 60000) if h < 4 else won(h) for h in range(12)], None, False),
    ("bosses-8-is-a-loss",
     [(h, 30000, 8, 255, 1, 255) if h < 4 else won(h) for h in range(12)], None, False),
    ("no-rows", [], None, False),
    ("repro-needs-every-hold", [lost(0), won(7)], "0 7", False),
    ("repro-all-won", [won(7), won(9)], "7 9", True),
]


def main() -> int:
    fails = []
    for name, rows, holds, expect in CASES:
        rc, out = verdict(name, rows, holds)
        tally = next((ln for ln in out.splitlines() if "holds won" in ln), "")
        print(f"  {name}: rc {rc} {tally.strip()}")
        if (rc == 0) != expect:
            fails.append(f"{name}: expected {'PASS' if expect else 'FAIL'}, rc {rc}\n{out}")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[final-sigil-rate] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
