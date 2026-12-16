#!/usr/bin/env python3
"""Drift lanes (#1381): bands of chevron floor that carry the hero and walking
enemies, and flip direction on a telegraphed beat.

A lane is 2 tiles wide and 6-10 long (BGT_DRIFT_H 105 / BGT_DRIFT_V 106,
drawn from VRAM bank 1 in the crystal palette). Its state is one byte,
_reach_queue + 641 (src/game/trap_drift.h): bit 7 live, bit 6 the drift
runs toward -x / -y, bits 0..5 the beat in units of 8 passes. Every 40
units it flips; the last 8 are the warning, when the chevrons flash the
coming direction.

Rooms are real generated dungeon cells (seed 0xCAFE1234):
  placement  lanes are rectangles 2 wide and 6-10 long, on plain floor with a
             floor-or-scenery ring, 4+ tiles from every door, clear of the
             hero's arrival, every enemy, the cross lanes and every hazard;
             a second boot builds the same lanes; the build costs at most
             DRIFT_BUILD_FRAMES frames
  carry      the hero rides a lane, walls stop the ride, the ride ends where
             the lane does, walking against it still makes way
  enemy      an enemy on a lane is carried (A/B: the same state with the
             lanes switched off)
  beat       flips every 320 passes, the warning lasts 64, and the VRAM art
             scrolls the live way and flashes the coming way
  never      Frost Vault, Shadow Keep and the Tone Path pocket have no lanes
             (the pocket's share of byte 641 is left alone)
Writes builds/trap-drift-<sha>/ with stills and capture.json; --gif PATH
writes the capture GIF.
"""
import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

from test_stage_archetypes import (ROM, NOI, boot_to_stage, enter_cell,
                                   select_rom_topology, symbol_addresses)
from test_stage_events import (BOTTOM, EXT, PL, TM, addr, clear_entities,
                               put16, world_tile)
from profile_calls import CYCLES_PER_FRAME, Profiler

ap = argparse.ArgumentParser()
ap.add_argument("--gif", type=Path, help="also write the capture GIF here")
args = ap.parse_args()

DRIFT_H, DRIFT_V = 105, 106
BGA_DRIFT = 2 | 0x08                     # BGPAL_CRYSTAL | VRAM bank 1
PLAIN = {1, 19, 20}
RING = PLAIN | {2, 21, 22, 23}            # floor, wall, pillar, crystal, rubble
# magma glow, pit, lava, spikes, launcher, and the Rift Sink's seal (45..48)
HAZARD = {4, 5, 6, 31, 125, 45, 46, 47, 48}
BGT_DOOR = 3
LIVE, NEG, BEAT = 0x80, 0x40, 0x3F
BEAT_UNITS, WARN_UNIT = 40, 32
DRIFT_BUILD_FRAMES = 12                   # measured 3-9 (see the spec)
Q = addr("_reach_queue")
STATE = Q + 641
SEED = 0xCAFE1234
GT_TWO_H = (6, SEED, 11)                  # Golden Temple: two across lanes
GT_PRESSES = (6, SEED, 13)                # Golden Temple: a lane among two presses
DOWN_V = (7, SEED, 16)                    # Bloodmoon: a down lane (#1416: Void Sanctum cell 8 now has a pivot)
# A spike wheel's room that still lays lanes, clear of the wheel's sweep
# (#1407: the room mark read as a swell count used to turn every lane down).
WHEEL_ROOM = (6, 0x0BADF00D, 3)
TONE = (6, SEED, 7)                       # Golden Temple's Tone Path pocket

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-drift-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif_frames = []


def banked(name):
    v = int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)
    return v >> 16, v & 0xFFFF


def get16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def hero_xy(pb):
    return get16(pb, PL + 9), get16(pb, PL + 11)


def feet(pb):
    x, y = hero_xy(pb)
    return (x + 8) >> 3, (y + 12) >> 3


