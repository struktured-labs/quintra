#!/usr/bin/env python3
"""Spike wheels (#1376): a solid 2x2 hub with one arm of spiked balls (two
opposite arms from Shadow Keep on) that snaps round it through eight angles,
clockwise or counter-clockwise, showing a shadow where it lands next.

The wheel is BG tiles only: hub BGT_PILLAR, ball BGT_WHEEL_BALL (26),
shadow BGT_WHEEL_SHADOW (27). Its state lives at _reach_queue + 608 when
byte + 667 is 0x80 (src/game/trap_magma.h). Rooms are real generated
dungeon cells. Writes builds/trap-wheel-<sha>/ with stills and capture.json;
--gif PATH assembles the capture GIF.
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

BGT_FLOOR, BGT_DOOR, BGT_PILLAR, BALL, SHADOW = 1, 3, 21, 26, 27
Q = addr("_reach_queue")
WS, MARK = Q + 608, Q + 667
WHEEL_MARK = 0x80
# (stage, seed, cell): rooms these seeds give a wheel.
FROST = (3, 0xCAFE1234, 11)       # Frost Vault, one arm, counter-clockwise
# Void Sanctum, two arms, counter-clockwise. Toxic Mire rolls thorn blooms
# first (#1383), and pit fields (#1379) took Golden Temple cell 3's open
# square. Cell 23 of this seed swept its arms across a pendulum's swing
# until #1439 (it holds a thorn bloom now), and no Void Sanctum cell of six
# seeds gives a clockwise pair, which TWO covers.
VOID = (8, 0x0BADF00D, 25)
TWO = (7, 0xCAFE1234, 17)         # Bloodmoon, two opposite arms (Shadow Keep cell 8 now holds a pivot floor, #1378)
EMBER = (2, 0xCAFE1234, 3)        # Ember Depths: never a wheel

ARM_DX = [(1, 1, 1), (2, 3), (2, 3, 4), (2, 3), (0, 0, 0), (-1, -2), (-1, -2, -3), (-1, -2)]
ARM_DY = [(-1, -2, -3), (-1, -2), (1, 1, 1), (2, 3), (2, 3, 4), (2, 3), (0, 0, 0), (-1, -2)]

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-wheel-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif_frames = []


def get16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def wheel(pb):
    m = pb.memory
    assert m[MARK] == WHEEL_MARK, f"no wheel (byte 667 = {m[MARK]})"
    return dict(hx=m[WS], hy=m[WS + 1], angle=m[WS + 2], timer=m[WS + 3],
                dir=m[WS + 4], arms=m[WS + 5])


def arm_cells(w, angle):
    cells, a = [], angle
    for _ in range(w["arms"]):
        cells += [(w["hx"] + dx, w["hy"] + dy) for dx, dy in zip(ARM_DX[a], ARM_DY[a])]
        a = (a + 4) & 7
    return cells


def hub_cells(w):
    return [(w["hx"] + i, w["hy"] + j) for j in (0, 1) for i in (0, 1)]


def sweep(w):
    return [(w["hx"] + i, w["hy"] + j) for j in range(-3, 5) for i in range(-3, 5)]


def feet(pb):
    return ((get16(pb, PL + 9) + 8) >> 3, (get16(pb, PL + 11) + 12) >> 3)


def park(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def step(pb, n=1, hold_hp=None, grab_every=0):
    for i in range(n):
        pb.tick()
        clear_entities(pb)
        if hold_hp is not None:
            pb.memory[PL + 2] = hold_hp
        if grab_every and i % grab_every == 0:
            gif_frames.append(pb.screen.image.copy().convert("RGB"))


def wait_angle_change(pb, limit=200, **kw):
    a = pb.memory[WS + 2]
    for f in range(limit):
        step(pb, **kw)
        if pb.memory[WS + 2] != a:
            return f + 1
    return None


def check_placement(pb, label):
    w = wheel(pb)
    W = pb.memory[addr("_room_world_width")] >> 3
    H = pb.memory[addr("_room_world_height")] >> 3
    rec = dict(case=f"placement-{label}", wheel=w, hero=feet(pb))
    records.append(rec)
    assert all(world_tile(pb, x, y) == BGT_PILLAR for x, y in hub_cells(w)), rec
    arm = arm_cells(w, w["angle"])
    assert all(world_tile(pb, x, y) == BALL for x, y in arm), (rec, arm)
    for x, y in sweep(w):
        assert world_tile(pb, x, y) in (BGT_FLOOR, BGT_PILLAR, BALL, SHADOW), (rec, x, y)
    x0, y0 = w["hx"] - 3, w["hy"] - 3
    for y in range(max(0, y0 - 4), min(H, y0 + 12)):
        for x in range(max(0, x0 - 4), min(W, x0 + 12)):
            assert world_tile(pb, x, y) != BGT_DOOR, (rec, "door", x, y)
    assert feet(pb) not in sweep(w), rec
    return w


def rotation(fixture, label, want_dir, want_arms, steps=9, gif=False):
    def probe(pb, _tiles):
        w = check_placement(pb, label)
        assert w["dir"] == want_dir and w["arms"] == want_arms, w
        pb.screen.image.save(str(out / f"{label}-placed.png"))
        clear_entities(pb)
        park(pb, w["hx"] - 6, w["hy"] + 1)
        angles, gaps, shadow_lead = [w["angle"]], [], []
        for _ in range(steps):
            prev = pb.memory[WS + 2]
            nxt = (prev + w["dir"]) & 7
            lead = None
            for f in range(200):
                step(pb, hold_hp=20, grab_every=4 if gif else 0)
                park(pb, w["hx"] - 6, w["hy"] + 1)
                if lead is None and all(world_tile(pb, x, y) == SHADOW
                                        for x, y in arm_cells(w, nxt)):
                    lead = f
                if pb.memory[WS + 2] != prev:
                    gaps.append(f + 1)
                    break
            step(pb, 2, hold_hp=20)
            a = pb.memory[WS + 2]
            angles.append(a)
            shadow_lead.append(None if lead is None else gaps[-1] - lead)
            assert a == nxt, (label, angles)
            assert all(world_tile(pb, x, y) == BALL for x, y in arm_cells(w, a)), (label, a)
            assert all(world_tile(pb, x, y) == BGT_FLOOR
                       for x, y in arm_cells(w, prev)), (label, prev)
            if label == "frost" and len(angles) == 3:
                pb.screen.image.save(str(out / f"{label}-turning.png"))
        rec = dict(case=f"rotation-{label}", angles=angles, step_frames=gaps,
                   shadow_lead_frames=shadow_lead)
        records.append(rec)
        assert all(s is not None and s >= 20 for s in shadow_lead), rec
        assert min(gaps[1:]) >= 40, rec
    generated_room(fixture[0], seed=fixture[1], local_room=fixture[2], probe=probe)


def hurt():
    def probe(pb, _tiles):
        w = wheel(pb)
        clear_entities(pb)
        pb.memory[PL + 2] = 20
        park(pb, w["hx"] - 6, w["hy"] + 1)
        # Right after a step: the arm is lit and the next shadow far off.
        wait_angle_change(pb, hold_hp=20)
        step(pb, 3, hold_hp=20)
        a = pb.memory[WS + 2]
        bx, by = arm_cells(w, a)[0]
        pb.memory[PL + 15] = 0
        park(pb, bx, by)
        hurt_at = None
        for f in range(20):
            step(pb, grab_every=2)
            if pb.memory[PL + 2] < 20:
                hurt_at = f
                break
        step(pb, 12, grab_every=3)
        after = dict(hp=pb.memory[PL + 2], feet=feet(pb),
                     feet_tile=world_tile(pb, *feet(pb)), hurt_at=hurt_at)
        pb.screen.image.save(str(out / "hurt.png"))

        # The shadow is harmless: stand on it until the arm lands.
        pb.memory[PL + 2] = 20
        while pb.memory[WS + 3] > 20:
            step(pb, hold_hp=20)
            park(pb, w["hx"] - 6, w["hy"] + 1)
        nxt = (pb.memory[WS + 2] + w["dir"]) & 7
        sx, sy = arm_cells(w, nxt)[-1]
        pb.memory[PL + 15] = 0
        park(pb, sx, sy)
        on_shadow_hp = None
        for _ in range(10):
            step(pb)
            park(pb, sx, sy)
        on_shadow_hp = pb.memory[PL + 2]

        # The hub is solid: walking into it stops at its face.
        step(pb, 60, hold_hp=20)
        pb.memory[PL + 15] = 0
        park(pb, w["hx"] - 2, w["hy"] + 1)
        pb.button_press("right")
        for _ in range(40):
            pb.tick()
            clear_entities(pb)
            pb.memory[PL + 2] = 20
            pb.memory[PL + 15] = 30
        pb.button_release("right")
        hub_feet = feet(pb)

        # One half-heart left: a ball is death.
        wait_angle_change(pb, hold_hp=20)
        step(pb, 2, hold_hp=20)
        bx, by = arm_cells(w, pb.memory[WS + 2])[1]
        pb.memory[PL + 15] = 0
        pb.memory[PL + 2] = 1
        park(pb, bx, by)
        step(pb, 8)
        rec = dict(case="hurt", wheel=w, burn=after, on_shadow_hp=on_shadow_hp,
                   hub_feet=hub_feet, death_hp=pb.memory[PL + 2])
        records.append(rec)
        assert hurt_at is not None and after["hp"] == 19, rec
        assert on_shadow_hp == 20, rec
        assert hub_feet not in hub_cells(w), rec
        assert rec["death_hp"] == 0, rec
    generated_room(FROST[0], seed=FROST[1], local_room=FROST[2], probe=probe)


def never_in_ember():
    def probe(pb, _tiles):
        records.append(dict(case="ember", mark=pb.memory[MARK]))
        assert pb.memory[MARK] != WHEEL_MARK
    generated_room(EMBER[0], seed=EMBER[1], local_room=EMBER[2], probe=probe)


try:
    rotation(FROST, "frost", want_dir=7, want_arms=1, gif=True)
    rotation(VOID, "void-two-arms-ccw", want_dir=7, want_arms=2, steps=4)
    rotation(TWO, "two-arms", want_dir=1, want_arms=2, steps=4)
    hurt()
    never_in_ember()
    print("[trap-wheel] PASS hubs clear of doors and the entry, arms step through "
          "eight angles both ways behind a shadow, balls hurt, shadows and the "
          "hub don't; none in Ember Depths")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
    if args.gif and gif_frames:
        args.gif.parent.mkdir(parents=True, exist_ok=True)
        big = [f.resize((f.width * 2, f.height * 2), 0) for f in gif_frames]
        big[0].save(args.gif, save_all=True, append_images=big[1:],
                    duration=67, loop=0, optimize=True)
        print(f"[trap-wheel] GIF {args.gif} ({len(big)} frames)")
