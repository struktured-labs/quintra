#!/usr/bin/env python3
"""#1346: corrupted decoy plates in the Aether Lattice (Phase Switch) row.

#1299 put decoy note plates in Rune Sequence courts (test_glitch_tiles.py).
The deep switch's call-and-response row now gets them too, at most two,
stored in the rune arrays' spare slot 4 (glitch_tiles.h). Contracts:

1. Gating (mirror): glitch_lattice_prepare's roll, mirrored here, never
   decorates stages 1-2, about 1 in 4 rows at stage 3 rising later, at most
   1 decoy at stages 3-4 and 2 from stage 5; ~70% Confusion.
2. Parity (live): deep-switch rows at stages 1-9 decorate exactly when the
   mirror says so, each decoy is an idle note tile of a row pitch, and its
   status field matches the mirror.
3. Solvability (live): with every decoy forbidden to the feet, the body
   still reaches all four row plates and loses nothing but the decoy cells.
4. Status (live): a decoy stutters in VRAM; feet on it apply its status
   (#1294 immunities respected), discharge it to floor, and leave the
   phrase progress, the lit mask and the hearts alone.
5. Remote switch (live): once the phrase is earned, a lightning shot on a
   decoy must not zap the gate; the same shot on a real plate does.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_glitch_tiles as g  # noqa: E402
from quintra_topology import (  # noqa: E402
    STAGE_START, dungeon_size, mission_graph, room_seed,
)
from test_stage_archetypes import generated_room  # noqa: E402

PUZZLE_PHASE_SWITCH = 3
addr = g.addr
RS, PL, EN, TM = g.RS, g.PL, g.EN, g.TM
KIND, LIT = g.KIND, g.LIT
RUNE_N, RUNE_X, RUNE_Y = g.RUNE_N, g.RUNE_X, g.RUNE_Y
RUNE_PITCH = addr("_room_rune_pitch")
PHRASE, ROW_LEN = addr("_room_row_phrase"), addr("_room_row_len")
PROGRESS, ECHO = addr("_room_row_progress"), addr("_room_echo_mode")
PHASE_BIT = addr("_room_puzzle_phase_bit")
DUNGEON_PHASE = RS + 28
KINDS = (g.QSTATUS_CONFUSION, g.QSTATUS_SLOW, g.QSTATUS_BLIND, g.QSTATUS_SEAL)
ROW_IDLE = range(111, 115)          # the row's four pitches


# ---- mirror of glitch_tiles.c (lat = 1) ------------------------------------
def row_mix(seed):
    """prepare_phase_switch's fold, handed to rune_row_prepare."""
    return (seed ^ (seed >> 8) ^ (seed >> 16) ^ (seed >> 21)) & 0xFF


def kind_index(gseed, i):
    r = g.xs8((gseed ^ ((i * 0x9D) & 0xFF)) | 1)
    return 0 if r < 179 else 1 if r < 205 else 2 if r < 230 else 3


def cap(bb):
    return min(1 if bb < 4 else 2 if bb < 6 else 3, 2)


def plan(bb, seed):
    """(decorated, wanted count, status-index seed) for a row."""
    mix = row_mix(seed)
    a = (mix * 0x6D + 0xA5) & 0xFF
    b = (g.xs8(a | 1) * 0x3B + mix) & 0xFF
    r = (a ^ 0x5A) or 0x5A
    gseed = r
    if b >= g.chance(bb):
        return False, 0, gseed
    r = g.xs8(r)
    want = 1 + (r & 3)
    while want > cap(bb):
        want -= cap(bb)
    return True, want, gseed


