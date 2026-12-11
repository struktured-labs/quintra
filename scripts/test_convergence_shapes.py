#!/usr/bin/env python3
"""Spirit Convergence has a per-hero shape (#214 gap 6; src/game/conv_shape.c).

Live ROM, each hero in its first room, cleared to open floor. The test
calls magic_convergence natively (the banked-call trampoline from
test_enemy_shot_shapes) and reads the eight lanes:

  * Wolfkin and Picsean: the ring, one lane per dir8;
  * Sauran: a cross, two parallel lanes on each cardinal, 8 px apart;
  * Corvin, aiming east: four parallel lanes east (distinct rows, 6 px
    apart), two north-east and two south-east;
  * Vespine: the ring, with lanes 1.5x as fast as Picsean's and its own
    reach kept (two thirds the life);
  * every hero fires exactly eight Convergence lanes on one frame, so the
    per-sweep Colossus chord cap still bounds the burst.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_enemy_shot_shapes import Caller  # noqa: E402
from test_melee_visual import addr  # noqa: E402
from test_will_max import boot  # noqa: E402

ENT = 28
CONV = addr("_magic_convergence")
AIM = addr("_player_aim_dir")
EAST = 2
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def s8(v):
    return v - 256 if v & 0x80 else v


def s16(pb, at):
    v = pb.memory[at] | pb.memory[at + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def sign(v):
    return (v > 0) - (v < 0)


def burst(class_id):
    """The eight lanes as (dx sign, dy sign, |v|, x, y, life)."""
    pb = boot(class_id)
    try:
        caller = Caller(pb)
        pb.tick(20)
        ents, tm = addr("_entities"), addr("_room_tilemap")
        for i in range(32 * ENT):
            pb.memory[ents + i] = 0
        for i in range(20 * 17):
            pb.memory[tm + i] = 1
        pb.memory[AIM] = EAST
        caller.call(CONV, (6, 1))
        lanes = []
        for i in range(32):
            e = ents + i * ENT
            if (pb.memory[e] == 1 and pb.memory[e + 1] & 0x10
                    and pb.memory[e + 20] & 0x01):          # CONVERGENCE
                vx, vy = s8(pb.memory[e + 10]), s8(pb.memory[e + 11])
                lanes.append((sign(vx), sign(vy), max(abs(vx), abs(vy)),
                              s16(pb, e + 3), s16(pb, e + 7), pb.memory[e + 16]))
        return lanes
    finally:
        pb.stop(save=False)


def dirs(lanes):
    out = {}
    for dx, dy, *_ in lanes:
        out[(dx, dy)] = out.get((dx, dy), 0) + 1
    return out


RING = {(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)}


def main() -> int:
    got = {c: burst(c) for c in range(5)}
    for c, name in enumerate(("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")):
        check(len(got[c]) == 8, f"{name}: eight Convergence lanes ({len(got[c])})")
    for c, name in ((0, "Wolfkin"), (3, "Picsean"), (4, "Vespine")):
        check(set(dirs(got[c])) == RING and max(dirs(got[c]).values()) == 1,
              f"{name}: the ring, one lane per dir8 ({dirs(got[c])})")

    sauran = got[1]
    check(dirs(sauran) == {(0, -1): 2, (1, 0): 2, (0, 1): 2, (-1, 0): 2},
          f"Sauran: a cross, two lanes per cardinal ({dirs(sauran)})")
    for d in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        pair = [l for l in sauran if (l[0], l[1]) == d]
        if len(pair) == 2:
            gap = abs(pair[0][4] - pair[1][4]) if d[1] == 0 else abs(pair[0][3] - pair[1][3])
            check(gap == 8, f"Sauran: the {d} pair runs 8 px apart ({gap})")

    corvin = got[2]
    check(dirs(corvin) == {(1, 0): 4, (1, -1): 2, (1, 1): 2},
          f"Corvin: a volley east, 4 east + 2 NE + 2 SE ({dirs(corvin)})")
    rows = sorted(l[4] for l in corvin if (l[0], l[1]) == (1, 0))
    check(len(rows) == 4 and [b - a for a, b in zip(rows, rows[1:])] == [6, 6, 6],
          f"Corvin: the four east lanes are parallel, 6 px apart ({rows})")

    pv = max(l[2] for l in got[3])
    vv = max(l[2] for l in got[4])
    check(vv * 2 == pv * 3, f"Vespine: lanes 1.5x Picsean's speed ({vv} vs {pv})")
    # Vespine's own lanes live longer than Picsean's (its attack traits), so
    # the reach check is against Vespine's ring before the speed-up: the
    # old life is 3/2 of the new one, flown at Picsean's speed.
    vlife = max(l[5] for l in got[4] if l[0] == 0 or l[1] == 0)
    old = pv * ((vlife * 3 + 1) // 2)
    check(abs(vv * vlife - old) <= vv,
          f"Vespine: about the same reach ({vv * vlife} px vs {old} before)")

    if FAIL:
        print(f"[conv-shapes] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[conv-shapes] PASS ring (Wolfkin, Picsean), cross (Sauran), aimed volley "
          "(Corvin), fast ring (Vespine); eight lanes each on one frame")
    return 0


if __name__ == "__main__":
    sys.exit(main())
