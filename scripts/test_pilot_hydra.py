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
  2. The pilot kills the Hydra, or takes MIN_DEALT off its core, within
     PLAY_FRAMES (#1659: 255 HP behind shut scales; MIN_DEALT is the old fight's 67).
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
# The fight depends on frame phase (#1403): Corvin from this state died at
# start offset 0 on a ROM whose timing moved, and killed from offsets 1-9
# (main killed from 0-9, at 0 with 4 HP left). Each hero plays from these
# offsets and must kill in at least MIN_KILLS; no phase may lose HP to the coil.
PHASES = (0, 1, 2)
MIN_KILLS = 2
# #1659: the bar-v2 Hydra has 255 HP behind shut scales (an idle head
# refuses shots), a fight of minutes. A phase passes when the pilot kills or
# takes the old fight's whole 67 HP off the core within PLAY_FRAMES.
MIN_DEALT = 67                   # the old fight's whole HP (Wolfkin, melee, deals ~85)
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


def contact_hook(env: QuintraPyBoyEnv) -> list[bool]:
    """Record, each time the cart runs hydra_huge_contact, whether the hero
    is on the coil then. That is before the hit lands and before its
    knockback: a shot that hits the hero beside the coil can knock them onto
    it, and their position after the frame would blame the coil for the
    shot (#1438: Sauran, phase 1, a shot at (123, 61) knocked the hero from
    (120, 48) to (116, 45))."""
    seen = [False]
    noi = ROM.with_suffix(".noi").read_text()
    addr = int(next(line.split()[2] for line in noi.splitlines()
                    if line.startswith("DEF _hydra_huge_contact ")), 16)
    player = env.addrs["_player"]
    mem = env.pb.memory

    def on_contact(_ctx):
        x = mem[player + 9] | mem[player + 10] << 8
        y = mem[player + 11] | mem[player + 12] << 8
        seen[0] = seen[0] or on_coil(x, y)

    env.pb.hook_register(addr >> 16, addr & 0xFFFF, on_contact, None)
    return seen


def play(state: Path, phase: int) -> tuple[dict | None, int | None, int, int, int]:
    """One fight from `phase` frames after the state: (first obs, kill frame
    or None, HP left, HP lost on the coil: lost on a frame the hero was on
    the coil when the cart tested contact, core HP dealt)."""
    env = QuintraPyBoyEnv(ROM)
    try:
        env.load_state(state)
        touched = contact_hook(env)
        for _ in range(phase):
            env.pb.tick()
        obs = first = env.observe()
        if the_hydra(obs) is None:
            return None, None, obs["hp"], 0, 0
        hp, coil_hp, killed = obs["hp"], 0, None
        # Dealt is the sum of every drop in the core's HP: an act's refill
        # (#1659: HY_PHASE_HP) would hide the damage from start - last.
        core_last = the_hydra(obs)["hp"]
        dealt = 0
        for frame in range(PLAY_FRAMES):
            env._set_action(controller_action(obs, frame))
            touched[0] = False
            env.pb.tick()
            obs = env.observe()
            if obs["hp"] < hp and touched[0]:
                coil_hp += hp - obs["hp"]
            hp = obs["hp"]
            if the_hydra(obs) is not None:
                now = the_hydra(obs)["hp"]
                dealt += max(0, core_last - now)
                core_last = now
            if hp == 0 or the_hydra(obs) is None:
                killed = frame if hp else None
                break
        if killed is not None:
            dealt += core_last              # the killing blow
        return first, killed, hp, coil_hp, dealt
    finally:
        env.close()


def fight(hero: str) -> None:
    state = STATES / f"quintra-stage-08-boss-{hero}.pyboy"
    print(f"[pilot-hydra] {hero}")
    if not state.exists():
        check(False, f"{state.name} exists (make stage-states)")
        return
    runs = [play(state, phase) for phase in PHASES]
    first = runs[0][0]
    hydra = the_hydra(first) if first else None
    check(hydra is not None, "the stage-8 boss state is in a live Hydra's arena")
    if hydra is None:
        return
    heads = hydra.get("hydra_heads", [])
    target = hydra.get("hydra_target")
    check(len(heads) == 3 and target in [(h["x"], h["y"]) for h in heads],
          f"observe() reports 3 heads and targets one ({target})")
    story = [(p, k, hp, d) for p, (_, k, hp, _, d) in zip(PHASES, runs)]
    kills = sum(k is not None or d >= MIN_DEALT for _, k, _, d in story)
    check(kills >= MIN_KILLS,
          f"the pilot kills the Hydra or deals {MIN_DEALT} within {PLAY_FRAMES} "
          f"frames from {kills} of {len(PHASES)} start phases, want {MIN_KILLS} "
          f"(phase, kill frame, HP left, core HP dealt: {story})")
    coil = [r[3] for r in runs]
    check(not any(coil), f"no HP lost on the coil ({coil})")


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
