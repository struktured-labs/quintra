#!/usr/bin/env python3
"""Each boss's bullets cost what boss_pace.h says (#1997).

BOSS_SHOT_HURT scales each fight's share of a bullet on Normal, in quarters,
and holds the values each fight was measured at (TUNED).
Forty half-heart hits on Wolfkin at every Colossus, as test_corvin_colossus_soak
delivers them, must cost main's price before #1997 times that boss's quarters,
give or take the carry's one half-heart. A wrong index (the share's own
`stage` is renumbered for its per-hero table) reads past the table and is
caught here: it once cost 14 to 18 half-hearts a minute at four bosses.

Uses ``make stage-states`` checkpoints.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import test_corvin_colossus_soak as soak
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
HITS = 40
# Main 956dbfc77, before #1997: half-hearts the 40 hits cost Wolfkin, stages 1-9.
BEFORE = (5, 10, 20, 10, 10, 16, 28, 16, 21)
# The quarters each fight was measured at, stages 1-9: Briar Crown three (#1823,
# 23 of 40 average wins against 11 at four), the Kiln King two (#2011). A change
# here needs its own measured fights (scripts/balance_arena.py, strong build).
TUNED = (4, 3, 2, 4, 4, 4, 4, 4, 4)


def main():
    hurt = [int(v) for v in re.search(r"#define BOSS_SHOT_HURT \{([^}]*)\}",
                                      (ROOT / "src/game/boss_pace.h").read_text())[1].split(",")]
    assert len(hurt) == 9, hurt
    assert tuple(hurt) == TUNED, f"BOSS_SHOT_HURT {tuple(hurt)} is not the measured {TUNED}"
    soak.HITS = HITS
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    bad = []
    for stage in range(1, 10):
        got = soak.hp_lost(env, f"quintra-stage-{stage:02d}-boss-wolfkin.pyboy")
        want = BEFORE[stage - 1] * hurt[stage - 1] / 4
        print(f"  stage {stage}: {got} (main {BEFORE[stage - 1]}, x{hurt[stage - 1]}/4 = {want:g})")
        if abs(got - want) > 1:
            bad.append((stage, got, want))
    assert not bad, f"bullet shares off: {bad}"
    print("[boss-shot-hurt] PASS")


if __name__ == "__main__":
    sys.exit(main())
