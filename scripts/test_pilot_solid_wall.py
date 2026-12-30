#!/usr/bin/env python3
"""The pilot does not stand beside a solid body for good (#1970).

Wolfkin's nearest stab at the Sun Golem's side lies inside the 4 px where
onto_solid_body stops every step. The route led there, evade_filter held the
hero on each frame, and the rest of the fight passed without a swing: 6 of 80
Boss Rushes ended so. After SOLID_WALL_FRAMES of that, the route takes only
poses and cells outside the stop.

From spots beside the statue, on the real controller and cart: the hero hits
him within LIMIT frames. With the count switched off, at least one spot must
still stick, or this test proves nothing.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_solid_wall.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
STATE = STATES / "quintra-stage-07-boss-wolfkin.pyboy"
SPOTS = ((145, 30), (145, 23), (137, 68), (60, 30))
# On main the slowest spot hit at frame 828. #1997's Sun Golem rays fly a
# quarter faster, and the pilot from (137, 68) waits them out across the arena
# (moving; never held at the statue) to hit at 1370.
LIMIT = 1800


def frames_to_hit(spot):
    """Frames until the Golem loses health, or None."""
    env = QuintraPyBoyEnv(ROOT / "rom/working/quintra.gbc")
    try:
        obs = env.load_state(STATE)
        mem, pl = env.pb.memory, env.addrs["_player"]
        for _ in range(60):
            env.pb.tick()
        for a, v in ((pl + 9, spot[0]), (pl + 11, spot[1])):
            mem[a], mem[a + 1] = v, 0
        env.pb.tick()
        obs, last = env.observe(), None
        for frame in range(LIMIT):
            mem[pl + 2] = mem[pl + 1]            # it must not end by dying
            env._set_action(rpc.controller_action(obs, frame))
            env.pb.tick()
            obs = env.observe()
            hp = next((e["hp"] for e in obs["hostiles"] if e["giant"]), 0)
            if last is not None and hp < last:
                return frame
            last = hp
        return None
    finally:
        env.close()


def main():
    now = {s: frames_to_hit(s) for s in SPOTS}
    real, rpc.SOLID_WALL_FRAMES = rpc.SOLID_WALL_FRAMES, 1 << 30
    old = {s: frames_to_hit(s) for s in SPOTS}
    rpc.SOLID_WALL_FRAMES = real
    print(f"[solid-wall] frames to the first hit: {now}; with the count off: {old}")
    bad = [s for s, f in now.items() if f is None]
    if bad:
        sys.exit(f"[solid-wall] FAIL no hit within {LIMIT} frames from {bad}")
    if all(f is not None for f in old.values()):
        sys.exit("[solid-wall] FAIL no spot sticks with the count off: move SPOTS")
    print("[solid-wall] PASS the hero walks round to a spot it may stand on")


if __name__ == "__main__":
    main()