# Wall slots (trap_hazards.h: trap_state_t at reach_queue 642) and Glare
# Sentry domes (trap_sentry.h, reach_queue 627), read where placement sees
# them. The footprints are written out here from the trap code's own
# geometry, independently of trap_slot_box, so the test checks that too.
TRAP_SLOTS = addr("_reach_queue") + 642
SENTRY_S = addr("_reach_queue") + 627
FACE_DX, FACE_DY = (1, 1, 0, 0), (0, 0, 1, 1)
IN_DX, IN_DY = (0, 0, 1, -1), (1, -1, 0, 0)
SHEAR_RUN = 8


def has_sym(name):
    return re.search(rf"DEF {name} ", NOI) is not None


def hazard_boxes(pb):
    """[(kind, x0, y0, x1, y1)] for every wall slot and sentry dome."""
    out = []
    n = pb.memory[TRAP_SLOTS + 5]
    for i in range(min(n, 4)):
        x, y = pb.memory[TRAP_SLOTS + 6 + i], pb.memory[TRAP_SLOTS + 10 + i]
        st = pb.memory[TRAP_SLOTS + 14 + i]
        kind, d = st & 0xB0, (st >> 2) & 3
        if kind == 0x00:      # wall spikes: two faces and a 3-deep apron
            b = (x, y, x + FACE_DX[d] + IN_DX[d] * 3, y + FACE_DY[d] + IN_DY[d] * 3)
        elif kind == 0x10:    # a press plate
            b = (x, y, x + 1, y + 1)
        elif kind == 0x20:    # a shear's housing and run
            b = (x, y, x + IN_DX[d] * (SHEAR_RUN + 1) + FACE_DX[d],
                 y + IN_DY[d] * (SHEAR_RUN + 1) + FACE_DY[d])
        elif kind == 0x30:    # a pendulum's swing
            b = (x - 3, y - 3, x + 4, y + 4)
        elif kind == 0x80:    # a pivot floor
            b = (x - 1, y - 1, x + 4, y + 4)
        elif kind == 0x90:    # a fault line (#1382) cracks plain floor only,
            b = (255, 255, 255, 255)  # never a lane's tiles: it claims nothing
        else:                 # unknown: lanes must stay out of the room
            b = (0, 0, 255, 255)
        out.append((hex(kind), min(b[0], b[2]), min(b[1], b[3]),
                    max(b[0], b[2]), max(b[1], b[3])))
    if has_sym("_trap_sentry_count"):
        for i in range(min(pb.memory[addr("_trap_sentry_count")], 2)):
            x, y = pb.memory[SENTRY_S + i], pb.memory[SENTRY_S + 2 + i]
            out.append(("sentry", x, y, x + 1, y + 1))
    # #1407: byte 667 is magma_count or a room mark. A spike wheel (0x80)
    # sweeps hx-3..hx+4 round its 2x2 hub; a thorn bloom (0x81) px-r..
    # px+1+r round its pod; an unknown mark keeps lanes out of the room.
    mc = pb.memory[Q + 667]
    if mc == 0x80:
        hx, hy = pb.memory[Q + 608], pb.memory[Q + 609]
        out.append(("wheel", hx - 3, hy - 3, hx + 4, hy + 4))
    elif mc == 0x81:
        px, py, r = (pb.memory[Q + 608], pb.memory[Q + 609],
                     pb.memory[Q + 616])
        out.append(("thorn", px - r, py - r, px + 1 + r, py + 1 + r))
    elif mc > 0x81:
        out.append(("mark?", 0, 0, 255, 255))
    return out


def enemies_now(pb):
    found = []
    for i in range(32):
        e = addr("_entities") + 28 * i
        if pb.memory[e] == 2 and pb.memory[e + 1] & 1:
            found.append((get16(pb, e + 3), get16(pb, e + 7)))
    return found


def set_world_tile(pb, x, y, t):
    """Write the compact/extension/bottom backing store (world_tile's inverse)."""
    if y < 17:
        if x < 20:
            pb.memory[TM + y * 20 + x] = t
        else:
            pb.memory[EXT + y * 11 + x - 20] = t
    else:
        pb.memory[BOTTOM + (y - 17) * 31 + x] = t


