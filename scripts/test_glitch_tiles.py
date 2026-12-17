#!/usr/bin/env python3
"""#1299: corrupted decoy plates in Rune Sequence courts.

From stage 3 an unsolved Rune Sequence court may carry one to three decoy
note plates (src/game/glitch_tiles.c). Each looks like a real plate but
stutters every 32 frames; stepping on one inflicts a status (mostly
Confusion) and discharges it to floor. Contracts:

1. Gating (mirror): glitch_prepare's roll, mirrored here, never decorates
   stages 1-2, about 1 in 4 courts at stage 3, more often later; never more
   decoys than the stage cap (1 / 2 / 3); ~70% of decoys are Confusion.
2. Parity (live): real rune courts at stages 1-9 decorate exactly when the
   mirror says so, every decoy is an idle note plate on the cart's tilemap,
   and stages 1-2 never carry one.
3. Solvability (live): with every decoy forbidden to the feet, the
   champion's body still reaches every plate and every position it could
   reach before (only the decoy cells themselves are lost).
4. Status (live): feet on a decoy applies its mirrored status, discharges it
   to floor, and neither lights a plate nor costs a heart. The decoy's VRAM
   tile stutters to a neighbouring pitch and back while untouched.
"""
from __future__ import annotations

import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import (  # noqa: E402
    STAGE_START, dungeon_size, mission_graph, puzzle_slot_kind, room_seed,
)
from test_stage_archetypes import generated_room  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
DEBUG = bool(os.environ.get("GLITCH_DEBUG"))

PUZZLE_RUNE_SEQUENCE = 2
QSTATUS_SLOW, QSTATUS_BLIND, QSTATUS_CONFUSION, QSTATUS_SEAL = 3, 5, 6, 15
# #1294: one natural immunity per hero (status_class_immune_kind).
IMMUNE = {0: QSTATUS_BLIND, 1: 2, 2: QSTATUS_CONFUSION, 3: QSTATUS_SLOW, 4: 1}
BGT_FLOOR = 1
PLAIN_FLOOR = {1, 19, 20}   # BGT_FLOOR, FLOOR2, FLOOR3
RUNE_IDLE = range(111, 116)
STUTTER = {0: 1, 1: 0, 2: 1, 3: 4, 4: 3}


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(name)
    return int(m.group(1), 16)


RS, PL, EN, TM = map(addr, ("_run_state", "_player", "_entities", "_room_tilemap"))
KIND, LOCKED = addr("_room_puzzle_kind"), addr("_room_puzzle_locked")
PHRASE = addr("_room_row_phrase")
RUNE_N, RUNE_X, RUNE_Y = map(addr, ("_room_rune_count", "_room_rune_x", "_room_rune_y"))
LIT = addr("_room_rune_lit_mask")
STATUS_KIND = addr("_player_status_kind")
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")


# ---- mirror of glitch_tiles.c --------------------------------------------
def xs8(r):
    r ^= (r << 7) & 0xFF
    r ^= r >> 5
    r ^= (r << 3) & 0xFF
    return r


def chance(bb):
    if bb < 2:
        return 0
    return 64 + (min(bb, 8) - 2) * 11


def mixes(seed):
    """The two bytes puzzle.c folds from the room seed."""
    b = seed.to_bytes(4, "little")
    return b[0] ^ b[2], b[1] ^ b[3]


def plan(bb, seed):
    """(decorated, wanted count, seed byte) for a court; positions need tiles."""
    mix_a, mix_b = mixes(seed)
    r = (mix_a ^ 0x5A) or 0x5A
    gseed = r
    if mix_b >= chance(bb):
        return False, 0, gseed
    cap = 1 if bb < 4 else 2 if bb < 6 else 3
    r = xs8(r)
    want = 1 + (r & 3)
    while want > cap:
        want -= cap
    return True, want, gseed


def kind(gseed, i):
    r = xs8((gseed ^ ((i * 0x9D) & 0xFF)) | 1)
    return (QSTATUS_CONFUSION if r < 179 else QSTATUS_SLOW if r < 205
            else QSTATUS_BLIND if r < 230 else QSTATUS_SEAL)


def mirror_contract():
    for bb in (0, 1):
        assert all(not plan(bb, s * 0x9E3779B1 & 0xFFFFFFFF)[0] for s in range(4096)), (
            f"stage {bb + 1} must never carry corrupted plates")
    rates, kinds = [], Counter()
    for bb in range(2, 10):
        hits = 0
        for s in range(4096):
            seed = (s * 0x9E3779B1 + bb * 0x01000193) & 0xFFFFFFFF
            ok, want, gseed = plan(bb, seed)
            if ok:
                hits += 1
                cap = 1 if bb < 4 else 2 if bb < 6 else 3
                assert 1 <= want <= cap, (bb, want)
                for i in range(want):
                    kinds[kind(gseed, i)] += 1
        rates.append(hits / 4096)
    assert 0.20 <= rates[0] <= 0.30, f"stage 3 should be ~1 in 4, got {rates[0]:.2f}"
    assert all(b >= a - 0.02 for a, b in zip(rates, rates[1:])), rates
    assert rates[-1] >= 0.45, f"late stages should corrupt more often: {rates}"
    total = sum(kinds.values())
    conf = kinds[QSTATUS_CONFUSION] / total
    assert 0.62 <= conf <= 0.78, f"Confusion share {conf:.2f}, want ~0.70"
    assert kinds[QSTATUS_SLOW] and kinds[QSTATUS_BLIND] and kinds[QSTATUS_SEAL]
    print(f"[glitch] mirror: rates by stage 3-10 {[round(r, 2) for r in rates]}, "
          f"Confusion {conf:.2f} of {total} decoys")


