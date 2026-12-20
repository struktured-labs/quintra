#!/usr/bin/env python3
"""#1439: no two room hazards share floor.

Magma swells, spike wheels and thorn blooms are laid after the wall slots
(wall spikes, presses, shears, the pendulum, the pivot) and the Glare
Sentries. Their site tests used to read tiles only, and a press plate, the
floor under a shear's run and a pendulum's swing all read as plain floor:
lane6's 513-room sweep found a press plate inside a swell, a pendulum
swinging over a swell and a wheel's arms crossing a pendulum's swing.

Each room is built through the real door crossing (generated_room) and
every hazard's footprint is read back as an inclusive tile box, the tiles
it ever touches:

  wall spikes  two faces plus the 3-deep spike apron
  press        the 2x2 plate
  shears       the housing plus the blade's whole run (SHEAR_RUN 8)
  pendulum     the swing, 3 tiles either side of the pivot (8x8 box)
  pivot        the 4x4 section plus the tile ring round it
  sentry       the 2x2 dome
  magma        each swell's rectangle
  wheel        the 2x2 hub and its arms' reach, hx-3..hx+4
  thorns       the pod and its bloom's reach, px-reach..px+1+reach
  hole         a pit field's 2x2 cell
  sink         the Rift Sink's 2x2 seal

Fault lines crack plain floor only and claim nothing. Pits are tiles, and
every placer tests tiles, so they are left out. No two boxes may touch.

Default: the twelve rooms that overlapped on main (red before the fix) plus controls that
must keep their hazards. --full OUT.json sweeps lane6's 513 rooms (every
non-boss cell of stage indexes 2-8 under three seeds) and writes every
room's hazards; --compare BASE.json then says which rooms' hazards differ
from BASE (the fix may only move a hazard in a room that overlapped).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stage_archetypes import generated_room  # noqa: E402
from test_stage_events import addr, world_tile  # noqa: E402
from quintra_topology import dungeon_size  # noqa: E402

RQ = addr("_reach_queue")
TRAP = RQ + 642                      # trap_state_t (trap_hazards.h)
MAGMA = RQ + 608                     # MAGMA_SCRATCH_OFS (trap_magma.h)
MCOUNT = RQ + 667                    # MAGMA_COUNT_OFS
WHEEL_MARK, THORN_MARK = 0x80, 0x81
FACE_DX, FACE_DY = (1, 1, 0, 0), (0, 0, 1, 1)
IN_DX, IN_DY = (0, 0, 1, -1), (1, -1, 0, 0)
SHEAR_RUN = 8


def opt(name):
    try:
        return addr(name)
    except RuntimeError:
        return None


SENTRY_N = opt("_trap_sentry_count")
SINK = opt("_trap_sink")
HOLES = opt("_trap_holes")           # cell[4] state[4] timer[4] count

# lane6's sweep (#1439 table; stage is generated_room's 0-based index).
FULL_STAGES = range(2, 9)
FULL_SEEDS = (0xCAFE1234, 0x5EED1395, 0xB0A710AD)

# Every room the sweep found overlapping on main 1a38b271c (lane6's six,
# whose scan did not model thorn blooms, plus five blooms), a seventh from
# test_trap_pivot.py's seed, what overlapped there and the kinds each room
# holds with the fix. Where no clean site is left the late hazard is not
# laid (the Rift Sink, rolled after it, may take the room instead).
# #1421's 6x8 / 8x6 pivot walkway fits a pivot floor into two of them
# (stage 8 0xCAFE1234 cell 24, stage 7 0x5EED1395 cell 13), still with no
# overlap.
FOUND = {
    (2, 0x5EED1395, 8): ("press plate inside a swell", "magma,magma,press"),
    (8, 0xCAFE1234, 24): ("press plate inside a swell",
                          "magma,magma,pivot,press,press,press"),
    (5, 0x5EED1395, 8): ("press plate inside a swell", "magma,press,press,sentry"),
    (7, 0xCAFE1234, 3): ("pendulum swing over a swell",
                         "magma,pendulum,sentry,sentry"),
    (8, 0xCAFE1234, 18): ("pendulum swing over a swell",
                          "pendulum,sentry,sentry,sink"),
    (5, 0x5EED1395, 12): ("pendulum swing across a spike wheel",
                          "pendulum,sentry,sink"),
    (6, 0xB0A710AD, 13): ("press plate in a thorn bloom", "press,press,sentry,thorns"),
    (7, 0x5EED1395, 13): ("press plate in a thorn bloom",
                          "hole,pivot,press,press,press,sentry,thorns"),
    (7, 0xB0A710AD, 23): ("spike apron in a thorn bloom",
                          "hole,sentry,spikes,spikes,spikes,spikes,thorns"),
    (8, 0xCAFE1234, 2): ("spike apron in a thorn bloom", "fault,spikes,spikes,thorns"),
    (8, 0x5EED1395, 3): ("pendulum swing over a thorn bloom", "pendulum,thorns"),
    (8, 0x1378BEEF, 5): ("press plate under a spike wheel's arms",
                         "pivot,press,press,press,sentry,sink"),
}
# Controls: rooms that held a swell, a wheel or a bloom beside a wall slot
# or a sentry with no overlap. They must keep it (--compare checks the whole
# sweep's other rooms move nothing).
CONTROLS = [
    (4, 0xCAFE1234, 2),    # wall spikes and swells
    (2, 0x1374BEEF, 2),    # swells and a sentry
    (3, 0xCAFE1234, 11),   # wall spikes and a spike wheel
    (6, 0xCAFE1234, 11),   # pits, wall spikes, fault lines and thorns
]


def norm(b):
    x0, y0, x1, y1 = b
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def hazards(pb):
    """Every hazard in the room as (kind, inclusive tile box or None)."""
    m = pb.memory
    out = []
    for i in range(min(m[TRAP + 5], 4)):
        x, y, st = m[TRAP + 6 + i], m[TRAP + 10 + i], m[TRAP + 14 + i]
        kind, d = st & 0xB0, (st >> 2) & 3
        if kind == 0x00:
            out.append(("spikes", norm((x, y, x + FACE_DX[d] + IN_DX[d] * 3,
                                        y + FACE_DY[d] + IN_DY[d] * 3))))
        elif kind == 0x10:
            out.append(("press", (x, y, x + 1, y + 1)))
        elif kind == 0x20:
            out.append(("shears", norm((x, y,
                                        x + IN_DX[d] * (SHEAR_RUN + 1) + FACE_DX[d],
                                        y + IN_DY[d] * (SHEAR_RUN + 1) + FACE_DY[d]))))
        elif kind == 0x30:
            out.append(("pendulum", (x - 3, y - 3, x + 4, y + 4)))
        elif kind == 0x80:
            out.append(("pivot", (x - 1, y - 1, x + 4, y + 4)))
        elif kind == 0x90:
            out.append(("fault", None))   # cracks plain floor; claims nothing
        else:
            out.append((f"slot{kind:#x}", (x, y, x, y)))
    if SENTRY_N is not None:
        for i in range(min(m[SENTRY_N], 2)):
            x, y = m[RQ + 627 + i], m[RQ + 629 + i]
            out.append(("sentry", (x, y, x + 1, y + 1)))
    mc = m[MCOUNT]
    if mc == WHEEL_MARK:
        hx, hy = m[MAGMA], m[MAGMA + 1]
        out.append(("wheel", (hx - 3, hy - 3, hx + 4, hy + 4)))
    elif mc == THORN_MARK:
        px, py, reach = m[MAGMA], m[MAGMA + 1], m[MAGMA + 8]
        out.append(("thorns", (px - reach, py - reach, px + 1 + reach, py + 1 + reach)))
    elif 0 < mc <= 3:
        for k in range(mc):
            x, y, w, h = m[MAGMA + k], m[MAGMA + 3 + k], m[MAGMA + 6 + k], m[MAGMA + 9 + k]
            out.append(("magma", (x, y, x + w - 1, y + h - 1)))
    elif mc:
        out.append((f"mark{mc:#x}", None))
    if HOLES is not None:
        for k in range(min(m[HOLES + 12], 4)):
            c = m[HOLES + k]
            x, y = (c & 15) * 2, (c >> 4) * 2
            out.append(("hole", (x, y, x + 1, y + 1)))
    if SINK is not None and m[SINK]:
        sx, sy = m[SINK] - 1, m[SINK + 1]
        out.append(("sink", (sx, sy, sx + 1, sy + 1)))
    return out


def touches(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def overlaps(hz):
    return [(hz[i], hz[j]) for i in range(len(hz)) for j in range(i + 1, len(hz))
            if hz[i][1] and hz[j][1] and touches(hz[i][1], hz[j][1])]


def scan(room):
    stage, seed, cell = room
    got = {}

    def probe(pb, _tiles):
        got["hz"] = hazards(pb)
        w = pb.memory[addr("_room_world_width")] >> 3
        h = pb.memory[addr("_room_world_height")] >> 3
        got["tiles"] = hashlib.sha1(bytes(
            world_tile(pb, x, y) for y in range(h) for x in range(w))).hexdigest()[:12]

    generated_room(stage, seed=seed, local_room=cell, probe=probe)
    # Through JSON, so a record compares equal to one read back from a file.
    return json.loads(json.dumps(dict(
        stage=stage, seed=hex(seed), cell=cell, hazards=got["hz"],
        tiles=got["tiles"], overlaps=overlaps(got["hz"]))))


def show(rec):
    tag = f"s{rec['stage']} {rec['seed']} c{rec['cell']}"
    kinds = ",".join(k for k, _ in rec["hazards"]) or "-"
    pairs = " ".join(f"{a[0]}{tuple(a[1])}x{b[0]}{tuple(b[1])}"
                     for a, b in rec["overlaps"])
    return f"{tag} {kinds} overlaps={len(rec['overlaps'])} {pairs}".rstrip()


def fixtures():
    failed = []
    for room in list(FOUND) + CONTROLS:
        rec = scan(room)
        kinds = ",".join(sorted(k for k, _ in rec["hazards"]))
        bad = []
        if rec["overlaps"]:
            bad.append("overlap")
        if room in FOUND:
            # The overlap check alone would pass a fix that dropped every
            # late hazard: each room holds the kinds it should.
            if kinds != FOUND[room][1]:
                bad.append(f"kinds {kinds}, want {FOUND[room][1]}")
        elif not {"magma", "wheel", "thorns"} & set(kinds.split(",")):
            bad.append("lost its floor hazard")
        print(f"[hazard-overlap] {'FAIL' if bad else 'ok  '} {show(rec)}"
              + (f" <- {bad}" if bad else ""), flush=True)
        if bad:
            failed.append((room, bad))
    assert not failed, failed
    print(f"[hazard-overlap] PASS {len(FOUND)} overlap rooms and "
          f"{len(CONTROLS)} controls: no two hazards share a tile", flush=True)


def full(out):
    records = []
    for stage in FULL_STAGES:
        for seed in FULL_SEEDS:
            for cell in range(dungeon_size(stage) - 1):   # the last is the boss
                rec = scan((stage, seed, cell))
                records.append(rec)
                print(f"[hazard-overlap] {show(rec)}", flush=True)
                out.write_text(json.dumps(records, indent=1))
    n = sum(1 for r in records if r["overlaps"])
    print(f"[hazard-overlap] full: {len(records)} rooms, {n} with an overlap",
          flush=True)
    return records


def compare(records, base_path):
    base = {(r["stage"], r["seed"], r["cell"]): r
            for r in json.loads(Path(base_path).read_text())}
    moved, unexplained = [], []
    for r in records:
        key = (r["stage"], r["seed"], r["cell"])
        b = base.get(key)
        if b is None or (b["hazards"] == r["hazards"]
                         and b.get("tiles", r["tiles"]) == r["tiles"]):
            continue
        moved.append(key)
        if not b.get("overlaps"):
            unexplained.append(key)
        print(f"[hazard-overlap] moved {key}: was {b['hazards']} tiles "
              f"{b.get('tiles')} now {r['hazards']} tiles {r['tiles']}", flush=True)
    print(f"[hazard-overlap] compare: {len(moved)} rooms' hazards or tiles moved, "
          f"{len(unexplained)} of them had no overlap in the base", flush=True)
    return unexplained


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", type=Path, help="sweep all 513 rooms; write JSON here")
    ap.add_argument("--compare", type=Path,
                    help="with --full: a base sweep's JSON; only its overlap "
                         "rooms may differ")
    a = ap.parse_args()
    if not a.full:
        fixtures()
        return
    a.full.parent.mkdir(parents=True, exist_ok=True)
    records = full(a.full)
    unexplained = compare(records, a.compare) if a.compare else []
    n = sum(1 for r in records if r["overlaps"])
    assert n == 0, f"{n} rooms with an overlap"
    assert not unexplained, ("hazards moved in rooms with no overlap", unexplained)
    print(f"[hazard-overlap] PASS full sweep: {len(records)} rooms, 0 overlaps",
          flush=True)


if __name__ == "__main__":
    main()
