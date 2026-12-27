#!/usr/bin/env python3
"""The test pilot walks out of a Blood Hydra bite it has seen (#1823).

The whole controller on three traced situations, with a real observation of
the fight and the bite's box and the Blood Rain pools put in; the pad moves the
hero a pixel a frame. An average player has reacted with LEFT frames of the
bite's 44-tick mark to go. On main the hero stood still, or flipped between
two ways out:

  * pool: the way chosen crosses a pool, and the pool's guard cancels it;
  * coil: the way chosen goes up into the coil, and the coil's guard sends the
    hero back down;
  * flip: a pool on one side, and a new way out every few frames.

At most a twentieth of the heroes, over the poses round each traced one, are
still in the mark as the bite lands.

And with no bite, a hero between the coil and a pool who aims up at a head does
not walk down into the pool: the coil's guard used to press DOWN unasked.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_bite_escape.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATE = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states")) \
    / "quintra-stage-08-boss-corvin.pyboy"
LEFT = 23
STRIDE = 4                   # px a hero walks in one busy pass of the room loop
SITUATIONS = {       # hero, the bite's box, floor patches (tile x, y, w, h, kind)
    "pool": ((131, 66), (128, 65, 150, 83), [(14, 9, 3, 2, 1)]),
    "coil": ((95, 66), (92, 65, 114, 93), [(13, 10, 3, 2, 1)]),
    "flip": ((87, 72), (87, 71, 109, 93), [(12, 11, 3, 2, 1), (1, 11, 2, 4, 5)]),
}


def inside(box, x, y):
    return box[0] <= x + 8 < box[2] and box[1] <= y + 12 < box[3]


def bitten(obs, at, box, patches):
    """(heroes still in the mark as it lands, heroes)."""
    hazard = dict(zip(("x0", "y0", "x1", "y1"), box), kind="hydra_head", delay=0)
    caught = n = 0
    for sx in range(at[0] - 4, at[0] + 5, 2):
        for sy in range(at[1] - 4, at[1] + 5, 2):
            x, y = sx, sy
            pool = {(tx, ty) for px, py, w, h, _ in patches
                    for tx in range(px, px + w) for ty in range(py, py + h)}
            if (not inside(box, x, y) or rpc.on_hydra_coil(obs, x, y)
                    or ((x + 8) >> 3, (y + 12) >> 3) in pool):
                continue
            rpc.reset_pilot()
            for t in range(LEFT):
                seen = {**obs, "x": x, "y": y, "projectiles": [], "will_level": 0,
                        "loop_counter": (obs["loop_counter"] + t) & 0xFFFF,
                        "floor_patches": patches, "hazards": [hazard]}
                dx, dy = rpc.pad_delta(rpc.controller_action(seen, 700 + t) & 0x0F)
                for ax, ay in ((dx, 0), (0, dy)):          # the cart walks each axis alone
                    if rpc.pose_open(seen, x + ax, y + ay, False) and not rpc.on_hydra_coil(obs, x + ax, y + ay):
                        x, y = x + ax, y + ay
            n += 1
            caught += inside(box, x, y)
    return caught, n


def pooled(obs):
    """(heroes the coil's guard walked into the pool below them, heroes). The
    layers before it hold the traced press, Up and A at a head above."""
    walked = n = 0
    layers, rpc._pilot_action = rpc._pilot_action, lambda *_: rpc.ACTION_UP | rpc.ACTION_A
    try:
        for sx in range(76, 145, 4):
            for sy in range(62, 68):
                y = sy
                pool = ((sx + 8) // 8 - 1, (sy + 12) // 8 + 1, 3, 2, 1)
                if rpc.on_hydra_coil(obs, sx, y) or not rpc.on_hydra_coil(obs, sx, y - 4):
                    continue
                rpc.reset_pilot()
                for t in range(24):
                    seen = {**obs, "x": sx, "y": y, "projectiles": [],
                            "loop_counter": (obs["loop_counter"] + t) & 0xFFFF,
                            "floor_patches": [pool], "hazards": []}
                    y += STRIDE * rpc.pad_delta(rpc.controller_action(seen, 700 + t) & 0x0F)[1]
                    if (y + 12) >> 3 >= pool[1]:
                        walked += 1
                        break
                n += 1
    finally:
        rpc._pilot_action = layers
    return walked, n


def main():
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATE)
    for _ in range(60):
        obs, *_ = env.step(0, 1)
    env.pb.stop(save=False)
    bad = []
    for name, situation in SITUATIONS.items():
        caught, n = bitten(obs, *situation)
        ok = n >= 8 and caught * 20 <= n
        print(f"[bite-escape] {'PASS' if ok else 'FAIL'} {name}: {caught} of {n} still in the mark")
        if not ok:
            bad.append(name)
    walked, n = pooled(obs)
    print(f"[bite-escape] {'PASS' if n >= 8 and not walked else 'FAIL'} "
          f"under the coil: {walked} of {n} walked down into a pool")
    return 1 if bad or walked or n < 8 else 0


if __name__ == "__main__":
    sys.exit(main())
