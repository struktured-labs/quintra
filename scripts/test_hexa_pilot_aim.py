#!/usr/bin/env python3
"""#839: the PyBoy pilot aims at Hexa Dragmar's limbs, not its closed core.

In phase 0 only the five limbs take hits (enemy_hexa.c hexa_shot_overlap);
the core box opens from phase 1. quintra_pyboy_env.observe() therefore gives
the core hostile a ``hexa_target`` on the nearest unbroken limb and lists
every unbroken limb as a "limb" contact hazard. This pins both against the
real cartridge's WRAM.

#1300 step 4: the 31x31 sanctum. The limb and core positions come from the
sanctum export (render/hexa_sanctum_art.h), not the env's own table, and a
lit coil wave is a "coil" hazard on exactly the cells the cart burns.

  uv run --with pyboy python scripts/test_hexa_pilot_aim.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quintra_pyboy_env import QuintraPyBoyEnv, _symbol_addresses  # noqa: E402
from run_pyboy_checkpoints import (FIRE_RANGES, WALKABLE, cell_open,  # noqa: E402
                                   hazard_score, hostile_firing_action,
                                   observation_grid)
import test_hexa_dragmar as H  # noqa: E402

failures = 0
ART_H = (Path(__file__).resolve().parent.parent
         / "src/render/hexa_sanctum_art.h").read_text()


def art_macro(name):
    m = re.search(rf"#define {name}\s+(\{{[^}}]*\}}|\d+)", ART_H).group(1)
    return [int(v) for v in m.strip("{} ").split(",")] if m.startswith("{") else int(m)


LIMB_CX, LIMB_CY = art_macro("HEXA31_LIMB_X"), art_macro("HEXA31_LIMB_Y")
CORE = (art_macro("HEXA31_HEART_X") - 8, art_macro("HEXA31_HEART_Y") - 8)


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
        # A target is the limb's centre - 8 (a 16x16 body's top-left).
        out[i] = (LIMB_CX[i] - 8 + env._i8(mem[a["_hexa_limb_ox"] + i]),
                  LIMB_CY[i] - 8 + env._i8(mem[a["_hexa_limb_oy"] + i]))
    return out


def core_of(obs):
    return next((h for h in obs["hostiles"] if "hexa_target" in h), None)


def main():
    pb = H.qualified_sanctum()
    env = env_for(pb)
    H.hold_safe(pb)
    obs = env.observe(include_tiles=False)
    core = core_of(obs)
    check(core is not None and (core["x"], core["y"]) == CORE,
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

    # #861: the arena's body art (tiles 40..54) is floor to the cart
    # (room_tile_walkable). The pilot read it as walls, so no limb had a
    # firing lane and the short kits timed out at full HP. Every arena tile
    # but the border must be pilot floor, and Vespine's 52 px Stinger must
    # find a firing pose on the nearest limb.
    tobs = env.observe()
    tiles, w, h = observation_grid(tobs)
    inner = {tiles[y * w + x] for y in range(1, h - 1) for x in range(1, w - 1)}
    check(inner <= WALKABLE, f"every arena tile is pilot floor (not: {sorted(inner - WALKABLE)})")
    target = {**core, "x": nearest[0], "y": nearest[1]}
    poses = [(x, y) for y in range(h - 1) for x in range(w - 1)
             if cell_open(tiles, w, h, x, y)
             and hostile_firing_action(tobs, target, FIRE_RANGES[4],
                                       player_x=x * 8 - 2, player_y=y * 8 - 8)]
    check(len(poses) > 0, f"a 52 px kit has a firing pose on the nearest limb ({len(poses)})")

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
    check(tuple(core_of(obs)["hexa_target"]) == CORE,
          "phase 1 with every limb broken aims at the open core")

    # #1300 step 4: a lit coil. Wait for a wave to burn, then a pose whose
    # feet stand on a lit run is a hazard and the cart agrees it hurts.
    for i in range(5):
        pb.memory[env.addrs["_hexa_limb_state"] + i] = 0
    pb.memory[env.addrs["_hexa_phase"]] = 0
    coil = env.addrs["_hexa_coil_phase"]
    for _ in range(900):
        H.hold_safe(pb)
        pb.tick()
        if pb.memory[coil] == 2:
            break
    for _ in range(12):     # the wave is fully drawn hot within a few frames
        H.hold_safe(pb)
        pb.tick()
    obs = env.observe(include_tiles=False)
    lit = [h for h in obs["hazards"] if h["kind"] == "coil"]
    check(pb.memory[coil] == 2 and len(lit) >= 4,
          f"a burning wave lists its coil runs ({len(lit)} boxes, state {pb.memory[coil]})")
    if lit:
        box = lit[0]
        px, py = box["x0"] - 8 + 4, box["y0"] - 12 + 4    # feet point inside the run
        check(hazard_score(obs, px, py) > 0, f"a pose on a lit run {box} is a hazard")
    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
