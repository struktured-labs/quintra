#!/usr/bin/env python3
"""Live-ROM contract for the laser guardian's body and gaze (#1377, #1923).

A seeded Golden Temple room carries one: a 2x2 stone dome whose eye sweeps a
cone round the room. Its attack, and the lobber, are test_trap_guardians.py's.

Checks, in order:
  placement   the dome sits on four BGT_SENTRY cells away from every door,
              and a second boot of the same seed places it the same way;
  art         its BG quarter and four OBJ tiles are in VRAM bank 1;
  sweep       the cone dots and eye are drawn in the calm palette, and a hero
              out of range is never seen;
  lock        the eye and its line flash hot, and the dome keeps its colours;
  rest        no cone while resting, then the sweep resumes;
  asleep      a Basilisk's blast art over its tiles: it draws and does nothing;
  frost       the Frost Vault has no guardians.

Writes screenshots under the scratch dir (quintra_tmp).
"""
from __future__ import annotations

import math
import sys

from gen_sentry_art import SRC, tile_2bpp
from quintra_tmp import tmp_path
from test_stage_archetypes import generated_room
from test_stage_events import EN, PL, addr, put16, world_tile, TM, EXT, BOTTOM, ROOM_W
import json

SEED = 0xCAFE1234
ROOM = (6, 16)                # Golden Temple: one sentry at (20, 24)
FROST_CELLS = (2, 3, 4, 5)
REACH = addr("_reach_queue")
S = REACH + 627
COUNT = addr("_trap_sentry_count")
BAS_ART = addr("_bas_art_have")
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")
OAM = 0xFE00
BGT_SENTRY = 8
DOOR = 3
FLOORS = {1, 19, 20}
LOCK_FRAMES, REST_FRAMES = 40, 60
EYE, PUPIL, DOT = 105, 106, 107
CALM, HOT = 0x08, 0x0C
OUT = tmp_path("trap_sentry")


def sentry(pb, i=0):
    return dict(count=pb.memory[COUNT], x=pb.memory[S + i], y=pb.memory[S + 2 + i],
                head=pb.memory[S + 4 + i], phase=pb.memory[S + 6 + i],
                timer=pb.memory[S + 8 + i], bolt=pb.memory[S + 10 + i])


def get16(pb, a):
    v = pb.memory[a] | pb.memory[a + 1] << 8
    return v - 65536 if v & 0x8000 else v


def set_world(pb, x, y, t):
    if y < 17:
        if x < ROOM_W:
            pb.memory[TM + y * ROOM_W + x] = t
        else:
            pb.memory[EXT + y * 11 + x - ROOM_W] = t
    else:
        pb.memory[BOTTOM + (y - 17) * 31 + x] = t


def shots(pb):
    """Live hostile projectiles: (x, y, vx, vy, damage)."""
    out = []
    for k in range(32):
        e = EN + k * 28
        if pb.memory[e] == 1 and pb.memory[e + 1] & 1:
            vx, vy = pb.memory[e + 10], pb.memory[e + 11]
            out.append((get16(pb, e + 3), get16(pb, e + 7),
                        vx - 256 if vx > 127 else vx, vy - 256 if vy > 127 else vy,
                        pb.memory[e + 26]))
    return out


def quiet(pb):
    """Drop every entity but projectiles, so only the sentry acts."""
    for k in range(32):
        e = EN + k * 28
        if pb.memory[e] != 1:
            for o in range(28):
                pb.memory[e + o] = 0


def hero(pb, cx, cy):
    """Stand the hero's hurtbox middle at world pixel (cx, cy), full health."""
    put16(pb, PL + 9, cx - 8)
    put16(pb, PL + 11, cy - 12)
    pb.memory[PL + 1] = pb.memory[PL + 2] = 24
    pb.memory[PL + 15] = 0


def sprites(pb):
    """(tile, palette-and-bank bits) of every shown sentry OBJ: the hardware's
    table. The shadow one can be half built when a frame ends."""
    out = []
    for k in range(40):
        y, x, t, p = (pb.memory[OAM + k * 4 + j] for j in range(4))
        if t in (EYE, PUPIL, DOT) and 0 < y < 160 and 0 < x < 168:
            out.append((t, p & 0x0F))
    return out


