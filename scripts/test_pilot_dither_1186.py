#!/usr/bin/env python3
"""The PyBoy pilot's #1186 left/right dither (stage 8/9 QA sweep, Normal).

Wolfkin in stage-9 room 201 (entry state, normal-wolfkin-s9-entry) stood at
(112,152) pressing LEFT and RIGHT for 600+ frames with no swing: three Fold
Stars stacked about (88,168) and one far away. Two faults, each replayed from
the observation recorded at the stall
(scripts/pilot_fixtures/1186-room201-fold-stars.json):

  * The shortest walk to a firing pose outside the retreat radius (24 px)
    went LEFT along the floor, inside the radius, so the next beat backed
    out RIGHT: every step turned round. _route_to_lane now routes around
    the radius when a route does (here UP first).
  * break_dither's watch restarts when the hostile count falls (a kill).
    It counted distinct poses, and the stacked stars share a pixel from
    frame to frame, so the count fell with no kill and the watch never
    reached DITHER_FRAMES. It now counts slots.

test_pilot_room201.py plays the room itself. No ROM here.

  python3 scripts/test_pilot_dither_1186.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402

FIX = ROOT / "scripts/pilot_fixtures/1186-room201-fold-stars.json"
RETREAT = 24          # retreat_ranges[0], Wolfkin
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def load() -> dict:
    obs = json.loads(FIX.read_text())
    gates = pilot.passable_gates(obs["class_id"], obs.get("waygear_owned", 0))
    pilot._move["walkable"] = pilot.move_walkable(obs, gates)
    return obs


def route_walk() -> None:
    obs = load()
    pilot.reset_pilot()
    # At the stall the pilot held star slot 9 (a Fold Star keeps the pick
    # within TARGET_STICK), 24 px off: just outside the radius.
    pilot._held_target["key"] = (obs["room"], obs.get("world_screen"), 9)
    star = pilot.pick_target(obs, 3991)
    check(star["slot"] == 9, f"fixture: the held target is slot 9 ({star['slot']})")
    first = pilot._controller_action(obs, 3991) & 0x0F
    check(first == pilot.ACTION_UP,
          f"the pilot's own beat steps UP round the radius, not LEFT ({first})")
    reach0 = max(abs(star["x"] - obs["x"]), abs(star["y"] - obs["y"]))
    check(reach0 >= RETREAT and not pilot.hostile_firing_action(
        obs, star, pilot.FIRE_RANGES[0]),
        f"fixture: outside the radius ({reach0} px) with no lane")
    x, y, closest = obs["x"], obs["y"], reach0
    for _ in range(20):
        here = {**obs, "x": x, "y": y}
        step = pilot.route_to_hostile(here, star, pilot.FIRE_RANGES[0], RETREAT)
        dx, dy = pilot.pad_delta(step & 0x0F)
        if not step or not pilot.pose_open(here, x + dx, y + dy):
            break
        x, y = x + dx, y + dy
        closest = min(closest, max(abs(star["x"] - x), abs(star["y"] - y)))
    # Main walked LEFT to 17 px, where the caller retreats: a shuttle.
    check(closest >= RETREAT - 1,
          f"the route keeps outside the retreat radius (closest {closest} px)")


def dither_watch() -> None:
    obs = load()
    pilot.reset_pilot()
    base = obs["hostiles"]
    tripped = None
    for frame in range(1, pilot.DITHER_FRAMES + 40):
        hostiles = [dict(h) for h in base]
        if frame % 3 == 0:
            # Two stacked stars on one pixel, as recorded every few frames.
            hostiles[2]["x"], hostiles[2]["y"] = hostiles[0]["x"], hostiles[0]["y"]
        here = {**obs, "hostiles": hostiles, "x": obs["x"] + frame % 3 - 1}
        pad = pilot.ACTION_RIGHT if frame % 2 else pilot.ACTION_LEFT
        out = pilot.break_dither(here, pad, frame)
        if out & 0x0F != pad:
            tripped = frame
            break
    check(tripped is not None and tripped <= pilot.DITHER_FRAMES + 2,
          f"break_dither trips on the stacked-star shuttle (frame {tripped})")


def main() -> int:
    route_walk()
    dither_watch()
    print("[pilot-dither-1186] " + ("FAIL" if failures else "PASS"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
