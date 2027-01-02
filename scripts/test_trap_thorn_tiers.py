#!/usr/bin/env python3
"""#2101: the Thorn Bloom's stage tiers, with a way through in every state.

Carmelo (beta261, Verdant Hollow) found the bloom "a little too easy to
avoid": one thin ring on a slow beat, with a 2-tile gap that turned a
quarter each bloom. trap_thorn.c now takes a tier from the stage
(run_state.bosses_beaten; no room before Verdant has floor traps):

    tier  stages               band   gap   rest  later pulse  step out
    0     Verdant Hollow       2      2     80    40           16
    1     Ember .. Toxic Mire  2      1     64    32           14
    2     Shadow Keep on       3      1     56    28           12

The room's first bloom always pulses 56 passes, and every gap opens on the
side away from the hero as the pulse starts. Three arms:

  stage   real generated rooms of Verdant, the Toxic Mire and the Golden
          Temple place their pod with tiers 0, 1 and 2.
  beat    in one Verdant room of reach 3, each tier is set before the first
          bloom, which then runs two blooms with the hero parked west of the
          pod, then north of it. Whenever no repaint job is in hand the
          thorns are exactly the band (radii max(1, d-thick+1)..d less the
          gap), every free cell of the sweep reaches floor outside it
          without a thorn (the way through), each gap faces away from the
          hero, the first pulse is the full one and the second the tier's,
          and the band steps out at the tier's pace.
  safe    with the shortest beat (tier 2), feet on the pod and feet against
          its face cost nothing through the rest and the whole pulse: only
          a drawn thorn hurts.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_trap_thorn_tiers.py
"""
import io
from collections import deque

from test_stage_archetypes import generated_room
from test_stage_events import PL, addr, clear_entities, put16, world_tile

POD, THORN = 99, 107
FLOORS = {1, 19, 20}                 # BGT_FLOOR, FLOOR2, FLOOR3
Q = addr("_reach_queue")
TS, MARK = Q + 608, Q + 667
THORN_MARK = 0x81
REST, PULSE = 0, 1
THICK = (2, 2, 3)
REST_PASSES = (80, 64, 56)
PULSE_PASSES = (40, 32, 28)
GROW_PASSES = (16, 14, 12)
FIRST_PULSE = 56
# (stage index, seed, cell, tier): rooms these seeds give a pod.
VERDANT = (1, 0x0BADF00D, 2, 0)      # reach 3
TOXIC = (4, 0xCAFE1234, 8, 1)
LATER = (6, 0xCAFE1234, 11, 2)


def pod(pb):
    m = pb.memory
    assert m[MARK] == THORN_MARK, f"no thorn bloom (byte 667 = {m[MARK]:#x})"
    return dict(px=m[TS], py=m[TS + 1], step=m[TS + 2], timer=m[TS + 3],
                radius=m[TS + 4], gap=m[TS + 5], job=m[TS + 6], reach=m[TS + 8],
                tier=m[TS + 9], late=m[TS + 10])


def ring(p, d, gap, width):
    x0, x1, y0, y1 = p["px"] - d, p["px"] + 1 + d, p["py"] - d, p["py"] + 1 + d
    cells = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)
             if x in (x0, x1) or y in (y0, y1)]
    holes = {0: [(p["px"], y0), (p["px"] + 1, y0)],
             1: [(x1, p["py"]), (x1, p["py"] + 1)],
             2: [(p["px"], y1), (p["px"] + 1, y1)],
             3: [(x0, p["py"]), (x0, p["py"] + 1)]}[gap][:width]
    return [c for c in cells if c not in holes], holes


def band(p, d, gap, tier):
    cells, holes = [], []
    for r in range(max(1, d - THICK[tier] + 1), d + 1):
        c, h = ring(p, r, gap, 1 if tier else 2)
        cells += c
        holes += h
    return sorted(cells), holes


def sweep(p):
    r = p["reach"]
    return {(p["px"] + i, p["py"] + j) for j in range(-r, r + 2) for i in range(-r, r + 2)}


def thorns(pb, p):
    return sorted(c for c in sweep(p) if world_tile(pb, *c) == THORN)


def stranded(pb, p):
    """Free sweep cells with no thorn-free way to floor outside the sweep."""
    inside = sweep(p)

    def free(c):
        return world_tile(pb, *c) in FLOORS

    start = [c for c in inside if free(c)]
    out = set()
    for c in start:
        if c in out:
            continue
        seen, todo, escaped = {c}, deque([c]), False
        while todo:
            x, y = todo.popleft()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in seen or min(n) < 0 or not free(n):
                    continue
                if n not in inside:
                    escaped = True
                    break
                seen.add(n)
                todo.append(n)
            if escaped:
                break
        if not escaped:
            out |= seen
    return sorted(out)


