#!/usr/bin/env python3
"""The PyBoy pilot's #1146 pos_stalls (beta109 QA sweep, stages 4-7, Normal).

Each case replays the pilot's own decision on an observation recorded at the
stall (scripts/pilot_fixtures/1146-*.json), and each goes red with its fix
taken out (the "control" checks rebuild the old behaviour in place):

  * stage-4 room 86, Corvin beside a giant (sanctuary, seed C0FFEE01):
    giant_orbit_action chose its sidestep by the room's midline (py 60), so
    at y 60 it stepped DOWN and at y 61 straight back UP, 1,000+ frames. The
    orbit now keeps its side while that side is open.
  * stage-4 court room 67, Picsean (court, seed C0FFEE01): a Mirror Moth
    steps against the hero's motion, so each step toward a firing pose slid
    it the other way, route_to_hostile's goal set swapped sides and the route
    turned back: a 4-14 px shuttle for 600+ frames. Routing now plans
    against the point where hero and moth line up.
  * stage-7 room 163, Picsean (boss, seed C0FFEE01): a Vault Hand carried the
    hero from the locked Sun Lattice room 164 back to the foyer 163 and the
    cart kept 164's puzzle state, so the solver struck vanes that are floor
    in 163 (45 strikes, 1,700 frames). The solver now needs the fixtures on
    the grid; room 164's own observation still plans.

  * Riftwild screen 3, Picsean (riftwild, seed 5EED1234): from the screen's
    top row the pilot held a DOWN lane to a Mire Spore for 600 frames, but
    projectile.c despawns player fire within 8 px of the room edge, so no
    shot lived past its first move. The lane test now applies that border.

The beta109 Riftwild screen 3 report (seed C0FFEE01) was a Warden fight
plus the major-item ceremony, not a pilot stall: test_qa_sweep_pos_stall.py
covers the detector change. No ROM.

  python3 scripts/test_pilot_stall_1146.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_DOWN, ACTION_UP  # noqa: E402

FIX = ROOT / "scripts/pilot_fixtures"
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def load(name: str) -> dict:
    obs = json.loads((FIX / name).read_text())
    gates = pilot.passable_gates(obs["class_id"], obs.get("waygear_owned", 0))
    pilot._move["walkable"] = pilot.move_walkable(obs, gates)
    return obs


def orbit_walk(obs: dict, beats: int, commit: bool) -> list[int]:
    """Ys the hero visits taking giant_orbit_action's pad each beat."""
    obs = dict(obs)
    enemy = obs["hostiles"][0]
    aim = pilot.axis_action(enemy["x"] - obs["x"], enemy["y"] - obs["y"])
    pilot._orbit.clear()
    ys = []
    for _ in range(beats):
        if not commit:
            pilot._orbit.clear()           # the pre-#1146 orbit: no memory
        pad = pilot.giant_orbit_action(obs, enemy, aim)
        dx, dy = pilot.pad_delta(pad)
        obs["x"], obs["y"] = obs["x"] + dx, obs["y"] + dy
        obs["loop_counter"] = (obs["loop_counter"] + 1) & 0xFFFF
        ys.append(obs["y"])
    return ys


def room86() -> None:
    obs = load("1146-room86-giant-orbit.json")
    enemy = obs["hostiles"][0]
    check(obs["room"] == 86 and enemy.get("giant") and (obs["x"], obs["y"]) == (63, 60),
          "fixture: Corvin at (63, 60) beside room 86's giant")
    old = orbit_walk(obs, 40, commit=False)
    check(max(old) - min(old) <= 1,
          f"control: the midline orbit shuttles y {min(old)}..{max(old)}")
    new = orbit_walk(obs, 40, commit=True)
    check(max(new) - min(new) >= 30,
          f"the orbit keeps its side and travels (y {min(new)}..{max(new)} in 40 beats)")
    # A lapse (a beat more than ORBIT_COMMIT_GAP passes later) or a new room
    # chooses afresh rather than keeping a stale side.
    pilot._orbit.clear()
    pilot.orbit_remember({**obs, "loop_counter": 0}, ACTION_UP)
    choices = ((ACTION_DOWN, 0, 1), (ACTION_UP, 0, -1))
    check(pilot.orbit_kept({**obs, "loop_counter": pilot.ORBIT_COMMIT_GAP}, choices) == ACTION_UP,
          "a running orbit keeps its side")
    check(pilot.orbit_kept({**obs, "loop_counter": pilot.ORBIT_COMMIT_GAP + 9}, choices) == 0,
          "a lapsed orbit chooses afresh")
    check(pilot.orbit_kept({**obs, "room": 87, "loop_counter": 1}, choices) == 0,
          "a new room chooses afresh")


