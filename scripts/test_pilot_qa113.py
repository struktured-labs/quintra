#!/usr/bin/env python3
"""Two pilot stalls from lane2's beta113 QA sweep (stages 4-6), offline.

  * Sun Lattice collateral strikes (stage-4 room 90, seed 0x1A2B3C4D,
    Vespine, Easy and Normal; also #1242's rooms 166 and 192). The solver's
    1 px strike line cleared a neighbouring vane's corner by a pixel; the
    cart's 8x8 shot clipped it. Every press from cell (9, 6) at vane (3, 12)
    turned (8, 6) instead, which came back to its solved angle every fourth
    press. Failures were keyed by the vane signature, so the stance was
    never given up: 200 strikes in 4,000 frames, the room never opened.
    SUN_SIDE_HITS presses that turn another vane now rule (target, cell) out
    for the room, and so do SUN_MISSES presses that turn nothing at all,
    whatever the signature (rooms 166 and 192 spent 150 frames a time on
    dead stances, then again after the next vane turned).

  * Guard ring hysteresis (stage-5 room 88). A guard creeping along the
    40 px THREAT_PX line handed the hero to the fight and back every 2 px:
    the solver stepped in, the fight stepped out, 300 frames. A guard that
    was fought last beat counts out to THREAT_PX + THREAT_HOLD_PX.

  * Mirror Moth meeting point (stage-4 room 78, seed 0x1A2B3C4D, Corvin
    Normal and Picsean Easy). The moth was off screen and never ticked. The
    axis test called y pinned at 6 px of hero travel and free again at 5:
    one plan routed up, the other down, and the hero shuttled 2 px for
    3,000+ frames. A pinned axis now stays pinned until the moth moves.

Each check has a control that reds with its fix taken out. No ROM.

  python3 scripts/test_pilot_qa113.py
"""
from __future__ import annotations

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
    pz = obs["puzzle"]
    pz["vanes"] = [tuple(v) for v in pz.get("vanes", [])]
    pz["sl_crystal"] = tuple(pz.get("sl_crystal", (0xFF, 0xFF)))
    gates = pilot.passable_gates(obs["class_id"], obs.get("waygear_owned", 0))
    pilot._move["walkable"] = pilot.move_walkable(obs, gates)
    return obs


def with_vane(obs: dict, cell, ang: int) -> dict:
    pz = dict(obs["puzzle"])
    pz["vanes"] = [(x, y, ang if (x, y) == cell else a, s) for x, y, a, s in pz["vanes"]]
    return {**obs, "puzzle": pz}


def press_until(obs: dict, start: int, limit: int = 400):
    """Beat until the solver presses A; (frame, commit) or (None, None)."""
    for t in range(start, start + limit):
        a = pp.puzzle_action(obs, t)
        if isinstance(a, int) and a & ACTION_A:
            return t, dict(pp._state["commit"])
    return None, None


def side_hit_cycle(obs: dict, t0: int, n: int):
    """n presses from the stall stance, each answered by the neighbour (8, 6)
    turning (alternating angles, so each answer is a new vane state) while
    the target holds. The frame after the last answer."""
    t = t0
    for i in range(n):
        t, _c = press_until(obs, t)
        hit = with_vane(obs, (8, 6), 2 if i % 2 == 0 else 1)
        for j in range(1, 12):
            pp.puzzle_action(hit, t + j)
        t += 12
    return t


def collateral() -> None:
    obs = load("qa113-room90-sun-collateral.json")
    check(obs["room"] == 90 and obs["puzzle"]["locked"], "fixture: locked Sun Lattice, room 90")
    key = ((3, 12), (9, 6))
    pp.reset()
    t, commit = press_until(obs, 1000)
    check(t is not None and (tuple(commit["target"]), tuple(commit["cell"])) == key,
          f"from the stall pose the solver strikes (3, 12) from (9, 6) ({commit and (commit['target'], commit['cell'])})")
    pp.reset()
    t = side_hit_cycle(obs, 1000, 1)
    check(key not in pp._state.get("sun_collateral", set()),
          "one press that turned (8, 6) is not yet enough to rule (9, 6) out")
    # The solver pressed again while (8, 6) was off its angle; the vane
    # coming home answers that press: the second side hit.
    for j in range(12):
        pp.puzzle_action(obs, t + j)
    t += 12
    check(key in pp._state.get("sun_collateral", set()),
          f"{pp.SUN_SIDE_HITS} presses that turned (8, 6) rule (9, 6) out for (3, 12)")
    # Back at the first vane state: still ruled out, whatever the signature.
    _t3, c3 = press_until(obs, t + 400)
    check(c3 is None or (tuple(c3["target"]), tuple(c3["cell"])) != key,
          f"the stance stays ruled out when the vanes come back ({c3 and (c3['target'], c3['cell'])})")

    # Control: without the bookkeeping the old stance comes straight back.
    saved = pp._note_collateral
    pp._note_collateral = lambda _elapsed: None
    try:
        pp.reset()
        t = side_hit_cycle(obs, 1000, pp.SUN_SIDE_HITS)
        _t3, c3 = press_until(obs, t + 400)
    finally:
        pp._note_collateral = saved
    check(c3 is not None and (tuple(c3["target"]), tuple(c3["cell"])) == key,
          "control: without it the same stance is struck again")


