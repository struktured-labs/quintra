#!/usr/bin/env python3
"""#1599: the pilot fights Briar Crown's buds from poses clear of the hedge.

lane 4's soak of main e363c7cc0 logged 13 pos_stalls in room 40 (Corvin 7,
Sauran 3, Wolfkin 3). Each time the hero stood in the top-right corner,
around (174..187, 3..45), and landed nothing for 600+ frames. The same 13
reproduced on main 22681f9c3. Both have one cause.

A ripe bud sits on the live hedge, and evade_filter keeps the hero out of
the hedge's reach (hazard_score, the "tail" margin). The bud branch's
lane was one whose aim tap (pad + A, which also walks a pixel) stepped
into that reach. evade_filter took the pad away, and bare A fired along the
old heading into the east wall. Its route to a farther bud ran along the
hedge row, so evade_filter cancelled each step and the action was 0.
briar_lane_guards now keeps a firing pose only if the pose and its aim tap
are clear, and walks only through clear cells.

  fixture  the pilot's real observations at three stalled beats, recorded
           on main 22681f9c3 (scripts/pilot_fixtures/
           1599-room40-briar-corner.jsonl: Wolfkin boss frames 8300 and
           8600, seed 4D1A7E01; Corvin sanctuary frame 3480, seed
           B0A75EED; obs and the old pilot's action).
           control: with the old bud branch put back, the
           replay gives the recorded stall action again (0, or bare A).
           fixed: the action is a move or an aimed shot, never the stall.
           Walked closed-loop over the held room for WALK_BEATS (its shots
           fly on by their velocity; the hedge and the Crown hold), the
           hero either reaches a firing pose whose pose and aim tap are
           clear, or leaves qa_sweep's 24 px pos_stall box. It never stands
           in the hedge's reach on the way. A longer walk would cross the
           Crown, which the replay holds still and the cart does not.
  unit     lane_ok refuses the recorded bare-A corner poses. Frame 8300
           had no lane at all: its route ran along the hedge row from 7 px
           off the row's aligned pose, and hazard_aligned_step slides onto
           that pose first.

No ROM: a replay of recorded observations.

  uv run --with "pyboy==2.7.0" python scripts/test_pilot_briar_corner.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_A  # noqa: E402

FIX = ROOT / "scripts/pilot_fixtures/1599-room40-briar-corner.jsonl"
WALK_BEATS = 120
STALL_BOX = 24          # qa_sweep pos_stall: inside a 24 px box
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def ready(obs: dict) -> dict:
    """Fresh pilot memory and this hero's walkable table, as a new task."""
    pilot.reset_pilot()
    gates = pilot.passable_gates(obs["class_id"], obs.get("waygear_owned", 0))
    pilot._move["walkable"] = pilot.move_walkable(obs, gates)
    return obs


def bud_of(obs: dict) -> dict:
    """The bud the pilot aims at, as the bud branch builds it."""
    crown = next(h for h in obs["hostiles"] if h.get("briar_target"))
    tx, ty = crown["briar_target"]
    return {**crown, "x": tx, "y": ty, "hitbox": 0x88, "giant": False}


def as_obs(row: dict) -> dict:
    obs = row["obs"]
    for h in obs["hostiles"]:
        if h.get("briar_target"):
            h["briar_target"] = tuple(h["briar_target"])
    return obs


def old_briar_action(obs, enemy, elapsed):
    """The pre-#1599 bud branch: any lane, any route, the tap on two beats
    in eight (#1724 replaced the aim since)."""
    bud, reach = bud_of(obs), pilot.FIRE_RANGES[obs["class_id"]]
    lane = pilot.hostile_firing_action(obs, bud, reach)
    if lane:
        return (lane | ACTION_A) if elapsed % 8 < 2 else ACTION_A
    return pilot.route_to_hostile(obs, bud, reach, 16) or None


def replay(row: dict) -> None:
    tag = f"{row['task']} f{row['frame']}"
    obs = as_obs(row)
    reach = pilot.FIRE_RANGES[obs["class_id"]]
    check(obs["room"] == 40 and any(h.get("briar_target") for h in obs["hostiles"]),
          f"{tag}: fixture is room 40 with a ripe bud targeted")

    fixed = pilot.briar_action
    pilot.briar_action = old_briar_action
    try:
        old = pilot.controller_action(ready(dict(obs)), row["frame"])
    finally:
        pilot.briar_action = fixed
    check(old == row["old_action"],
          f"{tag}: control: the old pilot gives the recorded stall {row['old_action']} (got {old})")

    new = pilot.controller_action(ready(dict(obs)), row["frame"])
    check(new not in (0, ACTION_A),
          f"{tag}: the pilot moves or aims, not the stall (action {new})")

    bud = bud_of(obs)
    lane_ok, clear = pilot.briar_lane_guards(obs, bud, reach)
    if row["old_action"] == ACTION_A:
        # A bare A held a lane whose aim tap evade_filter took away.
        check(not lane_ok(obs["x"], obs["y"]),
              f"{tag}: lane_ok refuses the stalled pose ({obs['x']}, {obs['y']})")

    # Closed loop over the held room: take each beat's pad.
    walk = ready(dict(obs))
    _, room_w, room_h = pilot.observation_grid(walk)
    width, height = room_w * 8, room_h * 8
    entered = None
    reached = None
    for beat in range(WALK_BEATS):
        action = pilot.controller_action(walk, row["frame"] + beat)
        lane = (pilot.hostile_firing_action(walk, bud, reach)
                if walk["class_id"] == 0 else True)
        if lane and lane_ok(walk["x"], walk["y"]):
            reached = ("lane", beat, walk["x"], walk["y"])
            break
        if max(abs(walk["x"] - obs["x"]), abs(walk["y"] - obs["y"])) > STALL_BOX:
            reached = ("left the box", beat, walk["x"], walk["y"])
            break
        dx, dy = pilot.pad_delta(action)
        if (dx or dy) and pilot.pose_open(walk, walk["x"] + dx, walk["y"] + dy):
            walk["x"], walk["y"] = walk["x"] + dx, walk["y"] + dy
        if walk.get("loop_counter") is not None:
            walk["loop_counter"] = (walk["loop_counter"] + 1) & 0xFFFF
        # The held room's shots fly on (a frozen shot is dodged forever).
        walk["projectiles"] = [
            {**shot, "x": shot["x"] + shot["vx"], "y": shot["y"] + shot["vy"]}
            for shot in walk["projectiles"]
            if 0 <= shot["x"] + shot["vx"] < width and 0 <= shot["y"] + shot["vy"] < height]
        if entered is None and pilot.hazard_score(walk, walk["x"], walk["y"]):
            entered = (beat, walk["x"], walk["y"])
    check(reached is not None,
          f"{tag}: a clear firing pose, or out of the stall box, within "
          f"{WALK_BEATS} beats ({reached})")
    check(entered is None, f"{tag}: never steps into the hedge's reach on the way ({entered})")


def main() -> int:
    rows = [json.loads(line) for line in FIX.read_text().splitlines() if line.strip()]
    check(len(rows) == 3, f"fixture holds the three recorded stalls ({len(rows)})")
    for row in rows:
        replay(row)
    if failures:
        print(f"[pilot-briar-corner] FAIL {len(failures)}: {failures}")
        return 1
    print("[pilot-briar-corner] PASS the bud lane keeps off the hedge (#1599)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
