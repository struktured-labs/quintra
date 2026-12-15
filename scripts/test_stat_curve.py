#!/usr/bin/env python3
"""#1268: a thorough Normal run reaches near-max stats around stage 8-9.

Carmelo (beta115): "I usually get near max stats halfway thru the game".
balance_stat_curve.py plays every live stat source forward from the source
tree's own numbers (stat_curve.h, items.rs, classes.rs, the class and boon
pools, which vaults pay a stat orb). This test holds its median ATK/DEF/LCK
percent of cap, per class, to the issue's targets:

  stage 2    at most 40%
  stage 5    at most 72%   (target 55-65%; the guaranteed Colossus relic
                            and secret-vault orbs set a floor a few points
                            above it, and the model is an estimate)
  stage 8-9  at least 80%  (target 85-100%)

It checks the curve twice: with #1276's heart changes modelled (the
combined result grokbot asked for) and on the source as it stands. On main
before #1268 every class was capped by stage 3-4; this fails there.
No ROM needed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import balance_stat_curve as m  # noqa: E402

TRIALS = 300


def check(res, label, strict):
    bad = []
    for name, r in res.items():
        c = [row["pct_combat"] for row in r["after_stage"]]
        line = f"  {label:9} {name:8} " + " ".join(f"{v:3}" for v in c)
        print(line)
        if c[1] > 40:
            bad.append(f"{label} {name}: stage 2 at {c[1]}% (max 40)")
        if strict and c[4] > 72:
            bad.append(f"{label} {name}: stage 5 at {c[4]}% (max 72)")
        if not strict and min(r["after_stage"][3]["pct"][s] for s in ("atk", "def", "lck")) >= 100:
            bad.append(f"{label} {name}: every combat stat capped by stage 4")
        if strict and max(c[7], c[8]) < 80:
            bad.append(f"{label} {name}: stage 8-9 only {max(c[7], c[8])}% (min 80)")
        if any(b < a - 2 for a, b in zip(c, c[1:])):
            bad.append(f"{label} {name}: curve falls {c}")
    return bad


def main():
    consts = m.header_consts(m.ROOT / "src/game/stat_curve.h")
    # The C side of the levers the model relies on.
    assert consts["STAT_ORB_DROP_NORMAL"] == 0, "Normal kills pay stat relics again"
    for k, v in consts.items():
        if k.startswith("PRICE_"):
            assert v <= 99, f"{k} = {v}: the HUD offer shows two digits"
    assert consts["SHOP_RELIC_EVERY"] >= 2, "a class relic in every dungeon shop"
    print("  stat % of cap (mean of ATK/DEF/LCK) after stages 1-9")
    bad = check(m.model(TRIALS, assume_1276=True), "with1276", strict=True)
    bad += check(m.model(TRIALS), "source", strict=False)
    assert not bad, "\n".join(bad)
    print("[stat-curve] PASS near-max at stages 8-9, not halfway (#1268)")


if __name__ == "__main__":
    main()
