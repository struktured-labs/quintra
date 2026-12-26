#!/usr/bin/env python3
"""#839, #1300 step 4: where the PyBoy pilot aims in Hexa Dragmar's sanctum.

A shut head is no target (enemy_hexa.c hexa_shot_overlap): the broods are,
then the open heart. quintra_pyboy_env.observe() marks the closed core
``hexa_idle`` (pick_target prefers any brood) with a ``hexa_target`` on the
next summoning point, aims at the core once the heart opens, and lists every
limb as a "limb" contact hazard. This pins all of it against the cart's WRAM.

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
                                   hexa_limb_cells, observation_grid,
                                   pick_target)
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

    # #1300 step 4: the limbs are no targets. Until the heart opens the core
    # is idle (any brood comes first) and aims at the next summoning point.
    check(core.get("hexa_idle") is True, "the closed heart is an idle target")
    points = env._hexa_brood_points()
    spot = pb.memory[env.addrs["_hexa_spotlight_limb"]]
    hx, hy = obs["x"], obs["y"]
    want = (points[spot] if spot < 5 else
            min(points, key=lambda p: abs(p[0] - hx) + abs(p[1] - hy)))
    check(tuple(core["hexa_target"]) == want,
          f"target is the next summoning point {want} (got {core['hexa_target']})")
    limbs = limb_boxes(env)
    check(all(tuple(core["hexa_target"]) != p for p in limbs.values()),
          "no limb is a target")
    hz = [h for h in obs["hazards"] if h["kind"] == "limb"]
    check(len(hz) == len(limbs) == 5, f"five limb hazards ({len(hz)})")
    lx, ly = next(iter(limbs.values()))
    check(hazard_score(obs, lx, ly - 8) > 0, "a pose on a limb is a hazard")

    # pick_target: a live brood beats the idle core, wherever it is; alone,
    # the core is the target (it walks the pilot to the next brood).
    brood = {**core, "slot": 31, "x": 230, "y": 230, "giant": False,
             "kind": 9, "hexa_idle": False}
    brood.pop("hexa_target", None)
    two = {**obs, "hostiles": [core, brood]}
    check(pick_target(two)["slot"] == 31, "a brood is picked over the idle core")
    check(pick_target({**obs, "hostiles": [core]}) is core, "the core alone is picked")

    # #861: the sanctum's art is floor to the cart; every arena tile but the
    # border is pilot floor, and Vespine's 52 px Stinger finds a firing pose
    # on a brood at the Wolfkin head's summoning point.
    # The limbs' 24x24 contact boxes are walls to the pilot (hexa_limb_cells:
    # it routed through a head and stalled for 8 minutes); nothing else is.
    tobs = env.observe()
    tiles, w, h = observation_grid(tobs)
    walled = set(hexa_limb_cells(tobs, w, h))
    inner = {tiles[y * w + x] for y in range(1, h - 1) for x in range(1, w - 1)
             if (x, y) not in walled}
    check(inner <= WALKABLE, f"every arena tile but the limbs is pilot floor (not: {sorted(inner - WALKABLE)})")
    for i in range(5):
        lx, ly = LIMB_CX[i], LIMB_CY[i]
        cell = ((lx - 8 + 2) // 8, (ly - 12 + 8) // 8)
        check(cell in walled and tiles[cell[1] * w + cell[0]] not in WALKABLE,
              f"limb {i}'s centre cell {cell} is a pilot wall")
    target = {**core, "x": points[0][0], "y": points[0][1]}
    poses = [(x, y) for y in range(h - 1) for x in range(w - 1)
             if cell_open(tiles, w, h, x, y)
             and hostile_firing_action(tobs, target, FIRE_RANGES[4],
                                       player_x=x * 8 - 2, player_y=y * 8 - 8)]
    check(len(poses) > 0, f"a 52 px kit has a firing pose on a summoning point ({len(poses)})")

    # #1818: an open head is the target, and no hazard; a head that is out is
    # neither wall nor hazard.
    pb.memory[H.LIMB_STATE + 1] = H.OUT
    pb.memory[env.addrs["_hexa_head_open"]] = 0
    for _ in range(3):
        H.hold_safe(pb)
        pb.tick()
    obs = env.observe(include_tiles=False)
    core = core_of(obs)
    check(core.get("hexa_open") and not core.get("hexa_idle")
          and tuple(core["hexa_target"]) == (LIMB_CX[0] - 8, LIMB_CY[0] - 4),
          f"the open head is the target ({core['hexa_target']})")
    check(len(core["hexa_limbs"]) == 3 and hazard_score(obs, LIMB_CX[0] - 8, LIMB_CY[0] - 12) == 0
          and hazard_score(obs, LIMB_CX[1] - 8, LIMB_CY[1] - 12) == 0,
          f"an open head and one that is out do not bite ({core['hexa_limbs']})")
    pb.memory[H.LIMB_STATE + 1] = 0
    pb.memory[env.addrs["_hexa_head_open"]] = 255

    # The open heart is the target.
    pb.memory[env.addrs["_hexa_heart_open"]] = 1
    for _ in range(3):                      # the core goes back to the heart
        H.hold_safe(pb)
        pb.tick()
    obs = env.observe(include_tiles=False)
    core = core_of(obs)
    check(tuple(core["hexa_target"]) == CORE and not core.get("hexa_idle"),
          f"the open heart is the target ({core['hexa_target']})")
    pb.memory[env.addrs["_hexa_heart_open"]] = 0

    # #1300 step 4: a lit coil. Wait for a wave to burn, then a pose whose
    # feet stand on a lit run is a hazard and the cart agrees it hurts.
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

    # #1300 step 5: a slam's square and (from the second phase) the tail's
    # band are "mark" hazards while they warn and burn; the tail's safe lane
    # is not.
    kind_at, box_at = env.addrs["_hexa_area_kind"], env.addrs["_hexa_area_box"]

    def wait_area(kind):
        for _ in range(4000):
            H.hold_safe(pb)
            H.set_hero(pb, *H.HERO_PARK)
            pb.tick()
            if pb.memory[coil] == 1 and pb.memory[kind_at] == kind:
                return [pb.memory[box_at + k] for k in range(6)]
        return None

    box = wait_area(1)
    obs = env.observe(include_tiles=False)
    marks = [h for h in obs["hazards"] if h["kind"] == "mark"]
    check(box is not None and len(marks) == 1 and marks[0]["delay"] == 1
          and (marks[0]["x0"], marks[0]["y0"], marks[0]["x1"], marks[0]["y1"])
          == (box[0] * 8, box[1] * 8, (box[2] + 1) * 8, (box[3] + 1) * 8),
          f"a warning slam {box} is one delayed mark hazard ({marks})")
    if box:
        cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        check(hazard_score(obs, cx * 8 - 8 + 4, cy * 8 - 12 + 4) > 0,
              "a pose in the slam's square is a hazard")
    H.clear_to_phase(pb, 1)
    box = wait_area(2)
    obs = env.observe(include_tiles=False)
    marks = [h for h in obs["hazards"] if h["kind"] == "mark"]
    check(box is not None and len(marks) == 2, f"the tail's band {box} is two mark boxes ({marks})")
    if box:
        lx, ly = box[4] + 1, (box[1] + box[3]) // 2
        inside = [m for m in marks if m["x0"] <= lx * 8 < m["x1"] and m["y0"] <= ly * 8 < m["y1"]]
        check(not inside, f"the tail's safe lane cell {(lx, ly)} is in no mark")
    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
