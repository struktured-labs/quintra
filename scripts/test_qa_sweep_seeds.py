#!/usr/bin/env python3
"""qa_sweep's --seeds and room events (#1031), checked without an emulator.

* --seeds runs every state task once per run seed, named "-seed<hex>", and
  each task carries the seed that run_task writes after the state loads.
  Without --seeds the task list, names and fields are what they were, so
  lane sweeps that diff old outputs are unaffected.
* seed_run writes run_state.run_seed as a little-endian u32 at offset 2,
  where make_stage_states and test_overworld put it.
* A room change is an event ("old->new"), the first room is not, and the
  summary still leaves the timeline kinds out.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import qa_sweep  # noqa: E402


def make_args(state_dir: Path, seeds: list[int]) -> argparse.Namespace:
    return argparse.Namespace(
        difficulty=["normal"], heroes=["wolfkin", "sauran"], stages="1-2",
        kinds=["entry", "boss"], state_dir=state_dir, rom=Path("q.gbc"),
        boss_frames=10800, frames=7200, shot_every=300, out=Path("out"), seeds=seeds)


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as d:
        state_dir = Path(d)
        for hero in ("wolfkin", "sauran"):
            for st in (1, 2):
                for kind in ("entry", "boss"):
                    (state_dir / f"quintra-stage-{st:02d}-{kind}-{hero}.pyboy").touch()

        plain = qa_sweep.state_tasks(make_args(state_dir, []))
        names = sorted(t["name"] for t in plain)
        results.append(("no --seeds: 8 tasks with the old names",
                        len(plain) == 8 and names[0] == "normal-sauran-s1-boss"
                        and all("seed" not in n for n in names)))
        results.append(("no --seeds: no task rewrites the seed",
                        all(t["run_seed"] is None for t in plain)))
        results.append(("no --seeds: boss tasks keep --boss-frames",
                        {t["frames"] for t in plain if t["kind"] == "boss"} == {10800}))

        seeds = [qa_sweep.parse_seed("0x51A6D00D"), qa_sweep.parse_seed("1234abcd")]
        seeded = qa_sweep.state_tasks(make_args(state_dir, seeds))
        results.append(("--seeds A B: one task per state per seed (16)",
                        len(seeded) == 16))
        results.append(("seeded names end -seed<8 hex>",
                        all(re.search(r"-seed[0-9a-f]{8}$", t["name"]) for t in seeded)
                        and len({t["name"] for t in seeded}) == 16))
        results.append(("each seeded task carries its seed",
                        all(int(t["name"][-8:], 16) == t["run_seed"] for t in seeded)))

    try:
        qa_sweep.parse_seed("1" * 9)
        too_big = False
    except argparse.ArgumentTypeError:
        too_big = True
    results.append(("a seed wider than u32 is refused", too_big))

    mem = {}
    qa_sweep.seed_run(mem, 0xC500, 0x51A6D00D)
    results.append(("seed_run writes little-endian at run_state+2",
                    mem == {0xC502: 0x0D, 0xC503: 0xD0, 0xC504: 0xA6, 0xC505: 0x51}))

    detail = qa_sweep.room_event_detail
    results.append(("the first room is not a room event",
                    detail(None, (4, 0, 0)) is None))
    results.append(("the same room is not a room event",
                    detail((4, 0, 0), (4, 0, 0)) is None))
    results.append(("a room change is 'old->new'",
                    detail((4, 0, 0), (5, 0, 0)) == "(4, 0, 0)->(5, 0, 0)"))
    results.append(("room and screen stay out of the summary",
                    qa_sweep.TIMELINE_KINDS == {"screen", "room"}))

    src = (ROOT / "scripts/qa_sweep.py").read_text()
    results.append(("run_task seeds after load_state and logs room events",
                    'seed_run(mem, env.addrs["_run_state"], task["run_seed"])' in src
                    and 'event(frame, "room", moved)' in src
                    and 'shot(frame, "room")' not in src))

    for label, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'} {label}")
    passed = sum(ok for _, ok in results)
    verdict = "PASS" if passed == len(results) else "FAIL"
    print(f"[qa-sweep-seeds] {verdict} {passed}/{len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
