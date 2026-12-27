#!/usr/bin/env python3
"""The pilot walks out from under a Sun Golem fist, one way, and gets there.

A fist holds still over the hero before it drops. The pilot's layers each
picked their own way out: the route went back toward the body while
evade_filter left by the other side, flipping until the fist landed, and
grid_guard cancelled any step over a warned square of the Solar Grid, so the
hero waited under the fist on a safe one. Of 59 slams that hit a skilled hero
with time to leave, 49 were one of the two (#1823).

  1. ROM-free, fist_guard on an open floor: from every pose under a fist, on
     every phase of the grid, with the layers before it pulling to and fro
     each frame, the hero is out within WALK frames, never turns back and
     never stands on a warned square at the end. Just outside a fist, a step
     back under it is dropped.
  2. The whole controller, on a real observation of the fight with the two
     traced situations put in and the hero at 49 poses round each: with LEFT
     frames to go, nearly nobody is under a fist when it lands.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_fist_escape.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
LEFT = 25                 # frames left to a skilled player, of a 40-tick warning
WALK = 22                 # frames: 11 px to the side, or a warned square to cross
U, R, D, L = rpc.ACTION_UP, rpc.ACTION_RIGHT, rpc.ACTION_DOWN, rpc.ACTION_LEFT
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print(f"[fist-escape] {'PASS' if ok else 'FAIL'} {what}", flush=True)


def inside(h, x, y):
    return h["x0"] <= x + 8 < h["x1"] and h["y0"] <= y + 12 < h["y1"]


def drill():
    """Every pose under a fist at (96, 88), every grid phase and none."""
    real, rpc.pose_open = rpc.pose_open, lambda obs, x, y, overlays=True: 8 <= x <= 200 and 8 <= y <= 112
    slow, turned, burnt, back, n = [], 0, 0, 0, 0
    try:
        for fx in range(88, 120, 5):
            for fy in range(80, 96, 5):
                fist = {"kind": "fist", "x0": fx - 2, "y0": fy + 2, "x1": fx + 19, "y1": fy + 19, "delay": 24}
                for grid in (None, {"state": 1, "par": 0}, {"state": 1, "par": 1}):
                    for sx in range(fx - 9, fx + 11, 3):
                        for sy in range(fy - 9, fy + 7, 3):
                            if not inside(fist, sx, sy):
                                continue
                            n += 1
                            rpc._fist["goal"] = None
                            x, y, pads = sx, sy, []
                            for t in range(40):
                                if not inside(fist, x, y):
                                    break
                                obs = {"x": x, "y": y, "hazards": [fist], "sun_grid": grid}
                                before = (U, D, L, R)[t % 4] | rpc.ACTION_A
                                if grid:
                                    before = rpc.grid_guard(obs, before)
                                act = rpc.fist_guard(obs, before)
                                assert act & rpc.ACTION_A, "the attack was dropped"
                                pads.append(act & 0x0F)
                                dx, dy = rpc.pad_delta(act & 0x0F)
                                x, y = x + dx, y + dy
                            if t > WALK:
                                slow.append((sx - fx, sy - fy, t))
                            turned += any((a & p and b & q) or (a & q and b & p) for a, b in zip(pads, pads[1:])
                                          for p, q in ((U, D), (L, R)))
                            # It goes on to the pose it chose: that one is not warned.
                            gx, gy = rpc._fist["goal"]
                            burnt += bool(grid) and rpc.sun_grid_burns((gx + 8) >> 3, (gy + 12) >> 3, grid["par"])
                # Beside it, the route pulls back under.
                rpc._fist["goal"] = None
                act = rpc.fist_guard({"x": fx - 14, "y": fy, "hazards": [fist]}, R | rpc.ACTION_A)
                back += bool(act & R) or not act & rpc.ACTION_A
    finally:
        rpc.pose_open = real
    check(n > 1000 and not slow, f"out within {WALK} frames from {n - len(slow)} of {n} poses {slow[:3]}")
    check(not turned, f"turned back on {turned} of {n} walks")
    check(not burnt, f"made for a warned square on {burnt} of {n} walks")
    check(not back, f"walked back under a fist from beside it {back} times")


def traced():
    """The whole controller, on the two traced situations and the poses round
    them: a real observation of the fight with the fists, the shut body and the
    grid put in, the hero moved a pixel a frame by the pad. How many are still
    under a fist when it lands, of how many."""
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / "quintra-stage-07-boss-corvin.pyboy")
    for _ in range(60):
        obs, *_ = env.step(0, 1)
    env.pb.stop(save=False)
    solid = {"kind": "solid", "x0": 74, "y0": 4, "x1": 151, "y1": 77, "delay": 0}

    def box(fx, fy, delay):
        return {"kind": "fist", "x0": fx - 2, "y0": fy + 2, "x1": fx + 19, "y1": fy + 19, "delay": delay}
    out = {}
    for name, (hx, hy), grids in (("flip", (53, 29), (None,)),
                                  ("grid", (41, 25), ({"state": 1, "par": 0}, {"state": 1, "par": 1}))):
        caught = n = 0
        for grid in grids:
            for sx in range(hx - 6, hx + 7, 2):
                for sy in range(hy - 4, hy + 9, 2):
                    rpc.reset_pilot()
                    x, y = sx, sy
                    for t in range(LEFT):
                        seen = {**obs, "x": x, "y": y, "sun_grid": grid, "projectiles": [],
                                "will_level": 0,     # else a MAX that never empties
                                "loop_counter": (obs["loop_counter"] + t) & 0xFFFF,
                                "hazards": [box(hx, hy, LEFT - t), box(64, 61, LEFT - t), solid]}
                        dx, dy = rpc.pad_delta(rpc.controller_action(seen, 700 + t) & 0x0F)
                        if 8 <= x + dx <= 61 and 8 <= y + dy <= 112:
                            x, y = x + dx, y + dy
                    n += 1
                    caught += inside(box(hx, hy, 0), x, y) or inside(box(64, 61, 0), x, y)
        out[name] = caught, n
    return out


def main():
    drill()
    for name, (caught, n) in traced().items():
        check(caught * 20 <= n, f"traced '{name}' situation: {caught} of {n} heroes under a fist as it lands")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
