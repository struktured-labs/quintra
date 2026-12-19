#!/usr/bin/env python3
"""#1495: reset_pilot forgets every per-run memory the pilot keeps.

qa_sweep runs many tasks in each worker process, and the pilot's memory is
module state. A dict reset_pilot() missed (the orbit side, the Mirror Moth
plans) is keyed by room and the cart's loop counter, which each state
restarts near the same value, so one task's plan steered the next task in
that room: Sauran's stage-4 court seed 3 stalled in room 66 in a 4-job
sweep and walked on when run alone.

This fills every module-level dict, set and list of run_pyboy_checkpoints and
pilot_puzzles (all but the read-only caches named in KEEP), calls
reset_pilot(), and checks each is back to its import-time value. A global
added later without a reset fails here by name. No ROM.

  uv run --with pyboy python scripts/test_pilot_reset.py
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402

# Recomputed every beat or read-only, never per-run memory.
KEEP = {
    (pilot, "_move"),           # controller_action rewrites it each beat
    (pilot, "_route_outside"),  # set before every read (route_to_hostile)
    (pilot, "_PAD_STEP"),       # a constant pad -> delta table
}


def mutable_globals():
    for mod in (pilot, pilot_puzzles):
        for name, value in vars(mod).items():
            if (name.startswith("_") and not name.startswith("__")
                    and isinstance(value, (dict, set, list))
                    and (mod, name) not in KEEP):
                yield mod, name, value


def main() -> int:
    found = list(mutable_globals())
    fresh = {(m.__name__, n): copy.deepcopy(v) for m, n, v in found}
    for mod, name, value in found:
        if isinstance(value, dict) and value:
            for key in value:           # a schema dict: spoil every field
                value[key] = "__leak__"
        elif isinstance(value, dict):
            value["__leak__"] = 1
        elif isinstance(value, set):
            value.add("__leak__")
        else:
            value.append("__leak__")
    pilot.reset_pilot()
    leaked = [f"{m.__name__}.{n}" for m, n, v in found
              if v != fresh[(m.__name__, n)]]
    results = [
        (f"{len(found)} per-run containers found (orbit and mirror among them)",
         {"_orbit", "_mirror_seen", "_mirror_real"} <= {n for _, n, _ in found}),
        (f"reset_pilot returns each to its import-time value (leaked: {leaked})",
         not leaked),
    ]
    for label, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {label}")
    ok = all(ok for _, ok in results)
    print(f"[pilot-reset] {'PASS' if ok else 'FAIL'} {sum(ok for _, ok in results)}/{len(results)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