def mirror_contract():
    for bb in (0, 1):
        assert all(not plan(bb, s * 0x9E3779B1 & 0xFFFFFFFF)[0] for s in range(4096)), (
            f"stage {bb + 1} must never carry Lattice decoys")
    rates, kinds = [], Counter()
    for bb in range(2, 10):
        hits = 0
        for s in range(4096):
            seed = (s * 0x9E3779B1 + bb * 0x01000193) & 0xFFFFFFFF
            ok, want, gseed = plan(bb, seed)
            if ok:
                hits += 1
                assert 1 <= want <= cap(bb) <= 2, (bb, want)
                for i in range(want):
                    kinds[KINDS[kind_index(gseed, i)]] += 1
        rates.append(hits / 4096)
    assert 0.18 <= rates[0] <= 0.32, f"stage 3 should be ~1 in 4, got {rates[0]:.2f}"
    assert rates[-1] >= 0.40, f"late stages should corrupt more often: {rates}"
    total = sum(kinds.values())
    conf = kinds[g.QSTATUS_CONFUSION] / total
    assert 0.62 <= conf <= 0.78, f"Confusion share {conf:.2f}, want ~0.70"
    assert kinds[g.QSTATUS_SLOW] and kinds[g.QSTATUS_BLIND] and kinds[g.QSTATUS_SEAL]
    print(f"[lattice-glitch] mirror: rates by stage 3-10 {[round(r, 2) for r in rates]}, "
          f"Confusion {conf:.2f} of {total} decoys")


# ---- live rooms -------------------------------------------------------------
def switch_cell(run_seed, stage):
    return mission_graph(dungeon_size(stage), run_seed, stage).get("deep_switch")


def decoys(pb):
    meta = pb.memory[RUNE_PITCH + 4]
    out = []
    for i, base in enumerate((RUNE_X, RUNE_Y)):
        if meta & (1 << i):
            c = pb.memory[base + 4]
            out.append((i, 2 + (c & 15), 3 + (c >> 4), (meta >> (2 + 2 * i)) & 3))
    return out


def plates(pb):
    return [(pb.memory[RUNE_X + i], pb.memory[RUNE_Y + i]) for i in range(4)]


def feet_on(pb, x, y):
    g.put16(pb, PL + 9, x * 8 - 8)
    g.put16(pb, PL + 11, y * 8 - 12)


def wait_echo_idle(pb, limit=900):
    for _ in range(limit):
        if pb.memory[ECHO] == 0:
            return
        pb.tick()
    raise AssertionError("the row echo never went idle")


def zap(pb, x, y):
    """Fire a lightning shot at tile (x, y) (test_puzzles' zap_plate)."""
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    pb.tick(4)
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    e = EN
    pb.memory[e] = 1
    pb.memory[e + 1] = 0x13
    g.put16(pb, e + 3, x * 8)
    g.put16(pb, e + 7, y * 8)
    pb.memory[e + 10] = pb.memory[e + 11] = 0
    pb.memory[e + 12] = 28
    pb.memory[e + 14] = 2
    pb.memory[e + 16] = 30
    pb.memory[e + 18] = 4          # lightning
    pb.memory[e + 19] = 0
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 2
    for _ in range(16):
        pb.tick()


