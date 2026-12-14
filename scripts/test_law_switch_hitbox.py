#!/usr/bin/env python3
"""ROM regression (#1092): the law switch is easy to press and easy to see.

* Hitbox: A flips the Dungeon Law when the hero's feet point (x + 8, y + 12)
  is anywhere in the 16x16 px square centred on the switch tile, which is four
  times the old 8x8 tile with the same shape. The test sweeps feet offsets
  -9/-8/0/7/8 px on each axis around the switch centre in the new-run Wolfkin
  foyer (switch at tile (3, 8)). A press flips the law exactly when both
  offsets are in [-8, 8), so the -9 and 8 rows and columns pin the edges. Of
  these 25 points the old single-tile rule took only (0, 0); the new one takes
  9.
* Pulse: the switch tile's own BG attribute alternates every 16 frames between
  gold (BGPAL_DOOR) and the stage's crystal colours (BGPAL_CRYSTAL), and the
  screen pixels on the switch change with it. No palette or tile changes.

A flip is read off the row-5 Law wall, whose two-tile gap moves between
x = 22-23 and x = 25-26. Captures of both pulse phases go to
$QUINTRA_CAPTURE_DIR when it's set.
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
SW_X, SW_Y = 3, 8                      # LAW_SWITCH_X / LAW_SWITCH_Y
CX, CY = SW_X * 8 + 4, SW_Y * 8 + 4    # switch tile centre, px
OFFSETS = (-9, -8, 0, 7, 8)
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


def switch_attr(pb, origin_x: int, origin_y: int) -> int:
    base = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    a = base + ((origin_y + SW_Y) & 31) * 32 + ((origin_x + SW_X) & 31)
    return pb.memory[1, a] & 0x07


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

    print("[law-switch] hitbox: feet offsets from the switch centre")
    for dy in OFFSETS:
        row = []
        for dx in OFFSETS:
            clear_entities(pb, entities)
            put16(pb, player + 9, CX + dx - 8)
            put16(pb, player + 11, CY + dy - 12)
            pb.tick(4)
            before = law_state(pb, ext)
            pb.button("a")
            pb.tick(48)
            flipped = law_state(pb, ext) != before
            want = -8 <= dx < 8 and -8 <= dy < 8
            row.append("F" if flipped else ".")
            if flipped != want:
                check(False, f"feet offset ({dx}, {dy}): flipped={flipped}, want {want}")
        print(f"    dy {dy:+3d}: {' '.join(row)}   (dx {OFFSETS})")
    check(not any(f.startswith("feet offset") for f in failures),
          "A flips the law exactly inside the 16x16 square centred on the switch")

    print("[law-switch] pulse: the switch tile's attribute over 96 frames")
    clear_entities(pb, entities)
    put16(pb, player + 9, 72)          # step away so nothing stands on it
    put16(pb, player + 11, 60)
    seen, changes, last = [], 0, None
    shots, colours = {}, {}
    for _ in range(96):
        pb.tick()
        a = switch_attr(pb, pb.memory[ox], pb.memory[oy])
        if last is not None and a != last:
            changes += 1
        # A write lands mid-frame, so judge the picture from the next frame on.
        if a == last and a not in shots:
            shots[a] = pb.screen.image.copy()
            sx, sy = SW_X * 8 - pb.memory[0xFF43], SW_Y * 8 - pb.memory[0xFF42]
            patch = pb.screen.ndarray[sy:sy + 8, sx:sx + 8, :3]
            colours[a] = {tuple(int(c) for c in px) for row in patch for px in row}
        last = a
        seen.append(a)
    check(set(seen) == {BGPAL_DOOR, BGPAL_CRYSTAL},
          f"it alternates gold and crystal (saw {sorted(set(seen))})")
    check(4 <= changes <= 7, f"about every 16 frames ({changes} changes in 96)")
    check(len(colours) == 2 and colours.get(BGPAL_DOOR) != colours.get(BGPAL_CRYSTAL),
          "the switch's screen pixels differ between the two phases")

    cap = os.environ.get("QUINTRA_CAPTURE_DIR")
    if cap:
        out = Path(cap)
        out.mkdir(parents=True, exist_ok=True)
        for a, im in shots.items():
            name = {BGPAL_DOOR: "gold", BGPAL_CRYSTAL: "crystal"}.get(a, str(a))
            im.save(out / f"law_switch_pulse_{name}.png")
            im.resize((im.width * 4, im.height * 4), 0).save(out / f"law_switch_pulse_{name}_x4.png")
        print(f"[law-switch] captures in {out}")
    pb.stop(save=False)
    if failures:
        print(f"[law-switch] FAIL {len(failures)}")
        return 1
    print("[law-switch] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
