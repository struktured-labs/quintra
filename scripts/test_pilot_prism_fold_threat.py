#!/usr/bin/env python3
"""A shut Fold Star does not hold a locked Prism chamber's solver (#1600).

Lane 4's soak of main e363c7cc0 (Normal, seed 0xB0A75EED): stage-5 Prism
room 125 stalled, locked, for Sauran, Vespine and Picsean. Three Fold Stars
of 44-88 HP sat near the chamber. threatened() counted them as guards to
fight first, so puzzle_action handed every beat from frame ~7,800 to the
combat pilot. The combat pilot could only wait out each star's damage window
(about 31 HP in 2,000 frames), and the solver never had another beat.

A Fold Star takes hits only while contracted, with fold_open's margin of its
window left. In any other phase there is nothing to fight, so it no longer
counts as a threat. The fixture (scripts/pilot_fixtures/
normal-sauran-s5-prism125.jsonl) is the pilot's recorded observations from
that stall, every 40 frames from 7,800 to 9,640. Checks:
  * every beat whose only near hostiles are shut Fold Stars stays with the
    solver, and the fixture holds enough such beats to prove it,
  * the same star opened beside the hero (contracted, window left) is still
    a fight, and so is any other hostile there.

    uv run --with pyboy==2.7.0 --with numpy python scripts/test_pilot_prism_fold_threat.py
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as rp  # noqa: E402

FIXTURE = ROOT / "pilot_fixtures/normal-sauran-s5-prism125.jsonl"
FOLD = rp.ENEMY_FOLD_STAR


def shut(h):
    """Expanded, or contracted with too little window left to strike."""
    return h["kind"] == FOLD and not rp.fold_open(h)


def near(obs, radius):
    inmate = obs["puzzle"].get("prism_inmate", 0xFF)
    return [h for h in obs["hostiles"] if h.get("slot") != inmate
            and max(abs(h["x"] - obs["x"]), abs(h["y"] - obs["y"])) <= radius]


def main():
    rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
    assert len(rows) >= 40, len(rows)
    assert all(r["obs"]["room"] == 125 and r["obs"]["puzzle"]["kind"] == pp.PUZZLE_PRISM
               and r["obs"]["puzzle"]["locked"] for r in rows), "fixture is not the locked room 125"
    rp.reset_pilot()
    only_shut, handoffs = 0, []
    for r in rows:
        obs = r["obs"]
        ring = near(obs, pp.THREAT_PX + pp.THREAT_HOLD_PX)
        if not ring or not all(shut(h) for h in ring):
            continue
        only_shut += 1
        if pp.threatened(obs, obs["puzzle"]) or pp.puzzle_action(obs, r["elapsed"]) is None:
            handoffs.append((r["elapsed"], [(h["x"], h["y"], h["state"], h["phase_timer"])
                                            for h in ring]))
    # The fixture must exercise the case, or the check proves nothing.
    assert only_shut >= 10, f"only {only_shut} beats with nothing but shut Fold Stars near"
    assert not handoffs, (
        f"the solver handed {len(handoffs)} beat(s) to the combat pilot for shut Fold "
        f"Stars (elapsed, [(x, y, state, timer)]): {handoffs[:6]}")

    # Opened beside the hero, the same star is a fight; so is a non-Fold guard.
    base = rows[0]["obs"]
    for label, kind, state, timer in (("open Fold Star", FOLD, 0, 60),
                                      ("Blue Crawler", 0, 5, 0)):
        obs = copy.deepcopy(base)
        star = next(h for h in obs["hostiles"] if h["kind"] == FOLD)
        star.update(kind=kind, state=state, phase_timer=timer,
                    x=obs["x"] + 8, y=obs["y"] - 16)
        pp._threat.clear()
        assert pp.threatened(obs, obs["puzzle"]), f"an {label} beside the hero no longer counts"
    # ...and a shut one there does not.
    obs = copy.deepcopy(base)
    obs["hostiles"] = [h for h in obs["hostiles"] if h["kind"] == FOLD][:1]
    obs["hostiles"][0].update(state=1, phase_timer=40, x=obs["x"] + 8, y=obs["y"] - 16)
    pp._threat.clear()
    assert not pp.threatened(obs, obs["puzzle"]), "an expanded Fold Star beside the hero counts"
    print(f"[pilot-prism-fold] PASS {len(rows)} beats, {only_shut} with only shut Fold Stars "
          f"near stay with the Prism solver; an open star or a crawler beside the hero "
          f"is still fought")


if __name__ == "__main__":
    main()