# ---- live rooms ----------------------------------------------------------
def rune_rooms(run_seed, stage):
    """Rune Sequence cells (trial/waystone) of this seed's stage dungeon."""
    graph = mission_graph(dungeon_size(stage), run_seed, stage)
    out = []
    for slot, role in ((0, "trial"), (1, "waystone")):
        if puzzle_slot_kind(run_seed, stage, slot) == PUZZLE_RUNE_SEQUENCE:
            out.append(graph[role])
    return out


def cart_seed(pb):
    run_seed = int.from_bytes(bytes(pb.memory[RS + 2 + i] for i in range(4)), "little")
    return room_seed(run_seed, pb.memory[RS], pb.memory[RS + 1])


def decoys(pb):
    live = pb.memory[PHRASE + 3]
    out = []
    for i in range(3):
        if live & (1 << i):
            c = pb.memory[PHRASE + i]
            out.append((i, 2 + (c & 15), 3 + (c >> 4)))
    return out


WALKABLE = {1, 3, 7, 19, 20, 23, 26, 27, 31, 33, 34, *range(9, 19), *range(111, 122)}


def reach(tiles, start, forbidden=frozenset()):
    """Body positions (feet tile) reachable by the 2x2 body (test_puzzles)."""
    def ok(x, y):
        return (1 <= x <= 19 and 1 <= y <= 16 and (x, y) not in forbidden
                and all(tiles[ty * 20 + tx] in WALKABLE
                        for tx, ty in ((x - 1, y - 1), (x, y - 1), (x - 1, y), (x, y))))
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for c in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
            if c not in seen and ok(*c):
                seen.add(c)
                todo.append(c)
    return seen


def feet_tile(pb):
    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    return (px + 8) >> 3, (py + 12) >> 3


def put16(pb, a, v):
    pb.memory[a] = v & 0xFF
    pb.memory[a + 1] = (v >> 8) & 0xFF


def vram_tile(pb, x, y):
    mx = (pb.memory[ORIGIN_X] + x) & 31
    my = (pb.memory[ORIGIN_Y] + y) & 31
    return pb.memory[0, 0x9800 + my * 32 + mx]


def clear_hostiles(pb):
    for i in range(32):
        ep = EN + i * 28
        if pb.memory[ep] == 2:
            pb.memory[ep] = pb.memory[ep + 1] = 0


def live_room(stage, run_seed, cell, probe_status=False):
    pb = generated_room(stage, seed=run_seed, local_room=cell, keep_running=True)
    try:
        assert pb.memory[RS + 1] == STAGE_START[stage] + cell
        assert pb.memory[KIND] == PUZZLE_RUNE_SEQUENCE and pb.memory[LOCKED] == 1, (
            f"stage {stage + 1} cell {cell}: kind {pb.memory[KIND]} locked {pb.memory[LOCKED]}")
        bb = pb.memory[RS + 11]
        ok, want, gseed = plan(bb, cart_seed(pb))
        got = decoys(pb)
        tiles = [pb.memory[TM + i] for i in range(20 * 17)]
        label = f"stage {stage + 1} seed {run_seed:#010x} cell {cell}"
        if DEBUG:
            print(label, "bb", bb, "plan", ok, want, "decoys", got)
        if not ok:
            assert not got, f"{label}: decorated but the mirror says no: {got}"
            return 0
        assert pb.memory[PHRASE + 4] == gseed, f"{label}: seed byte differs"
        # A court can fit fewer than wanted (site rule); never more.
        assert 1 <= len(got) <= want, f"{label}: {len(got)} decoys, plan {want}"
        plates = [(pb.memory[RUNE_X + i], pb.memory[RUNE_Y + i])
                  for i in range(pb.memory[RUNE_N])]
        for _, x, y in got:
            assert tiles[y * 20 + x] in RUNE_IDLE, f"{label}: decoy ({x},{y}) not a plate tile"
            assert (x, y) not in plates
            # The placement rule that makes a ring around every decoy: its
            # whole body window (5 wide, 6 tall) is plain floor on the final
            # tilemap, it is off every plate apron, and decoys keep apart.
            window = [tiles[wy * 20 + wx] for wy in range(y - 3, y + 3)
                      for wx in range(x - 2, x + 3) if (wx, wy) != (x, y)]
            assert all(v in PLAIN_FLOOR for v in window), (
                f"{label}: decoy ({x},{y}) window is not open floor: {window}")
            assert all(max(abs(x - px), abs(y - py)) >= 2 for px, py in plates)
            assert all(max(abs(x - ox), abs(y - oy)) >= 3
                       for _, ox, oy in got if (ox, oy) != (x, y))
        # Solvability: forbid the decoy feet cells; everything else that was
        # reachable must still be, including every plate.
        # Wide courts start the hero in the streamed extension, so walk
        # from the first plate: the phrase needs every plate from every other.
        start = plates[0]
        cells = frozenset((x, y) for _, x, y in got)
        before = reach(tiles, start)
        after = reach(tiles, start, cells)
        for p in plates:
            assert p in before, f"{label}: plate {p} unreachable even without decoys"
            assert p in after, f"{label}: plate {p} needs a decoy step"
        lost = before - after - cells
        assert not lost, f"{label}: decoys cut off {sorted(lost)[:6]}"
        if probe_status:
            status_probe(pb, label, got, gseed)
        return len(got)
    finally:
        pb.stop(save=False)


