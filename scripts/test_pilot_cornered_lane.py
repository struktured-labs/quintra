#!/usr/bin/env python3
"""The PyBoy pilot fights from a corner its room retreat cannot leave (#1661).

Normal Sauran (qa_sweep normal-sauran-s3-court-seed00000002, main
6c7d3337e) fought a sealed court of Fold Stars in Ember room 49 and backed
into a pocket on the north wall at (110, 0). The nearest star hovered at
(128, 8), inside Sauran's retreat radius. To the pilot every way out read
closed: lava (tile 21) to the left, the wall above, and every pose below
puts a foot probe on the spikes (tile 31) of column 15. And from y 0 no
shot lives: projectile.c despawns player fire born inside the 8 px border
(#1146), so hostile_firing_action found no lane. ordinary_retreat_action
returned its walled away-step, and the pilot pressed the lava from frame
~6500 to the end of the task: a pos_stall, the star never hit (lane5's
trace on the issue).

The pocket is closed to the pilot, not the cart: the cart walks spikes and
its spike damage reads only the feet centre, (x + 8, y + 12) (room.c
feet_tile). At (110, 6) the centre is (118, 18), plain floor, and the RIGHT
lane to the star is clear. cornered_lane_action now runs when the room
retreat would press a wall: it fires the lane from here (a turn tap, then
A alone), or steps toward the nearest cart-safe pose within
CORNER_LANE_REACH that has one.

Replayed from lane5's observation at frame 6520
(scripts/pilot_fixtures/1661-room49-fold-star-pocket.json), closed loop
through controller_action, the stars held still, the hero moved per axis
at Sauran's SPD under the cart's step rule (spikes walkable):
  * the fixture is the pocket: the pilot's own pose test closes left, up
    and down, the cart's opens down, and no lane leaves (110, 0);
  * the pilot presses a wall on few beats (main: 300 of 400);
  * it fires the star's lane: A while facing a live lane, from a pose the
    shot can leave (main: never);
  * it never stands in contact with a star, and its feet centre never
    touches spikes.

No ROM: the recorded observation. The live repro is the qa_sweep task above.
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

FIX = ROOT / "scripts/pilot_fixtures/1661-room49-fold-star-pocket.json"
BEATS = 400
SPD = 5            # Sauran's base SPD 4, plus one as gear raises it
FACE = {ACTION_DOWN: 0, ACTION_RIGHT: 1, ACTION_UP: 2, ACTION_LEFT: 3}
STAR = (128, 8)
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


def cart_open(obs: dict, x: int, y: int) -> bool:
    """The cart's step rule: the pilot's pose test with spikes walkable."""
    saved = pilot._move["walkable"]
    pilot._move["walkable"] = saved | pilot.HAZARD_FLOOR
    try:
        return pilot.pose_open(obs, x, y)
    finally:
        pilot._move["walkable"] = saved


def on_spikes(obs: dict) -> bool:
    tiles, w, h = pilot.observation_grid(obs)
    fx, fy = (obs["x"] + 8) // 8, (obs["y"] + 12) // 8
    return tiles[fy * w + fx] in pilot.HAZARD_FLOOR


def touching(obs: dict) -> bool:
    return any(pilot.detour_too_close(obs, h, 0) for h in obs["hostiles"])


def play(obs: dict, beats: int, start: int = 6520) -> dict:
    out = {"contact": 0, "wall": 0, "shots": 0, "first_shot": None,
           "spikes": 0}
    pilot.reset_pilot()
    obs = dict(obs)
    star = next(h for h in obs["hostiles"] if (h["x"], h["y"]) == STAR)
    acc = 0
    for f in range(beats):
        elapsed = start + f
        obs["loop_counter"] = elapsed
        act = pilot.controller_action(obs, elapsed)
        pad = act & 0x0F
        dx, dy = pilot.pad_delta(pad)
        if pad:
            obs["facing"] = next(FACE[b] for b in (ACTION_DOWN, ACTION_RIGHT,
                                                  ACTION_UP, ACTION_LEFT)
                                 if pad & b)
        if act & ACTION_A:
            lane = pilot.hostile_firing_action(obs, star, 120)
            if lane and FACE.get(lane) == obs["facing"]:
                out["shots"] += 1
                if out["first_shot"] is None:
                    out["first_shot"] = f
        if pad and not (dx and cart_open(obs, obs["x"] + dx, obs["y"])) \
                and not (dy and cart_open(obs, obs["x"], obs["y"] + dy)):
            out["wall"] += 1
        steps = 0
        if pad:
            acc += SPD
            while acc >= 5:
                acc -= 5
                steps += 1
        for _ in range(steps):
            if dx and cart_open(obs, obs["x"] + dx, obs["y"]):
                obs["x"] += dx
            if dy and cart_open(obs, obs["x"], obs["y"] + dy):
                obs["y"] += dy
        out["contact"] += touching(obs)
        out["spikes"] += on_spikes(obs)
    out["end"] = (obs["x"], obs["y"])
    return out


def main() -> int:
    base = load()
    x, y = base["x"], base["y"]
    star = next(h for h in base["hostiles"] if (h["x"], h["y"]) == STAR)
    check((x, y) == (110, 0), "fixture: Sauran at (110,0), a Fold Star at (128,8)")
    check([pilot.pose_open(base, x + sx, y + sy)
           for sx, sy in ((-1, 0), (0, -1), (0, 1))] == [False, False, False],
          "fixture: to the pilot's pose test left, up and down are closed")
    check(cart_open(base, x, y + 1)
          and not on_spikes({**base, "x": x, "y": 6}),
          "...but the cart walks down, and (110,6) keeps the feet off spikes")
    check(not pilot.hostile_firing_action(base, star, 120)
          and pilot.hostile_firing_action(base, star, 120,
                                          player_x=110, player_y=6) == ACTION_RIGHT,
          "no lane leaves (110,0) (border despawn); RIGHT does from (110,6)")

    run = play(base, BEATS)
    print(f"  run: {run}")
    check(run["wall"] <= BEATS // 10,
          f"the pilot presses a wall on few beats ({run['wall']} of {BEATS})")
    check(run["first_shot"] is not None and run["first_shot"] <= 60
          and run["shots"] >= BEATS // 4,
          f"it fires the star's lane (first at beat {run['first_shot']}, "
          f"{run['shots']} lane shots, ends at {run['end']})")
    check(run["contact"] == 0,
          f"it never stands in contact with a star ({run['contact']} beats)")
    check(run["spikes"] == 0,
          f"its feet centre never touches spikes ({run['spikes']} beats)")

    print("[pilot-cornered-lane] " + ("PASS" if not failures else
                                      f"FAIL ({len(failures)})"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
