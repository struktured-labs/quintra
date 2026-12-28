#!/usr/bin/env python3
"""Solmar's side and back views and his gear-tier colours (#1302), on the real ROM.

He is unlocked with the class-select code and plays with Sauran's attack (a
profile-native hero, so the slots differ from Sauran's own mapping), then
with Picsean's (its extra-view slots wrap past Vespine to Wolfkin's).

In each run:
- VRAM: his front poses sit in the attack hero's slot of every band, his side
  view in hero_dir_slot(class, 1) and his back view in hero_dir_slot(class, 2),
  in the idle, stride and Convergence bands (assets/solmar/views.json).
- Walking: facing south draws his front slot, east his side slot unflipped,
  west the same side slot flipped, north his back slot unflipped.
- His Convergence form turns as well (#1966): hero_pose takes that band's side
  slot, mirrored, facing west, and its back slot facing north. What the screen
  shows is test_hero_turns.py's.
- His face (#1768): in the idle and both down-facing strides, and in every
  gear look, both tall eyes and the mouth are on the head, in the same place.
  One stride used to have no eyes at all.
- Colours: class_palette_load_hero gives OBJ 1 his base colours at tier 0
  and his own three gear tiers at 1-3 (views.json); without his byte the
  same calls give the attack hero's own class_palettes.c rows.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with "pyboy==2.7.0" \\
        python scripts/test_solmar_views.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import test_hero_win_crowns as hw
import test_solmar as ts
from test_enemy_shot_shapes import Caller

ROOT = Path(__file__).resolve().parent.parent
VIEWS = json.loads((ROOT / "assets/solmar/views.json").read_text())
addr, press, check = hw.addr, hw.press, ts.check
PL, SCREEN = hw.PL, hw.SCREEN
LOAD_HERO = addr("_class_palette_load_hero")
HERO_POSE = addr("_hero_pose")
GEAR_ART = addr("_gear_art_load")
# OBJ bands (tiles.h): the four-tile bands step 4 tiles a slot, the
# Convergence stride strip 2.
BANDS = {"idle": (0, 4), "walk_a": (82, 4), "walk_b": (160, 4), "ascended": (102, 4),
         "ascended_step": (232, 2)}
WALK = ("idle", "walk_a", "walk_b")
NAMES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]


# Rows 4..6, columns 4..11 of his front view: two tall eyes,
# then rosy cheeks and a small mouth.
FACE = ["12111121", "12111121", "31122113"]


def pixels(data):
    """64 bytes of 2bpp (TL, TR, BL, BR) as 16 rows of 16 digits."""
    return ["".join(str((data[o + y * 2] >> x & 1) | (data[o + y * 2 + 1] >> x & 1) << 1)
                    for o in (half, half + 16) for x in range(7, -1, -1))
            for half in (0, 32) for y in range(8)]


class Caller16(Caller):
    """Caller that also keeps BC, where a u16 BANKED result comes back."""

    def _hook(self, ctx):
        rf = self.pb.register_file
        if self.busy is not None:
            self.bc = (rf.B << 8) | rf.C
        super()._hook(ctx)


def slot_of(cls: int, rank: int) -> int:
    return (cls + rank) % 5


def tiles(rows: list[str]) -> bytes:
    order = [(0, 0), (8, 0), (0, 8), (8, 8)] if len(rows) == 16 else [(0, 0), (8, 0)]
    out = []
    for ox, oy in order:
        for y in range(8):
            lo = hi = 0
            for x in range(8):
                c = rows[oy + y][ox + x]
                v = int(c) if c != "." else 0
                if v & 1:
                    lo |= 0x80 >> x
                if v & 2:
                    hi |= 0x80 >> x
            out += [lo, hi]
    return bytes(out)


def bgr(rgb) -> int:
    r, g, b = rgb
    return r | (g << 5) | (b << 10)


def solmar_tiers() -> list[list[int]]:
    return [[0] + [bgr(t[k]) for k in ("body", "outline", "accent")] for t in VIEWS["tiers"]]


def class_tiers() -> list[list[list[int]]]:
    src = (ROOT / "src/render/class_palettes.c").read_text()
    block = src.split("class_obj_upgrade_palettes[5][3][4] = {", 1)[1].split("};", 1)[0]
    v = [bgr(tuple(int(x) for x in t)) for t in
         re.findall(r"BGR555\(\s*(\d+),\s*(\d+),\s*(\d+)\)", block)]
    assert len(v) == 60, f"class_obj_upgrade_palettes: {len(v)} colours"
    return [[v[(c * 3 + t) * 4:(c * 3 + t) * 4 + 4] for t in range(3)] for c in range(5)]


def start_run(attack: int):
    """Unlock him, pick `attack` (RIGHT presses from Wolfkin) and
    Wolfkin's magic, and start the run."""
    pb = hw.boot()
    hw.to_class_select(pb)
    ts.meet_him(pb)
    pb.tick(60)
    press(pb, "a"); pb.tick(8)
    for _ in range(attack):
        press(pb, "right"); pb.tick(6)
    press(pb, "a"); pb.tick(8)
    press(pb, "a")
    for _ in range(1200):
        if pb.memory[SCREEN] == ts.SCREEN_ROOM:
            break
        pb.tick()
    pb.tick(90)
    return pb


