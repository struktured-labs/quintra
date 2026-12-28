#!/usr/bin/env python3
"""The two stone guardians hurt, warn, and tell cover from no cover (#1923):
Glarestone, the laser, and Cragmortar, the lobber (#1976).

Carmelo asked for guardians that hurt much harder, in two kinds: a laser that a
wall stops, and a lobber whose shot goes over walls. trap_sentry.c, live ROM, a
seeded room of each kind (LASER, LOBBER):

  both      nothing hurts before the attack's warning is over: SENTRY_LOCK_FRAMES
            (more on Easy), and for the lobber the shot's flight as well;
            a hero who stands still is hit once, and pays SENTRY_COST by stage
            whatever their DEF (0, 1 and 6); on Easy one half-heart, as for any hit;
            a hero who takes 21 frames to react and walks at the slowest hero's
            0.8 px a frame is not hit;
  laser     never locks through a wall, and a wall put up after the lock stops
            the beam; it attacks more often than the lobber;
  lobber    hits over the same wall; its ring marks the spot from the first
            frame and stays there, its shot rises and falls and its shadow keeps
            to the floor; the mark is inside the room.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_trap_guardians.py
"""
import json
import re
import sys
from pathlib import Path

from gen_sentry_art import tile_2bpp
from quintra_tmp import tmp_path
from test_stage_archetypes import generated_room
from test_stage_events import PL, addr, put16
from test_trap_sentry import get16, hero, quiet, run_until, sentry, set_world, stand_spot, world_tile

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/trap_sentry.h").read_text()
RS = addr("_run_state")
BOSSES = addr("_run_state") + 11
HP, DEF, IFRAMES = PL + 2, PL + 6, PL + 15
SWEEP, LOCK, REST, FIRE = 0, 1, 2, 3
REACT, PACE = 21, 0.8
RING, BALL, SHADOW = 106, 105, 104
FULL = 24
# (stage index, seed, local cell); one guardian each. find_rooms() lists others.
LASER = (6, 0xCAFE1234, 16)
LOBBER = (6, 0x1, 17)
ART_ROOMS = ((4, 0xCAFE1234, 5), (5, 0x1, 11), (6, 0x1, 17), (7, 0xCAFE1234, 17), (8, 0xCAFE1234, 5))
OUT = tmp_path("trap_guardians")
fails, report = [], []


def num(name):
    return int(re.search(rf"#define {name} +(\d+)", HDR)[1])


def ok(cond, what):
    if not cond:
        fails.append(what)


def cells(tile, pb):
    """World px of the middle of every shown guardian OBJ with this tile."""
    cam = pb.memory[addr("_room_camera_x")], pb.memory[addr("_room_camera_y")]
    out = []
    for k in range(40):
        y, x, t, p = (pb.memory[0xFE00 + k * 4 + j] for j in range(4))
        if t == tile and p & 8 and 0 < y < 160 and 0 < x < 168:
            out.append((x - 4 + cam[0], y - 12 + cam[1]))
    return out


def ready(pb, spot):
    """The hero at spot, and the guardian about to look for them."""
    def phase_is(want):
        def cond():
            if sentry(pb)["phase"] == want:
                return True
            hero(pb, *spot)                        # a hit's knock-back moved them
            return False
        return cond
    hero(pb, *spot)
    run_until(pb, phase_is(SWEEP), 400)
    return run_until(pb, phase_is(LOCK), 400)


def attack(pb, spot, walk=None, each=None):
    """From the lock to the rest: (frames to the first loss, health lost,
    frames in all). walk: (dx, dy) signs, after REACT frames."""
    lost_at, n = None, 0
    x, y = float(spot[0]), float(spot[1])
    pb.memory[HP] = FULL
    while sentry(pb)["phase"] in (LOCK, FIRE) and n < 300:
        if walk and n >= REACT:
            x += walk[0] * PACE
            y += walk[1] * PACE
        put16(pb, PL + 9, int(x) - 8)
        put16(pb, PL + 11, int(y) - 12)
        if each:
            each(pb, n)
        pb.tick()
        quiet(pb)
        n += 1
        if lost_at is None and pb.memory[HP] < FULL:
            lost_at = n
    for _ in range(4):
        pb.tick()
        quiet(pb)
        if lost_at is None and pb.memory[HP] < FULL:
            lost_at = n
    return lost_at, FULL - pb.memory[HP], n