def park_hero(pb, tx, ty):
    """Feet centre in the middle of tile (tx, ty)."""
    put16(pb, PL + 9, tx * 8 - 8 + 4)
    put16(pb, PL + 11, ty * 8 - 12 + 4)


def dims(pb):
    return (pb.memory[addr("_room_world_width")] >> 3,
            pb.memory[addr("_room_world_height")] >> 3)


def lanes(pb):
    """Each lane as (kind, x0, y0, x1, y1, cells), by 4-connected component."""
    W, H = dims(pb)
    seen, found = set(), []
    for y in range(H):
        for x in range(W):
            t = world_tile(pb, x, y)
            if t not in (DRIFT_H, DRIFT_V) or (x, y) in seen:
                continue
            stack, cells = [(x, y)], set()
            while stack:
                cx, cy = stack.pop()
                if (cx, cy) in cells or not (0 <= cx < W and 0 <= cy < H):
                    continue
                if world_tile(pb, cx, cy) != t:
                    continue
                cells.add((cx, cy))
                stack += [(cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)]
            seen |= cells
            xs, ys = [c[0] for c in cells], [c[1] for c in cells]
            found.append((t, min(xs), min(ys), max(xs), max(ys), cells))
    return found


def enter(room, hooks=None):
    stage, seed, cell = room
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    pb, _ram, _entry = boot_to_stage(ROM, addrs, stage, "normal", 0)
    if hooks:
        hooks(pb)
    enter_cell(pb, addrs, stage, seed, cell)
    return pb


def step(pb, n=1, hp=None, clear=True):
    for _ in range(n):
        pb.tick()
        if clear:
            clear_entities(pb)
        if hp is not None:
            pb.memory[PL + 2] = hp
            pb.memory[PL + 15] = 0


def grab(pb):
    gif_frames.append(pb.screen.image.copy().convert("RGB"))


def art_rows():
    """The eight scrolled frames of every art tile, as trap_drift.c builds them."""
    text = Path("src/game/trap_drift_art.h").read_text()

    def table(name):
        body = text[text.index(name):]
        nums = [int(t, 16) for t in re.findall(r"0x[0-9A-F]{2}", body)[:64]]
        return [nums[i * 16:(i + 1) * 16] for i in range(4)]
    art, flash = table("drift_art["), table("drift_flash_art[")

    def h_frames(tile, neg):
        res = []
        for o in range(8):
            if neg:
                res.append([((b << o) | (b >> (8 - o))) & 0xFF for b in tile])
            else:
                res.append([((b >> o) | (b << (8 - o))) & 0xFF for b in tile])
        return res

    def v_frames(tile, neg):
        res = []
        for o in range(8):
            rows = []
            for r in range(8):
                src = (r + o) & 7 if neg else (r - o) & 7
                rows += tile[src * 2:src * 2 + 2]
            res.append(rows)
        return res
    RIGHT, LEFT, DOWN, UP = range(4)
    return {
        ("h", 0, "art"): h_frames(art[RIGHT], 0), ("h", 1, "art"): h_frames(art[LEFT], 1),
        ("v", 0, "art"): v_frames(art[DOWN], 0), ("v", 1, "art"): v_frames(art[UP], 1),
        ("h", 0, "flash"): h_frames(flash[RIGHT], 0), ("h", 1, "flash"): h_frames(flash[LEFT], 1),
        ("v", 0, "flash"): v_frames(flash[DOWN], 0), ("v", 1, "flash"): v_frames(flash[UP], 1),
    }


def vram_tile(pb, tile):
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
    return [pb.memory[1, base + 16 * tile + i] for i in range(16)]


def check_art_header():
    r = subprocess.run([sys.executable, "scripts/gen_drift_art.py", "--check"],
                       capture_output=True, text=True)
    records.append(dict(case="art-header", out=r.stdout.strip()))
    assert r.returncode == 0, r.stdout + r.stderr