def stand_spot(pb, mx, my, dist, bearings=None):
    """A hero middle at `dist` px from the dome's middle with floor under it
    and floor on the straight line between them; the first clear bearing of
    `bearings` (degrees; default every 22.5)."""
    for deg in (bearings or [b * 22.5 for b in range(16)]):
        a = math.radians(deg)
        cx, cy = int(mx + dist * math.cos(a)), int(my + dist * math.sin(a))
        # The sprite around a hurtbox middle: x -8..+7, y -12..+3.
        cells = {((cx + dx) >> 3, (cy + dy) >> 3)
                 for dx in (-8, 0, 7) for dy in (-12, -4, 3)}
        steps = [(int(mx - 1 + (cx - mx + 1) * s / 16) >> 3,
                  int(my - 1 + (cy - my + 1) * s / 16) >> 3) for s in range(4, 17)]
        tiles = [world_tile(pb, x, y) for x, y in cells | set(steps)]
        if all(t in FLOORS for t in tiles):
            return cx, cy
    raise AssertionError(f"no clear spot {dist}px from the sentry")


def run_until(pb, cond, frames, frames_out=None):
    for n in range(frames):
        pb.tick()
        quiet(pb)
        if frames_out is not None and n % 2 == 0:
            frames_out.append(pb.screen.image.copy())
        if cond():
            return n + 1
    return None


def wait_lock(pb, frames=320, frames_out=None):
    return run_until(pb, lambda: sentry(pb)["phase"] == 1, frames, frames_out)


def dome_pattern(pb, x, y, art):
    """The dome on screen is the quarter mirrored into a 2x2 from bank 1:
    pixels the art gives one colour index share one colour, and different
    indices differ (the eye OBJ covers the middle 8x8, so it is skipped)."""
    q = [[int(c) for c in row] for row in art["body_quarter"]]
    want = [[q[j if j < 8 else 15 - j][i if i < 8 else 15 - i] for i in range(16)]
            for j in range(16)]
    sx, sy = x * 8 - pb.memory[CAM_X], y * 8 - pb.memory[CAM_Y]
    assert 0 <= sx <= 144 and 0 <= sy <= 112, ("dome off screen", sx, sy)
    img = pb.screen.image.convert("RGB")
    seen = {}
    for j in range(16):
        for i in range(16):
            if 4 <= i < 12 and 4 <= j < 12:
                continue
            seen.setdefault(want[j][i], set()).add(img.getpixel((sx + i, sy + j)))
    assert all(len(c) == 1 for c in seen.values()), f"dome pixels mixed: {seen}"
    colours = [next(iter(c)) for c in seen.values()]
    assert len(set(colours)) == len(colours), f"dome indices share a colour: {seen}"


placements = []


