#!/usr/bin/env python3
"""The PyBoy pilot engages a still body it can only hit from inside its
retreat radius, without touching it (#1596).

Normal Wolfkin (qa_sweep normal-wolfkin-s8-boss, seed 0x7C3E9A51) cleared
Bloodmoon's Colossus and entered the Void Sanctum's sealed room 191, where a
Nox Basilisk sat wedged in the south-east corner at (216,208) and never
moved. Every Claw lane on it (Claw reach 36) lies 8-16 px from it, inside
Wolfkin's 24 px retreat radius, so the route stepped in and the retreat
stepped out: the hero shuttled between y 182 and 190 for 5,000 frames. The
beam took it to 1 HP and stops there (enemy_new_ai.c leaves the last
half-heart), so nothing hit either way. Replayed from the observation
recorded at the stall (scripts/pilot_fixtures/1596-room191-nox-basilisk.json):

  1. Closed loop through controller_action (evade, dash and aim
     bookkeeping included). The hero moves as room.c moves it: each axis
     on its own, at the champion's SPD through a 5-per-px accumulator (a
     press can move 2 px), walls from pose_open. Against the still Basilisk
     the pilot reaches a lane and strikes, and never stands in contact with
     its hitbox (the cart's aabb_overlap_player box). Main's pilot shuttled
     with no strike.
  2. The body must hold still: the same pose with a Basilisk seen moving
     keeps the ordinary retreat.
  3. A hero already in contact steps out by the centres (the top-left
     retreat pointed DOWN, deeper into the box).
  4. A lane outside the radius keeps the retreat: engage_still is only for
     bodies with none.
  5. Open approach (review of the first cut): a still body on open floor
     whose outside lanes are taken away. The old one-in-four lane tap walked
     a pixel in on each beat with nothing walking it back, and a 1 px
     clearance check missed the cart's 2 px presses. Wolfkin and Corvin
     from four sides: lane strikes, and no frame in contact.

No ROM: the recorded observation. The live repro is the qa_sweep task above.

  uv run --with pyboy python scripts/test_pilot_still_body.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (ACTION_A, ACTION_DOWN, ACTION_LEFT,  # noqa: E402
                               ACTION_RIGHT, ACTION_UP)

FIX = ROOT / "scripts/pilot_fixtures/1596-room191-nox-basilisk.json"
BEATS = 400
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


def touching(obs: dict) -> bool:
    return pilot.detour_too_close(obs, obs["hostiles"][0], 0)


# One above the base SPD (content/src/classes.rs: Wolfkin 5, Corvin 4), as
# gear raises it, so 2 px presses come up more often than at the base.
SPD = {0: 6, 2: 5}
FACE = {ACTION_DOWN: 0, ACTION_RIGHT: 1, ACTION_UP: 2, ACTION_LEFT: 3}


def play(obs: dict, beats: int, start: int = 1000) -> dict:
    """Drive controller_action for ``beats`` frames against a body that
    stays put, moving the hero per axis at its SPD (room.c move_acc)."""
    out = {"strikes": 0, "contact": 0, "first_strike": None}
    pilot.reset_pilot()
    obs = dict(obs)
    spd, acc = SPD[obs["class_id"]], 0
    for f in range(beats):
        elapsed = start + f
        obs["loop_counter"] = elapsed
        act = pilot.controller_action(obs, elapsed)
        if act & ACTION_A and pilot.hostile_firing_action(
                obs, obs["hostiles"][0], pilot.FIRE_RANGES[obs["class_id"]]):
            out["strikes"] += 1
            if out["first_strike"] is None:
                out["first_strike"] = f
        pad = act & 0x0F
        dx, dy = pilot.pad_delta(pad)
        steps = 0
        if pad:
            acc += spd
            while acc >= 5:
                acc -= 5
                steps += 1
            obs["facing"] = next(FACE[b] for b in (ACTION_DOWN, ACTION_RIGHT,
                                                  ACTION_UP, ACTION_LEFT) if pad & b)
        for _ in range(steps):
            if dx and pilot.pose_open(obs, obs["x"] + dx, obs["y"]):
                obs["x"] += dx
            if dy and pilot.pose_open(obs, obs["x"], obs["y"] + dy):
                obs["y"] += dy
        out["contact"] += touching(obs)
    out["end"] = (obs["x"], obs["y"])
    return out


def main() -> int:
    base = load()
    bas = base["hostiles"][0]
    check((base["x"], base["y"], bas["x"], bas["y"]) == (208, 183, 216, 208),
          "fixture: Wolfkin at (208,183), the Nox Basilisk still at (216,208)")
    check(not pilot.hostile_firing_action(base, bas, pilot.FIRE_RANGES[0]),
          "fixture: no Claw lane from the stall pose")

    # 1. Closed loop from the stall pose.
    run = play(base, BEATS)
    check(run["strikes"] >= 20,
          f"the pilot strikes from a lane ({run['strikes']} lane beats with A, "
          f"first at beat {run['first_strike']})")
    check(run["contact"] == 0,
          f"and never stands in contact with the body ({run['contact']} beats)")
    check(run["first_strike"] is not None
          and run["first_strike"] <= pilot.STILL_FRAMES + 60,
          f"it engages within STILL_FRAMES + 60 beats (first strike "
          f"{run['first_strike']})")

    # 2. A body seen moving keeps the retreat (no still window yet).
    pilot.reset_pilot()
    near = {**base, "y": 190}
    moved = {**near, "hostiles": [{**bas, "x": bas["x"] - 4}]}
    pilot._controller_action(moved, 1000)
    beat = pilot._controller_action(near, 1001)
    check(beat == pilot.ordinary_retreat_action(near, bas),
          f"a moving Basilisk keeps the ordinary retreat (got {beat:#04x})")

    # 3. In contact: out by the centres, not DOWN into the box.
    inside = {**base, "x": 216, "y": 200}
    check(touching(inside), "fixture: (216,200) touches the Basilisk")
    step = pilot._centre_away(inside, bas)
    check(step == ACTION_UP,
          f"in contact, the step out goes UP, away from its centre (got {step:#04x})")
    pilot.reset_pilot()
    for f in range(pilot.STILL_FRAMES + 1):
        beat = pilot._controller_action(inside, 2000 + f)
    check(beat & 0x0F == ACTION_UP,
          f"and the pilot takes it (got {beat:#04x})")

    # 4. A lane outside the radius keeps the retreat. Open floor all round:
    # the same body in the room's middle has lanes 24-36 px out.
    mid = {**base, "x": 112, "y": 112 + 14,
           "hostiles": [{**bas, "x": 112, "y": 112}]}
    pilot.reset_pilot()
    beats = [pilot.engage_still(mid, mid["hostiles"][0], pilot.FIRE_RANGES[0],
                                24, 3001, True)]
    check(beats == [None],
          f"with a lane outside the radius, engage_still stands aside (got {beats})")

    # 5. Open approach, no lane outside the radius (the walls that cut those
    # lanes off are modelled by taking the verdict away).
    real = pilot._lane_outside
    pilot._lane_outside = lambda *a, **k: False
    try:
        floor = [1] * len(base["world_tiles"])
        for cls, name in ((0, "Wolfkin"), (2, "Corvin")):
            for hx, hy in ((112, 126), (112, 92), (96, 112), (128, 112)):
                o = {**base, "world_tiles": floor, "class_id": cls,
                     "x": hx, "y": hy, "hostiles": [{**bas, "x": 112, "y": 112}]}
                gates = pilot.passable_gates(cls, 0)
                pilot._move["walkable"] = pilot.move_walkable(o, gates)
                run = play(o, BEATS)
                check(run["strikes"] >= 20 and run["contact"] == 0,
                      f"open floor, {name} from ({hx},{hy}): {run['strikes']} lane "
                      f"strikes, {run['contact']} frames in contact")
    finally:
        pilot._lane_outside = real

    print(f"[pilot-still-body] {'FAIL' if failures else 'PASS'} "
          f"{'; '.join(failures) if failures else 'engages the room-191 Basilisk from a lane, never in contact'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
