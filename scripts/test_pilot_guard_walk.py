#!/usr/bin/env python3
"""A puzzle guard counts by its walk, not by a line through the wall.

#1250, stage 1-3 QA sweep (beta113): Easy Wolfkin, seed 0x1A2B3C4D, stage-2 Prism
room 30. A kind-12 guard 38-42 px from the hero stood across the Prism
chamber's wall, 21 cells away on foot. threatened() counted it whenever the
line was within THREAT_PX, so every step the solver took up the chamber
handed the beat to the combat pilot, which walked back down: 5,000+ frames
between (106,46) and (106,50), the room never solved.

The fixture (scripts/pilot_fixtures/easy-wolfkin-s2-prism30.jsonl) is the
pilot's recorded observations from that stall. Every beat must stay with
the puzzle solver. The same guard moved onto open floor beside the hero
must still count as a threat.

    uv run --with pyboy==2.7.0 --with numpy python scripts/test_pilot_guard_walk.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as rp  # noqa: E402

FIXTURE = ROOT / "pilot_fixtures/easy-wolfkin-s2-prism30.jsonl"


def main():
    rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
    assert len(rows) > 30
    rp.reset_pilot()
    handoffs = []
    near_line = 0
    for r in rows:
        obs = r["obs"]
        guard = min(max(abs(h["x"] - obs["x"]), abs(h["y"] - obs["y"]))
                    for h in obs["hostiles"] if h["kind"] == 12)
        near_line += guard <= pp.THREAT_PX
        if pp.threatened(obs, obs["puzzle"]) or pp.puzzle_action(obs, r["elapsed"]) is None:
            handoffs.append((r["elapsed"], guard))
    # The fixture must exercise the threshold, or the check proves nothing.
    assert near_line >= 5, f"only {near_line} beats with the guard inside THREAT_PX"
    assert not handoffs, (
        f"the solver handed {len(handoffs)} beat(s) to the combat pilot for a guard "
        f"behind the chamber wall (elapsed, px): {handoffs[:8]}")

    # The same guard two cells off on open floor inside the chamber is a fight.
    obs = json.loads(json.dumps(rows[0]["obs"]))
    guard = next(h for h in obs["hostiles"] if h["kind"] == 12)
    guard["x"], guard["y"] = obs["x"] + 8, obs["y"] - 16
    assert pp.threatened(obs, obs["puzzle"]), "a guard beside the hero no longer counts"
    print(f"[pilot-guard-walk] PASS {len(rows)} beats ({near_line} with the guard inside "
          f"THREAT_PX by line, 21 cells by foot) stay with the Prism solver; "
          f"a guard on open floor still counts")


if __name__ == "__main__":
    main()
