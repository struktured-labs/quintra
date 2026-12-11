#!/usr/bin/env python3
"""#839: the PyBoy pilot aims at Hexa Dragmar's limbs, not its closed core.

In phase 0 only the five limbs take hits (enemy_hexa.c hexa_shot_overlap);
the core box opens from phase 1. quintra_pyboy_env.observe() therefore gives
the core hostile a ``hexa_target`` on the nearest unbroken limb and lists
every unbroken limb as a "limb" contact hazard. This pins both against the
real cartridge's WRAM.

  uv run --with pyboy python scripts/test_hexa_pilot_aim.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quintra_pyboy_env import QuintraPyBoyEnv, _symbol_addresses  # noqa: E402
from run_pyboy_checkpoints import hazard_score  # noqa: E402
import test_hexa_dragmar as H  # noqa: E402

failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg)
    failures += not ok


def env_for(pb):
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.addrs = _symbol_addresses(H.ROM)
    env.pb = pb
    env.report_fold_cells = False
    return env


def limb_boxes(env):
    """Live limbs straight from WRAM: index -> top-left (x, y)."""
    mem, a = env.pb.memory, env.addrs
    out = {}
    for i in range(5):
        if mem[a["_hexa_limb_state"] + i] == QuintraPyBoyEnv.HEXA_LIMB_BROKEN:
            continue
        out[i] = (QuintraPyBoyEnv.HEXA_LIMB_X[i] + env._i8(mem[a["_hexa_limb_ox"] + i]),
                  QuintraPyBoyEnv.HEXA_LIMB_Y[i] + env._i8(mem[a["_hexa_limb_oy"] + i]))
    return out


def core_of(obs):
    return next((h for h in obs["hostiles"] if "hexa_target" in h), None)


def main():
    pb = H.qualified_sanctum()
    env = env_for(pb)
    H.hold_safe(pb)
    obs = env.observe(include_tiles=False)
    core = core_of(obs)
    check(core is not None and (core["x"], core["y"]) == (72, 40),
          f"the core hostile carries a hexa_target ({core and (core['x'], core['y'])})")
    if core is None:
        return 1
    check(core["hexa_phase"] == 0, f"fight opens in phase 0 ({core['hexa_phase']})")

    limbs = limb_boxes(env)
    hx, hy = obs["x"], obs["y"]
    nearest = min(limbs.values(), key=lambda p: abs(p[0] - hx) + abs(p[1] - hy))
    check(tuple(core["hexa_target"]) == nearest,
          f"target is the nearest unbroken limb {nearest}, not the core "
          f"(got {core['hexa_target']})")
    hz = [h for h in obs["hazards"] if h["kind"] == "limb"]
    check(len(hz) == len(limbs) == 5, f"five limb hazards ({len(hz)})")

    # A hero pose touching a limb (hexa_touches_player's own boxes) scores
    # as a hazard; one well clear of every limb and the core does not.
    lx, ly = nearest
    check(hazard_score(obs, lx, ly - 8) > 0, "a pose on the nearest limb is a hazard")

    # Break that limb: it leaves both the hazards and the target.
    idx = next(i for i, p in limbs.items() if p == nearest)
    pb.memory[env.addrs["_hexa_limb_state"] + idx] = QuintraPyBoyEnv.HEXA_LIMB_BROKEN
    obs = env.observe(include_tiles=False)
    core = core_of(obs)
    hz = [h for h in obs["hazards"] if h["kind"] == "limb"]
    check(len(hz) == 4, f"a broken limb is no longer a hazard ({len(hz)})")
    check(core is not None and tuple(core["hexa_target"]) != nearest,
          f"a broken limb is no longer the target ({core and core['hexa_target']})")

    # Every limb broken: phase 0 has nothing to aim at (no target), phase 1
    # opens the core.
    for i in range(5):
        pb.memory[env.addrs["_hexa_limb_state"] + i] = QuintraPyBoyEnv.HEXA_LIMB_BROKEN
    obs = env.observe(include_tiles=False)
    check(core_of(obs)["hexa_target"] is None,
          "phase 0 with every limb broken leaves no target")
    pb.memory[env.addrs["_hexa_phase"]] = 1
    obs = env.observe(include_tiles=False)
    check(tuple(core_of(obs)["hexa_target"]) == (72, 40),
          "phase 1 with every limb broken aims at the open core")

    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
