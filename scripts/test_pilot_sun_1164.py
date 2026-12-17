#!/usr/bin/env python3
"""The PyBoy pilot's Sun Lattice solver is quick in a locked lattice (#1164).

The beta109 sweep found the solver slow in Sun Lattice rooms: about 1,100
frames in stage-5 room 115, and in Riftwild-after-stage-3 room 65 it never
struck at all (1,600 frames). Each case replays the solver on an observation
recorded in room 65 (scripts/pilot_fixtures/1164-room65-sun-doorway.json),
and each goes red with its fix taken out (the "control" checks):

  * An unreachable stance, or route step, is given up in SUN_BLOCKED_FRAMES. The solver's
    first stance sits beside the sealed west door, 5 px past where the cart
    lets the hero walk. It used to push into it for all of COMMIT_FRAMES
    (150) and then try the next cell of the same doorway.
  * A vane's post-turn debounce is waited out. spin() (sun_lattice.c)
    consumes a strike that lands within SL_DEBOUNCE frames of the vane's
    last turn. A vane that needs two or three turns used to get its next
    press the beat its first turn showed, so the shot was wasted and the
    solver sat out STRIKE_WAIT (30 frames).
  * A firm line from where the hero already stands is taken. The solver
    used to walk to the planned stance first.
  * Sauran's Tail Spike fans: a spike on each neighbouring diagonal joins
    the aimed one (projectile_tail_fan). Its stances rank clean fans first,
    so it stops turning vanes it already set. In room 115 its side spikes
    kept undoing solved vanes (143 strikes, never solved). One-shot kits
    are unaffected.

No ROM.

  python3 scripts/test_pilot_sun_1164.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_A  # noqa: E402

FIX = ROOT / "scripts/pilot_fixtures"
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def load(name: str) -> dict:
    obs = json.loads((FIX / name).read_text())
    # read_puzzle gives tuples; JSON brought them back as lists.
    pz = obs["puzzle"]
    pz["vanes"] = [tuple(v) for v in pz.get("vanes", [])]
    pz["sl_crystal"] = tuple(pz.get("sl_crystal", (0xFF, 0xFF)))
    gates = pilot.passable_gates(obs["class_id"], obs.get("waygear_owned", 0))
    pilot._move["walkable"] = pilot.move_walkable(obs, gates)
    return obs


def frozen_hero(obs: dict, beats: int, start: int = 300) -> list:
    """The solver's commit cell each beat while the hero cannot move."""
    pp.reset()
    cells = []
    for i in range(beats):
        pp.puzzle_action(obs, start + i)
        commit = pp._state.get("commit")
        cells.append(None if commit is None else tuple(commit["cell"]))
    return cells


def door_lip() -> None:
    """Mid-fight, a stance on the west door's lip is never chosen: the
    controller turns each step onto it into a sidestep (steps_out_door)."""
    obs = load("1164-room65-sun-doorway.json")
    check(bool(obs["hostiles"]), "fixture: hostiles in the room")
    pp.reset()
    answer = pp.puzzle_action(obs, 300)
    commit = pp._state.get("commit")
    check(isinstance(answer, int) and not answer & 0x08 and not answer & ACTION_A
          and (commit is None or not pp._on_door_lip(obs, commit["pose"])),
          f"mid-fight the solver walks away from the west door lip (action {answer})")
    saved = pp._off_door_lips
    pp._off_door_lips = lambda _obs, cells: cells
    try:
        old = frozen_hero(obs, 1)[0]
    finally:
        pp._off_door_lips = saved
    check(old is not None and old[0] <= 1,
          f"control: without the filter it takes the door-lip stance ({old})")