def placement():
    def check(room, tag):
        prof = {}

        def hooks(pb):
            # Inclusive cycles of trap_drift_prepare (entry to its real
            # return site), with profile_calls.py's profiler.
            p = Profiler(pb)
            b, a = banked("_trap_drift_prepare")
            p.install({"trap_drift_prepare": (b, a)})
            p.active = True
            prof["p"] = p

            # The enemies where placement sees them (they walk afterwards),
            # taken on the profiler's own entry hook.
            enter_fn = p._enter

            def snap(name, sp, now):
                prof["enemies"] = enemies_now(pb)
                prof["slots"] = hazard_boxes(pb)
                enter_fn(name, sp, now)
            p._enter = snap
        pb = enter(room, hooks)
        prof["p"].active = False
        cost = {"frames": prof["p"].incl["trap_drift_prepare"] / CYCLES_PER_FRAME,
                "calls": prof["p"].calls["trap_drift_prepare"]}
        W, H = dims(pb)
        hero = feet(pb)
        enemies = prof["enemies"]
        ls = lanes(pb)
        state = pb.memory[STATE]
        rec = dict(case="placement", room=tag, state=state, hero=hero,
                   build_frames=round(cost["frames"], 2), prepares=cost["calls"],
                   lanes=[dict(kind=t, box=[x0, y0, x1, y1]) for t, x0, y0, x1, y1, _ in ls])
        rec["slots"] = prof["slots"]
        records.append(rec)
        assert state & LIVE, rec
        assert 1 <= len(ls) <= 2, rec
        # Every build on the way in prepares; together they stay in budget.
        assert cost["calls"] >= 1 and cost["frames"] <= DRIFT_BUILD_FRAMES, rec
        for t, x0, y0, x1, y1, cells in ls:
            w, h = x1 - x0 + 1, y1 - y0 + 1
            assert len(cells) == w * h, (rec, "not a rectangle")
            assert (t == DRIFT_H and h == 2 and 6 <= w <= 10) or \
                   (t == DRIFT_V and w == 2 and 6 <= h <= 10), (rec, w, h)
            # Ring: floor or solid scenery.
            for y in range(y0 - 1, y1 + 2):
                for x in range(x0 - 1, x1 + 2):
                    if not (x0 <= x <= x1 and y0 <= y <= y1):
                        assert world_tile(pb, x, y) in RING, (rec, "ring", x, y)
            # Doors: four tiles clear.
            for y in range(max(0, y0 - 4), min(H, y1 + 5)):
                for x in range(max(0, x0 - 4), min(W, x1 + 5)):
                    assert world_tile(pb, x, y) != BGT_DOOR, (rec, "door", x, y)
            # Hazards: three beside, four past either end.
            ex, ey = (4, 3) if t == DRIFT_H else (3, 4)
            for y in range(max(0, y0 - ey), min(H, y1 + ey + 1)):
                for x in range(max(0, x0 - ex), min(W, x1 + ex + 1)):
                    assert world_tile(pb, x, y) not in HAZARD, (rec, "hazard", x, y)
            # Wall slots and sentry domes, by area: a press plate and a
            # shear's run are plain floor at rest.
            for kind, bx0, by0, bx1, by1 in rec["slots"]:
                assert not (bx1 >= x0 - ex and bx0 <= x1 + ex
                            and by1 >= y0 - ey and by0 <= y1 + ey), \
                    (rec, "slot", kind, (bx0, by0, bx1, by1))
            # Not along a cross lane.
            assert not (t == DRIFT_V and x0 <= 10 and x1 >= 9), rec
            assert not (t == DRIFT_H and y0 <= 9 and y1 >= 8), rec
            # The hero's arrival and every enemy are clear of it.
            assert not (x0 - 4 <= hero[0] <= x1 + 4 and y0 - 4 <= hero[1] <= y1 + 4), rec
            for exy in enemies:
                ex0, ey0 = exy
                assert not (ex0 + 16 > (x0 - 1) * 8 and ex0 < (x1 + 2) * 8
                            and ey0 + 16 > (y0 - 1) * 8 and ey0 < (y1 + 2) * 8), (rec, "enemy", exy)
            # Drawn from bank 1 in the crystal palette.
            ox = pb.memory[addr("_room_bg_origin_x")]
            oy = pb.memory[addr("_room_bg_origin_y")]
            mapbase = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
            mx, my = (ox + x0) & 31, (oy + y0) & 31
            attr = pb.memory[1, mapbase + my * 32 + mx]
            rec.setdefault("attrs", []).append(attr)
            assert attr & 0x0F == BGA_DRIFT, (rec, "attr", hex(attr))
        pb.screen.image.save(str(out / f"placed-{tag}.png"))
        boxes = sorted(tuple(l["box"]) for l in rec["lanes"])
        pb.stop(save=False)
        return boxes

    first = check(GT_TWO_H, "temple-11")
    check(GT_PRESSES, "temple-13")
    check(DOWN_V, "blood-16")
    check(WHEEL_ROOM, "temple-wheel")
    # A revisit or a Continue builds the same lanes (a fresh boot here).
    again = check(GT_TWO_H, "temple-11-again")
    assert first == again, (first, again)


