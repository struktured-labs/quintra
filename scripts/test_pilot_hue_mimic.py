#!/usr/bin/env python3
"""#1157: the PyBoy pilot's Hue Mimic rule.

The Hue Mimic (#1136, enemy 51) takes hits only while it wears the hero's
starting colour ("open"). While it is closed, shots bounce, and only then
does it attack. The pilot holds HUE_SAFE px off a closed Mimic with A up,
in a firing lane when its kit reaches that far, and engages once it opens.

  1. observe() reports hue_open on the Mimic, matching hue_colour in WRAM,
     both ways, in a real generated stage-5 room.
  2. Controller unit checks on that room's live observation: A stays up
     at a closed Mimic, goes down at an open one, and a closed Mimic inside
     HUE_SAFE makes the hero back away.
  3. The pilot clears the room and kills the Mimic, never pressing A with a
     closed Mimic as its target.

    uv run --with pyboy python scripts/test_pilot_hue_mimic.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as pilot  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402
from quintra_pyboy_env import ENEMY_HUE_MIMIC, QuintraPyBoyEnv  # noqa: E402
from test_will_max import addr  # noqa: E402

CORVIN = 2
STAGE = 4                    # stage 5: Mimics appear in stages 5-9
SEED = 0xCAFE1234            # cell 1 holds a Mimic (#1157 probe)
CELL = 1
PLAY_FRAMES = 3000
FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def mimic_room(env: QuintraPyBoyEnv) -> None:
    """Boot Corvin into the generated room, then hand its emulator to env."""
    tsa.select_rom_topology(tsa.ROM)
    addrs = tsa.symbol_addresses(tsa.ROM)
    pb, _ram, _entry = tsa.boot_to_stage(tsa.ROM, addrs, STAGE, "normal", CORVIN)
    tsa.enter_cell(pb, addrs, STAGE, SEED, CELL)
    for _ in range(8):
        pb.tick()
    if env.pb is not None:
        env.pb.stop(save=False)
    env.pb = pb


def the_mimic(obs: dict) -> dict | None:
    return next((h for h in obs["hostiles"] if h["kind"] == ENEMY_HUE_MIMIC), None)


def observe_reports_the_colour(env: QuintraPyBoyEnv) -> None:
    print("[observe] hue_open follows hue_colour")
    colour = addr("_hue_colour")
    seen, wrong = set(), 0
    for _ in range(400):                    # >= 3 colour changes (60-120 f)
        env._set_action(0)
        env.pb.tick()
        mimic = the_mimic(env.observe())
        if mimic is None:
            break
        seen.add(mimic.get("hue_open"))
        wrong += mimic.get("hue_open") != (env.pb.memory[colour] == 1)
    check(seen == {True, False}, f"saw the Mimic open and closed ({seen})")
    check(wrong == 0, f"hue_open matched WRAM every frame ({wrong} wrong)")


def controller_units(env: QuintraPyBoyEnv) -> None:
    print("[units] controller at a closed / open Mimic")
    base = env.observe()
    mimic = the_mimic(base)
    check(mimic is not None, "the room holds a Mimic")
    if mimic is None:
        return

    def act(open_: bool, dx: int, dy: int, frames: int = 48) -> list[int]:
        body = {**mimic, "hue_open": open_, "vx": 0, "vy": 0,
                "x": base["x"] + dx, "y": base["y"] + dy}
        obs = {**base, "hostiles": [body], "projectiles": []}
        pilot.reset_pilot()
        out = [pilot._controller_action(obs, 1000 + f) for f in range(frames)]
        pilot.reset_pilot()
        return out

    # Corvin fires 96 px: a Mimic 64 px right is in its lane.
    closed = act(False, 64, 0)
    opened = act(True, 64, 0)
    check(not any(a & pilot.ACTION_A for a in closed),
          "A stays up at a closed Mimic in the lane")
    check(any(a & pilot.ACTION_A for a in opened),
          "CONTROL: A goes down at the same Mimic once it is open")
    near = act(False, 24, 0, 1)[0]
    check(bool(near & pilot.ACTION_LEFT) and not near & pilot.ACTION_A,
          f"a closed Mimic 24 px right: the hero backs left (action {near:#04x})")


def pilot_clears_the_room(env: QuintraPyBoyEnv) -> None:
    print("[play] the pilot clears a Mimic room")
    obs = env.observe()
    room = obs["room"]
    pilot.reset_pilot()
    closed_fire = killed = cleared = None
    closed_fire = 0
    for frame in range(PLAY_FRAMES):
        obs = env.observe()
        if obs["room"] != room or not obs["hostiles"]:
            cleared = frame
            break
        mimic = the_mimic(obs)
        if mimic is None and killed is None:
            killed = frame
        action = pilot.controller_action(obs, frame)
        if (mimic is not None and mimic.get("hue_open") is False
                and pilot._target_key(obs, mimic) == pilot._held_target["key"]
                and action & pilot.ACTION_A):
            closed_fire += 1
        env._set_action(action)
        env.pb.tick()
    pilot.reset_pilot()
    print(f"  Mimic dead at {killed}, room clear at {cleared}, "
          f"A at a closed target {closed_fire}")
    check(killed is not None, "the Mimic dies")
    check(cleared is not None, f"the room is cleared within {PLAY_FRAMES} frames")
    check(closed_fire == 0, f"A never pressed at a closed Mimic target ({closed_fire})")


def main() -> int:
    env = QuintraPyBoyEnv(tsa.ROM)
    try:
        mimic_room(env)
        check(the_mimic(env.observe()) is not None,
              f"fixture: stage {STAGE + 1} cell {CELL} seed {SEED:08x} holds a Mimic")
        if not FAILS:
            observe_reports_the_colour(env)
            controller_units(env)
            pilot_clears_the_room(env)
    finally:
        if env.pb is not None:
            env.pb.stop(save=False)
    print(f"[pilot-hue-mimic] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
