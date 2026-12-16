#!/usr/bin/env python3
"""Pivot floors place wherever their rule allows one (#1416).

trap_pivot_place used to try 128 strided sites out of a 22x22 grid and miss
most rooms' few valid sites: on seeds 0xCAFE1234/0x1378BEEF/0x0BADF00D,
stages 4-8, cells 2-17, it placed 2 pivots in 240 rooms. It now sweeps the
whole room once. For each fixture room this hooks trap_pivot_place's entry,
evaluates the placement rule in Python on the state it is called with (a copy
of pivot_site_ok plus the 8x8 floor box the sweep proves), and checks:

  every placing fixture  called with a free wall slot, at least one site
                         passes the rule, and the section lands on one of
                         them (the old search placed 2 of these 4);
  the no-site fixture    called, no site passes, nothing placed;
  the held-slot fixtures (#1420) a rolled pivot holds one wall slot back
                         from the spikes, shears and presses. Where they
                         wanted all four, the pivot still gets a slot and
                         places (it used to find all four full); where it
                         then finds no site, the retry hands the slot back
                         and the room ends with four slots, as before #1420;
  cost                   trap_pivot_place's inclusive cycles, in frames
                         (profile_calls.Profiler): the sweep keeps a room
                         with no site under NO_SITE_FRAMES (the 128 tries
                         took up to 10 VBL ticks), a placing room under
                         PLACE_FRAMES. Since #1420 the sentries, and a
                         top-up when the pivot finds no site, run after the
                         pivot, so a span to the next call would count them.
                         The retry itself costs a room build at most +3.5
                         frames (0x0BADF00D stage 8 cell 2: 14.0 -> 17.5 per
                         trap_prepare_room), +1.0 on average where it runs
                         (13 of 320 census rooms).

  uv run --with "pyboy==2.7.0" --with pillow python scripts/test_pivot_placement.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pyboy import PyBoy  # noqa: E402

from test_stage_archetypes import ROM, generated_room  # noqa: E402
from test_stage_events import PL, addr, world_tile  # noqa: E402
from profile_calls import CYCLES_PER_FRAME, Profiler  # noqa: E402

PLACING = [
    (0x1378BEEF, 8, 4),   # test_trap_pivot's fixtures: the old search found these
    (0x1378BEEF, 8, 5),
    (0xCAFE1234, 4, 8),   # one site at the call: the 128 tries missed it
    (0xCAFE1234, 8, 8),
    (0x1378BEEF, 4, 5),   # #1420: three spikes and a press filled the slots
]
RETRY = (0x1378BEEF, 4, 17)        # #1420: the held slot, no site, a press takes it back
NO_SITE = (0x0BADF00D, 4, 7)       # a free slot, no site: the sweep runs in full
NO_SITE_FRAMES = 6.0
PLACE_FRAMES = 10.0

NOI = {line.split()[1]: int(line.split()[2], 16)
       for line in open(str(ROM)[:-4] + ".noi") if line.startswith("DEF ")}
PLACE = NOI["_trap_pivot_place"]
TS = addr("_reach_queue") + 642          # trap_state_t (trap_hazards.h)
LIVE = addr("_trap_pivot_live")
LARGE = addr("_procgen_current_room_is_large")
EN = addr("_entities")
FLOOR = {1, 19, 20}                       # BGT_FLOOR, BGT_FLOOR2, BGT_FLOOR3
DOOR, PILLAR = 3, 21
TRAP_WALL_MAX = 4


def rule_sites(pb) -> list[tuple[int, int]]:
    """Every (x, y) pivot_site_ok and the sweep's floor box accept."""
    m = pb.memory
    w, h = m[TS + 22], m[TS + 23]
    large = m[LARGE]
    t = [[world_tile(pb, x, y) & 0x7F for x in range(w)] for y in range(h)]
    walls = [(m[TS + 6 + i], m[TS + 10 + i]) for i in range(m[TS + 5])]
    hx = ((m[PL + 9] | m[PL + 10] << 8) + 8) >> 3
    hy = ((m[PL + 11] | m[PL + 12] << 8) + 12) >> 3
    doors = [(x, y) for y in range(h) for x in range(w)
             if t[y][x] == DOOR or (t[y][x] == PILLAR
                                    and (x in (0, w - 1) or y in (0, h - 1)))]
    bodies = []
    for i in range(32):
        p = EN + i * 28
        if m[p + 1] & 1 and m[p] not in (1, 4):   # not ENT_PROJECTILE / ENT_FX
            bodies.append((m[p + 3] | m[p + 4] << 8, m[p + 7] | m[p + 8] << 8))

    def law(x, y):
        return large and ((3 <= y <= 7 and x >= 19) or (24 <= x <= 28 and y >= 22))

    def ok(x, y):
        if x < 3 or y < 3 or x + 6 >= w - 1 or y + 6 >= h - 1:
            return False
        if abs(hx - (x + 2)) + abs(hy - (y + 2)) < 10:
            return False
        for wx, wy in walls:
            if abs(wx - x) + abs(wy - y) < 9:
                return False
            if wx + 4 >= x and wx <= x + 7 and wy + 4 >= y and wy <= y + 7:
                return False
        if any(t[j][i] not in FLOOR or law(i, j)
               for j in range(y - 2, y + 6) for i in range(x - 2, x + 6)):
            return False
        left, top = (x - 2) * 8, (y - 2) * 8
        right, bottom = (x + 5) * 8 + 8, (y + 5) * 8 + 8
        if any(ex + 16 > left and ex < right and ey + 16 > top and ey < bottom
               for ex, ey in bodies):
            return False
        return not any(x - 5 <= dx <= x + 8 and y - 5 <= dy <= y + 8 for dx, dy in doors)

    return [(x, y) for y in range(h) for x in range(w) if ok(x, y)]


