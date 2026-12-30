#!/usr/bin/env python3
"""ROM regression (#1092, #2007): the law switch is one 2x2 face, pressed
where it is drawn, and it does not flash.

* Face: the four tiles (3..4, 8..9) are BGT_SWITCH, drawn from one quarter in
  VRAM bank 1 (BG 33) in switch gold, flipped across the face, and that tile
  holds the face art from dungeon_law.c.
* Hitbox: A flips the Dungeon Law exactly when the hero's feet point
  (x + 8, y + 12) is on the 16x16 face. Both sides of each edge.
* Shots: a lightning shot on any of the four tiles flips it, once; one on a
  tile beside the face does not. (The Golden Oath calls the same
  room_elemental_tile on the first switch tile it finds, then stops.)
* No flashing: over 256 frames the face's palette and tiles never change; only
  the art shines (its top bevel) for 16 frames in every 128.

A flip is read off the row-5 Law wall, whose two-tile gap moves between
x = 22-23 and x = 25-26. Pictures go to $QUINTRA_CAPTURE_DIR when it's set.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from room_reveal import wait_room_shown  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi")
BGT_SWITCH, BGT_FLOOR2 = 33, 19
BGPAL_DOOR, BGPAL_CRYSTAL = 3, 2
ROOM_W, ROOM_WIDE_EXT_W = 20, 11
SW_X, SW_Y = 3, 8                      # the face's top-left (LAW_SWITCH_X / _Y)
FX, FY = SW_X * 8, SW_Y * 8            # the face's top-left corner, px
OFFSETS = (-5, -1, 0, 8, 15, 16, 20)   # feet from that corner
SRC = ROOT / "src/game/dungeon_law.c"


def face_art(name: str) -> list[int]:
    m = re.search(rf"#define FACE_ART_{name} \{{([^}}]*)\}}", SRC.read_text())
    return [int(v, 16) for v in re.findall(r"0x(..)", m.group(1))]
failures: list[str] = []


def addr(name: str) -> int:
    text = NOI.read_text()
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", text).group(1), 16) & 0xFFFF


def check(ok: bool, msg: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {msg}")
    if not ok:
        failures.append(msg)


def put16(pb, a: int, v: int) -> None:
    pb.memory[a] = v & 0xFF
    pb.memory[a + 1] = (v >> 8) & 0xFF


def boot() -> PyBoy:
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    pb.tick(240)
    pb.button("start")
    pb.tick(30)
    pb.button("a")            # Wolfkin, the first class
    wait_room_shown(pb, after=30)
    return pb


def law_state(pb, ext: int) -> int:
    # Row 5 holds the Law's horizontal wall; x = 22 is the gap in WAX (0).
    return 0 if pb.memory[ext + 5 * ROOM_WIDE_EXT_W + (22 - ROOM_W)] == BGT_FLOOR2 else 1


def clear_entities(pb, entities: int) -> None:
    for i in range(32 * 28):
        pb.memory[entities + i] = 0


def cell_attr(pb, origin_x: int, origin_y: int, x: int, y: int) -> int:
    base = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    return pb.memory[1, base + ((origin_y + y) & 31) * 32 + ((origin_x + x) & 31)]


def zap(pb, entities: int, x: int, y: int) -> None:
    """A lightning shot planted on tile (x, y): the projectile code hands it to
    room_elemental_tile, as a real shot (test_lattice_glitch's zap)."""
    for i in range(32 * 28):
        pb.memory[entities + i] = 0
    pb.tick(4)
    for i in range(32 * 28):
        pb.memory[entities + i] = 0
    e = entities
    pb.memory[e] = 1
    pb.memory[e + 1] = 0x13
    put16(pb, e + 3, x * 8)
    put16(pb, e + 7, y * 8)
    pb.memory[e + 10] = pb.memory[e + 11] = 0
    pb.memory[e + 12] = 28
    pb.memory[e + 14] = 2
    pb.memory[e + 16] = 30
    pb.memory[e + 18] = 4          # lightning
    pb.memory[e + 19] = 0
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 2
    pb.tick(40)


def cart(pb):
    import test_sound_slides as ts
    c = ts.Cart.__new__(ts.Cart)
    c.pb, c.m = pb, pb.memory
    c.sym = {k: int(v, 16) for k, v in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", NOI.read_text())}
    c.at = c.sym["s__HEAP"] + 48
    return c


def main() -> int:
    player, entities, tilemap = addr("_player"), addr("_entities"), addr("_room_tilemap")
    ext, lsx, lsy = addr("_room_world_extension"), addr("_law_switch_x"), addr("_law_switch_y")
    ox, oy = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
    pb = boot()
    print("[law-switch] fixture: new-run Wolfkin foyer")
    check(pb.memory[tilemap + SW_Y * ROOM_W + SW_X] == BGT_SWITCH,
          "the foyer has its law switch at tile (3, 8)")
    check((pb.memory[lsx], pb.memory[lsy]) == (SW_X, SW_Y),
          f"law_switch_x/y name it (got {pb.memory[lsx]}, {pb.memory[lsy]})")

    face = [(x, y) for y in (SW_Y, SW_Y + 1) for x in (SW_X, SW_X + 1)]
    check(all(pb.memory[tilemap + y * ROOM_W + x] == BGT_SWITCH for x, y in face),
          "all four tiles of the face are BGT_SWITCH")
    o = (pb.memory[ox], pb.memory[oy])
    attrs = [cell_attr(pb, *o, x, y) for x, y in face]
    want = [BGPAL_DOOR | 0x08, BGPAL_DOOR | 0x28, BGPAL_DOOR | 0x48, BGPAL_DOOR | 0x68]
    check(attrs == want, f"gold, VRAM bank 1, flipped by quarter (got {[hex(a) for a in attrs]})")
    art = [pb.memory[1, 0x9000 + BGT_SWITCH * 16 + k] for k in range(16)]
    check(art == face_art("SWITCH"), "bank-1 BG 33 holds the switch face's quarter")
    check(cell_attr(pb, *o, SW_X - 1, SW_Y) & 0x0F == 0 and cell_attr(pb, *o, SW_X + 2, SW_Y + 1) & 0x0F == 0,
          "the floor beside it keeps its own colour (no pad)")

    print("[law-switch] hitbox: feet offsets from the face's top-left corner")
    for dy in OFFSETS:
        row = []
        for dx in OFFSETS:
            clear_entities(pb, entities)
            put16(pb, player + 9, FX + dx - 8)
            put16(pb, player + 11, FY + dy - 12)
            pb.tick(4)
            before = law_state(pb, ext)
            pb.button("a")
            pb.tick(48)
            flipped = law_state(pb, ext) != before
            want_flip = 0 <= dx < 16 and 0 <= dy < 16
            row.append("F" if flipped else ".")
            if flipped != want_flip:
                check(False, f"feet offset ({dx}, {dy}): flipped={flipped}, want {want_flip}")
        print(f"    dy {dy:+3d}: {' '.join(row)}   (dx {OFFSETS})")
    check(not any(f.startswith("feet offset") for f in failures),
          "A flips the law exactly on the 16x16 face")

    print("[law-switch] shots: a lightning shot on each tile, and beside the face")
    clear_entities(pb, entities)
    put16(pb, player + 9, 72)
    put16(pb, player + 11, 60)
    pb.tick(10)
    for x, y in face + [(SW_X + 2, SW_Y), (SW_X, SW_Y - 1)]:
        before = law_state(pb, ext)
        put16(pb, player + 9, 72)
        put16(pb, player + 11, 60)
        zap(pb, entities, x, y)
        on_face = (x, y) in face
        check((law_state(pb, ext) != before) == on_face,
              f"a lightning shot on ({x}, {y}) {'flips' if on_face else 'does not flip'} it")

    print("[law-switch] no flashing: the face over 256 frames")
    seen_attrs, arts, shine, shots = set(), {}, 0, {}
    for f in range(256):
        pb.tick()
        o = (pb.memory[ox], pb.memory[oy])
        seen_attrs.add(tuple(cell_attr(pb, *o, x, y) for x, y in face))
        a = tuple(pb.memory[1, 0x9000 + BGT_SWITCH * 16 + k] for k in range(16))
        arts[a] = arts.get(a, 0) + 1
        if a != tuple(face_art("SWITCH")):
            shine += 1
        key = "shine" if a != tuple(face_art("SWITCH")) else "plain"
        if key not in shots and f > 2:
            shots[key] = pb.screen.image.copy()
    check(len(seen_attrs) == 1, f"its palette and flips never change ({len(seen_attrs)} sets)")
    check(len(arts) == 2 and 16 <= shine <= 40, f"the art shines now and then ({shine} of 256 frames)")
    first = next(iter(arts))
    diff = [sum(bin(x ^ y).count("1") for x, y in zip(a, face_art("SWITCH"))) for a in arts]
    check(max(diff) <= 8, f"the shine is a few pixels, not a new picture ({max(diff)} bits)")

    cap = os.environ.get("QUINTRA_CAPTURE_DIR")
    if cap:
        out = Path(cap)
        out.mkdir(parents=True, exist_ok=True)
        for name, im in shots.items():
            im.save(out / f"law_switch_face_{name}.png")
            im.resize((im.width * 4, im.height * 4), 0).save(out / f"law_switch_face_{name}_x4.png")
        print(f"[law-switch] captures in {out}")
    pb.stop(save=False)
    if failures:
        print(f"[law-switch] FAIL {len(failures)}")
        return 1
    print("[law-switch] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