def live_room(stage, run_seed, cell, probe=None):
    pb = generated_room(stage, seed=run_seed, local_room=cell, keep_running=True)
    try:
        label = f"stage {stage + 1} seed {run_seed:#010x} cell {cell}"
        if pb.memory[RS + 1] != STAGE_START[stage] + cell:
            # The harness walk did not land in this graph cell; try another.
            print(f"[lattice-glitch] {label}: harness could not enter, skipped")
            return None
        assert pb.memory[KIND] == PUZZLE_PHASE_SWITCH, f"{label}: kind {pb.memory[KIND]}"
        assert pb.memory[RUNE_N] == 4
        bit = pb.memory[PHASE_BIT]
        assert not pb.memory[DUNGEON_PHASE] & bit, f"{label}: row already solved"
        bb = pb.memory[RS + 11]
        ok, want, gseed = plan(bb, g.cart_seed(pb))
        got = decoys(pb)
        tiles = [pb.memory[TM + i] for i in range(20 * 17)]
        if g.DEBUG:
            print(label, "bb", bb, "plan", ok, want, "decoys", got)
        if not ok:
            assert not got, f"{label}: decorated but the mirror says no: {got}"
            return 0
        # A row may fit fewer than wanted, even none, when clutter leaves no
        # ring site (~1 in 20 decorated rows); never more.
        assert len(got) <= want, f"{label}: {len(got)} decoys, plan {want}"
        if not got:
            print(f"[lattice-glitch] {label}: plan {want}, no ring site fits")
            return 0
        row = plates(pb)
        for i, x, y, k in got:
            assert k == kind_index(gseed, i), f"{label}: decoy {i} status {k}"
            assert tiles[y * 20 + x] in ROW_IDLE, f"{label}: decoy ({x},{y}) tile {tiles[y * 20 + x]}"
            assert (x, y) not in row
            window = [tiles[wy * 20 + wx] for wy in range(y - 3, y + 3)
                      for wx in range(x - 2, x + 3) if (wx, wy) != (x, y)]
            assert all(v in g.PLAIN_FLOOR for v in window), (
                f"{label}: decoy ({x},{y}) window is not open floor: {window}")
            assert all(max(abs(x - px), abs(y - py)) >= 2 for px, py in row)
            assert all(max(abs(x - ox), abs(y - oy)) >= 3
                       for _, ox, oy, _ in got if (ox, oy) != (x, y))
        cells = frozenset((x, y) for _, x, y, _ in got)
        before = g.reach(tiles, row[0])
        after = g.reach(tiles, row[0], cells)
        for p in row:
            assert p in before, f"{label}: plate {p} unreachable even without decoys"
            assert p in after, f"{label}: plate {p} needs a decoy step"
        lost = before - after - cells
        assert not lost, f"{label}: decoys cut off {sorted(lost)[:6]}"
        if probe == "status":
            status_probe(pb, label, got)
        elif probe == "zap":
            zap_probe(pb, label, got, row, bit)
        return len(got)
    finally:
        pb.stop(save=False)


PROBED = set()


def status_probe(pb, label, got):
    g.clear_hostiles(pb)
    i, x, y, k = got[0]
    pitch = pb.memory[TM + y * 20 + x] - 111
    seen = set()
    for _ in range(70):
        pb.tick()
        seen.add(g.vram_tile(pb, x, y))
    want = {111 + pitch, 111 + g.STUTTER[pitch]}
    assert seen == want, f"{label}: decoy VRAM tiles {sorted(seen)}, want {sorted(want)}"
    status = KINDS[k]
    hp, lit, progress = pb.memory[PL + 2], pb.memory[LIT], pb.memory[PROGRESS]
    hero = pb.memory[PL]
    corvin = status == g.QSTATUS_CONFUSION and "corvin" not in PROBED
    if corvin:
        pb.memory[PL] = 2
    want_status = 0 if g.IMMUNE[pb.memory[PL]] == status else status
    pb.memory[g.STATUS_KIND] = 0
    feet_on(pb, x, y)
    for _ in range(6):
        pb.tick()
    assert pb.memory[g.STATUS_KIND] == want_status, (
        f"{label}: status {pb.memory[g.STATUS_KIND]}, want {want_status} "
        f"(decoy {status}, hero class {pb.memory[PL]})")
    pb.memory[PL] = hero
    PROBED.add("corvin" if corvin else status if want_status else "immune")
    assert pb.memory[TM + y * 20 + x] == g.BGT_FLOOR, f"{label}: decoy did not discharge"
    assert not pb.memory[RUNE_PITCH + 4] & (1 << i)
    assert g.vram_tile(pb, x, y) == g.BGT_FLOOR
    assert pb.memory[PL + 2] == hp, f"{label}: a decoy cost a heart"
    assert pb.memory[LIT] == lit, f"{label}: a decoy lit a plate"
    assert pb.memory[PROGRESS] == progress, f"{label}: a decoy moved the phrase"
    print(f"[lattice-glitch] {label}: decoy ({x},{y}) status {status} -> "
          f"{'immune' if not want_status else 'applied'}"
          f"{' (as Corvin)' if corvin else ''}, discharged")


