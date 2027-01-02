#!/usr/bin/env python3
"""Thorn blooms (#1383): a solid 2x2 seed pod that pulses as a warning,
then grows a band of thorns outward a step at a time (radius 1, 2, 3),
holds it and draws it back in (2, 1), with a gap in line with the pod.
The stage tier (#2101, test_trap_thorn_tiers.py) sets the band's
thickness, the gap's width and the beat, and the gap opens away from the
hero: Verdant Hollow (tier 0) is two rings thick with a 2-tile gap, the
Toxic Mire (tier 1) two rings thick with a 1-tile gap.

The bloom is BG tiles only: the pod is BGT_THORN_POD (99) and the thorns
BGT_THORN (107). Its state lives at _reach_queue + 608 when byte + 667 is
0x81 (src/game/trap_magma.h). Rooms are real generated dungeon cells.
Writes builds/trap-thorn-<sha>/ with stills and capture.json; --gif PATH
assembles the capture GIF.
"""
import argparse
import hashlib
import json
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import PL, addr, clear_entities, put16, world_tile

ap = argparse.ArgumentParser()
ap.add_argument("--gif", type=Path, help="also write the capture GIF here")
args = ap.parse_args()

BGT_FLOOR, BGT_DOOR, POD, THORN = 1, 3, 99, 107
Q = addr("_reach_queue")
TS, MARK = Q + 608, Q + 667
THORN_MARK = 0x81
REST, PULSE = 0, 1
RADII = [0, 0, 1, 2, 3, 2, 1]
# (stage, seed, cell[, bosses_beaten]): rooms these seeds give a pod, or
# rooms that would roll one anywhere but the Frost Vault.
VERDANT = (1, 0x0BADF00D, 2)      # Verdant Hollow, a home dungeon
TOXIC = (4, 0xCAFE1234, 8)        # Toxic Mire, the other
LATER = (6, 0xCAFE1234, 11)       # Golden Temple: mixed in, rarer
# Only the Frost Vault rule keeps a pod out of these two rooms: a build with
# trap_thorn_prepare's `theme == 3` test removed puts one in each (checked
# 2026-12-16), and nothing else takes them (byte 667 stays 0).
FROST = (3, 0xCAFE1234, 6)        # Frost Vault: never
DESCENT_FROST = (8, 0xCAFE1234, 5, 12)   # the post-win descent's Frost Vault

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-thorn-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif_frames = []


def get16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def pod(pb):
    m = pb.memory
    assert m[MARK] == THORN_MARK, f"no thorn bloom (byte 667 = {m[MARK]:#x})"
    return dict(px=m[TS], py=m[TS + 1], step=m[TS + 2], timer=m[TS + 3],
                radius=m[TS + 4], gap=m[TS + 5], job=m[TS + 6], reach=m[TS + 8],
                tier=m[TS + 9], late=m[TS + 10])


THICK = [2, 2, 3]            # rings per band, by tier (trap_thorn.c)


def gap_width(tier):
    return 1 if tier else 2


def pod_cells(p):
    return [(p["px"] + i, p["py"] + j) for j in (0, 1) for i in (0, 1)]


def sweep(p):
    r = p["reach"]
    return [(p["px"] + i, p["py"] + j) for j in range(-r, r + 2) for i in range(-r, r + 2)]


def ring(p, d, gap, width=2):
    """(cells of the ring at radius d less its gap, the gap's cells)."""
    x0, x1, y0, y1 = p["px"] - d, p["px"] + 1 + d, p["py"] - d, p["py"] + 1 + d
    band = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)
            if x in (x0, x1) or y in (y0, y1)]
    holes = {0: [(p["px"], y0), (p["px"] + 1, y0)],
             1: [(x1, p["py"]), (x1, p["py"] + 1)],
             2: [(p["px"], y1), (p["px"] + 1, y1)],
             3: [(x0, p["py"]), (x0, p["py"] + 1)]}[gap][:width]
    return [c for c in band if c not in holes], holes


def band(p, d, gap, tier):
    """(thorn cells of the band at outer radius d, its gap cells)."""
    cells, holes = [], []
    for r in range(max(1, d - THICK[tier] + 1), d + 1):
        c, h = ring(p, r, gap, gap_width(tier))
        cells += c
        holes += h
    return cells, holes


def thorns_in_sweep(pb, p):
    return sorted(c for c in sweep(p) if world_tile(pb, *c) == THORN)


def feet(pb):
    return ((get16(pb, PL + 9) + 8) >> 3, (get16(pb, PL + 11) + 12) >> 3)