def placement_probe(pb, _tiles):
    s = sentry(pb)
    placements.append((s["count"], s["x"], s["y"]))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    art = json.loads(SRC.read_text())
    want_bg = tile_2bpp(art["body_quarter"], "0123")
    want_obj = sum((tile_2bpp(art[k], ".123") for k in ("beam", "eye", "pupil", "dot")), [])
    report = {}

    def probe(pb, _tiles):
        s = sentry(pb)
        placements.append((s["count"], s["x"], s["y"]))
        assert s["count"] == 1, s
        x, y = s["x"], s["y"]
        foot = [world_tile(pb, x + i, y + j) for j in (0, 1) for i in (0, 1)]
        assert foot == [BGT_SENTRY] * 4, (x, y, foot)
        w, h = pb.memory[addr("_room_world_width")] >> 3, pb.memory[addr("_room_world_height")] >> 3
        doors = [(i, j) for j in range(h) for i in range(w) if world_tile(pb, i, j) == DOOR]
        near = [d for d in doors if abs(d[0] - x) <= 6 and abs(d[1] - y) <= 6]
        assert not near, f"sentry {x, y} within six tiles of doors {near}"
        # Art in VRAM bank 1: the dome's BG quarter (tile 8, $8800 mode) and
        # the three OBJ tiles.
        got_bg = [pb.memory[1, 0x9080 + i] for i in range(16)]
        got_obj = [pb.memory[1, 0x8000 + (EYE - 1) * 16 + i] for i in range(64)]
        assert got_bg == want_bg, "dome quarter missing from BG VRAM bank 1"
        assert got_obj == want_obj, "beam/eye/pupil/dot missing from OBJ VRAM bank 1"

        # The count is its own byte, never in the scratch a pocket owns.
        assert not REACH <= COUNT < REACH + 680, hex(COUNT)

        mx, my = x * 8 + 8, y * 8 + 8
        quiet(pb)
        # Sweep: out of range, the eye sweeps with its cone, calm.
        far = stand_spot(pb, mx, my, 80)
        hero(pb, *far)
        run_until(pb, lambda: False, 90)   # the camera follows the teleport
        heads, seen = [], []

        def look():
            heads.append(sentry(pb)["head"])
            seen.append(sprites(pb))
            return False
        assert run_until(pb, look, 64) is None
        assert sentry(pb)["phase"] == 0, sentry(pb)
        assert len(set(heads)) > 32, "the eye does not sweep"
        assert all((EYE, CALM) in f and (PUPIL, CALM) in f for f in seen), seen[-1]
        dots = max(sum(1 for t, _ in f if t == DOT) for f in seen)
        assert dots >= 2, f"no cone dots while sweeping: {seen[-1]}"
        pb.screen.image.save(OUT / "sweep.png")
        # Out of range for a full turn: no lock.
        assert wait_lock(pb, 300) is None, "locked on a hero 80 px away"

        # Lock: the eye and the line flash hot; then rest, with no cone.
        spot = stand_spot(pb, mx, my, 40)
        hero(pb, *spot)
        s0 = sentry(pb)
        n = wait_lock(pb, 320)
        assert n is not None, f"no lock on a hero 40 px away at {spot}"
        shown = []
        run_until(pb, lambda: shown.append(sprites(pb)), LOCK_FRAMES - 6)
        assert any((EYE, HOT) in f for f in shown), "the eye never flashed hot"
        assert any(sum(q == (DOT, HOT) for q in f) >= 2 for f in shown), "no hot line"
        dome_pattern(pb, x, y, art)
        pb.screen.image.save(OUT / "lock.png")
        assert run_until(pb, lambda: sentry(pb)["phase"] == 2, 80) is not None, "it never rested"
        hero(pb, *far)
        run_until(pb, lambda: False, 2)
        assert sum(1 for t, _ in sprites(pb) if t == DOT) == 0, "cone drawn at rest"
        assert run_until(pb, lambda: sentry(pb)["phase"] == 0, REST_FRAMES + 4) is not None
        report.update(lock_after=n, spot=spot)

        # Blast art (a Basilisk or Fuse Hurler wave) overwrites the eye's
        # tiles: the sentry sleeps, drawing nothing and never locking.
        run_until(pb, lambda: sentry(pb)["phase"] == 0, REST_FRAMES + 4)
        pb.memory[BAS_ART] = 4
        hero(pb, *spot)
        assert run_until(pb, lambda: bool(sprites(pb)) or sentry(pb)["phase"] != 0,
                         300) is None, "a sleeping sentry drew or locked"
        pb.memory[BAS_ART] = 0

        report.update(sentry=s0)

    generated_room(ROOM[0], seed=SEED, local_room=ROOM[1], probe=probe)
    generated_room(ROOM[0], seed=SEED, local_room=ROOM[1], probe=placement_probe)
    assert placements[0] == placements[1], f"revisit moved the sentry: {placements}"

    for cell in FROST_CELLS:
        generated_room(3, seed=SEED, local_room=cell, probe=placement_probe)
        assert placements[-1][0] == 0, f"Frost Vault cell {cell} has a sentry"

    print("trap sentry:", report)
    print("PASS test_trap_sentry")
    return 0


if __name__ == "__main__":
    sys.exit(main())