def park(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def step(pb, hold_hp=True):
    pb.tick()
    clear_entities(pb)
    if hold_hp:
        pb.memory[PL + 2] = 20


def check_stage(fixture, label):
    def probe(pb, _tiles):
        p = pod(pb)
        assert p["tier"] == fixture[3], (label, p)
        print(f"[thorn-tiers] {label}: tier {p['tier']}, reach {p['reach']}", flush=True)
    generated_room(fixture[0], seed=fixture[1], local_room=fixture[2], probe=probe)


def check_beat():
    results = []

    def probe(pb, _tiles):
        p0 = pod(pb)
        assert p0["reach"] == 3 and p0["step"] == REST and p0["radius"] == 0, p0
        west = (p0["px"] - 7, p0["py"] + 1)
        north = (p0["px"], p0["py"] - 7)
        assert west[0] >= 1 and north[1] >= 1, (p0, west, north)
        snap = io.BytesIO()
        pb.save_state(snap)
        for tier in range(3):
            snap.seek(0)
            pb.load_state(snap)
            pb.memory[TS + 9] = tier
            p = pod(pb)
            spots = [west, north]
            want_gaps = [1, 2]       # east of a hero to the west; south of one to the north
            blooms, pulse, grow, gaps, frames = 0, [], [], [], 0
            pulse_at = r1_at = None
            drawn2 = False
            last = (p["step"], p["radius"])
            # Until the second bloom has drawn its band and taken it back in.
            while not (drawn2 and pod(pb)["radius"] == 0 and pod(pb)["job"] == 0):
                # West until the first pulse has aimed its gap, then north.
                park(pb, *spots[min(blooms, 1)])
                step(pb)
                frames += 1
                assert frames < 2000, (tier, "bloom never finished")
                st = pod(pb)
                drawn2 |= blooms == 2 and st["radius"] > 0
                if st["step"] == PULSE and last[0] != PULSE:
                    pulse_at = frames
                    gaps.append(st["gap"])
                    blooms += 1
                    assert thorns(pb, p) == [], (tier, "thorns before the pulse")
                if pulse_at is not None and thorns(pb, p):
                    pulse.append(frames - pulse_at)
                    pulse_at = None
                if st["job"] == 0:
                    d = st["radius"]
                    if d == 1 and last[1] != 1 and st["step"] == 2:
                        r1_at = frames
                    if d == 2 and last[1] != 2 and st["step"] == 3 and r1_at:
                        grow.append(frames - r1_at)
                    want, holes = band(p, d, st["gap"], tier) if d else ([], [])
                    got = thorns(pb, p)
                    assert got == want, (tier, d, st, got, want)
                    assert all(world_tile(pb, *c) in FLOORS for c in holes), (tier, holes)
                    lost = stranded(pb, p)
                    assert not lost, (tier, d, st["gap"], "no way out from", lost)
                    last = (st["step"], d)
                else:
                    last = (st["step"], last[1])
            rec = dict(tier=tier, pulse=pulse, grow=grow, gaps=gaps, frames=frames)
            results.append(rec)
            print(f"[thorn-tiers] beat {rec}", flush=True)
            assert gaps == want_gaps, rec
            assert len(pulse) == 2, rec
            assert FIRST_PULSE - 8 <= pulse[0] <= FIRST_PULSE + 6, rec
            assert PULSE_PASSES[tier] - 2 <= pulse[1] <= PULSE_PASSES[tier] + 6, rec
            assert grow and all(GROW_PASSES[tier] <= g <= GROW_PASSES[tier] + 6 for g in grow), rec
    generated_room(VERDANT[0], seed=VERDANT[1], local_room=VERDANT[2], probe=probe)
    # Each tier is quicker than the one before it.
    assert [r["pulse"][1] for r in results] == sorted((r["pulse"][1] for r in results), reverse=True)


def check_safe():
    def probe(pb, _tiles):
        pb.memory[TS + 9] = 2
        p = pod(pb)
        for label, spot in (("on the pod", (p["px"], p["py"])),
                            ("against its face", (p["px"] - 1, p["py"] + 1))):
            # From the start of a rest through the pulse to the first thorn.
            while pod(pb)["step"] != REST or pod(pb)["radius"] or pod(pb)["job"]:
                step(pb)
            pb.memory[PL + 2] = 20
            pb.memory[PL + 15] = 0
            saw_pulse = False
            for _ in range(400):
                park(pb, *spot)
                step(pb, hold_hp=False)
                saw_pulse |= pod(pb)["step"] == PULSE
                if thorns(pb, p):
                    break
                assert pb.memory[PL + 2] == 20, (label, pod(pb), "hurt without a thorn")
            assert saw_pulse and thorns(pb, p), (label, "no bloom")
            print(f"[thorn-tiers] safe {label}: rest and pulse cost nothing", flush=True)
            for _ in range(200):           # let the bloom finish, hero clear
                park(pb, p["px"] - 7, p["py"] + 1)
                step(pb)
    generated_room(VERDANT[0], seed=VERDANT[1], local_room=VERDANT[2], probe=probe)


check_stage(VERDANT, "verdant")
check_stage(TOXIC, "toxic-mire")
check_stage(LATER, "golden-temple")
check_beat()
check_safe()
print("[thorn-tiers] PASS tiers 0/1/2 by stage; each tier's band, 1- or 2-tile "
      "gap away from the hero, pulse and pace, with a way out of the sweep in "
      "every state; the pod and its pulse never hurt")
