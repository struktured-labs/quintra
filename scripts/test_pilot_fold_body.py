#!/usr/bin/env python3
"""The PyBoy pilot keeps off Fold Star bodies (#1495).

A Fold Star's body hurts in both phases; only the contracted core takes
hits. On main a4c0e1965 the Normal soak of stages 2, 3, 5 and 8 (5 heroes x
entry/court/boss/sanctuary x seeds 1-3) lost 8 of 59 deaths to Fold Star
bodies. A frame trace of each touch showed the hero closing 13-83 px of the
last 60 frames' gap and the star 0-14: the pilot walked into slow or still
stars, mostly expanded ones in 9-14-star courts. evade_filter steered round
shots, hazard cells and giants only. hazard_score now counts a Fold Star's
contact box (the cart's aabb_overlap_player, plus FOLD_BODY_MARGIN), and
evade_filter runs whenever one is in the room. Same sweep after: 0 Fold Star
kills, 47 deaths, room changes 1,296 -> 1,300.

Checks, on synthetic observations (no ROM):
  - the keep-out box matches the cart's contact test at its edges;
  - evade_filter turns a walk into an expanded star aside, and the pad it
    picks does not reach contact within the horizon;
  - a walk past a far star, and a room with no star, are left alone;
  - CONTROL: with the star's kind changed to a plain crawler (the old rule),
    the walk-in is kept, so the check above is not vacuous.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_DOWN, ACTION_RIGHT  # noqa: E402

FOLD = pilot.ENEMY_FOLD_STAR
TILES = [1] * (20 * 17)
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def star(x, y, state=1, hitbox=0xCC, kind=FOLD):
    return {"slot": 3, "kind": kind, "x": x, "y": y, "state": state,
            "phase_timer": 40, "hp": 20, "vx": 0, "vy": 0, "hitbox": hitbox}


def obs(x, y, hostiles, class_id=0):
    return {"x": x, "y": y, "class_id": class_id, "hostiles": hostiles,
            "tiles": TILES, "room": 191, "world_screen": 0, "world_mode": 0,
            "projectiles": [], "pickups": [], "hazards": [], "active_charge": 0,
            "shield_timer": 0, "mp": 0, "hp": 10, "hp_max": 10}


def cart_touch(px, py, s) -> bool:
    """entity.c aabb_overlap_player: hurtbox x+5..x+10, y+9..y+14."""
    w, h = s["hitbox"] >> 4, s["hitbox"] & 15
    return (px + 5 < s["x"] + w and px + 11 > s["x"]
            and py + 9 < s["y"] + h and py + 15 > s["y"])


def box() -> None:
    s = star(80, 80)
    o = obs(0, 0, [s])
    touching = [(px, py) for px in range(40, 120) for py in range(40, 120)
                if cart_touch(px, py, s)]
    check(all(pilot.hazard_score(o, px, py) for px, py in touching),
          f"every pose the cart counts as a touch scores as a hazard ({len(touching)} poses)")
    m = pilot.FOLD_BODY_MARGIN
    far = [(px, py) for px in range(40, 120) for py in range(40, 120)
           if not any(cart_touch(px + dx, py + dy, s)
                      for dx in range(-m - 1, m + 2) for dy in range(-m - 1, m + 2))]
    check(not any(pilot.hazard_score(o, px, py) for px, py in far),
          f"no pose more than the margin from a touch is a hazard ({len(far)} poses)")


def steer() -> None:
    pilot._pace["rate"] = 1.0
    s = star(60, 104)                       # still, expanded, 30 px below
    o = obs(60, 70, [s])
    out = pilot.evade_filter(o, ACTION_DOWN)
    check(out & 0x0F != ACTION_DOWN, f"a walk down into the star is turned aside (pad {out & 0x0F:#x})")
    poses = pilot._path(o, out & 0x0F)
    check(not any(cart_touch(px, py, s) for px, py in poses),
          "the chosen pad reaches no contact within the horizon")
    far = obs(60, 70, [star(140, 20)])
    check(pilot.evade_filter(far, ACTION_DOWN) == ACTION_DOWN, "a walk past a far star is kept")
    none = obs(60, 70, [])
    check(pilot.evade_filter(none, ACTION_RIGHT) == ACTION_RIGHT, "a room without stars is untouched")
    crawler = obs(60, 70, [star(60, 104, kind=0)])
    check(pilot.evade_filter(crawler, ACTION_DOWN) == ACTION_DOWN,
          "CONTROL: the same body as a plain crawler is walked into (the old rule)")


def main() -> int:
    print("[pilot-fold-body] units")
    box()
    steer()
    print(f"[pilot-fold-body] {'FAIL ' + str(len(failures)) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
