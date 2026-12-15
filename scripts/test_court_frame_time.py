#!/usr/bin/env python3
"""#1194: the stage-9 court (room 194) loop pass, in frames, does not regress.

lane3's overrun probe had this crowded court (18 hostiles and a Nox Basilisk)
at 1.67-2.27 frames a main-loop pass. court_frame_time.py measures it pass
keyed, so a faster or slower ROM plays the same game pass for pass and the
figure is a pure cost: the hero is held on its arrival spot with i-frames
and full HP, turning and firing on the default pass-keyed walk.

Measured over 600 passes on main 8b8d7ecc (Wolfkin, Sauran, Corvin,
Picsean, Vespine): 1.65 1.35 1.52 1.51 1.43. #1194's cuts (pointer-walked
entity scans, then one enemy scan for the whole new-monster draw pass)
give 1.36 1.08 1.24 1.23 1.15 with the entity table, tilemaps, player and
shadow OAM byte-identical to main at every pass. MAX is that measurement
plus about 0.03: a gameplay change elsewhere moves the court's play a
little (#1198's knockback fix moved Corvin 1.235 -> 1.237), and the gate
is for a real slowdown, well short of #1194's 1.5 target. Lower it as
cuts land.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_court_frame_time.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import court_frame_time as cft  # noqa: E402

ROM = Path(__file__).resolve().parent.parent / "rom/working/quintra.gbc"
PASSES = 600
MAX = {"wolfkin": 1.40, "sauran": 1.12, "corvin": 1.27, "picsean": 1.26,
       "vespine": 1.18}


def main():
    fails = []
    for hero, name in enumerate(cft.HEROES):
        r = cft.run_hero(ROM, hero, PASSES)
        print(f"[court-frame-time] {name:8s} {r['frames_per_pass']:.3f} frames a pass "
              f"(max {MAX[name]}), hostiles mean {r['hostiles_mean']:.1f}, "
              f"rooms {r['rooms']}", flush=True)
        if r["rooms"] != [cft.ROOM]:
            fails.append(f"{name} left room {cft.ROOM}: {r['rooms']}")
        if r["hostiles_mean"] < 15:
            fails.append(f"{name}: only {r['hostiles_mean']:.1f} hostiles on average; "
                         "the court is no longer crowded")
        if r["frames_per_pass"] > MAX[name]:
            fails.append(f"{name} court passes take {r['frames_per_pass']:.3f} frames "
                         f"(max {MAX[name]})")
    for f in fails:
        print("FAIL:", f)
    if fails:
        sys.exit(1)
    print("PASS: test_court_frame_time")


if __name__ == "__main__":
    main()