def wall_between(pb, spot, mx, my):
    """A 3x3 wall on the middle of the way; returns what was there."""
    wx, wy = ((spot[0] + mx) // 2) >> 3, ((spot[1] + my) // 2) >> 3
    old = {}
    for j in (-1, 0, 1):
        for i in (-1, 0, 1):
            old[wx + i, wy + j] = world_tile(pb, wx + i, wy + j)
            set_world(pb, wx + i, wy + j, 2)
    return old


def put_back(pb, old):
    for c, t in old.items():
        set_world(pb, *c, t)


def probe_kind(lob, easy):
    kind = "lobber" if lob else "laser"
    lock = num("SENTRY_LOCK_EASY" if easy else "SENTRY_LOCK_FRAMES")
    fly = num("LOBBER_FLY_FRAMES") if lob else 0

    def probe(pb, _tiles):
        s = sentry(pb)
        ok(s["count"] >= 1, f"{kind}: no guardian in its room")
        ok(bool(s["x"] & 2) == lob, f"{kind}: the room has the other kind (x {s['x']})")
        pb.memory[addr("_trap_sentry_count")] = 1
        mx, my = s["x"] * 8 + 8, s["y"] * 8 + 8
        quiet(pb)
        spot = stand_spot(pb, mx, my, 44)

        # The price, by DEF and by stage. The first loss is not before the tell.
        beaten = pb.memory[BOSSES]
        for stage, name in ((4, "SENTRY_COST"), (5, "SENTRY_COST_LATE")):
            pb.memory[BOSSES] = stage
            want = 1 if easy else num(name) + (num("LOBBER_COST_EXTRA") if lob else 0)
            for armour in (0, 1, 6):
                pb.memory[DEF] = armour
                ok(ready(pb, spot) is not None, f"{kind}: no lock at {spot}")
                at, lost, frames = attack(pb, spot)
                ok(lost == want, f"{kind}, {stage} bosses, DEF {armour}: cost {lost}, want {want}")
                ok(at is None or at >= lock + fly - 1,
                   f"{kind}: hurt {at} frames after the lock, want {lock + fly}")
        report.append(f"{kind}{' Easy' if easy else ''}: warned {lock}+{fly} frames, costs {want} late")
        pb.memory[DEF] = 1

        # Walk off: across the line, or out of the ring, whichever way is floor.
        away = [w for w in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if (lob or abs(w[0] * (spot[1] - my)) + abs(w[1] * (spot[0] - mx)) > 24)
                and all(world_tile(pb, (spot[0] + w[0] * d + k) >> 3, (spot[1] + w[1] * d) >> 3)
                        in (1, 19, 20) for d in range(0, 42, 6) for k in (-6, 6))]
        ok(away, f"{kind}: no floor to walk to from {spot}")
        for w in away[:2]:
            ready(pb, spot)
            _, lost, _ = attack(pb, spot, w)
            ok(not lost, f"{kind}: hit for {lost} walking {w}")

        # Walls.
        if lob:
            ready(pb, spot)
            old = wall_between(pb, spot, mx, my)
            run_until(pb, lambda: sentry(pb)["phase"] == REST, 300)
            pb.memory[IFRAMES] = 0
            got = ready(pb, spot)
            ok(got is not None, "lobber: a wall kept it from marking the hero")
            rings, balls, shades = [], [], []

            def look(pb, n):
                rings.append(sorted(cells(RING, pb)))
                balls.append(cells(BALL, pb))
                shades.append(cells(SHADOW, pb))
            _, lost, _ = attack(pb, spot, each=look)
            ok(lost, "lobber: the wall stopped its shot")
            full = [r for r in rings if len(r) == 4]
            ok(len(full) >= lock, f"lobber: the ring showed on {len(full)} frames")
            r = num("LOBBER_RADIUS")
            want = sorted((spot[0] + i * r, spot[1] + j * r) for i in (-1, 1) for j in (-1, 1))
            ok(all(max(abs(a - c) + abs(b - d) for (a, b), (c, d) in zip(f, want)) <= 2 for f in full),
               f"lobber: the ring is not on the hero's spot {want}: {full[:1]}")
            ups = [min(p[1] for p in s) - min(p[1] for p in b) for b, s in zip(balls, shades) if b and s]
            ok(ups and max(ups) >= 30 and ups[-1] <= 12, f"lobber: no arc over the shadow: {ups}")
            pb.screen.image.save(OUT / "lobber.png")
            put_back(pb, old)
        else:
            old = wall_between(pb, spot, mx, my)
            hero(pb, *spot)
            ok(run_until(pb, lambda: sentry(pb)["phase"] == LOCK, 300) is None,
               "laser: locked through a wall")
            put_back(pb, old)
            ready(pb, spot)
            old = {}

            def shut(pb, n):
                if n == 4:
                    old.update(wall_between(pb, spot, mx, my))
            _, lost, _ = attack(pb, spot, each=shut)
            ok(not lost, f"laser: the beam went through a wall for {lost}")
            put_back(pb, old)

        # How often: lock to lock, the hero in reach all along.
        ready(pb, spot)
        first = 0
        run_until(pb, lambda: sentry(pb)["phase"] == REST, 300)
        first = run_until(pb, lambda: sentry(pb)["phase"] == SWEEP, 300) or 0
        pace[kind] = lock + (fly or num("SENTRY_BEAM_FRAMES")) + first
        pb.memory[BOSSES] = beaten

    return probe


def contrast(a, b):
    def lum(c):
        v = [x / 31 for x in c]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    lo, hi = sorted((lum(a), lum(b)))
    return (hi + 0.05) / (lo + 0.05)


def readable():
    """The ring and the shadow stand out on every floor a lobber is on: one of
    their two tones, against the floor's main colour, by at least 2.5."""
    art = json.loads((ROOT / "assets/sentry/sentry_art.json").read_text())
    stages = (ROOT / "content/src/stages.rs").read_text()
    floors = [[tuple(int(n) for n in re.findall(r"\d+", c)) for c in re.findall(r"c\(([^)]*)\)", f)]
              for f in re.findall(r"floor:\s*\[(.*?)\],", stages)]
    names = re.findall(r'name: "([^"]+)"', stages)
    red = {"1": (31, 12, 12), "2": (16, 4, 4), "3": (31, 26, 6)}      # OBJ palette 4
    for tile in ("ring", "shadow"):
        tones = {ch for row in art[tile] for ch in row if ch != "."
                 and sum(r.count(ch) for r in art[tile]) >= 12}
        for stage in range(num("LOBBER_FROM_BOSSES"), 9):
            best = max(contrast(red[t], floors[stage][2]) for t in tones)
            ok(best >= 2.5, f"the {tile} hardly shows on {names[stage]}'s floor: {best:.1f}")
    report.append("the ring and the shadow stand out on the floors of stages "
                  f"{num('LOBBER_FROM_BOSSES') + 1} to 9")


def art_kept():
    """Its four tiles stay its own through a room's fight, in every stage. In the
    Shadow Keep the bullet kit's art took the ones it used to have, and its ring
    and shadow were drawn as crescents; three stages keep a Colossus in 40..63."""
    kit = []

    def probe(pb, _tiles):
        s = sentry(pb)
        if not s["count"]:
            return ok(False, f"no guardian in the room for the art: {room}")
        spot = stand_spot(pb, s["x"] * 8 + 8, s["y"] * 8 + 8, 44)
        art = art_of(pb.memory[BOSSES] >= num("LOBBER_FROM_BOSSES") and s["x"] & 2)
        for _ in range(600):                       # the room's own fight
            hero(pb, *spot)
            pb.memory[IFRAMES] = 60
            pb.tick()
        now = [pb.memory[1, 0x8000 + SHADOW * 16 + i] for i in range(64)]
        ok(now == art, f"stage {room[0] + 1}: other art over the guardian's")
        kit.append(any(pb.memory[1, 0x8000 + 36 * 16 + i] for i in range(64)))

    for room in ART_ROOMS:
        generated_room(room[0], seed=room[1], local_room=room[2], probe=probe)
    ok(any(kit), "CONTROL: no volley art was loaded in any of these rooms")
    report.append(f"its art stays its own in stages {', '.join(str(r[0] + 1) for r in ART_ROOMS)}")


def art_of(lob):
    art = json.loads((ROOT / "assets/sentry/sentry_art.json").read_text())
    return sum((tile_2bpp(art[k], ".123") for k in (
        ("shadow", "ball", "ring", "dot") if lob else ("beam", "eye", "pupil", "dot"))), [])


pace = {}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    readable()
    art_kept()
    for easy in (False, True):
        for lob, room in ((False, LASER), (True, LOBBER)):
            generated_room(room[0], seed=room[1], local_room=room[2], probe=probe_kind(lob, easy),
                           difficulty="easy" if easy else "normal")
        ok(pace["laser"] < pace["lobber"], f"the laser is not the faster one: {pace}")
        report.append(f"one attack every {pace['laser']} frames (laser, plus its search) "
                      f"and {pace['lobber']} (lobber)")
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[trap-guardians] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


def find_rooms():
    """Rooms with a guardian of each kind: python scripts/test_trap_guardians.py find"""
    for stage in (4, 6, 7):
        for seed in (0xCAFE1234, 0x1, 0x54B82DF1):
            for cell in range(3, 18):
                try:
                    generated_room(stage, seed=seed, local_room=cell, probe=lambda pb, _t: print(
                        stage, hex(seed), cell, sentry(pb), flush=True) if sentry(pb)["count"] else None)
                except AssertionError:
                    pass


if __name__ == "__main__":
    sys.exit(find_rooms() if sys.argv[1:] == ["find"] else main())
