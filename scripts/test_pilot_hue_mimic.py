#!/usr/bin/env python3
"""#1157: the PyBoy pilot against the Hue Mimic.

The Hue Mimic (#1136, enemy 51) takes hits only while it wears the hero's
starting colour ("open", about a third of the time). The pilot needs no
special rule: it fires through the closed phases and its shots land when
the Mimic opens. A hold-fire rule measured slower than that over 95 rooms
(#1157). This test pins the behaviour so a later pilot or Mimic change that
leaves the hero unable to kill one fails here.

  1. observe() reports hue_open on the Mimic, matching hue_colour in WRAM,
     both ways, in a real generated stage-5 room.
  2. The pilot kills the Mimic and clears the room within PLAY_FRAMES, from at
     least KILLS of STARTS starts.

    uv run --with pyboy python scripts/test_pilot_hue_mimic.py
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as pilot  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402
from quintra_pyboy_env import ENEMY_HUE_MIMIC, QuintraPyBoyEnv  # noqa: E402
from test_will_max import addr  # noqa: E402

CORVIN = 2
PICKUP_WAYFARER = 21
STAGE = 4                    # stage 5: Mimics appear in stages 5-9
SEED = 0xCAFE123C            # an ordinary court with a Mimic in view of the door (#1819)
CELL = 5
PLAY_FRAMES = 3000
STARTS, KILLS = 6, 5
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
    # The room's Bog Toad talks when A is pressed beside it. A pilot that ends
    # up there closes the dialog and opens it again with its next shot, for
    # good (#1853). Not what is on trial here: the toad goes.
    entities = addrs["_entities"]
    for e in range(entities, entities + 32 * 28, 28):
        if pb.memory[e] == 3 and pb.memory[e + 1] & 1 and pb.memory[e + 17] == PICKUP_WAYFARER:
            pb.memory[e] = pb.memory[e + 1] = 0
    if env.pb is not None:
        env.pb.stop(save=False)
    env.pb = pb


def mimic_alive(env: QuintraPyBoyEnv) -> bool:
    """From WRAM, not observe(): a live enemy (type 2, active) whose
    ai_data[0] is ENEMY_HUE_MIMIC."""
    entities = env.addrs["_entities"]
    mem = env.pb.memory
    return any(mem[entities + i * 28] == 2 and mem[entities + i * 28 + 1] & 1
               and mem[entities + i * 28 + 17] == ENEMY_HUE_MIMIC
               for i in range(32))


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



def play(env: QuintraPyBoyEnv) -> tuple[int | None, int | None]:
    """The frames at which the Mimic fell and the room was clear (or left)."""
    room = env.observe()["room"]
    pilot.reset_pilot()
    killed = cleared = None
    for frame in range(PLAY_FRAMES):
        obs = env.observe()
        # Before the clear check: the Mimic may be the room's last body.
        if killed is None and obs["room"] == room and not mimic_alive(env):
            killed = frame
        if obs["room"] != room or not obs["hostiles"]:
            cleared = frame
            break
        env._set_action(pilot.controller_action(obs, frame))
        env.pb.tick()
    pilot.reset_pilot()
    return killed, cleared


def pilot_clears_the_room(env: QuintraPyBoyEnv, entry: io.BytesIO) -> None:
    """From several starts: now and then the pilot is out of the door first (1
    of 60 over five carts)."""
    print("[play] the pilot clears a Mimic room")
    runs = []
    for start in range(STARTS):
        entry.seek(0)
        env.pb.load_state(entry)
        env._set_action(0)
        for _ in range(start * 10):
            env.pb.tick()
        runs.append(play(env))
    print(f"  Mimic dead at, room clear at: {runs}")
    kills = sum(k is not None for k, _ in runs)
    check(kills >= KILLS, f"the Mimic dies in {kills} of {STARTS} starts (want {KILLS})")
    check(all(c is not None for _, c in runs), f"the room is cleared within {PLAY_FRAMES} frames")


def main() -> int:
    env = QuintraPyBoyEnv(tsa.ROM)
    try:
        mimic_room(env)
        check(the_mimic(env.observe()) is not None,
              f"fixture: stage {STAGE + 1} cell {CELL} seed {SEED:08x} holds a Mimic")
        if not FAILS:
            # Each phase starts from the room as entered: idling through the
            # observe phase can leave the hero knocked into the doorway.
            entry = io.BytesIO()
            env.pb.save_state(entry)
            observe_reports_the_colour(env)
            pilot_clears_the_room(env, entry)
    finally:
        if env.pb is not None:
            env.pb.stop(save=False)
    print(f"[pilot-hue-mimic] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
