#!/usr/bin/env python3
"""The PyBoy pilot steps out of a Basilisk's leybeam during its tell (#1672).

lane2's QA soak of main 3ffa4daa9 lost 5 trajectories in stage 9's room
193: the Nox Basilisk's beam took 6-10 HP of each death, in pairs ~30
frames apart, because the observation had no leybeam hazard and the pilot
fought on in the lane through the 48-frame tell. quintra_pyboy_env now
reports each locked lane as a "leybeam" box (test_leybeam_obs.py checks the
boxes against the cart), and evade_filter treats it like any warned hazard.

Checks, on synthetic observations (no ROM):
  - a hero standing in a 4-lane (Nox) horizontal beam during the tell is
    moved, and the pad it picks leaves the band (with the margin) before
    the burn;
  - a walk into the band during the tell is turned aside;
  - a walk that stays clear of the band is kept;
  - CONTROL: with no leybeam box (main's observation), the hero stands in
    the lane, so the checks above are not vacuous.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_DOWN, ACTION_LEFT, ACTION_UP  # noqa: E402

TILES = [1] * (20 * 17)
# A Nox Basilisk's 4 lanes, beam heading east along rows 6..9 (y 48..79):
# in hero-centre space the band is y 47..81 (the cart's 4 px hurt band
# meets the 8 px lanes) from x 48 to 152.
BAND = [{"kind": "leybeam", "x0": 48, "y0": 47 + 8 * k, "x1": 152,
         "y1": 47 + 8 * k + 11, "delay": 30} for k in range(4)]
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def obs(x, y, hazards):
    return {"x": x, "y": y, "class_id": 0, "hostiles": [], "tiles": TILES,
            "room": 193, "world_screen": 0, "world_mode": 0, "projectiles": [],
            "pickups": [], "hazards": hazards, "active_charge": 0,
            "shield_timer": 0, "mp": 0, "hp": 10, "hp_max": 10}


def in_band(px, py, margin=0):
    cx, cy = px + 8, py + 12
    return any(b["x0"] - margin <= cx < b["x1"] + margin
               and b["y0"] - margin <= cy < b["y1"] + margin for b in BAND)


def main() -> int:
    print("[pilot-leybeam] units")
    pilot._pace["rate"] = 1.0
    m = pilot.HAZARD_MARGIN["leybeam"]
    # Standing in the middle of the band (centre y 68): the beam burns in
    # 30 frames.
    o = obs(96, 56, BAND)
    pad = pilot.evade_filter(o, 0) & 0x0F
    check(pad != 0, f"a hero standing in the band during the tell moves (pad {pad:#x})")
    poses = pilot._path(o, pad)
    out = next((i for i, (px, py) in enumerate(poses, 1) if not in_band(px, py, m)), None)
    check(out is not None and out <= BAND[0]["delay"],
          f"the pad leaves the band (with the {m} px margin) before the burn (frame {out})")
    # Walking down into the band from above, the tell running.
    above = obs(96, 20, BAND)
    walk = pilot.evade_filter(above, ACTION_DOWN)
    check(walk & 0x0F != ACTION_DOWN, f"a walk down into the band is turned aside (pad {walk & 0x0F:#x})")
    # Walking along, clear of the band.
    clear = obs(96, 4, BAND)
    check(pilot.evade_filter(clear, ACTION_LEFT) == ACTION_LEFT, "a walk clear of the band is kept")
    # CONTROL: main's observation has no leybeam box.
    blind = obs(96, 56, [])
    check(pilot.evade_filter(blind, 0) == 0,
          "CONTROL: with no leybeam box the hero stays in the lane (main)")
    check(pilot.evade_filter(obs(96, 20, []), ACTION_DOWN) == ACTION_DOWN,
          "CONTROL: with no leybeam box the walk into the lane is kept (main)")
    print(f"[pilot-leybeam] {'FAIL ' + str(len(failures)) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
