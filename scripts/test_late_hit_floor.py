#!/usr/bin/env python3
"""#1268: from Shadow Keep on, a hostile hit costs at least 2 half-hearts.

DEF subtracts from every hit and the result has a floor of 1, so a mid-run
DEF turned every late hit into one half-heart. stat_curve.h's
STAGE_HIT_BONUS raises that floor on Normal from stage 6, outside the
Colossus arena (each Colossus has its own boss_dmg_bonus), and never on
Easy. A hit that already costs more after DEF is not inflated.

Live ROM, real stage states: one enemy shot parked on a DEF-10 hero, the
HP it costs read back.
  stage 3 court, shot 1        -> 1     (no floor before Shadow Keep)
  stage 6 court, shot 1        -> 2     (the raised floor)
  stage 6 court Easy, shot 1   -> 1
  stage 6 Colossus arena, 1    -> 1
  stage 3 / 6 court, shot 13   -> 3 / 3 (13 - DEF 10: not inflated)
"""
from __future__ import annotations

import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / "tmp/stage-states"
ENEMY_CINDER_MAW = 14


def shot_cost(state: Path, damage: int) -> int:
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        env.load_state(state)
        pb, mem, a = env.pb, env.pb.memory, env.addrs
        pl, en = a["_player"], a["_entities"]
        for i in range(32):
            mem[en + i * 28] = mem[en + i * 28 + 1] = 0
        for _ in range(60):   # let any room-entry beat finish
            pb.tick()
        px, py = 96, 96
        body = en + 31 * 28
        bx, by = px + 4, py + 8
        mem[pl + 1] = mem[pl + 2] = 16
        mem[pl + 6] = 10                  # DEF at cap
        before = mem[pl + 2]
        for _ in range(60):
            for j in range(28):
                mem[body + j] = 0
            # An enemy shot as test_balance_hit_source.py parks one.
            mem[body] = 1
            mem[body + 1] = 0x03
            mem[body + 3], mem[body + 4] = bx & 0xFF, bx >> 8
            mem[body + 7], mem[body + 8] = by & 0xFF, by >> 8
            mem[body + 14] = 1                # pierce count
            mem[body + 16] = 20
            mem[body + 22] = ENEMY_CINDER_MAW + 1
            mem[body + 25] = 0x88
            mem[body + 26] = damage           # entity_t.damage
            mem[pl + 9], mem[pl + 10] = px, 0
            mem[pl + 11], mem[pl + 12] = py, 0
            mem[pl + 15] = mem[pl + 20] = 0
            mem[pl + 6] = 10
            pb.tick()
            if mem[pl + 2] < before:
                return before - mem[pl + 2]
        raise AssertionError(f"{state.name}: the shot never hit the hero")
    finally:
        env.close()


def main() -> int:
    cases = (
        ("quintra-stage-03-court-wolfkin.pyboy", 1, 1),
        ("quintra-stage-06-court-wolfkin.pyboy", 1, 2),
        ("quintra-stage-06-court-wolfkin-easy.pyboy", 1, 1),
        ("quintra-stage-06-boss-wolfkin.pyboy", 1, 1),
        ("quintra-stage-03-court-wolfkin.pyboy", 13, 3),
        ("quintra-stage-06-court-wolfkin.pyboy", 13, 3),
    )
    bad = []
    for name, damage, want in cases:
        state = STATES / name
        if not state.exists():
            print(f"[late-hit-floor] FAIL missing stage state (make stage-states): {name}")
            return 1
        got = shot_cost(state, damage)
        print(f"  {name:45} shot {damage:2} -> {got} half-heart(s) (want {want})", flush=True)
        if got != want:
            bad.append(f"{name} shot {damage}: cost {got}, want {want}")
    assert not bad, "\n".join(bad)
    print("[late-hit-floor] PASS late hits cost 2 on Normal; Easy, the Colossus "
          "arena and early stages keep 1; hard hits are not inflated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