def misses() -> None:
    obs = load("qa113-room90-sun-collateral.json")
    pp.reset()
    t, commit = press_until(obs, 1000)
    key = (tuple(commit["target"]), tuple(commit["cell"]))
    # Nothing turns: SUN_MISSES dead presses, the last one waited out.
    for _ in range(pp.SUN_MISSES - 1):
        t, c = press_until(obs, t + 1)
        check(t is not None and (tuple(c["target"]), tuple(c["cell"])) == key,
              f"a dead press is tried again from the same stance ({key})")
    for i in range(1, pp.STRIKE_WAIT + 2):
        pp.puzzle_action(obs, t + i)
    check(key in pp._state.get("sun_collateral", set()),
          f"{pp.SUN_MISSES} dead presses rule the stance out ({pp._state.get('sun_misses')})")

    # Control: with no miss limit the dead stance is pressed again.
    saved = pp.SUN_MISSES
    pp.SUN_MISSES = 10_000
    try:
        pp.reset()
        t, _c = press_until(obs, 1000)
        for _ in range(saved):
            t, c3 = press_until(obs, t + 1)
    finally:
        pp.SUN_MISSES = saved
    check(c3 is not None and (tuple(c3["target"]), tuple(c3["cell"])) == key,
          "control: without the miss limit the dead stance keeps being pressed")


def mirror_latch() -> None:
    moth = {"kind": pilot.ENEMY_MIRROR_MOTH, "x": 46, "y": 17, "slot": 1}

    def plan(y, counter, latched=True):
        obs = {"room": 78, "world_screen": 34, "world_mode": False, "x": 135, "y": y,
               "loop_counter": counter}
        return pilot.route_target(obs, moth)["y"]

    def shuttle():
        pilot._mirror_seen.clear()
        pilot._mirror_real.clear()
        ys = []
        for i, y in enumerate([80, 82, 84, 86, 85, 84, 85, 86, 85]):
            ys.append(plan(y, 100 + i))
        return ys

    ys = shuttle()
    check(ys[3:] == [17] * len(ys[3:]),
          f"after 6 px of travel the moth's y stays planned at its own pixel ({ys})")

    # Control: the plain threshold flips back to the meeting point at 5 px.
    src = pilot._mirror_axis_free

    def unlatched(obs, enemy, axis):
        key = (*pilot._mirror_key(obs, enemy), axis)
        seen = pilot._mirror_seen.get(key)
        r = src(obs, enemy, axis)
        seen = pilot._mirror_seen.get(key)
        if seen is not None:
            seen.pop("pinned", None)
            return abs(obs[axis] - seen["hero"]) < pilot.MIRROR_PINNED_PX
        return r
    pilot._mirror_axis_free = unlatched
    try:
        old = shuttle()
    finally:
        pilot._mirror_axis_free = src
    check(17 in old[3:] and any(v != 17 for v in old[3:]),
          f"control: unlatched, the plan flips between the moth and the meeting point ({old})")

    # The latch lets go once the moth itself moves.
    pilot._mirror_seen.clear()
    for i, y in enumerate([80, 86]):
        plan(y, 200 + i)
    moth["y"] = 18
    obs = {"room": 78, "world_screen": 34, "world_mode": False, "x": 135, "y": 86, "loop_counter": 203}
    check(pilot._mirror_axis_free(obs, moth, "y"), "a moth that moves frees the axis again")


def threat_hold() -> None:
    """A guard that handed the hero to the fight stays a threat a little
    past THREAT_PX, so it can't flip at the 40 px line every 2 px."""
    obs = load("qa113-room90-sun-collateral.json")

    def at(dx: int) -> dict:
        guard = {"kind": 41, "x": obs["x"] + dx, "y": obs["y"], "slot": 3}
        return {**obs, "hostiles": [guard]}

    def run():
        pp.reset()
        return [pp.threatened(o, o["puzzle"]) for o in (at(39), at(43), at(39), at(48), at(70))]

    got = run()
    check(got == [True, True, True, True, False],
          f"39 px fights, and the same guard at 43 and 48 px is still fought; 70 px is not ({got})")
    saved = pp.THREAT_HOLD_PX
    pp.THREAT_HOLD_PX = 0
    try:
        old = run()
    finally:
        pp.THREAT_HOLD_PX = saved
    check(old[:2] == [True, False],
          f"control: without the hold the guard flips at 41 px ({old})")
    pp.reset()
    check(not pp.threatened(at(43), obs["puzzle"]),
          "a guard 43 px away that was never fought is no threat")


def main() -> int:
    collateral()
    misses()
    mirror_latch()
    threat_hold()
    if failures:
        print(f"[pilot-qa113] FAIL {len(failures)}: {failures}")
        return 1
    print("[pilot-qa113] PASS Sun collateral and dead stances ruled out, moth axis latched, guard ring held")
    return 0


if __name__ == "__main__":
    sys.exit(main())
