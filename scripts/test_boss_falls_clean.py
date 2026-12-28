#!/usr/bin/env python3
"""Nothing hurts once a boss is dead (#1949's review), for all ten bosses.

Each fight is played in its late acts, and at MOMENTS points of it, picked for
what is on the floor and in the air, the boss is killed for real
(combat_defeat_enemy). From that frame on:
  - an unshielded hero is set down all over the arena for SWEEP frames, as one
    who walks to the relic would be, and loses no health;
  - no hostile shot, stream or add is left, no floor patch, pool or omen;
  - boss_floor_live is down: the next room must not find it up.
The same sweep with the boss alive has to hurt, or the sweep proves nothing.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_boss_falls_clean.py [stage index ...]
"""
import io
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_hexa_dragmar as hexa  # noqa: E402
import test_kiln_king as kiln  # noqa: E402
from test_boss_identity import EN, PL, SCREEN, addr, enter_boss, put16  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402

NAMES = ("Harkstone", "Briar Crown", "Kiln King", "Rimeweaver", "Bogheart", "Duskharrow",
         "Sun Golem", "Blood Hydra", "The Unnamer", "Hexa Dragmar")
ROOM_SCREEN = 5
ACT_FRAMES = 1500                        # watched in each act
MOMENTS = 12                             # kills a boss, each with another mix of dangers
SWEEP = 420
SPOTS = [(x, y) for y in (28, 52, 76, 100, 112) for x in range(12, 200, 16)]
DOOM = addr("_reach_queue") + 614
BF = {n: addr(f"_bf_{n}") for n in ("kind", "painted")}
FLAG = addr("_boss_floor_live")
FIRE = addr("_cinder_fire_ttl")
STREAM, RING = addr("_kit_stream"), addr("_ct_ring")
STATUS, TICKS = addr("_player_status_kind"), addr("_player_status_ticks")
CARRY = addr("_colossus_soak_carry")     # full: the next hit costs its half-heart
FIRE_BOSSES = (2, 4)                     # the others keep something else in those bytes


def entities(m):
    """(hostile shots, other living enemies)"""
    shots = sum(m[EN + i * 28] == 1 and m[EN + i * 28 + 1] & 0x11 == 1 for i in range(32))
    foes = sum(m[EN + i * 28] == 2 and m[EN + i * 28 + 1] & 1 for i in range(32))
    return shots, foes


def dangers(m, stage):
    """What is on the floor and in the air, coarsely: one kill a mix."""
    shots, foes = entities(m)
    floor = tuple(sorted({(m[BF["kind"] + i], m[BF["painted"] + i]) for i in range(4)
                          if m[BF["kind"] + i]})) if m[FLAG] and stage != 1 else ()
    fire = any(m[FIRE + i] for i in range(8)) if stage in FIRE_BOSSES else False
    return floor, m[DOOM], fire, min(shots // 4, 2), min(foes, 3), bool(m[STREAM] or m[RING])


def moments(stage):
    """States of the fight, one for each new mix of dangers, latest acts first."""
    if stage == 9:
        pb, core = hexa.qualified_sanctum(), None
        core = EN + pb.memory[addr("_hexa_core_entity")] * 28
    else:
        pb, core = enter_boss(stage, keep_open=True)
        if stage == 2:
            kiln.fuse(pb, core, (16, 112))
    m, top, found = pb.memory, pb.memory[core + 23], {}
    for act in (3, 2, 1) if stage != 9 else (0,):
        hp = max(2, top * (100, 70, 45, 20)[act] // 100) if stage != 9 else None
        for f in range(ACT_FRAMES * (3 if stage == 9 else 1)):
            if hp and (f == 0 or m[core + 14] < hp or f % 300 == 0):
                m[core + 14] = hp
            m[PL + 15] = 60
            m[PL + 2] = m[PL + 1]
            if f % 180 == 0:
                put16(pb, PL + 9, (112, 48, 176, 80)[f // 180 % 4])
                put16(pb, PL + 11, (112, 96, 104, 112)[f // 180 % 4])
            pb.tick()
            if f > 150 and m[SCREEN] == ROOM_SCREEN:
                key = dangers(m, stage)
                if key not in found:
                    found[key] = io.BytesIO()
                    pb.save_state(found[key])
    # The fullest mixes: floor and fire first, then an omen, adds, shots.
    keys = sorted(found, key=lambda k: (len(k[0]) + k[2] + bool(k[1]), k[4], k[3]), reverse=True)
    return pb, core, {k: found[k] for k in keys[:MOMENTS]}


def sweep(pb, frames):
    """Health lost by a hero set down all over the arena: {(x, y): half-hearts}."""
    m, lost = pb.memory, Counter()
    for f in range(frames):
        x, y = SPOTS[f // 3 % len(SPOTS)]
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
        m[PL + 15] = m[STATUS] = m[TICKS] = 0
        m[CARRY] = 99
        hp = m[PL + 2] = m[PL + 1]
        pb.tick()
        if m[SCREEN] != ROOM_SCREEN:
            break
        if m[PL + 2] < hp:
            lost[x, y] += hp - m[PL + 2]
    return lost


def boss(stage):
    pb, core, states = moments(stage)
    m, bad, alive = pb.memory, [], 0
    slot = (core - EN) // 28
    call = Caller(pb)
    for key, state in states.items():
        state.seek(0)
        pb.load_state(state)
        alive += sum(sweep(pb, SWEEP // 3).values()) > 0
        state.seek(0)
        pb.load_state(state)
        m[core + 14] = 1
        call.call(addr("_combat_defeat_enemy"), (slot, 1), ((slot + 1) % 32, 1), (0, 1))
        lost = sweep(pb, SWEEP)
        shots, foes = entities(m)
        left = {"health lost": dict(lost.most_common(4)), "shots": shots, "foes": foes,
                "omen": m[DOOM], "stream": m[STREAM] | m[RING], "floor flag": m[FLAG],
                "patches": [m[BF["painted"] + i] for i in range(4)] if m[FLAG] else 0,
                "fires": [m[FIRE + i] for i in range(8)] if stage in FIRE_BOSSES else 0}
        left = {k: v for k, v in left.items() if (any(v) if isinstance(v, list) else v)}
        if left and m[SCREEN] == ROOM_SCREEN:
            bad.append((key, left))
    pb.stop(save=False)
    return NAMES[stage], len(states), alive, bad


def main():
    stages = [int(a) for a in sys.argv[1:]] or list(range(10))
    fails = 0
    with ProcessPoolExecutor(3) as pool:
        for name, n, alive, bad in pool.map(boss, stages):
            ok = not bad and alive and n >= 3
            fails += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}: {n} kills, {len(bad)} left something; "
                  f"alive the sweep hurt in {alive}", flush=True)
            for key, left in bad[:6]:
                print("      ", key, left)
    if fails:
        sys.exit(f"[boss-falls] FAIL {fails} of {len(stages)} bosses")
    print("[boss-falls] PASS a dead boss leaves nothing that hurts, and no flag up")


if __name__ == "__main__":
    main()