calls: list[dict] = []
profs: list[Profiler] = []
_init = PyBoy.__init__


def _hooked_init(self, *a, **k):
    _init(self, *a, **k)
    p = Profiler(self)
    p.install({"trap_pivot_place": (PLACE >> 16, PLACE & 0xFFFF)})
    enter = p._enter

    def at_place(name, sp, now):
        m = self.memory
        calls.append(dict(sites=rule_sites(self), slots=m[TS + 5]))
        enter(name, sp, now)

    p._enter = at_place
    p.active = True
    profs.append(p)


PyBoy.__init__ = _hooked_init


def play(seed: int, stage: int, cell: int) -> dict:
    calls.clear()
    profs.clear()
    out: dict = {}

    def probe(pb, _tiles):
        m = pb.memory
        live = m[LIVE]
        out["live"] = live
        out["final_slots"] = m[TS + 5]
        out["last_kind"] = m[TS + 14 + m[TS + 5] - 1] & 0xB0 if m[TS + 5] else None
        if live:
            out["site"] = (m[TS + 6 + live - 1], m[TS + 10 + live - 1])

    generated_room(stage, seed=seed, local_room=cell, probe=probe)
    assert len(calls) == 1, f"{hex(seed)} {stage}:{cell}: trap_pivot_place called {len(calls)}x"
    call = calls[0]
    p = profs[-1]
    p.active = False
    assert p.calls["trap_pivot_place"] == 1, \
        f"{hex(seed)} {stage}:{cell}: trap_pivot_place's return was not seen"
    out.update(sites=call["sites"], slots=call["slots"],
               frames=p.incl["trap_pivot_place"] / CYCLES_PER_FRAME)
    # Drop the stopped emulator now: a profiler kept to interpreter exit
    # makes its teardown print a bare "Error in sys.excepthook".
    profs.clear()
    del p
    return out


def main() -> int:
    failures = []
    for seed, stage, cell in PLACING:
        r = play(seed, stage, cell)
        tag = f"{hex(seed)} stage {stage} cell {cell}"
        print(f"{tag}: slots {r['slots']}, {len(r['sites'])} rule sites, "
              f"placed {r.get('site')}, {r['frames']:.2f} frames")
        if r["slots"] >= TRAP_WALL_MAX:
            failures.append(f"{tag}: no free wall slot: the fixture moved")
        elif not r["sites"]:
            failures.append(f"{tag}: no site passes the rule: the fixture moved")
        elif not r["live"]:
            failures.append(f"{tag}: {len(r['sites'])} sites pass the rule but none placed")
        elif r["site"] not in r["sites"]:
            failures.append(f"{tag}: placed at {r['site']}, not a rule site")
        if r["frames"] > PLACE_FRAMES:
            failures.append(f"{tag}: placement took {r['frames']:.2f} frames > {PLACE_FRAMES}")
    r = play(*NO_SITE)
    tag = f"{hex(NO_SITE[0])} stage {NO_SITE[1]} cell {NO_SITE[2]}"
    print(f"{tag}: slots {r['slots']}, {len(r['sites'])} rule sites, "
          f"placed {r.get('site')}, {r['frames']:.2f} frames")
    if r["slots"] >= TRAP_WALL_MAX:
        failures.append(f"{tag}: no free wall slot, so no sweep: the fixture moved")
    if r["sites"]:
        failures.append(f"{tag}: the no-site fixture has {len(r['sites'])} sites: it moved")
    if r["live"]:
        failures.append(f"{tag}: placed a pivot with no rule site")
    if r["frames"] < 0.5:
        failures.append(f"{tag}: {r['frames']:.2f} frames: the sweep did not run, the cost check is blind")
    if r["frames"] > NO_SITE_FRAMES:
        failures.append(f"{tag}: a room with no site took {r['frames']:.2f} frames > {NO_SITE_FRAMES}")
    r = play(*RETRY)
    tag = f"{hex(RETRY[0])} stage {RETRY[1]} cell {RETRY[2]}"
    print(f"{tag}: slots {r['slots']} at the call, {len(r['sites'])} rule sites, "
          f"placed {r.get('site')}, {r['final_slots']} slots after the retry")
    if r["slots"] != TRAP_WALL_MAX - 1:
        failures.append(f"{tag}: {r['slots']} slots at the call, not the held {TRAP_WALL_MAX - 1}: the fixture moved")
    if r["sites"] or r["live"]:
        failures.append(f"{tag}: the retry fixture has a site: it moved")
    elif r["final_slots"] != TRAP_WALL_MAX:
        failures.append(f"{tag}: the retry left {r['final_slots']} slots, not {TRAP_WALL_MAX}: the held slot was lost")
    elif r["last_kind"] != 0x10:
        failures.append(f"{tag}: the held slot went to kind {r['last_kind']:#x}, not the press it held back")
    for f in failures:
        print("FAIL", f)
    print("[pivot-placement]", "FAIL" if failures else "PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