def carry():
    pb = enter(GT_PRESSES)
    ls = lanes(pb)
    h_lane = next(l for l in ls if l[0] == DRIFT_H)
    _, x0, y0, x1, y1, _ = h_lane
    mid = (x0 + x1) // 2
    clear_entities(pb)
    park_hero(pb, mid, y0)
    step(pb, 2, hp=20)
    # Wait for the start of a fresh beat so the ride has time before a flip.
    while pb.memory[STATE] & BEAT != 1:
        park_hero(pb, mid, y0)
        step(pb, hp=20)
    neg = 1 if pb.memory[STATE] & NEG else 0
    d = -1 if neg else 1
    park_hero(pb, mid, y0)
    step(pb, hp=20)
    x_start, y_start = hero_xy(pb)
    xs = []
    for f in range(40):
        step(pb, hp=20)
        xs.append(hero_xy(pb)[0])
    rec = dict(case="carry", lane=[x0, y0, x1, y1], neg=neg, x_start=x_start, xs=xs)
    records.append(rec)
    moved = (xs[-1] - x_start) * d
    rec["moved"] = moved
    # 1 px every other pass: about 20 px in 40 passes (lag can drop a few).
    assert 14 <= moved <= 21, rec
    assert hero_xy(pb)[1] == y_start, rec
    assert all((b - a) * d >= 0 for a, b in zip([x_start] + xs, xs)), rec

    # The ride ends where the lane does: feet a tile past the end at most.
    for _ in range(300):
        step(pb, hp=20)
        if pb.memory[STATE] & BEAT >= WARN_UNIT - 1:
            break
    fx = feet(pb)[0]
    end_x = x1 if d > 0 else x0
    rec["ride_end_feet"] = fx
    assert (fx - end_x) * d in (0, 1), rec
    step(pb, 16, hp=20)

    # A wall in the lane stops the carry (the step's own collision).
    while pb.memory[STATE] & BEAT != 1:
        step(pb, hp=20)
    neg = 1 if pb.memory[STATE] & NEG else 0
    d = -1 if neg else 1
    wall_x = mid + 3 * d
    for wy in (y0, y0 + 1):
        set_world_tile(pb, wall_x, wy, 2)
    park_hero(pb, mid, y0)
    step(pb, 50, hp=20)
    held = hero_xy(pb)[0]
    step(pb, 20, hp=20)
    rec["wall"] = dict(wall_x=wall_x, d=d, held=held, after=hero_xy(pb)[0])
    assert held == hero_xy(pb)[0], rec
    edge = held + (13 if d > 0 else 2)          # the feet box's leading column
    assert ((wall_x * 8 - edge) if d > 0 else (edge - (wall_x * 8 + 7))) > 0, rec
    for wy in (y0, y0 + 1):
        set_world_tile(pb, wall_x, wy, DRIFT_H)

    # Walking against the drift still makes way.
    while pb.memory[STATE] & BEAT != 1:
        step(pb, hp=20)
    neg = 1 if pb.memory[STATE] & NEG else 0
    d = -1 if neg else 1
    park_hero(pb, mid, y0)
    step(pb, hp=20)
    xa = hero_xy(pb)[0]
    btn = "left" if d > 0 else "right"
    pb.button_press(btn)
    for f in range(30):
        step(pb, hp=20)
    pb.button_release(btn)
    against = (xa - hero_xy(pb)[0]) * d
    rec["against"] = against
    assert against >= 8, rec
    pb.stop(save=False)


