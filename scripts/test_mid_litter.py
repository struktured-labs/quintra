#!/usr/bin/env python3
"""Mid-sized litter (docs/superpowers/specs/2026-12-14-mid-sized-litter.md).

Generates the same six ordinary rooms per stage that the audit sampled and
checks, against the pre-litter census pinned below (main 9b5b9cb):

  * stages 1-3 roll exactly the same bodies (no litter there);
  * stages 4-9 keep every room's head count (no RNG drift, no extra spawn),
    only ever trade small bodies for that stage's litter species, never hold
    fewer mid-sized bodies than before, and land on the pinned totals;
  * every 16x16 body is drawn, and no scanline carries more than 10 sprites;
  * the Bomber death burst carries damage + 1 + min(stage, 8) / 2 per spark.

When an unrelated pool change reshuffles these seeds, rerun with
MID_LITTER_REBASELINE=1 on the commit before the change and paste the lists.

  uv run --with "pyboy==2.7.0" --with pillow python scripts/test_mid_litter.py
"""
import collections
import json
import os
import sys

import test_stage_archetypes as A
from quintra_new_monsters import boot, spawn_arena, poke_enemy, slot
from test_will_max import addr, put16

BIG = {1, 4, 6, 8, 14, 33, 34, 35, 36, 37, 38, 39, 41, 45, 46, 47, 48, 49, 50}
ORC, BOMBER, WARLOCK = 4, 6, 8
QUOTA = (0, 0, 0, 1, 1, 2, 1, 2, 2)
LITTER = {3: {WARLOCK, ORC}, 4: {ORC, WARLOCK}, 5: {WARLOCK, ORC},
          6: {WARLOCK, BOMBER}, 7: {ORC, BOMBER}, 8: {WARLOCK, BOMBER}}
SEEDS = 6
RS_BOSSES = 11

# Sorted enemy ids per sampled room before the litter pass.
BASELINE = {
    0: [[0, 0, 0, 0, 0, 0, 30], [0, 0, 0, 0, 2, 9, 9, 12, 12], [0, 0, 0, 0, 2, 9, 9, 9, 12, 12, 12, 13, 30, 33], [13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13], [0, 0, 0, 0], [0, 0, 2, 2, 9, 9, 9, 9, 12, 12, 12, 12, 12, 12, 13, 13, 13, 13]],
    1: [[4, 9, 12, 39], [4, 12, 12, 12, 12, 12, 12, 12], [0, 9, 9, 9, 9, 9, 9, 39], [4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 9], [2, 2, 2, 2, 4, 4, 9, 9, 9, 9, 12, 13, 13, 36, 36, 36], [4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 29]],
    2: [[4, 4, 4, 4, 4, 4, 6, 6, 6, 14, 15, 15, 15, 25, 39], [6, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11], [4, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11], [4, 4, 4, 6, 6, 6, 11, 11, 14, 14, 15, 40, 45], [4, 4, 4, 4, 6, 6, 6, 6, 6, 11, 14, 15, 25, 25, 45], [14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14]],
    3: [[0, 5, 5, 5, 5, 16, 16, 16, 16], [5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 36], [5, 5, 5, 5], [6, 6, 6, 6, 6, 6, 6, 6, 32], [10, 10, 10, 10, 10, 10, 10, 10], [5, 5, 5, 5, 5, 5, 5, 5]],
    4: [[12, 12, 12, 12, 12, 12, 12, 12, 12, 26, 26, 26, 26, 26, 26, 26, 26, 26], [15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15], [6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6], [0, 17, 17, 17, 17, 17, 17, 17, 51], [12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 15], [5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 15]],
    5: [[11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 22, 51], [5, 5, 5, 5, 5, 7, 7, 11, 11, 11, 11, 19, 19, 22, 44], [5, 5, 5, 7, 7, 7, 11, 11, 19, 19, 19, 22, 22, 27, 44, 44, 44, 44], [11, 11, 11, 19], [5, 5, 5, 5, 5, 5, 5, 5, 22, 22, 22, 22, 22, 22, 22, 22, 51], [5, 5, 7, 7, 7, 7, 19, 19, 19, 19, 19, 22, 32, 37, 47]],
    6: [[7, 7, 7, 7, 24, 24, 24, 24], [4, 4, 4, 4, 18, 18, 20, 20, 20, 20, 21, 21, 21, 24, 24, 32, 49, 51], [7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7], [4, 4, 4, 4, 4, 4, 24, 24, 24, 24, 24, 24, 24, 51], [24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24], [18, 18, 18, 21]],
    7: [[23, 23, 23, 23, 23, 23, 23, 23, 23, 23, 23, 23, 23, 23], [7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 48], [7, 7, 7, 7, 7, 7, 23, 23, 23, 23, 23, 23, 23, 23, 51], [0, 7, 7, 7, 7, 7, 7, 7, 7], [7, 7, 7, 7, 8, 8, 8, 11, 11, 11, 11, 11, 20, 21, 23, 35], [7, 7, 7, 7, 7, 7, 7, 7, 11, 11, 11, 11, 11, 11, 11, 11]],
    8: [[11, 19, 21, 31, 32, 43, 50], [15, 19, 19, 19, 20, 32, 35, 51], [11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11], [31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31], [11, 11, 11, 15, 15, 15, 20, 20, 20, 21, 31, 44, 50, 50], [11, 11, 11, 51]],
}

