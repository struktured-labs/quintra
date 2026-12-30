#!/usr/bin/env python3
"""The PyBoy pilot fights Fold Stars by their damage window (#1063).

A Fold Star takes hits only while contracted (state 0, 60 frames) and rejects
every shot while bloomed (state 1, 83+ frames); phase_timer counts down to
the next flip. Lane3's stage 1-3 sweep logged slow fights in the Ember courts
that follow the stage-2 Riftwild: room 49 (seed DEC13001) holds 14 stars at
20 HP. Main took the nearest body, which was bloomed on 643 of 1,300 frames
while another star lay open on 1,238, and inside the retreat radius it fired
one beat in four at an open star and backed off on the rest.

* target_cost: a Fold Star costs its distance, plus the frames its window
  keeps the hero waiting after the walk to firing range (a window must keep
  FOLD_WALK_MARGIN frames past the walk). Any other body,
  or a star without phase data, costs its plain distance.
* pick_target takes an open star over a nearer bloomed one, keeps a held
  star unless another is TARGET_STICK cheaper, and leaves other kinds on the
  nearest pick.
* _controller_action fires on every beat at an open star in lane inside the
  retreat radius while FOLD_STRIKE_MARGIN frames of its window remain, and
  still backs off a bloomed one or one about to bloom. Wolfkin keeps one
  beat in four: its Claw lane sits inside the bloom.

On synthetic observations; no ROM.

  uv run --with pyboy python scripts/test_pilot_fold_star_window.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_A, ACTION_B, ACTION_RIGHT  # noqa: E402

FOLD = pilot.ENEMY_FOLD_STAR
TILES = [1] * (20 * 17)
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def star(slot, x, y, state, timer):
    return {"slot": slot, "kind": FOLD, "x": x, "y": y, "state": state,
            "phase_timer": timer, "hp": 20, "vx": 0, "vy": 0, "hitbox": 0x88}


def obs(x, y, hostiles, class_id=1):
    return {"x": x, "y": y, "class_id": class_id, "hostiles": hostiles,
            "tiles": TILES, "room": 49, "world_screen": 21, "world_mode": 0,
            "projectiles": [], "pickups": [], "active_charge": 0,
            "shield_timer": 0, "mp": 0, "hp": 10, "hp_max": 10}


def costs() -> None:
    o = obs(40, 64, [])
    reach = pilot.fire_reach(o, star(0, 0, 0, 0, 0))     # Sauran: 40
    near = star(0, 70, 64, 0, 50)                       # 30 px, open 50 more
    check(pilot.target_cost(o, near) == 30,
          "an open star in reach costs its distance")
    closing = star(1, 70, 64, 0, 4)                     # window shuts first
    check(pilot.target_cost(o, closing) == 30 + 4 + pilot.FOLD_OPEN_TICKS,
          "an open star whose window closes before the strike waits a bloom")
    far = star(2, 40 + reach + 60, 64, 0, 40)           # 60 px walk, 40 left
    check(pilot.target_cost(o, far) > reach + 60,
          "an open star too far to reach in its window costs the next one")
    bloomed = star(3, 70, 64, 1, 70)
    check(pilot.target_cost(o, bloomed) == 30 + 70,
          "a bloomed star in reach costs its remaining bloom")
    walking = star(4, 40 + reach + 50, 64, 1, 30)       # 50 px walk > 30
    check(pilot.target_cost(o, walking) == reach + 50,
          "a bloom shorter than the walk adds nothing")
    crawler = {"slot": 5, "kind": 0, "x": 70, "y": 64, "state": 1,
               "phase_timer": 90}
    check(pilot.target_cost(o, crawler) == 30, "other kinds cost their distance")
    bare = {"slot": 6, "kind": FOLD, "x": 70, "y": 64, "state": 1}
    check(pilot.target_cost(o, bare) == 30,
          "a star without phase data costs its distance")


def picks() -> None:
    pilot.reset_pilot()
    bloomed = star(0, 60, 64, 1, 80)                    # 20 px, shut 80 more
    open_far = star(1, 100, 64, 0, 55)                  # 60 px, open 55 more
    o = obs(40, 64, [bloomed, open_far])
    check(pilot.pick_target(o, 0) is open_far,
          "an open star beats a nearer bloomed one")
    crawler = {"slot": 2, "kind": 0, "x": 60, "y": 64}
    pilot.reset_pilot()
    o = obs(40, 64, [crawler, open_far])
    check(pilot.pick_target(o, 0) is crawler,
          "a nearer body of another kind is still the nearest pick")

    pilot.reset_pilot()
    held = star(0, 70, 64, 0, 50)                       # 30 px
    other = star(1, 50, 64, 0, 50)                      # 10 px, cheaper by 20
    check(pilot.pick_target(obs(40, 64, [held]), 0) is held, "fixture: hold a star")
    check(pilot.pick_target(obs(40, 64, [held, other]), 1) is held,
          "a held star keeps the pick against one less than TARGET_STICK cheaper")
    nearer = star(1, 41, 64, 0, 50)                     # 1 px, cheaper by 29
    check(pilot.pick_target(obs(40, 64, [held, nearer]), 2) is nearer,
          "and gives it up to one more than TARGET_STICK cheaper")
    pilot.reset_pilot()


def engage() -> None:
    # A star 16 px east on the hero's row: inside the 24 px retreat radius
    # of Sauran (class 1) and Wolfkin (class 0), in their lane.
    def act(cls, state, timer, t):
        pilot.reset_pilot()
        return pilot._controller_action(
            obs(40, 64, [star(0, 56, 64, state, timer)], class_id=cls), t)

    fired = [act(1, 0, 50, t) for t in (1, 2, 3, 5, 6, 7)]
    check(all(a == ACTION_RIGHT | ACTION_A for a in fired),
          f"Sauran strikes an open star in lane every beat (got {sorted(set(fired))})")
    a = act(1, 1, 50, 1)
    check(not a & ACTION_A, f"a bloomed star there is still backed off ({a:#04x})")
    a = act(1, 0, pilot.FOLD_STRIKE_MARGIN - 1, 1)
    check(not a & ACTION_A,
          f"an open star about to bloom is backed off too ({a:#04x})")
    beats = [bool(act(0, 0, 50, t) & ACTION_A) for t in range(8)]
    check(beats == [t % 4 == 0 for t in range(8)],
          f"Wolfkin keeps one strike beat in four there ({beats})")
    pilot.reset_pilot()


def thunder() -> None:
    """Room 212 after the Easy Hydra. A pillar blocks the last Fold Star."""
    target = dict(star(2, 72, 32, 0, 50), on_screen=True)
    tiles = TILES.copy()
    tiles[5 * 20 + 9] = 21
    room = dict(obs(72, 55, [target]), tiles=tiles, mp=3, room=212)

    def beat(frame=312, marked=True, **changes):
        pilot.reset_pilot()
        if marked:
            pilot._shun(room, target, 300)
        return pilot.controller_action({**room, **changes}, frame)

    check(not beat(marked=False) & ACTION_B, "try the usual route first")
    check(not beat(tiles=TILES) & ACTION_B, "use Tail Spike on a clear lane")
    actions = [beat()] + [pilot.controller_action(room, t) for t in range(313, 317)]
    check([a & (ACTION_A | ACTION_B) for a in actions] == [ACTION_B] * 4 + [0],
          f"tap Thunder through cover and release without A ({actions})")
    for changes in (dict(state=1), dict(phase_timer=5), dict(on_screen=False),
                    dict(y=160)):
        check(not beat(hostiles=[{**target, **changes}]) & ACTION_B,
              f"save MP outside the Thunder window {changes}")
    check(not beat(mp=0) & ACTION_B, "skip Thunder without MP")
    check(not beat(class_id=4) & ACTION_B, "Vespine keeps the ordinary route")
    check(not beat(hostiles=[target, dict(target, slot=3)]) & ACTION_B,
          "save Thunder while a second target could take it")
    pilot.reset_pilot()


def main() -> int:
    print("[fold-window] target_cost")
    costs()
    print("[fold-window] pick_target")
    picks()
    print("[fold-window] _controller_action inside the retreat radius")
    engage()
    thunder()
    if failures:
        print(f"[fold-window] FAIL {len(failures)}")
        return 1
    print("[fold-window] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