def mirror_walk(obs: dict, moth: dict, beats: int) -> tuple[int, list]:
    """Closed loop: the hero takes route_to_hostile's step each beat and the
    moth steps 1 px against the hero's motion every third moving frame
    (enemy_mirror.c). The beat a real firing lane opens, else -1, and the
    hero's poses."""
    obs, moth = dict(obs), dict(moth)
    fire = pilot.FIRE_RANGES[obs["class_id"]]
    moved, poses = 0, []
    for beat in range(beats):
        if pilot.hostile_firing_action(obs, moth, fire):
            return beat, poses
        pad = pilot.route_to_hostile(obs, moth, fire, 56) & 0x0F
        dx, dy = slide_step(obs, *pilot.pad_delta(pad))
        if dx or dy:
            obs["x"], obs["y"] = obs["x"] + dx, obs["y"] + dy
            moved += 1
            if moved % 3 == 0:
                moth["x"], moth["y"] = moth["x"] - dx, moth["y"] - dy
        poses.append((obs["x"], obs["y"]))
    return -1, poses


def slide_step(obs: dict, dx: int, dy: int) -> tuple[int, int]:
    """The pixel a held direction moves the hero: the step itself, or the
    cart's corner slide (room_player_corner_slide: 1 px toward a gap up to 3
    px aside), or nothing."""
    if not (dx or dy):
        return 0, 0
    if pilot.pose_open(obs, obs["x"] + dx, obs["y"] + dy):
        return dx, dy
    sx, sy = (1 if dy else 0), (1 if dx else 0)
    for distance in (1, 2, 3):
        for sign in (-1, 1):
            x, y = obs["x"] + sign * sx * distance, obs["y"] + sign * sy * distance
            if pilot.pose_open(obs, x, y) and pilot.pose_open(obs, x + dx, y + dy):
                return sign * sx, sign * sy
    return 0, 0


def room67() -> None:
    obs = load("1146-room67-mirror-moth.json")
    moth = next(h for h in obs["hostiles"] if (h["kind"], h["x"]) == (16, 123))
    check(obs["room"] == 67 and (obs["x"], obs["y"]) == (198, 79)
          and moth["kind"] == pilot.ENEMY_MIRROR_MOTH,
          "fixture: Picsean at (198, 79) in court room 67, a Mirror Moth at (123, 150)")
    real = pilot.route_target
    pilot.route_target = lambda o, e: e          # the pre-#1146 route
    try:
        old_beat, old = mirror_walk(obs, moth, 400)
    finally:
        pilot.route_target = real
    span = max(p[1] for p in old[-200:]) - min(p[1] for p in old[-200:])
    check(old_beat < 0 and span <= 12,
          f"control: routing at the moth's pixel never finds a lane and shuttles "
          f"(y span {span} px over the last 200 beats)")
    new_beat, _ = mirror_walk(obs, moth, 400)
    check(0 <= new_beat < 200, f"routing at the meeting point opens a real lane (beat {new_beat})")
    hero = {**obs, "x": 100, "y": 40}
    meet = pilot.route_target(hero, {**moth, "x": 140, "y": 160})
    check((meet["x"], meet["y"]) == (130, 130), "the meeting point is (3 * moth + hero) / 4")
    stepped = {**hero, "x": hero["x"] + 12}
    check(pilot.route_target(stepped, {**moth, "x": 136, "y": 160})["x"] == 130,
          "it stays put while the hero walks and the moth steps back")
    other = {**moth, "kind": 5}
    check(pilot.route_target(hero, other) is other, "other bodies plan at their own pixel")
    # A wall-pinned moth: the hero walks 6 px east and the moth never moves
    # on x, so x is planned at the moth; y, untested yet, keeps the meeting point.
    pilot._mirror_seen.clear()
    pilot._mirror_real.clear()
    wall = {**moth, "x": 140, "y": 160}
    for step in range(pilot.MIRROR_PINNED_PX + 1):
        got = pilot.route_target({**hero, "x": hero["x"] + step,
                                  "loop_counter": step}, wall)
    check((got["x"], got["y"]) == (140, 130),
          f"an axis the moth never moves on is planned at its pixel ({got['x']}, {got['y']})")
    # The court's last moth sat asleep off camera (no mirroring) in the
    # south-east corner while the hero shuffled at (197-199, 152) for 600
    # frames: the meeting-point plan held at a pose with no real lane, the
    # moth's own plan stepped off it, and the next beat walked back.
    corner = load("1146-room67-pinned-moth.json")
    stuck = next(h for h in corner["hostiles"] if h["kind"] == pilot.ENEMY_MIRROR_MOTH)
    check((corner["x"], corner["y"], stuck["x"], stuck["y"]) == (198, 152, 206, 231),
          "fixture: Picsean at (198, 152), the last moth still at (206, 231)")

    fire = pilot.FIRE_RANGES[corner["class_id"]]

    def corner_pads(remember: bool) -> list[int]:
        pilot._mirror_seen.clear()
        pilot._mirror_real.clear()
        o, pads = dict(corner), []
        for _ in range(12):
            if not remember:
                pilot._mirror_real.clear()     # no hold memory
            pad = pilot.route_to_hostile(o, stuck, fire, 56) & 0x0F
            dx, dy = slide_step(o, *pilot.pad_delta(pad))
            o["x"], o["y"] = o["x"] + dx, o["y"] + dy
            o["loop_counter"] = (o["loop_counter"] + 1) & 0xFFFF
            pads.append(pad)
        return pads

    old = corner_pads(remember=False)
    check({ACTION_UP, ACTION_DOWN} <= set(old),
          f"control: without the hold memory the plans alternate ({old})")
    new = corner_pads(remember=True)
    check(ACTION_UP not in new and new[0] == ACTION_DOWN,
          f"a held meeting point hands the moth's own route the next beats ({new})")
    key = pilot._mirror_key(corner, stuck)
    check(key in pilot._mirror_real
          and pilot.route_target({**corner, "loop_counter": corner["loop_counter"] + 5}, stuck) is stuck,
          "while the hold is fresh the moth is planned at its own pixel")
    check(pilot.route_target({**corner, "loop_counter": corner["loop_counter"]
                              + pilot.MIRROR_REAL_HOLD + 13}, stuck) is not stuck,
          "after MIRROR_REAL_HOLD passes the meeting point is back")


