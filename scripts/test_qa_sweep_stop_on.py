#!/usr/bin/env python3
"""qa_sweep --stop-on ends a task at a stall event, opt-in (#1610).

The stall detectors only reported. A task idle beside one body (Void room
191, a 1-HP Wolfkin) ran on to its 10,800-frame cap, and its 6 pos_stall +
1 no_progress events read as a slow fight. --stop-on KIND ends a task at
the first such event and logs a 'stopped' event naming it. The default
stays "run to the cap", so a soak still gets the full picture.

This checks stop_rule() (the callback run_task builds) and that a task
carrying it still pickles into the process pool. No emulator.

usage: python3 scripts/test_qa_sweep_stop_on.py
"""
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402


def ev(kind):
    return {"task": "t", "frame": 1, "kind": kind, "detail": ""}


def main():
    results = []
    results.append(("no stop_on: no callback (every task runs to its cap)",
                    qa_sweep.stop_rule({"name": "t"}) is None
                    and qa_sweep.stop_rule({"name": "t", "stop_on": []}) is None))
    rule = qa_sweep.stop_rule({"name": "t", "stop_on": ["no_progress", "pos_stall"]})
    results.append(("stop_on no_progress/pos_stall stops on those two only",
                    rule is not None and rule(ev("no_progress")) and rule(ev("pos_stall"))
                    and not any(rule(ev(k)) for k in ("room", "screen", "death", "in_wall",
                                                      "stopped"))))
    explicit = qa_sweep.stop_rule({"name": "t", "stop": len, "stop_on": ["pos_stall"]})
    results.append(("an explicit stop callable wins over stop_on", explicit is len))
    task = {"name": "t", "rom": "x.gbc", "kind": "boss", "frames": 10, "stop_on": ["pos_stall"]}
    results.append(("a task with stop_on still pickles for the process pool",
                    pickle.loads(pickle.dumps(task)) == task))
    results.append(("STOP_KINDS are stall/fault events, never the timeline or 'stopped'",
                    not (set(qa_sweep.STOP_KINDS) & (qa_sweep.TIMELINE_KINDS | {"stopped", "death"}))))
    ok = True
    for label, passed in results:
        print(f"  {'PASS' if passed else 'FAIL'}  {label}")
        ok &= bool(passed)
    print(f"[qa-sweep-stop-on] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