def enemy_carry():
    pb = enter(DOWN_V)
    ls = lanes(pb)
    v_lane = next(l for l in ls if l[0] == DRIFT_V)
    _, x0, y0, x1, y1, _ = v_lane
    while pb.memory[STATE] & BEAT != 1:
        pb.tick()
        pb.memory[PL + 2] = 20
    # The hero waits far from the lane; one enemy stands on its middle.
    E = addr("_entities")
    idx = None
    for i in range(32):
        if pb.memory[E + 28 * i] == 2 and pb.memory[E + 28 * i + 1] & 1:
            idx = i
            break
    assert idx is not None, "the fixture room has enemies"
    for i in range(32):
        if i != idx and pb.memory[E + 28 * i] == 2:
            pb.memory[E + 28 * i + 1] = 0
    e = E + 28 * idx
    ey0 = (y0 + 2) * 8 - 12 + 4
    put16(pb, e + 3, x0 * 8 - 8 + 4 + 4)
    put16(pb, e + 7, ey0)
    neg = 1 if pb.memory[STATE] & NEG else 0
    d = -1 if neg else 1
    snap = io.BytesIO()
    pb.save_state(snap)
    runs = {}
    for mode in ("live", "off"):
        snap.seek(0)
        pb.load_state(snap)
        if mode == "off":
            pb.memory[STATE] = 0
        ys = []
        for _ in range(24):
            pb.tick()
            pb.memory[PL + 2] = 20
            ys.append(get16(pb, e + 7))
        runs[mode] = ys
    diff = (runs["live"][-1] - runs["off"][-1]) * d
    rec = dict(case="enemy", lane=[x0, y0, x1, y1], enemy_kind=pb.memory[e + 17],
               neg=neg, live=runs["live"], off=runs["off"], diff=diff)
    records.append(rec)
    assert diff >= 6, rec
    pb.stop(save=False)


