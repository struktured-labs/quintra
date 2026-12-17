#!/usr/bin/env python3
"""#1495: the pilot's accidental double tap never dodge-dashes into a body.

The pilot re-presses a direction often (aim taps between retreat steps), and
two presses inside the cart's tap window are a dodge-dash. controller_action
dropped that re-press only at a door or a pit. In stage 5's Warden room the
aim tap and the retreat alternated UP / DOWN / UP, so Wolfkin lunged ~20 px
from (89,97) under the Warden at (85,74), and its 14 i-frames ran out before
the contact did: 2 of its 4 HP, 13 frames later (court seed 3, frame 1209).
Corvin and a second Wolfkin seed took the same hit.

dash_into_body answers whether a lunge would carry the hero's hurt box onto
a live body it does not already touch. Poses are the traced ones.

    uv run python scripts/test_pilot_warden_dash.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_pyboy_env import ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP  # noqa: E402
from run_pyboy_checkpoints import dash_into_body  # noqa: E402

WARDEN = {"kind": 1, "x": 85, "y": 74, "hitbox": 0xEE}   # 14x14 core


def obs(x: int, y: int, *bodies: dict, world: int = 0) -> dict:
    return {"x": x, "y": y, "hostiles": list(bodies), "world_mode": world}


def main() -> None:
    hero = obs(89, 97, WARDEN)
    assert dash_into_body(hero, ACTION_UP), \
        "frame 1209: a dash UP from (89,97) lands under the Warden at (85,74)"
    for pad in (ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT):
        assert not dash_into_body(hero, pad), f"a dash {pad:#x} away from the Warden is not into it"
    assert not dash_into_body(obs(89, 130, WARDEN), ACTION_UP), \
        "a dash that stops short of the body is allowed"
    assert not dash_into_body(obs(91, 78, WARDEN), ACTION_UP), \
        "a hero already in contact keeps every move (it must be able to leave)"
    assert not dash_into_body(obs(89, 97, WARDEN, world=1), ACTION_UP), \
        "Riftwild fields keep their own route rules"
    assert not dash_into_body(obs(89, 97), ACTION_UP), "no body, no block"
    small = {"kind": 9, "x": 93, "y": 80, "hitbox": 0x66}     # a Rope's 6x6 box
    assert dash_into_body(obs(89, 97, small), ACTION_UP), \
        "a small body on the lunge counts as well"
    print("[pilot-warden-dash] PASS an accidental re-press never lunges the hero"
          " into a body; away, short and already-touching dashes stay allowed")


if __name__ == "__main__":
    main()