PROBED = set()


def status_probe(pb, label, got, gseed):
    clear_hostiles(pb)
    i, x, y = got[0]
    pitch = pb.memory[TM + y * 20 + x] - 111
    # Stutter: the VRAM tile flips to the neighbouring pitch and back.
    seen = set()
    for _ in range(70):
        pb.tick()
        seen.add(vram_tile(pb, x, y))
    want = {111 + pitch, 111 + STUTTER[pitch]}
    assert seen == want, f"{label}: decoy VRAM tiles {sorted(seen)}, want {sorted(want)}"
    hp, lit = pb.memory[PL + 2], pb.memory[LIT]
    k = kind(gseed, i)
    hero = pb.memory[PL]
    # #1294: Corvin is immune to Confusion. Take one Confusion decoy as Corvin.
    corvin = k == QSTATUS_CONFUSION and "corvin" not in PROBED
    if corvin:
        pb.memory[PL] = 2
    want_status = 0 if IMMUNE[pb.memory[PL]] == k else k
    pb.memory[STATUS_KIND] = 0
    put16(pb, PL + 9, x * 8 - 8)
    put16(pb, PL + 11, y * 8 - 12)
    for _ in range(6):
        pb.tick()
    assert pb.memory[STATUS_KIND] == want_status, (
        f"{label}: status {pb.memory[STATUS_KIND]}, want {want_status} "
        f"(decoy {k}, hero class {pb.memory[PL]})")
    pb.memory[PL] = hero
    if corvin:
        PROBED.add("corvin")
    elif want_status:
        PROBED.add(k)
    assert pb.memory[TM + y * 20 + x] == BGT_FLOOR, f"{label}: decoy did not discharge"
    assert not pb.memory[PHRASE + 3] & (1 << i)
    assert pb.memory[PL + 2] == hp, f"{label}: a decoy cost a heart"
    assert pb.memory[LIT] == lit, f"{label}: a decoy lit a plate"
    assert vram_tile(pb, x, y) == BGT_FLOOR
    print(f"[glitch] {label}: decoy ({x},{y}) status {k} -> "
          f"{'immune' if not want_status else 'applied'}"
          f"{' (as Corvin)' if corvin else ''}, discharged")


def pick(stages, early, limit=1):
    """(stage, run seed, cell) of rune courts the mirror decorates.

    With early=True (stages 1-2) pick courts whose roll WOULD decorate at
    stage 3, so a clean court proves the gate rather than a lucky roll."""
    out = []
    for stage in stages:
        found = 0
        for n in range(4000):
            run_seed = (0x1299ABCD + n * 0x9E3779B1) & 0xFFFFFFFF
            for cell in rune_rooms(run_seed, stage):
                seed = room_seed(run_seed, stage, STAGE_START[stage] + cell)
                if plan(2 if early else stage, seed)[0]:
                    out.append((stage, run_seed, cell))
                    found += 1
                    break
            if found >= limit:
                break
        assert found, f"no rune court found for stage {stage + 1}"
    return out


def main():
    mirror_contract()
    # Stages 1-2: courts whose roll WOULD pass from stage 3 still stay clean.
    for stage, run_seed, cell in pick((0, 1), True):
        assert live_room(stage, run_seed, cell) == 0
        print(f"[glitch] stage {stage + 1} rune court {run_seed:#010x}/{cell}: clean")
    total = 0
    for stage, run_seed, cell in pick(range(2, 9), False, 3):
        n = live_room(stage, run_seed, cell, probe_status=True)
        total += n
        print(f"[glitch] stage {stage + 1} rune court {run_seed:#010x}/{cell}: {n} decoys, solvable")
    assert total >= 7, f"too few decoys placed live ({total})"
    assert {"corvin", QSTATUS_CONFUSION} <= PROBED and len(PROBED) >= 3, (
        f"live probes should cover Corvin's immunity, an applied Confusion "
        f"and another status: {PROBED}")
    print("[glitch] PASS: gated from stage 3, solvable around every decoy, "
          "status applied and discharged")


if __name__ == "__main__":
    main()