def beat():
    pb = enter(GT_TWO_H)
    art = art_rows()
    ls = lanes(pb)
    _, x0, y0, x1, y1, _ = ls[0]
    park_far = (x0 + 1, y0 - 3)
    flips, warn_len = [], []
    seen = {"art": 0, "art_in_warn": 0, "flash": 0, "other": 0}
    flash_dir_ok = True
    in_warn = 0
    last = pb.memory[STATE]
    loops = addr("_loop_frame_counter")
    lp = lambda: pb.memory[loops] | (pb.memory[loops + 1] << 8)
    l_prev = lp()
    passes = 0
    for f in range(1500):
        park_hero(pb, *park_far)
        step(pb, hp=20)
        l_now = lp()
        passes += (l_now - l_prev) & 0xFFFF
        l_prev = l_now
        s = pb.memory[STATE]
        neg = 1 if s & NEG else 0
        if (s ^ last) & NEG:
            flips.append(passes)
            if in_warn:
                warn_len.append(in_warn)
            in_warn = 0
        if s & BEAT >= WARN_UNIT:
            in_warn += 1
        tile = vram_tile(pb, DRIFT_H)
        if tile in art[("h", neg, "art")]:
            seen["art"] += 1
            if s & BEAT >= WARN_UNIT:
                seen["art_in_warn"] += 1
        elif tile in art[("h", 1 - neg, "flash")]:
            seen["flash"] += 1
            if s & BEAT < WARN_UNIT - 1:
                flash_dir_ok = False
        else:
            # The flip pass carries, it does not upload, so for a pass the
            # tile still shows the old frame against the new direction.
            seen["other"] += 1
        if s & BEAT == WARN_UNIT + 4 and not (out / "warning.png").exists():
            pb.screen.image.save(str(out / "warning.png"))
        last = s
        if len(flips) >= 3:
            break
    gaps = [b - a for a, b in zip(flips, flips[1:])]
    rec = dict(case="beat", flips_at=flips, gaps=gaps, warn_frames=warn_len, art=seen,
               flash_only_in_warning=flash_dir_ok)
    records.append(rec)
    assert len(flips) >= 3, rec
    # 40 units of 8 passes between flips, give or take the first unit.
    assert all(312 <= g <= 328 for g in gaps), rec
    # The warning lasts at least a second of frames before every flip.
    assert warn_len and all(w >= 60 for w in warn_len), rec
    # Outside the warning the tile is the live way's art (scrolled); in it,
    # the flash frames point the coming way.
    assert seen["flash"] >= 20 and seen["art_in_warn"] >= 20, rec
    assert flash_dir_ok, rec
    assert seen["other"] <= 6, rec
    pb.stop(save=False)


def never():
    def none_in(room, tag):
        pb = enter(room)
        ls = lanes(pb)
        rec = dict(case="never", room=tag, state=pb.memory[STATE], lanes=len(ls))
        records.append(rec)
        assert not ls and not (pb.memory[STATE] & LIVE), rec
        pb.stop(save=False)
    # The Tone Path: drift leaves byte 641 to the pocket (its `inside`, 0/1).
    none_in(TONE, "tone-path")
    for cell in (2, 4, 8, 11, 13):
        none_in((3, SEED, cell), f"frost-{cell}")
    for cell in (4, 11):
        none_in((5, SEED, cell), f"keep-{cell}")


def showcase():
    """The GIF: the hero rides the long lane, the chevrons flash the coming
    way, the lane flips and carries the hero back."""
    pb = enter(GT_TWO_H)
    _, x0, y0, x1, y1, _ = max(lanes(pb), key=lambda l: l[3] - l[1])
    clear_entities(pb)
    # Start at the lane's upstream end half a second before the warning:
    # 96 passes to the flip carry the hero 48 px, still on a 10-tile lane.
    while pb.memory[STATE] & BEAT != WARN_UNIT - 4:
        park_hero(pb, (x0 + x1) // 2, y0)
        step(pb, hp=20)
    d = -1 if pb.memory[STATE] & NEG else 1
    park_hero(pb, x1 - 1 if d < 0 else x0 + 1, y0)
    flipped = 0
    for f in range(420):
        step(pb, hp=20)
        if f % 3 == 0:
            grab(pb)
        if pb.memory[STATE] & BEAT == 0:
            flipped += 1
        if flipped and pb.memory[STATE] & BEAT == 12:
            break
    pb.stop(save=False)


try:
    check_art_header()
    placement()
    carry()
    enemy_carry()
    beat()
    never()
    if args.gif:
        showcase()
    print("[trap-drift] PASS lanes place clear of doors, spawns and hazards, carry the "
          "hero and enemies, stop at walls, flip on a flashed beat; none in Frost Vault, "
          "Shadow Keep or the Tone Path")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
    if args.gif and gif_frames:
        args.gif.parent.mkdir(parents=True, exist_ok=True)
        big = [f.resize((f.width * 2, f.height * 2), 0) for f in gif_frames]
        big[0].save(args.gif, save_all=True, append_images=big[1:],
                    duration=66, loop=0, optimize=True)
        print(f"[trap-drift] GIF {args.gif} ({len(big)} frames)")