def obj0(pb):
    return pb.memory[0xFE02], pb.memory[0xFE03]


def face(pb, button: str):
    # The views are the walk bands'. A body touching the hero shows the hurt
    # pose, and when it touches depends on the loop's timing: a faster loop
    # moved one hit into the sample (#1166). I-frames keep him untouched.
    pb.button_press(button)
    for f in range(24):
        if f == 20:
            pb.button_release(button)
        pb.memory[PL + 15] = 60
        pb.tick()
    return obj0(pb)


def walk_slot(tile: int):
    """(band, slot) of an OAM tile in the idle or stride bands."""
    for pose in WALK:
        base, _ = BANDS[pose]
        if base <= tile < base + 20:
            return pose, (tile - base) // 4
    return None, None


def run(cls: int) -> None:
    name = NAMES[cls]
    print(f"[solmar views] with {name}'s attack")
    pb = start_run(cls)
    m = pb.memory
    try:
        check(m[PL] == cls and m[PL + ts.PL_SOLMAR] & 0x80,
              f"class {cls} with his byte ({m[PL]}, {m[PL + ts.PL_SOLMAR]:#x})")
        side, up = slot_of(cls, 1), slot_of(cls, 2)
        for pose, (base, n) in BANDS.items():
            front = ts.art(pose)
            check(ts.obj_tiles(pb, base + cls * n, n) == front,
                  f"his front {pose} in {name}'s slot {cls}")
            for view, slot in (("side", side), ("up", up)):
                want = tiles(VIEWS["views"][view][pose])
                check(ts.obj_tiles(pb, base + slot * n, n) == want,
                      f"his {view} {pose} in slot {slot}")
        for button, want_slot, flip, what in (("down", cls, False, "south: his front"),
                                              ("right", side, False, "east: his side"),
                                              ("left", side, True, "west: his side, mirrored"),
                                              ("up", up, False, "north: his back")):
            tile, attr = face(pb, button)
            pose, slot = walk_slot(tile)
            check(slot == want_slot and bool(attr & 0x20) == flip,
                  f"{what} (OAM tile {tile} = {pose} slot {slot}, attr {attr:#x})")
        caller = Caller16(pb)
        asc = BANDS["ascended"][0]
        for button, slot, how, what in (("left", side, 3, "side view, mirrored"), ("up", up, 0, "back view")):
            face(pb, button)
            caller.call(HERO_POSE, (asc, 1))
            pose = caller.bc
            check(pose & 0xFF == asc + slot * 4 and (pose >> 8) & 3 == how,
                  f"facing {button}, his Convergence pose is its {what} ({pose:#06x})")
        beats = {}
        for tier in (0, 2, 3):
            caller.call(GEAR_ART, (tier, 1), (0, 1))
            for pose in WALK:
                base = BANDS[pose][0] + cls * 4
                px = pixels(bytes(m[0, 0x8000 + base * 16 + i] for i in range(64)))
                beats[tier, pose] = [row[4:12] for row in px[4:7]]
        lost = [k for k, face_px in beats.items() if face_px != FACE]
        check(not lost, f"his face is whole in the idle and both strides, in every gear look {lost}")
        caller.call(GEAR_ART, (0, 1), (0, 1))
        pal = ts.OBJ_PAL + 8

        def obj1():
            return [m[pal + 2 * i] | (m[pal + 1 + 2 * i] << 8) for i in range(4)]

        base_cols = ts.solmar_colours()
        for tier in range(4):
            caller.call(LOAD_HERO, (cls, 1), (tier, 1), (0, 1))
            want = base_cols if tier == 0 else solmar_tiers()[tier - 1]
            got = obj1()
            check(got[1:] == want[1:], f"tier {tier}: his colours on OBJ 1 ({[hex(v) for v in got]})")
        byte = m[PL + ts.PL_SOLMAR]
        m[PL + ts.PL_SOLMAR] = 0
        for tier in (1, 2, 3):
            caller.call(LOAD_HERO, (cls, 1), (tier, 1), (0, 1))
            check(obj1()[1:] == class_tiers()[cls][tier - 1][1:],
                  f"without his byte, tier {tier} is {name}'s own")
        m[PL + ts.PL_SOLMAR] = byte
    finally:
        pb.stop(save=False)


def main() -> int:
    tiers = solmar_tiers()
    check(len({tuple(t) for t in tiers}) == 3 and all(t[1:] != ts.solmar_colours()[1:] for t in tiers),
          "three distinct gear tiers, none his base colours")
    run(1)   # Sauran: profile-native, slots 2 and 3
    run(3)   # Picsean: slots 4 and 0 (the wrap)
    if ts.FAILS:
        print(f"[solmar views] FAIL {len(ts.FAILS)}: " + "; ".join(ts.FAILS))
        return 1
    print("[solmar views] PASS his side and back views load and draw by facing, "
          "and his gear tiers colour him")
    return 0


if __name__ == "__main__":
    sys.exit(main())