def zap_probe(pb, label, got, row, bit):
    """Earn the phrase on foot, then zap a decoy (no effect) and a plate."""
    g.clear_hostiles(pb)
    _, dx, dy, _ = got[0]
    home = g.feet_tile(pb)
    wait_echo_idle(pb)
    for step in range(pb.memory[ROW_LEN]):
        g.clear_hostiles(pb)
        pb.memory[PL + 2] = 14
        x, y = row[pb.memory[PHRASE + step]]
        feet_on(pb, x, y)
        for _ in range(10):
            pb.tick()
        feet_on(pb, *home)
        for _ in range(30):
            pb.tick()
        wait_echo_idle(pb)
    assert pb.memory[DUNGEON_PHASE] & bit, f"{label}: walking the phrase did not solve the row"
    assert decoys(pb) and decoys(pb)[0][1:3] == (dx, dy), f"{label}: the decoy was touched"
    zap(pb, dx, dy)
    assert pb.memory[DUNGEON_PHASE] & bit, (
        f"{label}: lightning on decoy ({dx},{dy}) zapped the remote gate")
    zap(pb, *row[0])
    assert not pb.memory[DUNGEON_PHASE] & bit, (
        f"{label}: control: lightning on plate {row[0]} did not zap the gate")
    print(f"[lattice-glitch] {label}: lightning on decoy ({dx},{dy}) ignored; "
          f"on plate {row[0]} it closes the gate")


def candidates(stage, early):
    """(run seed, cell) of deep-switch rows the mirror decorates (early:
    rows whose roll WOULD decorate at stage 3), in a fixed order."""
    for n in range(4000):
        run_seed = (0x1346ABCD + n * 0x9E3779B1) & 0xFFFFFFFF
        cell = switch_cell(run_seed, stage)
        if cell is None:
            continue
        # biome_id stays 0 through a run (run_state_init.c).
        seed = room_seed(run_seed, 0, STAGE_START[stage] + cell)
        if plan(2 if early else stage, seed)[0]:
            yield run_seed, cell


def main():
    mirror_contract()
    for stage in (0, 1):
        for run_seed, cell in candidates(stage, True):
            n = live_room(stage, run_seed, cell)
            if n is None:
                continue
            assert n == 0
            print(f"[lattice-glitch] stage {stage + 1} row {run_seed:#010x}/{cell}: clean")
            break
    total, zapped, nofit = 0, False, 0
    for stage in range(2, 9):
        found = 0
        for tries, (run_seed, cell) in enumerate(candidates(stage, False)):
            assert tries < 12, f"stage {stage + 1}: too few decorated rows"
            probe = "zap" if not zapped and stage >= 4 else "status"
            n = live_room(stage, run_seed, cell, probe=probe)
            if n is None:
                continue
            if n == 0:
                nofit += 1
                continue
            zapped = zapped or probe == "zap"
            total += n
            found += 1
            print(f"[lattice-glitch] stage {stage + 1} row {run_seed:#010x}/{cell}: "
                  f"{n} decoys, solvable")
            if found >= 2:
                break
    # Cluttered biomes (Bloodmoon) leave some rows no ring site; the decoys
    # must still land in most decorated rows. 14 rows placed here.
    assert nofit * 2 < 14, f"{nofit} decorated rows fit no decoy"
    assert total >= 18, f"too few decoys placed live ({total})"
    assert zapped, "no row ran the lightning probe"
    assert "corvin" in PROBED and g.QSTATUS_CONFUSION in PROBED and len(PROBED) >= 3, (
        f"live probes should cover Corvin's immunity, an applied Confusion and "
        f"another outcome: {PROBED}")
    print(f"[lattice-glitch] PASS: gated from stage 3, {total} decoys over 14 rows "
          f"({nofit} rows fit none), solvable around every decoy, status applied "
          f"and discharged, decoys are not remote switches")


if __name__ == "__main__":
    main()
