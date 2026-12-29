#!/usr/bin/env python3
"""The arena pilot walks round Bogheart's flood pools (#1882).

Live ROM, closed loop: run_pyboy_checkpoints.controller_action fights in the
stage-5 Colossus arena through a minute and a half of Act III, whose flood
lays up to eight 3x3 pools. The hero's and the boss's health are held.

bog_action and bog_stand_back walk straight at a firing spot. With a pool in
the way the evade layer dropped the step and the hero stood at the arena's
side while the valve opened and shut.

  * Sauran (the soak's hero), Wolfkin (blade) and Corvin (shoots from
    further back) keep landing hits. The heart's curtains are taken out: a
    hero who dodges bullets hits less, whatever the pools do. One fight's
    count swings with its start, so three starts are summed. Two sums each,
    with the pilot before #1882's fix and after: Sauran 68, 70 and 157, 151;
    Wolfkin 96, 96 and 178, 163; Corvin 141, 151 and 264, 276;
  * they do not pay for it: at most 9 half-hearts over the three;
  * pure: bog_dry_ways leads round a pool, never into one, picks a dry row
    when one covers the spot, and says so when there is no dry way.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_bog_pools.py
"""
import os
import re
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
EN, PL, ACT = SYM["_entities"], SYM["_player"], SYM["_boss_act"]
FRAMES, ACT_III = 5400, 2
KIT_MARKER = 0xD1         # bullet_kit.h, ai_data[6]
STARTS = (0, 19, 48)      # idle frames before the pilot takes over
# #1905: with the root web in the floods' place half the time. A pilot that
# cannot route round a pool lands 82, 111 and 148 (Corvin shoots over them:
# his is a floor only). Sauran's sum is a floor only since #1905: routing on
# 90-118 over nine starts, off about 86 (lane 2, #1958); the pilot that stood
# by the wall before #1882 landed 68-70. Wolfkin's sum and pure() carry the
# routing.
WANT = {"sauran": 75, "wolfkin": 130, "corvin": 100}
ROOM = (28, 17)
BOG = {"vx": 111, "vy": 63, "foot": 68, "mode": 0, "open": False,
       "bladders": [], "spores": []}


def fight(hero, idle):
    """Act III: (hits landed, HP lost, frames with a pool down)."""
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / f"quintra-stage-05-boss-{hero}.pyboy")
    mem = env.pb.memory
    core = EN + mem[SYM["_large_boss_index"]] * 28
    for _ in range(idle):
        obs, *_ = env.step(0, 1)
    rpc.reset_pilot()
    hits = lost = wet = 0
    begun = None
    for f in range(FRAMES + 1200):
        full = mem[core + 14] = max(1, mem[core + 23] * 45 // 100)
        hp = mem[PL + 2] = mem[PL + 1]
        # The curtains go: a hero who dodges more bullets lands fewer hits,
        # which says nothing about the pools (#1823 doubled them).
        for e in range(EN, EN + 32 * 28, 28):
            if mem[e] == 1 and mem[e + 23] == KIT_MARKER:
                mem[e] = mem[e + 1] = 0
        obs, *_ = env.step(rpc.controller_action(obs, f), 1)
        if mem[ACT] != ACT_III:
            continue
        begun = f if begun is None else begun
        hits += mem[core + 14] < full
        lost += max(0, hp - mem[PL + 2])
        wet += any(h["kind"] == "brand" for h in obs["hazards"])
        if f - begun >= FRAMES:
            break
    env.pb.stop(save=False)
    assert begun is not None, "Act III never began"
    return hits, lost, wet


def way(at, pools, bog=BOG, low=rpc.BOG_LOW):
    """bog_dry_ways for a hero at ``at`` with 3x3 pools at tiles ``pools``."""
    w, h = ROOM
    tiles = [2 if x in (0, w - 1) or y in (0, h - 1) else 1
             for y in range(h) for x in range(w)]
    marks = [{"kind": "brand", "x0": x * 8 + 2, "y0": y * 8 + 2,
              "x1": x * 8 + 22, "y1": y * 8 + 22, "delay": 0} for x, y in pools]
    return rpc.bog_dry_ways({"x": at[0], "y": at[1], "tiles": [], "world_tiles": tiles,
                             "world_width": w * 8, "world_height": h * 8,
                             "hazards": marks, "hostiles": []}, bog, low), marks


def walk(at, pools, spot):
    """Follow the way, a pixel a press: (where it ends, pools entered)."""
    x, y = at
    entered = 0
    for _ in range(400):
        go, marks = way((x, y), pools)
        step, _low = go(*spot)
        if not step:
            return (x, y), entered, step
        dx, dy = rpc.pad_delta(step)
        x, y = x + dx, y + dy
        entered += any(m["x0"] <= x + 8 < m["x1"] and m["y0"] <= y + 12 < m["y1"]
                       for m in marks)
    return (x, y), entered, "still walking"


def pure():
    valve = (103, 88, 98)
    assert way((180, 96), [])[0] is None, "no pool: the routines walk as they always did"
    # Two pools between the hero at the right wall and the valve's column.
    at, entered, left = walk((198, 92), [(22, 10), (22, 13)], valve)
    assert left == 0 and abs(at[0] - 103) <= 6 and 88 <= at[1] <= 98, (at, left)
    assert not entered, f"{entered} px of the way were in a pool"
    # Anywhere in the last cell, it ends where the routines fire: within 6 px.
    for x in range(90, 117):
        at, _n, left = walk((x, 95), [(2, 13)], (98, 88, 98))
        assert left == 0 and abs(at[0] - 98) <= 6, (x, at, left)
    # A pool on the firing spot: a row below it that a shot still reaches,
    # but not for a blade (low 0).
    go, _ = way((150, 104), [(12, 11)])
    step, low = go(103, 80, 90)
    assert step is not None and low > 90, (step, low)
    go, _ = way((150, 104), [(12, 11)], low=0)
    assert go(103, 84, 90)[0] is None, "a blade does not reach from below the pool"
    # Shut in by pools and walls: no way, and it says so.
    go, _ = way((10, 100), [(4, 10), (4, 13), (1, 8)])
    assert go(*valve)[0] is None, "a walled-in hero was sent somewhere"
    # The thump's ring is shut while the beat swells.
    ring = dict(BOG, mode=rpc.BOG_SWELL)
    go, _ = way((150, 104), [(2, 2)], ring, low=0)
    assert go(103, 66, 76)[0] is None, "sent into the ring on the swell"
    print("[pilot-bog-pools] PASS pure: round the pools, off the bark and the ring")


def main():
    pure()
    failed = 0
    for hero, want in WANT.items():
        runs = [fight(hero, idle) for idle in STARTS]
        hits, lost = sum(r[0] for r in runs), sum(r[1] for r in runs)
        # The flood takes turns with the root web (#1905): about half the act.
        assert min(r[2] for r in runs) > FRAMES // 4, "the flood hardly came"
        ok = hits >= want and lost <= 9
        failed += not ok
        print(f"[pilot-bog-pools] {'PASS' if ok else 'FAIL'} {hero}: {hits} hits in three "
              f"flooded minutes and a half ({[r[0] for r in runs]}, want {want}), "
              f"{lost} HP lost", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
