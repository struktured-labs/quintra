#!/usr/bin/env python3
"""The PyBoy pilot keeps off spike tiles (#1062).

Spikes (BGT_SPIKES, tile 31) are floor the hero can stand on, but each touch
costs a half-heart. The pilot's movement counted them as plain floor, so in
Ember room 56 (cell 15, the Stage Reaper Hunt with its eight spike jaws) it
lost 52 of 178 HP to spikes and died in 10 of 15 seeded Normal runs.

controller_action now builds the beat's movement table with move_walkable:
WALKABLE plus the hero's gates, less HAZARD_FLOOR, unless the hero already
stands on a spike (then it may step any way off). WALKABLE itself is
unchanged, so qa_sweep's tile checks and firing lanes still read spikes as
floor.

Checks, on synthetic observations (no ROM):
  - move_walkable drops spikes, keeps gates, and gives spikes back when the
    feet-box centre (x + 8, y + 12) is on one, and only then;
  - qa_sweep's in_wall detector (hero_pose_open) reads spikes as floor;
  - firing lanes (hostile_firing_action) do not run across spike floor;
  - with that table, the route to a goal beyond a spike strip goes round it,
    pose_open refuses a step onto a spike, and a hero on a spike can leave;
  - WALKABLE still contains 31;
  - controller_action installs move_walkable each beat.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import ACTION_RIGHT  # noqa: E402
from run_pyboy_checkpoints import (HAZARD_FLOOR, KILN_BODY_AS, SHOT_LANE_TILES, WALKABLE,  # noqa: E402
                                   _bfs, hostile_firing_action, move_walkable,
                                   pose_open)

W, H = 20, 17
SPIKE = 31


def path(parent, end):
    out = []
    while end is not None:
        out.append(end)
        end = parent[end]
    return out[::-1]


def main() -> int:
    failures: list[str] = []

    def check(ok: bool, msg: str) -> None:
        print(("PASS " if ok else "FAIL ") + msg)
        if not ok:
            failures.append(msg)

    check(SPIKE in WALKABLE, "WALKABLE still holds spikes (qa_sweep reads it)")
    check(HAZARD_FLOOR == {SPIKE}, "HAZARD_FLOOR is BGT_SPIKES")

    # move_walkable.
    tiles = [1] * (W * H)
    tiles[12 * W + 10] = SPIKE                 # x 80..87, y 96..103
    clear = {"x": 40, "y": 84, "tiles": tiles}  # feet centre (48, 96)
    on = {"x": 74, "y": 84, "tiles": tiles}     # feet centre (82, 96): on it
    edge = {"x": 70, "y": 84, "tiles": tiles}   # feet centre (78, 96) clear; a corner on it
    check(SPIKE not in move_walkable(clear, set()), "a clear hero's moves avoid spikes")
    check(SPIKE in move_walkable(on, set()), "a hero on a spike may step onto spikes (to leave)")
    check(SPIKE not in move_walkable(edge, set()),
          "a corner on a spike (harmless: the cart reads the feet centre) does not open spikes")
    check(100 in move_walkable(clear, {100}), "passable gates are kept")

    # Routing and steps with the table installed, as controller_action does.
    tiles = [1] * (W * H)
    for y in range(6, 11):
        tiles[y * W + 10] = SPIKE
    obs = {"x": 30, "y": 56, "tiles": tiles}
    rpc._move["walkable"] = move_walkable(obs, set())
    found, parent = _bfs(tiles, W, H, (4, 8), {(15, 8)})
    route = path(parent, found) if found else []
    touched = [c for c in route if tiles[c[1] * W + c[0]] == SPIKE
               or tiles[c[1] * W + c[0] + 1] == SPIKE]
    check(found == (15, 8), "the far side of a spike strip is reached")
    check(not touched, f"the route goes round the strip (feet over spikes at {touched})")
    check(not pose_open(obs, 74, 56), "pose_open refuses a pose with feet on a spike")
    check(pose_open(obs, 60, 56), "and accepts one clear of it")
    standing = {"x": 74, "y": 72, "tiles": tiles}   # feet centre (82, 84): row 10, on it
    rpc._move["walkable"] = move_walkable(standing, set())
    check(any(pose_open(standing, 74 + dx, 72 + dy) for dx, dy in ((-2, 0), (2, 0), (0, 2))),
          "a hero standing on a spike has an open step off it")
    rpc._move["walkable"] = WALKABLE

    # Firing lanes skip spike floor (a firing pose across a spike column held
    # Vespine shuttling beside it in Ember room 55).
    # #1480 adds exactly one non-floor tile: shots fly over the Kiln King's
    # BG body (kiln_lane_clear decides which brick stops them).
    check(SPIKE not in SHOT_LANE_TILES and KILN_BODY_AS not in HAZARD_FLOOR
          and SHOT_LANE_TILES == (WALKABLE - HAZARD_FLOOR) | {KILN_BODY_AS},
          "SHOT_LANE_TILES is WALKABLE less hazard floor, plus the Kiln body")
    tiles = [1] * (W * H)
    obs = {"x": 40, "y": 56, "tiles": tiles}
    enemy = {"x": 120, "y": 56}
    check(hostile_firing_action(obs, enemy, 96) == ACTION_RIGHT,
          "a clear row is a firing lane")
    for row in range(H):
        tiles[row * W + 10] = SPIKE      # a spike column across the shot's path
    check(hostile_firing_action({**obs, "tiles": tiles}, enemy, 96) == 0,
          "a row with a spike between is not")

    # qa_sweep's in_wall detector must not flag a hero standing on a spike.
    import qa_sweep
    tiles = [1] * (W * H)
    tiles[12 * W + 10] = SPIKE
    rpc._move["walkable"] = move_walkable({"x": 40, "y": 84, "tiles": tiles}, set())
    check(qa_sweep.hero_pose_open(pose_open, {"x": 74, "y": 84, "tiles": tiles}, 74, 84, set()),
          "qa_sweep's in_wall check reads a hero on a spike as on floor")
    rpc._move["walkable"] = WALKABLE

    src = Path(rpc.__file__).read_text()
    check('_move["walkable"] = move_walkable(obs, gates)' in src,
          "controller_action installs move_walkable every beat")

    print(f"{'FAIL' if failures else 'PASS'} test_pilot_spike_cost "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
