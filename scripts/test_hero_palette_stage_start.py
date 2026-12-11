#!/usr/bin/env python3
"""The hero keeps its class-select colours into the first room (#347).

Regression gate: #307 moved src/game/appearance.c from bank 7 to bank 23,
but room_refresh_player_appearance() still indexed class_obj_palettes /
class_obj_upgrade_palettes / weapon_obj_palettes, which live in bank 7.
From bank 23 those addresses read bank 23's own bytes, so every room setup
loaded junk into OBJ 1 (hero) and OBJ 2 (weapon): Wolfkin turned cyan,
Corvin orange, Picsean yellow, Vespine lime.

For each of the five heroes, new game with the real Crystal Caverns foyer:
  * class select: the hero preview uses OBJ 1, holding the authored palette,
  * foyer walk: at full brightness OBJ 1 is that palette, and the champion's
    idle tiles are byte-identical to class select's (the walk is the real
    sprite, not a recoloured or blanked one),
  * first room: the hero OAM uses OBJ 1, OBJ 1 is still the class palette
    (a fresh run has earned no upgrade tier), and OBJ 2 is one of the
    authored weapon palettes.
"""
import io
import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_VIGNETTES"] = "1"
from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi")
if not NOI.exists():
    NOI = ROOT / "rom/working/quintra.noi"
NOI = NOI.read_text()


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR, PL = sym("_loop_current_screen"), sym("_player")
TITLE, CLASS_SELECT, INTRO, ROOM, VIGNETTE = 1, 2, 4, 5, 6
HEROES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
SPR_CLASS_BASE, STRIDE = 0, 4   # render/tiles.h


def bgr555(r, g, b):
    return (b << 10) | (g << 5) | r


# src/render/class_palettes.c
CLASS_OBJ = (
    (bgr555(0, 0, 0), bgr555(28, 22, 14), bgr555(14, 8, 4), bgr555(30, 28, 20)),
    (bgr555(0, 0, 0), bgr555(10, 24, 8), bgr555(4, 12, 4), bgr555(24, 30, 12)),
    (bgr555(0, 0, 0), bgr555(14, 10, 22), bgr555(6, 4, 12), bgr555(26, 24, 30)),
    (bgr555(0, 0, 0), bgr555(10, 20, 28), bgr555(4, 8, 18), bgr555(20, 30, 30)),
    (bgr555(0, 0, 0), bgr555(30, 26, 6), bgr555(12, 10, 2), bgr555(30, 14, 4)),
)
WEAPON_OBJ = (
    (bgr555(0, 0, 0), bgr555(31, 24, 0), bgr555(28, 16, 0), bgr555(31, 31, 4)),
    (bgr555(0, 0, 0), bgr555(24, 26, 29), bgr555(8, 10, 14), bgr555(31, 31, 31)),
    (bgr555(0, 0, 0), bgr555(24, 8, 30), bgr555(9, 3, 15), bgr555(31, 19, 5)),
    (bgr555(0, 0, 0), bgr555(8, 27, 31), bgr555(3, 10, 18), bgr555(31, 27, 8)),
    # Starter rows (#508): Sauran, Corvin, Picsean, Vespine.
    (bgr555(0, 0, 0), bgr555(16, 28, 8), bgr555(5, 13, 3), bgr555(29, 31, 22)),
    (bgr555(0, 0, 0), bgr555(22, 14, 31), bgr555(9, 4, 17), bgr555(31, 29, 31)),
    (bgr555(0, 0, 0), bgr555(10, 28, 31), bgr555(2, 12, 21), bgr555(28, 31, 31)),
    (bgr555(0, 0, 0), bgr555(31, 15, 3), bgr555(14, 4, 1), bgr555(31, 29, 14)),
)
# Each class starts with its own weapon row: Wolfkin steel, then 4..7.
STARTER_WEAPON_ROW = (1, 4, 5, 6, 7)
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def fmt(pal):
    return "[" + " ".join(f"({c & 31},{(c >> 5) & 31},{c >> 10})" for c in pal) + "]"


