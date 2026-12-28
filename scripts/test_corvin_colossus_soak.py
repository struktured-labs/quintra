#!/usr/bin/env python3
"""ROM contract (#815): Corvin's Colossus relief keeps the glass cannon.

#214 cut Corvin to three hearts. On Normal a Colossus's hits on him cost
3/4 of that stage's soak share (fight_relief.c), so his three hearts last
like four in a Colossus fight, and only there. The Blood Hydra has a share per
hero on top (#1909: many light hits; Wolfkin 40%, Corvin 32% and Vespine 35% of
the 3/4). A share is paid through a carry, so it takes a run of hits to see it:

  * stage 8 Colossus: 25 1-HP hits cost Wolfkin 10 (40%), Corvin 6 (24%);
  * stage 8 entry room (no soak): the same 25 cost Corvin 50, since from
    stage 6 a hit costs at least 2 outside the Colossus arena (#1268).

#936: Vespine gets the same 3/4 in a Colossus fight (her stinger must close
in, and her room relief skips boss rooms): 25 hits cost her 6 there (26%).

Every other entity is cleared, so only the test's own hostile shots land.
They go through the real combat_resolve() path, as test_colossus_checkpoint
delivers its fatal shot. Uses ``make stage-states`` checkpoints.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / "tmp/stage-states"
CASES = (("quintra-stage-08-boss-wolfkin.pyboy", 10),
         ("quintra-stage-08-boss-corvin.pyboy", 6),
         ("quintra-stage-08-boss-vespine.pyboy", 6),
         ("quintra-stage-08-entry-corvin.pyboy", 50))
HITS = 25
ROOM = 60                 # HP: more than any run of hits here costs


def put_fix8(mem, address, pixels):
    raw = pixels << 8
    for i in range(4):
        mem[address + i] = (raw >> (i * 8)) & 0xFF


def hp_lost(env, name):
    env.load_state(STATES / name)
    pb, mem, a = env.pb, env.pb.memory, env.addrs
    pl, en = a["_player"], a["_entities"]
    noi = Path(DEFAULT_ROM).with_suffix(".noi").read_text()
    carry = int(re.search(r"DEF _colossus_soak_carry 0x([0-9A-Fa-f]+)", noi).group(1), 16)
    mem[carry] = 0
    lost = 0
    for hit in range(HITS):
        mem[pl + 1] = mem[pl + 2] = ROOM
        for i in range(32 * 28):
            mem[en + i] = 0
        mem[pl + 15] = 0                      # no i-frames
        hp = mem[pl + 2]
        px = mem[pl + 9] | (mem[pl + 10] << 8)
        py = mem[pl + 11] | (mem[pl + 12] << 8)
        mem[en] = 1                           # ENT_PROJECTILE, hostile
        mem[en + 1] = 3
        put_fix8(mem, en + 2, px + 5)
        put_fix8(mem, en + 6, py + 9)
        mem[en + 14] = 1
        mem[en + 16] = 20
        mem[en + 25] = 0x77
        mem[en + 26] = 1                      # one half-heart, under any DEF
        for _ in range(12):
            pb.tick()
            if mem[pl + 2] != hp:
                break
        assert mem[pl + 2] <= hp, f"{name}: hit {hit} healed the hero"
        lost += hp - mem[pl + 2]
        # A soaked hit costs nothing and grants no i-frames; let the shot go.
        for _ in range(4):
            pb.tick()
    return lost


def main() -> int:
    missing = [n for n, _ in CASES if not (STATES / n).exists()]
    if missing:
        print(f"[corvin-soak] FAIL missing stage states (make stage-states): {missing}")
        return 1
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        for name, want in CASES:
            got = hp_lost(env, name)
            assert got == want, f"{name}: {HITS} 1-HP hits cost {got}, want {want}"
            print(f"[corvin-soak] {name}: {HITS} hits cost {got}")
    finally:
        env.close()
    print("[corvin-soak] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
