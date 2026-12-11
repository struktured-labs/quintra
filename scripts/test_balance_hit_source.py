#!/usr/bin/env python3
"""#710: balance_rooms.py records the exact source of each hit.

Live ROM, a stage-3 Normal court. hook_hit_sources() hooks
status_hostile_damage_taken(idx); this parks one hostile body (a Fold Star)
on the hero, then one enemy shot tagged with an owner (a Cinder Maw), then a
spike tile under the hero's feet, and checks the records ("body", "11"),
("shot", "14") and ("hazard", ""). A Fold
Star contact and a Fold Star shot are the cases the old nearest-body guess
could not tell apart.
"""
from __future__ import annotations

import sys
from pathlib import Path

from balance_rooms import hook_hit_sources, noi_symbols
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-stage-03-court-wolfkin.pyboy"
ENEMY_FOLD_STAR, ENEMY_CINDER_MAW = 11, 14
SPIKES = 31   # BGT_SPIKES


def park(env, slot_type, kind):
    """Park one hostile (slot_type 2 body, 1 shot) or a spike (0) on the hero
    until it costs HP; return the hook's record."""
    pb, mem, a = env.pb, env.pb.memory, env.addrs
    pl, en = a["_player"], a["_entities"]
    seen = hook_hit_sources(pb, noi_symbols(Path(DEFAULT_ROM)), en)
    for i in range(32):
        mem[en + i * 28] = mem[en + i * 28 + 1] = 0
    for _ in range(60):   # let any room-entry beat finish
        pb.tick()
    px, py = 96, 96
    body = en + 31 * 28
    bx, by = px + 4, py + 8   # covers the hero's 6x6 box at (x+5, y+9)
    mem[pl + 2] = mem[pl + 1]
    before = mem[pl + 2]
    if slot_type == 0:
        # A spike (BGT_SPIKES) under the feet tile, ((x+8)>>3, (y+12)>>3).
        mem[a["_room_tilemap"] + ((py + 12) >> 3) * 20 + ((px + 8) >> 3)] = SPIKES
    for _ in range(60):
        if slot_type == 0:
            mem[pl + 9], mem[pl + 10] = px, 0
            mem[pl + 11], mem[pl + 12] = py, 0
            mem[pl + 15] = 0
            seen.clear()
            pb.tick()
            if mem[pl + 2] < before:
                assert seen, "the hero lost HP but the hook saw nothing"
                return seen[-1]
            continue
        for j in range(28):
            mem[body + j] = 0
        mem[body] = slot_type
        mem[body + 1] = 0x07          # active, alive, on screen
        mem[body + 3], mem[body + 4] = bx & 0xFF, bx >> 8
        mem[body + 7], mem[body + 8] = by & 0xFF, by >> 8
        mem[body + 14] = 50
        mem[body + 25] = 0x88
        mem[body + 26] = 1
        if slot_type == 2:
            mem[body + 17] = kind
        else:
            # An enemy shot as test_gameover.py fires one: active, a lifetime
            # in state_timer, and the owner tag (enemy id + 1) in ai_data[5].
            mem[body + 1] = 0x03
            mem[body + 14] = 1
            mem[body + 16] = 20
            mem[body + 22] = kind + 1
        mem[pl + 9], mem[pl + 10] = px, 0
        mem[pl + 11], mem[pl + 12] = py, 0
        mem[pl + 15] = mem[pl + 20] = 0
        seen.clear()
        pb.tick()
        if mem[pl + 2] < before:
            assert seen, "the hero lost HP but the hook saw no combat-loop hit"
            return seen[-1]
    raise AssertionError(f"type {slot_type} kind {kind} never hit the hero")


def main() -> int:
    if not STATE.exists():
        print(f"[hit-source] FAIL missing stage state (make stage-states): {STATE.name}")
        return 1
    found = []
    for slot_type, kind in ((2, ENEMY_FOLD_STAR), (1, ENEMY_CINDER_MAW), (0, 0)):
        env = QuintraPyBoyEnv(DEFAULT_ROM)   # one hook per emulator
        try:
            env.load_state(STATE)
            found.append(park(env, slot_type, kind))
        finally:
            env.close()
    body, shot, spike = found
    print(f"[hit-source] body contact -> {body}; enemy shot -> {shot}; spike -> {spike}", flush=True)
    assert body == ("body", str(ENEMY_FOLD_STAR)), body
    assert shot == ("shot", str(ENEMY_CINDER_MAW)), shot
    assert spike == ("hazard", ""), spike
    print("[hit-source] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