def park(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def step(pb, n=1, hold_hp=None, grab_every=0, counter=[0]):
    for _ in range(n):
        pb.tick()
        clear_entities(pb)
        if hold_hp is not None:
            pb.memory[PL + 2] = hold_hp
        counter[0] += 1
        if grab_every and counter[0] % grab_every == 0:
            gif_frames.append(pb.screen.image.copy().convert("RGB"))


def check_placement(pb, label):
    p = pod(pb)
    W = pb.memory[addr("_room_world_width")] >> 3
    H = pb.memory[addr("_room_world_height")] >> 3
    rec = dict(case=f"placement-{label}", pod=p, hero=feet(pb))
    records.append(rec)
    assert all(world_tile(pb, x, y) == POD for x, y in pod_cells(p)), rec
    for x, y in sweep(p):
        assert world_tile(pb, x, y) in (BGT_FLOOR, POD, THORN), (rec, x, y)
    assert p["reach"] in (2, 3), rec
    # Doors stay four tiles clear of the whole reach.
    side = 2 * p["reach"] + 2
    x0, y0 = p["px"] - p["reach"], p["py"] - p["reach"]
    for y in range(max(0, y0 - 4), min(H, y0 + side + 4)):
        for x in range(max(0, x0 - 4), min(W, x0 + side + 4)):
            assert world_tile(pb, x, y) != BGT_DOOR, (rec, "door", x, y)
    # The arrival point is outside the reach, with room to spare.
    fx, fy = feet(pb)
    assert not (x0 - 3 <= fx <= x0 + side + 2 and y0 - 3 <= fy <= y0 + side + 2), rec
    return p


def bloom(fixture, label, cycles=2, gif=False):
    """Run whole blooms: the pulse comes first and lasts, then the ring
    steps out and back one radius at a time, one band, always with a gap."""
    def probe(pb, _tiles):
        p = check_placement(pb, label)
        pb.screen.image.save(str(out / f"{label}-placed.png"))
        clear_entities(pb)
        safe = (p["px"] - p["reach"] - 4, p["py"] + 1)
        park(pb, *safe)
        seen, pulses, gaps, frames = [], [], [], 0
        pulse_start = None
        first = True
        # Until the last bloom has drawn its ring back in.
        while frames < 3000 and not (len(pulses) == cycles and seen[-1:] == [0]
                                     and pod(pb)["job"] == 0):
            prev = pb.memory[TS + 2]
            step(pb, hold_hp=20, grab_every=3 if gif else 0)
            park(pb, *safe)
            frames += 1
            s = pb.memory[TS + 2]
            if s != prev and s == PULSE:
                pulse_start = frames
                gaps.append(pb.memory[TS + 5])
                assert thorns_in_sweep(pb, p) == [], (label, "thorns before the pulse")
            if pulse_start is not None and thorns_in_sweep(pb, p):
                pulses.append(frames - pulse_start)
                pulse_start = None
            # Whenever no repaint job is in hand, the ring on screen is
            # exactly the band at the drawn radius less its gap.
            st = pod(pb)
            if st["job"] == 0:
                d = st["radius"]
                want, holes = band(p, d, st["gap"], st["tier"]) if d else ([], [])
                got = thorns_in_sweep(pb, p)
                assert got == sorted(want), (label, d, got, want)
                assert all(world_tile(pb, *c) == BGT_FLOOR for c in holes), (label, holes)
                if (not seen or seen[-1] != d) and (d or seen):
                    seen.append(d)
                if label == "verdant" and d == p["reach"] and first:
                    pb.screen.image.save(str(out / f"{label}-ring3.png"))
                    first = False
        rec = dict(case=f"bloom-{label}", pod=p, radii=seen, pulse_frames=pulses,
                   gap_sides=gaps, frames=frames)
        records.append(rec)
        assert len(pulses) == cycles, rec
        # The room's first bloom pulses in full; later ones at least 24.
        assert pulses[0] >= 48 and min(pulses) >= 24, rec
        # Out one step at a time and back, every bloom: 1 2 3 2 1 0, or
        # 1 2 1 0 for a bloom of reach 2.
        out_back = list(range(1, p["reach"] + 1)) + list(range(p["reach"] - 1, -1, -1))
        assert seen == out_back * cycles, rec
        # The hero waits west of the pod: every gap opens east.
        assert gaps == [1] * cycles, rec
    generated_room(fixture[0], seed=fixture[1], local_room=fixture[2], probe=probe)


def hurt():
    def probe(pb, _tiles):
        p = pod(pb)
        clear_entities(pb)
        safe = (p["px"] - p["reach"] - 4, p["py"] + 1)
        park(pb, *safe)
        # Wait for the full ring, settled.
        for _ in range(1500):
            step(pb, hold_hp=20)
            park(pb, *safe)
            st = pod(pb)
            if st["radius"] == p["reach"] and st["job"] == 0:
                break
        st = pod(pb)
        assert st["radius"] == p["reach"], st
        cells, holes = ring(p, p["reach"], st["gap"])
        tx, ty = cells[len(cells) // 2]
        pb.memory[PL + 2] = 20
        pb.memory[PL + 15] = 0
        park(pb, tx, ty)
        hurt_at = None
        for f in range(10):
            step(pb, grab_every=2)
            if pb.memory[PL + 2] < 20:
                hurt_at = f
                break
        step(pb, 8)
        touch = dict(hp=pb.memory[PL + 2], hurt_at=hurt_at)
        pb.screen.image.save(str(out / "hurt.png"))

        # #1413: a side-band thorn whose north neighbour is a thorn too. The
        # stumble tries north first; it must not land on the same ring, so
        # standing still after the i-frames costs nothing more. The ring is
        # held (timer pinned) so it can't recede and hide a second hit.
        col = p["px"] + 1 + p["reach"] if st["gap"] == 3 else p["px"] - p["reach"]
        row = p["py"] + p["reach"]
        assert world_tile(pb, col, row) == THORN, (col, row)
        assert world_tile(pb, col, row - 1) == THORN, (col, row - 1)
        pb.memory[PL + 2] = 20
        pb.memory[PL + 15] = 0
        park(pb, col, row)
        side_hit = None
        for f in range(10):
            pb.memory[TS + 3] = 40
            step(pb)
            if pb.memory[PL + 2] < 20:
                side_hit = f
                break
        landed = feet(pb)
        landed_tile = world_tile(pb, *landed)
        for _ in range(90):                  # past the 50 i-frames, no input
            pb.memory[TS + 3] = 40
            step(pb)
        side = dict(cell=(col, row), hit=side_hit, landed=landed,
                    landed_thorn=landed_tile == THORN, hp=pb.memory[PL + 2])

        # The gap is safe floor: stand in it.
        gx, gy = holes[0]
        pb.memory[PL + 2] = 20
        pb.memory[PL + 15] = 0
        park(pb, gx, gy)
        for _ in range(6):
            step(pb)
            park(pb, gx, gy)
        gap_hp = pb.memory[PL + 2]

        # The pod is solid: walking into it stops at its face.
        step(pb, 40, hold_hp=20)
        pb.memory[PL + 15] = 0
        park(pb, p["px"] - 2, p["py"] + 1)
        pb.button_press("right")
        for _ in range(40):
            pb.tick()
            clear_entities(pb)
            pb.memory[PL + 2] = 20
            pb.memory[PL + 15] = 30
        pb.button_release("right")
        pod_feet = feet(pb)

        # One heart left: a thorn is death.
        for _ in range(1500):
            step(pb, hold_hp=20)
            park(pb, *safe)
            st = pod(pb)
            if st["radius"] and st["job"] == 0:
                break
        st = pod(pb)
        cells, _ = ring(p, st["radius"], st["gap"])
        pb.memory[PL + 15] = 0
        pb.memory[PL + 2] = 2
        park(pb, *cells[0])
        step(pb, 8)
        rec = dict(case="hurt", pod=p, touch=touch, side=side, gap_hp=gap_hp,
                   pod_feet=pod_feet, death_hp=pb.memory[PL + 2])
        records.append(rec)
        assert hurt_at is not None and touch["hp"] == 18, rec     # one heart
        assert side["hit"] is not None and not side["landed_thorn"], rec
        assert side["hp"] == 18, rec      # one touch, one heart (#1413)
        assert gap_hp == 20, rec
        assert pod_feet not in pod_cells(p), rec
        assert rec["death_hp"] == 0, rec
    generated_room(VERDANT[0], seed=VERDANT[1], local_room=VERDANT[2], probe=probe)


def never(fixture, label):
    def pre(pb, addrs):
        if len(fixture) > 3:
            pb.memory[addrs["_run_state"] + 11] = fixture[3]   # bosses_beaten

    def probe(pb, _tiles):
        records.append(dict(case=label, mark=pb.memory[MARK]))
        assert pb.memory[MARK] != THORN_MARK, (label, "a thorn bloom")
        assert pb.memory[MARK] == 0, (label, "the fixture no longer isolates the rule")
    generated_room(fixture[0], seed=fixture[1], local_room=fixture[2], probe=probe,
                   pre_cross=pre)


def placed(fixture, label):
    def probe(pb, _tiles):
        check_placement(pb, label)
    generated_room(fixture[0], seed=fixture[1], local_room=fixture[2], probe=probe)


try:
    bloom(VERDANT, "verdant", gif=True)
    bloom(TOXIC, "toxic", cycles=1)
    placed(LATER, "golden-temple")
    hurt()
    never(FROST, "frost")
    never(DESCENT_FROST, "descent-frost")
    print("[trap-thorn] PASS pods clear of doors and the arrival point, first pulse "
          "48+ frames before any thorn, a band out and back a step at a time "
          "with its tier's gap, a thorn costs a heart, the gap and the pod don't; "
          "none in Frost Vault, descent included")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
    if args.gif and gif_frames:
        args.gif.parent.mkdir(parents=True, exist_ok=True)
        big = [f.resize((f.width * 2, f.height * 2), 0) for f in gif_frames]
        big[0].save(args.gif, save_all=True, append_images=big[1:],
                    duration=50, loop=0, optimize=True)
        print(f"[trap-thorn] GIF {args.gif} ({len(big)} frames)")
