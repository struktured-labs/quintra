#!/usr/bin/env python3
"""The arena pilot shoots a boss from range when the hero has range.

Two boss routines walked every hero to one spot close to the body: under
Bogheart's valve (bog_action), where the curtains burst out on top of them,
and 44 px below the Frost Wyrm's head (wyrm_action). Corvin and Picsean cross
a room with a shot. From 16 px below Bogheart's ring Corvin's average tier won
49 of 64 fights, against 3 of 64 at the valve.

  * Bogheart, live ROM, closed loop, 40 seconds of Act I with the health held
    (later acts pull the hero about after the bladders): Corvin and Picsean
    fire from below the ring, and still land hits.
  * The Wyrm: wyrm_action, called with what the pilot passes for the hero,
    comes to rest WYRM_BACK px further from an open head.
  * control: Wolfkin and Sauran, whose reach is short, still go in close.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_stand_back.py
"""
import os
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
SYM = {m[1]: int(m[2], 16) for m in re.finditer(
    r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
EN, PL = SYM["_entities"], SYM["_player"]
FRAMES = 2400
WYRM_BACK = 12           # run_pyboy_checkpoints.WYRM_BACK


def bog_gap(obs):
    """px below the valve's foot row, while the valve is open."""
    bog = next((h["bog_target"] for h in obs["hostiles"] if h.get("bog_target")), None)
    if bog and bog["open"] and not any(st >= 3 for _x, _y, st in bog["bladders"]):
        return obs["y"] - bog["foot"]
    return None


def bog_fight(hero):
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / f"quintra-stage-05-boss-{hero}.pyboy")
    mem = env.pb.memory
    core = EN + mem[SYM["_large_boss_index"]] * 28
    rpc.reset_pilot()
    rows, hits, full = [], 0, mem[core + 23]
    for f in range(FRAMES):
        mem[core + 14] = full
        mem[PL + 2] = mem[PL + 1]
        at = bog_gap(obs)
        pad = rpc.controller_action(obs, f)
        obs, *_ = env.step(pad, 1)
        hits += mem[core + 14] < full
        if at is not None and pad & rpc.ACTION_A:
            rows.append(at)
    env.pb.stop(save=False)
    assert rows, f"{hero}: no shot at the open valve"
    return statistics.median(rows), hits


def wyrm_stop(hero):
    """The row, below the body's top, where wyrm_action comes to rest under an
    open head, called with what the pilot passes for this hero."""
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / f"quintra-stage-04-boss-{hero}.pyboy")
    real, calls = rpc.wyrm_action, []

    def spy(*args, **kw):
        calls.append((args, kw))
        return real(*args, **kw)

    rpc.reset_pilot()
    rpc.wyrm_action = spy
    try:
        for f in range(600):
            obs, *_ = env.step(rpc.controller_action(obs, f), 1)
            if calls:
                break
    finally:
        rpc.wyrm_action = real
        env.pb.stop(save=False)
    assert calls, f"{hero}: the pilot never called wyrm_action"
    args, kw = calls[-1]
    body = {"x": 80, "y": 40, "mode": 0, "open": 1, "eyes": None, "icicles": ()}
    rests = []
    for y in (72, 110):                       # from its waiting row, and from below
        x = body["x"] + 32
        for f in range(200):
            # Facing up already: a shot is a bare A and does not walk.
            pad = real(body, x, y, f, args[4], rpc.KILN_FACE[rpc.ACTION_UP], *args[6:], **kw)
            y += bool(pad & rpc.ACTION_DOWN) - bool(pad & rpc.ACTION_UP)
        rests.append(y - body["y"])
    return rests


def main():
    bad = 0
    for hero, ranged in (("corvin", True), ("picsean", True),
                         ("wolfkin", False), ("sauran", False)):
        at, hits = bog_fight(hero)
        # The thump's ring reaches 20 px below the foot row.
        ok = (at >= 24) == ranged and hits >= 15
        rests = wyrm_stop(hero)
        near = min(rests), max(rests)
        far = 44 + (WYRM_BACK if ranged else 0)
        fine = far - 4 <= near[0] and near[1] <= far + 6
        bad += (not ok) + (not fine)
        print(f"[pilot-stand-back] {'PASS' if ok else 'FAIL'} Bogheart, {hero}: fires "
              f"{at:.0f} px below the foot row, {hits} hits", flush=True)
        print(f"[pilot-stand-back] {'PASS' if fine else 'FAIL'} Frost Wyrm, {hero}: rests "
              f"{near[0]}-{near[1]} px below its top, for {far}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
