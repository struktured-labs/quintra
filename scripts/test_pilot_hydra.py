#!/usr/bin/env python3
"""#1391: the PyBoy pilot against the huge Hydra (stage 8).

Since #1352 the coil is a body (touching its art costs half a hit) and
armour (shots into it are spent); only the three sprite heads take hits.
The pilot aimed at the core entity, pinned at the coil's heart, so it walked
up under the coil and stood in its art (the game's wall box stops only the
feet above y 48). In lane2's sweep it died in 410-900 frames on Normal, for
every hero, 9-12 of 12 HP of it to the coil.

observe() now gives the Hydra's core ``hydra_heads`` and ``hydra_target``
(the nearest living head) and publishes a head in its tell or strike as a
hazard; observation_grid walls the coil and the row under it. For each
hero's Normal stage-8 boss state:

  1. observe() reports the living heads and a target among them.
  2. The pilot kills the Hydra within PLAY_FRAMES (measured 631-1,229).
  3. No HP is lost while the hero's sprite is on the coil's art.

    uv run --with pyboy python scripts/test_pilot_hydra.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import controller_action  # noqa: E402
from test_hydra_coil import coil_cells  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
STATES = ROOT / "tmp/stage-states"
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
HYDRA_SKIN = 7
PLAY_FRAMES = 2400
CELLS = coil_cells()
FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def on_coil(x: int, y: int) -> bool:
    """hydra_huge_contact's coil test for a hero at (x, y)."""
    return any(x + 3 < cx * 8 + 8 and x + 13 > cx * 8
               and y + 1 < cy * 8 + 8 and y + 16 > cy * 8 for cx, cy in CELLS)


def the_hydra(obs: dict) -> dict | None:
    return next((h for h in obs["hostiles"]
                 if h["giant"] and h["pattern"] == HYDRA_SKIN), None)


def fight(hero: str) -> None:
    state = STATES / f"quintra-stage-08-boss-{hero}.pyboy"
    print(f"[pilot-hydra] {hero}")
    if not state.exists():
        check(False, f"{state.name} exists (make stage-states)")
        return
    env = QuintraPyBoyEnv(ROM)
    try:
        env.load_state(state)
        obs = env.observe()
        hydra = the_hydra(obs)
        check(hydra is not None, "the stage-8 boss state is in a live Hydra's arena")
        if hydra is None:
            return
        heads = hydra.get("hydra_heads", [])
        target = hydra.get("hydra_target")
        check(len(heads) == 3 and target in [(h["x"], h["y"]) for h in heads],
              f"observe() reports 3 heads and targets one ({target})")
        hp, coil_hp, killed = obs["hp"], 0, None
        for frame in range(PLAY_FRAMES):
            env._set_action(controller_action(obs, frame))
            env.pb.tick()
            obs = env.observe()
            if obs["hp"] < hp and on_coil(obs["x"], obs["y"]):
                coil_hp += hp - obs["hp"]
            hp = obs["hp"]
            if hp == 0 or the_hydra(obs) is None:
                killed = frame if hp else None
                break
        check(killed is not None,
              f"the pilot kills the Hydra within {PLAY_FRAMES} frames "
              f"(frame {killed}, {hp} HP left)")
        check(coil_hp == 0, f"no HP lost on the coil ({coil_hp})")
    finally:
        env.close()


def main() -> int:
    for hero in HEROES:
        fight(hero)
    if FAILS:
        print(f"[pilot-hydra] FAIL {len(FAILS)}: {FAILS[0]}")
        return 1
    print("[pilot-hydra] PASS the pilot fights the Hydra's heads, off its coil")
    return 0


if __name__ == "__main__":
    sys.exit(main())