class Emu:
    def __init__(self):
        self.pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
                        ram_file=io.BytesIO(bytes(32 * 1024)))
        self.m = self.pb.memory

    def scr(self):
        return self.m[SCR]

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()

    def until(self, pred, limit):
        for _ in range(limit):
            if pred():
                return True
            self.tick()
        return pred()

    def tap(self, button):
        self.pb.button_press(button)
        self.tick(3)
        self.pb.button_release(button)
        self.tick(2)

    def oam(self, i):
        b = 0xFE00 + 4 * i
        return self.m[b], self.m[b + 1], self.m[b + 2], self.m[b + 3]

    def tile(self, t):
        a = 0x8000 + 16 * t
        return bytes(self.m[0, a:a + 16])

    def obj_pal(self, slot):
        """OBJ palette RAM, read between frames; restores the OCPS index."""
        saved = self.m[0xFF6A]
        out = []
        for i in range(4):
            self.m[0xFF6A] = slot * 8 + i * 2
            lo = self.m[0xFF6B]
            self.m[0xFF6A] = slot * 8 + i * 2 + 1
            out.append((lo | (self.m[0xFF6B] << 8)) & 0x7FFF)
        self.m[0xFF6A] = saved & 0xBF
        return tuple(out)


def hero(cls):
    name = HEROES[cls]
    want = CLASS_OBJ[cls]
    e = Emu()
    # The intro may be muted by the test sitecustomize; skip it if it plays.
    for _ in range(2400):
        if e.scr() == TITLE:
            break
        if e.scr() == INTRO:
            e.tick(30)
            e.tap("start")
        e.tick()
    check(e.scr() == TITLE, f"{name}: reached the title")
    e.tick(30)
    e.tap("start")
    check(e.until(lambda: e.scr() == CLASS_SELECT, 200), f"{name}: class select")
    e.tick(30)
    for _ in range(cls):
        e.tap("down")
        e.tick(6)
    e.tick(20)
    ids = list(range(SPR_CLASS_BASE + cls * STRIDE, SPR_CLASS_BASE + cls * STRIDE + 4))
    sel_oam = [e.oam(i) for i in range(4)]
    sel_pal = e.obj_pal(1)
    sel_art = {t: e.tile(t) for t in ids}
    check([o[2] for o in sel_oam] == ids and all(o[3] & 7 == 1 for o in sel_oam),
          f"{name}: class select preview is tiles {ids} on OBJ 1 ({sel_oam})")
    check(sel_pal == want, f"{name}: class select OBJ 1 {fmt(sel_pal)} is authored {fmt(want)}")

    e.tap("a")
    check(e.until(lambda: e.scr() == VIGNETTE, 120), f"{name}: Crystal Caverns foyer plays")
    full, art_bad = 0, set()
    for _ in range(600):
        e.tick()
        if e.scr() != VIGNETTE:
            break
        if e.obj_pal(1) == sel_pal:
            full += 1
        art_bad |= {t for t in ids if e.tile(t) != sel_art[t]}
    check(full >= 30, f"{name}: foyer walk shows OBJ 1 = class select palette ({full} frames)")
    check(not art_bad, f"{name}: foyer champion idle art matches class select (differs: {sorted(art_bad)})")

    check(e.until(lambda: e.scr() == ROOM, 300), f"{name}: foyer hands to the first room")
    e.tick(180)
    check(e.m[PL] == cls, f"{name}: player class is {name}")
    room_oam = [e.oam(i) for i in range(4)]
    check(all(o[3] & 7 == 1 for o in room_oam), f"{name}: room hero OAM uses OBJ 1 ({room_oam})")
    room_pal = e.obj_pal(1)
    check(room_pal == sel_pal,
          f"{name}: first room OBJ 1 {fmt(room_pal)} equals class select {fmt(sel_pal)}")
    w = e.obj_pal(2)
    check(w in WEAPON_OBJ, f"{name}: first room OBJ 2 {fmt(w)} is an authored weapon palette")
    want = WEAPON_OBJ[STARTER_WEAPON_ROW[cls]]
    check(w == want, f"{name}: first room OBJ 2 {fmt(w)} is its own starter row {fmt(want)}")
    e.pb.stop(save=False)


def main():
    for cls in range(len(HEROES)):
        hero(cls)
    if FAIL:
        print(f"{len(FAIL)} failure(s)")
        sys.exit(1)
    print("hero palette stage start OK")


if __name__ == "__main__":
    main()
