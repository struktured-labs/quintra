#!/usr/bin/env python3
"""#710: a Fold Star cannot pin a hero for hit after hit.

Live ROM, a stage-3 Normal court. Each case clears the room, parks one body
on the hero and waits for its first contact. A Fold Star must leave at
least FOLD_STAR_CONTACT_IFRAMES (src/game/fight_relief.h) of i-frames and be
shoved off the hero's contact box; a Skeleton keeps the ordinary 30-frame
recovery (the rule is Fold Star only).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / "tmp/stage-states"
STATE = "quintra-stage-03-court-wolfkin.pyboy"
ENT_ENEMY, EF_ACTIVE, EF_ALIVE, EF_ON_SCREEN = 2, 0x01, 0x02, 0x04
ENEMY_SKELETON, ENEMY_FOLD_STAR = 3, 11
IFRAMES = int(re.search(r"#define FOLD_STAR_CONTACT_IFRAMES (\d+)",
                        (ROOT / "src/game/fight_relief.h").read_text()).group(1))


def contact(env, kind):
    """(i-frames after the hit, body pixels moved off its parked spot)."""
    env.load_state(STATES / STATE)
    pb, mem, a = env.pb, env.pb.memory, env.addrs
    pl, en = a["_player"], a["_entities"]
    for i in range(32):
        mem[en + i * 28] = mem[en + i * 28 + 1] = 0
    for _ in range(60):   # let any room-entry beat finish
        pb.tick()
    px, py = 96, 96
    mem[pl + 2] = mem[pl + 1]
    before = mem[pl + 2]
    body = en + 31 * 28
    # The hero's contact box is 6x6 at (x+5, y+9): cover it.
    bx, by = px + 4, py + 8
    for _ in range(60):
        for j in range(28):
            mem[body + j] = 0
        mem[body] = ENT_ENEMY
        mem[body + 1] = EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN
        mem[body + 3], mem[body + 4] = bx & 0xFF, bx >> 8
        mem[body + 7], mem[body + 8] = by & 0xFF, by >> 8
        mem[body + 14] = 50
        mem[body + 17] = kind
        mem[body + 25] = 0x88
        mem[body + 26] = 1
        mem[pl + 9], mem[pl + 10] = px, 0
        mem[pl + 11], mem[pl + 12] = py, 0
        mem[pl + 15] = mem[pl + 20] = 0
        pb.tick()
        if mem[pl + 2] < before:
            x = mem[body + 3] | (mem[body + 4] << 8)
            y = mem[body + 7] | (mem[body + 8] << 8)
            return mem[pl + 15], abs(x - bx) + abs(y - by)
    raise AssertionError(f"kind {kind} never touched the hero")


def main() -> int:
    if not (STATES / STATE).exists():
        print(f"[fold-star-unpin] FAIL missing stage state (make stage-states): {STATE}")
        return 1
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        star_if, star_moved = contact(env, ENEMY_FOLD_STAR)
        skel_if, _ = contact(env, ENEMY_SKELETON)
    finally:
        env.close()
    print(f"[fold-star-unpin] Fold Star i-frames {star_if}, moved {star_moved}px; "
          f"Skeleton i-frames {skel_if}", flush=True)
    # One game frame may already have counted the i-frames down.
    assert star_if >= IFRAMES - 2, ("Fold Star contact recovery", star_if, IFRAMES)
    assert star_moved >= 4, ("Fold Star stayed on the hero", star_moved)
    assert skel_if <= 30, ("the rule leaked to other bodies", skel_if)
    print("[fold-star-unpin] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
