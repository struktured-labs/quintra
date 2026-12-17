#!/usr/bin/env python3
"""Live-ROM contract for the Law Lock generator's borrowed scratch (#1499).

ll_generate and ll_route_first keep their search arrays in the spawn flood's
queue (spawn_reach.h, LL_SCRATCH_*). scripts/check_queue_leases.py proves at
link time that the arrays miss every queue byte the ROOM and MAP screens
keep and that nothing else runs while they are live; this runs the real
calls and watches them.

For Stages 2, 5 and 8 (one, two and three gates), on the first Law Lock seed
test_law_lock.py uses:

* hook each banked call to ll_generate (law_lock_ensure) and ll_route_first
  (law_lock_route) just before and just after it, and check that the bytes
  ROOM and MAP keep (class select's rows, the Compass, the pack cursor, the
  title pulse, every room lease from 608) are the same after the call;
* the cart's gates and altars still equal the Rust reference (lawlock-dump),
  so the generator's answer did not change;
* each stage cold-builds the graph on room entry (ll_generate runs), routes
  on room entry (SCREEN_ROOM) and again on the Compass (SCREEN_MAP).

Run: uv run --with pyboy python scripts/test_law_scratch_lease.py
"""
import re
from pathlib import Path

from test_law_lock import (SCREEN, SCREEN_MAP, SCREEN_ROOM, check_cart_matches,
                           find_case)
from test_stage_archetypes import ROM, generated_room

ROOT = Path(__file__).resolve().parent.parent
LST = ROOT / "obj/src/game/law_lock.lst"
NOI = ROM.with_suffix(".noi").read_text()
QUEUE = int(re.search(r"DEF _reach_queue 0x([0-9A-Fa-f]+)", NOI).group(1), 16)
# Queue bytes the ROOM and MAP screens keep between frames (spawn_reach.h).
KEPT = [(64, 261), (262, 264), (278, 281), (608, 679)]
CALLEES = ("ll_generate", "ll_route_first")


def sym(name):
    v = int(re.search(rf"DEF _{name} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)
    return v >> 16, v & 0xFFFF


def call_sites():
    """(callee, bank, before, after) for each banked call in law_lock.c."""
    lines = LST.read_text(errors="replace").splitlines()
    off = re.compile(r"^\s+([0-9A-F]{8})\s")
    sites, func, base = [], None, 0
    for i, line in enumerate(lines):
        m = re.search(r";\s*Function\s+(\w+)", line)
        if m:
            func = m.group(1)
            continue
        if func and re.search(rf"^\s+([0-9A-F]{{8}})\s.*\s_{func}::\s*$", line):
            base = int(off.match(line).group(1), 16)
            continue
        m = re.search(r"\bld\s+e,\s*#b_(\w+)", line)
        if not m or m.group(1) not in CALLEES:
            continue
        call = next(j for j in range(i + 1, i + 6)
                    if "___sdcc_bcall_ehl" in lines[j])
        after = next(j for j in range(call + 1, len(lines)) if off.match(lines[j]))
        bank, at = sym(func)
        before = at + int(off.match(line).group(1), 16) - base
        resume = at + int(off.match(lines[after]).group(1), 16) - base
        sites.append((m.group(1), bank, before, resume))
    assert {s[0] for s in sites} == set(CALLEES), f"call sites {sites}"
    return sites


def kept(pb):
    return bytes(pb.memory[QUEUE + i] for lo, hi in KEPT for i in range(lo, hi + 1))


def run_stage(stage, want_gates, sites):
    seed, gates, altars, gate, _altar = find_case(stage, want_gates)
    cell = gate[0]
    seen = []          # (callee, screen)
    broke = []         # callees that changed a kept byte (raising in a hook
                       # only prints, so the check runs after the room)

    def hooks(pb, _addrs):
        for callee, bank, before, after in sites:
            snap = {}

            def pre(_ctx, c=callee, s=snap):
                s["kept"] = kept(pb)
                s["screen"] = pb.memory[SCREEN]

            def post(_ctx, c=callee, s=snap):
                if "kept" not in s:
                    return
                now = kept(pb)
                if now != s["kept"]:
                    broke.append((c, [i for i, (a, b) in enumerate(zip(now, s["kept"])) if a != b][:8]))
                del s["kept"]
                seen.append((c, s.pop("screen")))
            pb.hook_register(bank, before, pre, None)
            pb.hook_register(bank, after, post, None)

    def probe(pb, _tiles):
        pb.tick(30)
        check_cart_matches(pb, gates, altars, f"stage {stage + 1}")
        pb.button_press("select")
        for _ in range(120):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_MAP:
                break
        pb.button_release("select")
        assert pb.memory[SCREEN] == SCREEN_MAP, "SELECT did not open the Compass"
        for b in ("right", "down", "left", "up"):   # scrolling re-routes
            pb.button_press(b)
            pb.tick(12)
            pb.button_release(b)
            pb.tick(12)
        pb.button_press("b")
        for _ in range(120):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        pb.button_release("b")

    generated_room(stage, seed, local_room=cell, pre_cross=hooks, probe=probe)
    assert not broke, (f"stage {stage + 1}: the Law Lock generator changed queue "
                       f"bytes ROOM/MAP keep (index into KEPT): {broke[:4]}")
    calls = {(c, s) for c, s in seen}
    for want in (("ll_generate", SCREEN_ROOM), ("ll_route_first", SCREEN_ROOM),
                 ("ll_route_first", SCREEN_MAP)):
        assert want in calls, f"stage {stage + 1}: no {want[0]} on screen {want[1]}: {seen}"
    print(f"[law-scratch] stage {stage + 1} seed {seed:#010x}: {len(seen)} calls "
          f"({sorted(calls)}), kept bytes unchanged, gates match the reference")


def main():
    sites = call_sites()
    for stage, want_gates in ((1, 1), (4, 2), (7, 3)):
        run_stage(stage, want_gates, sites)
    print("[law-scratch] PASS")


if __name__ == "__main__":
    main()