def doorway() -> None:
    # Calm room: the door-lip filter is off, so this is the stance give-up
    # alone, for any stance the cart won't let the hero reach.
    obs = {**load("1164-room65-sun-doorway.json"), "hostiles": []}
    check(obs["room"] == 65 and obs["puzzle"]["locked"], "fixture: locked Sun Lattice, room 65")
    cells = frozen_hero(obs, 60)
    first = cells[0]
    check(first is not None and first[0] <= 1,
          f"the solver's first stance is beside the west door ({first})")
    moved_on = next((i for i, c in enumerate(cells) if c != first), None)
    check(moved_on is not None and moved_on <= pp.SUN_BLOCKED_FRAMES + 2,
          f"an unreachable stance is given up in {moved_on} beats "
          f"(limit {pp.SUN_BLOCKED_FRAMES + 2})")
    failed = {c for _sig, c in pp._state.get("failed", ())}
    check({(first[0] + dx, first[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} <= failed,
          "the doorway stance and the cells beside it are failed together")
    answer = pp.puzzle_action(obs, 300 + 60)
    check(isinstance(answer, int) and answer != 0 and not answer & ACTION_A,
          f"the solver walks on to another stance (action {answer})")
    # Still frozen: the walk's first step is the next thing given up, so the
    # hero is never left walking into a wall with no commit to time out
    # (room 78, seed 0xC0FFEE01: 2,600 frames).
    for i in range(61, 61 + pp.SUN_BLOCKED_FRAMES + 4):
        pp.puzzle_action(obs, 300 + i)
    check(len(pp._state.get("sun_forbid", ())) >= 1,
          f"a route step the hero cannot close on is forbidden ({sorted(pp._state.get('sun_forbid', ()))})")

    # Control: with the old give-up (only COMMIT_FRAMES) the frozen hero
    # keeps the doorway stance for the whole minute.
    saved = pp.SUN_BLOCKED_FRAMES
    pp.SUN_BLOCKED_FRAMES = 10_000
    try:
        old = frozen_hero(obs, 60)
    finally:
        pp.SUN_BLOCKED_FRAMES = saved
    check(all(c == first for c in old),
          "control: without the blocked-stance give-up the doorway stance holds")


def stance_for(obs: dict, target) -> tuple:
    """A firm (heading, pose) strike on target away from the door."""
    tiles, room_w, room_h = pilot.observation_grid(obs)
    k = pp.kit(obs["class_id"])
    cells = pp._strike_cells(tiles, room_w, room_h, target, k)
    for cell in sorted(cells, key=lambda c: (abs(c[0] - target[0]) + abs(c[1] - target[1]))):
        if cell[0] > 2:
            return cells[cell]
    raise AssertionError("no stance for the target")


def debounce() -> None:
    base = load("1164-room65-sun-doorway.json")
    x, y, ang, solved = base["puzzle"]["vanes"][0]
    check(pp.vane_turns(ang, solved) >= 2,
          f"vane ({x},{y}) needs {pp.vane_turns(ang, solved)} turns")
    heading, pose = stance_for(base, (x, y))
    obs = copy.deepcopy(base)
    obs["x"], obs["y"] = pose
    # The first strike: pressed on arrival.
    pp.reset()
    t = 500
    a0 = pp.puzzle_action(obs, t)
    check(isinstance(a0, int) and a0 & ACTION_A, f"the stance presses at once (action {a0})")
    # Its turn shows a few frames later; the vane still needs more turns.
    turned = copy.deepcopy(obs)
    turned["puzzle"]["vanes"][0] = (x, y, pp.sl_next_ang(ang), solved)

    def presses(window: int, t_turn: int) -> list:
        out = []
        for i in range(window):
            a = pp.puzzle_action(turned, t_turn + i)
            out.append(bool(isinstance(a, int) and a & ACTION_A))
        return out

    t_turn = t + 6
    pp.puzzle_action(obs, t + 3)
    got = presses(pp.SL_DEBOUNCE + 2, t_turn)
    first_press = got.index(True) if True in got else None
    check(first_press is not None and first_press >= pp.SL_DEBOUNCE,
          f"the next press waits out the {pp.SL_DEBOUNCE}-frame debounce "
          f"(pressed {first_press} frames after the turn)")

    # Control: with no debounce hold the solver presses the beat the turn shows.
    saved = pp.SL_DEBOUNCE
    pp.SL_DEBOUNCE = 0
    try:
        pp.reset()
        pp.puzzle_action(obs, t)
        pp.puzzle_action(obs, t + 3)
        old = presses(3, t_turn)
    finally:
        pp.SL_DEBOUNCE = saved
    check(old[0], "control: without the hold the press lands inside the debounce")


def aim_from_here() -> None:
    base = load("1164-room65-sun-doorway.json")
    x, y, _ang, _solved = base["puzzle"]["vanes"][0]
    tiles, room_w, room_h = pilot.observation_grid(base)
    k = pp.kit(base["class_id"])
    heading, pose = stance_for(base, (x, y))
    commit = {"heading": None, "pose": (0, 0), "target": (x, y)}
    for h in k["headings"]:
        if h != heading:
            commit["heading"] = h
            if not pp.strike_hits(tiles, room_w, room_h, pose, h, (x, y), k):
                break
    obs = {**base, "x": pose[0], "y": pose[1]}
    pp._aim_from_here(obs, tiles, room_w, room_h, commit, k)
    check(pp.strike_hits(tiles, room_w, room_h, pose, commit["heading"], (x, y), k)
          and commit["pose"] == pose,
          f"from a pose with a firm line the commit takes it (heading {commit['heading']})")


def sauran_fan() -> None:
    from quintra_pyboy_env import ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP
    check(sorted(pp._fan_sides(ACTION_RIGHT)) == sorted([ACTION_RIGHT | ACTION_UP,
                                                         ACTION_RIGHT | ACTION_DOWN])
          and sorted(pp._fan_sides(ACTION_UP | ACTION_LEFT)) == sorted([ACTION_UP, ACTION_LEFT]),
          "the fan's side spikes are the two neighbouring diagonals")
    obs = load("1164-room65-sun-doorway.json")
    tiles, room_w, room_h = pilot.observation_grid(obs)
    vanes = {(x, y) for x, y, _a, _s in obs["puzzle"]["vanes"]}
    k = pp.kit(pp.SAURAN)
    dirty = clean = 0
    for target in sorted(vanes):
        others = vanes - {target}
        for _cell, opt in pp._strike_cells(tiles, room_w, room_h, target, k).items():
            pp.reset()
            if pp._grazes(opt, target, others, pp.SAURAN, tiles, room_w, room_h, k):
                dirty += 1
                pp.reset()
                if pp._grazes(opt, target, others, 2, tiles, room_w, room_h, k):
                    clean = -1_000
            else:
                clean += 1
    check(dirty > 0 and clean > 0,
          f"room 65 has Sauran stances whose fan turns another vane ({dirty}) and clean ones ({clean})")

    # The solver's pick for Sauran is a clean stance when one exists.
    sauran = {**obs, "class_id": pp.SAURAN, "x": 120, "y": 96}
    pp.reset()
    pp.puzzle_action(sauran, 900)
    commit = pp._state.get("commit")
    if commit is None:
        # Walking: replay the planner's ranking for the target it chose.
        tiles2, w2, h2 = pilot.observation_grid(sauran)
        picks = []
        for target in [(x, y) for x, y, a, s2 in sauran["puzzle"]["vanes"] if a != s2]:
            for cell, opt in pp._strike_cells(tiles2, w2, h2, target, k).items():
                picks.append(pp._grazes(opt, target, vanes - {target}, pp.SAURAN,
                                        tiles2, w2, h2, k))
        check(0 in picks, "a clean Sauran stance exists to be chosen")
    else:
        g = pp._grazes((commit["heading"], commit["pose"]), commit["target"],
                       vanes - {tuple(commit["target"])}, pp.SAURAN, tiles, room_w, room_h, k)
        check(g == 0, f"the committed Sauran stance has a clean fan (graze {g})")


def room115_coupled() -> None:
    """The room-115 stall: from cell (9, 7) each strike on (11, 6) also turns
    (13, 9) and the other way round, so the pair never settled."""
    obs = load("1164-room115-sauran-fan.json")
    check(obs["room"] == 115 and obs["class_id"] == pp.SAURAN and obs["puzzle"]["locked"],
          "fixture: locked Sun Lattice, room 115, Sauran")
    calm = {**obs, "hostiles": []}
    tiles, room_w, room_h = pilot.observation_grid(calm)
    start = pp._start_cell(calm, room_w, room_h)

    def plan():
        pp.reset()
        a = pp.puzzle_action(calm, 2000)
        return a, pp._state.get("commit")
    action, commit = plan()
    check(isinstance(action, int) and not action & ACTION_A and commit is None,
          f"from the coupled stance {start} the solver walks to a clean one (action {action})")

    # Control: with the fan check off it strikes from where it stands.
    saved = pp._grazes
    pp._grazes = lambda *a, **kw: 0
    try:
        action, commit = plan()
    finally:
        pp._grazes = saved
    check(isinstance(action, int) and action & ACTION_A,
          f"control: without the fan check it strikes from {start} (action {action})")


def main() -> int:
    door_lip()
    doorway()
    debounce()
    aim_from_here()
    sauran_fan()
    room115_coupled()
    if failures:
        print(f"[pilot-sun-1164] FAIL {len(failures)}: {failures}")
        return 1
    print("[pilot-sun-1164] PASS doorway stance given up, debounce waited out, "
          "firm line from here taken, Sauran fans kept clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
