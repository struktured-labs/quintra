#!/usr/bin/env python3
"""#1557 mutation contract: test_retro_chip_music must catch each way back
to an inaudible per-bar gain, each by name.

  no DC block     score.dc_block passes the audio through (PyBoy's raw
                  unipolar samples): the DC checks go red.
  raw-RMS gains   calibration.gains maps the take's RMS alone, without
                  density compensation: the heard-following check goes red.
  heard ungated   score.HEARD_R = 0 (heard_r reported only, #1528's rule):
                  the deaf-render check goes red.

Each mutation is applied in-process to the real modules, the real check
groups run, and the named checks must be among the failures; unmutated,
every group is green. No ROM, no audio files: numpy only.

  uv run --with numpy python scripts/test_song_gain_mutations.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import test_retro_chip_music as t                         # noqa: E402
from retro_chip_music import calibration, score           # noqa: E402

GROUPS = (t.gate_checks, t.dc_checks, t.calibration_checks)


def run() -> list[str]:
    t.failures.clear()
    for g in GROUPS:
        g()
    return list(t.failures)


def raw_gains(cal: dict, floor: float = calibration.FLOOR) -> list[int]:
    take = np.asarray(cal["take"], dtype=float)
    loud = float(np.percentile(take, 95)) or 1.0
    g = np.clip(np.round(15 * take / loud), 1, 15).astype(int)
    g[take <= calibration.SILENT * loud] = 0
    return [int(x) for x in g]


MUTATIONS = (
    ("no DC block", (score, "dc_block", lambda y, sr: np.asarray(y, dtype=np.float64)),
     ("a constant offset does not move the RMS", "a unipolar pulse keeps its swing")),
    ("raw-RMS gains", (calibration, "gains", raw_gains),
     ("compensated gains are heard following the take",)),
    ("heard ungated", (score, "HEARD_R", 0.0),
     ("a render that never changes level fails the heard rule",)),
)


def main() -> int:
    bad = []
    base = run()
    print(f"[mutation] unmutated: {len(base)} failures")
    if base:
        bad.append(f"unmutated run is red: {base}")
    for name, (mod, attr, value), must in MUTATIONS:
        was = getattr(mod, attr)
        setattr(mod, attr, value)
        try:
            got = run()
        finally:
            setattr(mod, attr, was)
        missed = [m for m in must if not any(f.startswith(m) for f in got)]
        print(f"[mutation] {name}: {len(got)} failures; "
              f"{'caught' if not missed else 'MISSED ' + str(missed)}")
        if missed:
            bad.append(f"{name} not caught by {missed}")
    t.failures.clear()
    if bad:
        print(f"[song-gain-mutations] FAIL {bad}")
        return 1
    print(f"[song-gain-mutations] PASS {len(MUTATIONS)} mutations, each red by name")
    return 0


if __name__ == "__main__":
    sys.exit(main())