# Mid-sized bodies over the same rooms with the litter pass (mixed rooms,
# command captains, small pair halves, and since Dec 22, 2026 a bruiser or
# two in broods and in pairs or packs that could not promote).
AFTER = {3: 10, 4: 20, 5: 8, 6: 14, 7: 12, 8: 8}

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def seed_for(stage, k):
    return (0x51D00000 + stage * 0x1111 + k * 0x9E37) & 0xFFFFFFFF


def room_bodies(pb):
    out = []
    for s in range(32):
        b = A.EN + s * 28
        if pb.memory[b] == 2 and pb.memory[b + 1] & 1:
            out.append((pb.memory[b + 17], pb.memory[b + 1]))
    return out


def sprites_per_line(pb):
    tall = 16 if pb.memory[0xFF40] & 0x04 else 8
    lines = [0] * 144
    for n in range(40):
        y = pb.memory[0xFE00 + n * 4] - 16
        x = pb.memory[0xFE00 + n * 4 + 1]
        if x == 0 or x >= 168:
            continue
        for ly in range(max(0, y), min(144, y + tall)):
            lines[ly] += 1
    return max(lines)


def census():
    seen = {}
    for stage in range(9):
        rooms = []
        for k in range(SEEDS):
            got = {}

            def probe(pb, _tiles):
                for _ in range(90):
                    pb.tick()
                got["bodies"] = room_bodies(pb)
                got["line"] = sprites_per_line(pb)
            A.generated_room(stage, seed_for(stage, k), probe=probe)
            rooms.append(got)
        seen[stage] = rooms
    return seen


def check_rooms(seen):
    for stage in range(9):
        before_all, after_all = 0, 0
        for k, got in enumerate(seen[stage]):
            ids = sorted(i for i, _f in got["bodies"])
            base = BASELINE[stage][k]
            tag = f"stage {stage + 1} room {k}"
            if QUOTA[stage] == 0:
                check(ids == base, f"{tag}: same bodies as before ({len(ids)})")
                continue
            check(len(ids) == len(base), f"{tag}: head count {len(ids)} kept")
            before = collections.Counter(base)
            after = collections.Counter(ids)
            gained = after - before
            check(set(gained) <= LITTER[stage],
                  f"{tag}: only litter species added {dict(gained)}")
            lost = before - after
            check(not (set(lost) & BIG), f"{tag}: no mid-sized body removed")
            mids_b = sum(1 for i in base if i in BIG)
            mids_a = sum(1 for i in ids if i in BIG)
            check(mids_a >= mids_b, f"{tag}: mid-sized {mids_b} -> {mids_a}")
            before_all += mids_b
            after_all += mids_a
            check(got["line"] <= 10, f"{tag}: at most 10 sprites a line "
                  f"({got['line']})")
        if QUOTA[stage]:
            check(after_all == AFTER[stage], f"stage {stage + 1}: mid-sized "
                  f"bodies {before_all} -> {after_all} over {SEEDS} rooms "
                  f"(expected {AFTER[stage]})")


def burst_damage(stage, elite=False):
    pb = boot(0)
    spawn_arena(pb)
    pb.memory[addr("_run_state") + RS_BOSSES] = stage
    e = poke_enemy(pb, BOMBER, 72, 64, hp=1, i=0, hitbox=0xDD, damage=2)
    if elite:
        pb.memory[e + 1] |= 0x20
        pb.memory[e + 26] = 3
    # A player shot on the Bomber's centre kills it this frame.
    s = slot(30)
    for n in range(28):
        pb.memory[s + n] = 0
    pb.memory[s] = 1
    pb.memory[s + 1] = 0x13
    put16(pb, s + 3, 72 + 6)
    put16(pb, s + 7, 64 + 6)
    pb.memory[s + 14] = 1
    pb.memory[s + 16] = 20
    pb.memory[s + 25] = 0x44
    pb.memory[s + 26] = 8
    sparks = []
    for _ in range(4):
        pb.tick()
        sparks = []
        for n in range(32):
            b = slot(n)
            if (pb.memory[b] == 1 and pb.memory[b + 1] & 1
                    and not pb.memory[b + 1] & 0x10):
                sparks.append(pb.memory[b + 26])
        if sparks:
            break
    pb.stop(save=False)
    return sparks


def check_burst():
    for stage in range(9):
        want = 2 + 1 + min(stage, 8) // 2
        got = burst_damage(stage)
        check(len(got) == 4 and set(got) == {want},
              f"Bomber burst stage {stage + 1}: 4 sparks of {want} ({got})")
    got = burst_damage(8, elite=True)
    check(set(got) == {3 + 1 + 4}, f"elite Bomber burst stage 9: 8 ({got})")


def main():
    if os.environ.get("MID_LITTER_REBASELINE"):
        seen = census()
        for stage in range(9):
            print(f"    {stage}: "
                  f"{[sorted(i for i, _ in r['bodies']) for r in seen[stage]]},")
        return 0
    check_burst()
    check_rooms(census())
    print(f"{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