def riftwild3() -> None:
    obs = load("1146-riftwild3-border-lane.json")
    spore = next(h for h in obs["hostiles"] if h["kind"] == 17)
    fire = pilot.FIRE_RANGES[obs["class_id"]]
    check((obs["world_mode"], obs["world_screen"], obs["x"], obs["y"]) == (True, 3, 146, 0)
          and (spore["x"], spore["y"]) == (144, 64),
          "fixture: Picsean on Riftwild screen 3's top row, a Mire Spore 64 px below")
    real = pilot.shot_inside_border
    pilot.shot_inside_border = lambda *a: True       # no border
    try:
        old = pilot.hostile_firing_action(obs, spore, fire)
    finally:
        pilot.shot_inside_border = real
    check(old == ACTION_DOWN, "control: without the border the top row reads as a DOWN lane")
    check(pilot.hostile_firing_action(obs, spore, fire) == 0,
          "a shot born within 8 px of the edge despawns: no lane from y 0")
    check(pilot.hostile_firing_action(obs, spore, fire, player_x=146, player_y=4) == ACTION_DOWN,
          "from y 4 the shot's first move clears the border: a real lane")
    check(pilot.route_to_hostile(obs, spore, fire, 56) != 0,
          "the route leaves the dead pose instead of holding A on it")


def room163() -> None:
    foyer = load("1146-room163-stale-sun.json")
    puzzle = foyer["puzzle"]
    check(foyer["room"] == 163 and puzzle["kind"] == pilot_puzzles.PUZZLE_SUN
          and puzzle["locked"], "fixture: room 163 carries a locked Sun puzzle state")
    check(not pilot_puzzles.sun_fixtures_here(foyer, puzzle),
          "room 163's grid holds none of the named vanes or the crystal")
    pilot_puzzles.reset()
    check(pilot_puzzles.puzzle_action(foyer, 9040) is None,
          "the solver leaves room 163 to the room pilot")
    lattice = load("1146-room164-sun.json")
    check(lattice["room"] == 164 and pilot_puzzles.sun_fixtures_here(lattice, lattice["puzzle"]),
          "room 164's grid holds its lattice")
    calm = {**lattice, "hostiles": []}
    pilot_puzzles.reset()
    beat = pilot_puzzles.puzzle_action(calm, 7400)
    check(isinstance(beat, int), f"the solver still plans in room 164 (beat {beat})")
    # Control: the same foyer observation with 164's grid planned a strike.
    staged = {**foyer, "world_tiles": lattice["world_tiles"], "hostiles": []}
    pilot_puzzles.reset()
    check(isinstance(pilot_puzzles.puzzle_action(staged, 9040), int),
          "control: with the lattice on the grid the foyer pose plans (the check is the only gate)")


def main() -> int:
    room86()
    room67()
    riftwild3()
    room163()
    print(f"[pilot-stall-1146] {'FAIL ' + str(len(failures)) if failures else 'OK'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
