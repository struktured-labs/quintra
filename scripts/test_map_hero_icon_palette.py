#!/usr/bin/env python3
"""The stage map's hero icon wears the hero's own class colours (#427).

Regression gate: the Spirit Compass draws the hero as BG tiles (the class's
16x16 sprite on the dungeon node, its one-tile mini in the YOU key) on BG
palette 7, whose colours map_marks_begin() copied from obj_pal_cache[1].
That cache is the title / class-select mirror, not the in-run hero palette:
the title fills slot 1 with spirit 0 (Wolfkin) and nothing in a run updates
it, so a Picsean (or any other class) map showed Wolfkin's palette.

For each of the five heroes, new game into the first room, then SELECT; and
again after a power-cycle and CONTINUE from the title (no class select, so
the cache holds the title's Wolfkin -- the reported Picsean-as-Wolfkin map):
  * the hero icon on the dungeon map is BGT_MAP_BIG_HERE, its 2x2 cells use
    BG palette 7, and the YOU key's BGT_MAP_HERE mini uses it too;
  * the hero's sprite on the stage itself (OAM, OBJ 1) has the class-select
    palette, and BG palette 7 colours 1..3 equal that same palette, which is
    the authored class palette for a fresh run (no upgrade tier earned).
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
CAPTURE = os.environ.get("QUINTRA_MAP_ICON_CAPTURE")  # dir for 3x PNGs


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR, PL = sym("_loop_current_screen"), sym("_player")
TITLE, CLASS_SELECT, INTRO, ROOM, VIGNETTE, MAP = 1, 2, 4, 5, 6, 8
HEROES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
BGT_MAP_HERE, BGT_MAP_BIG_HERE = 50, 110   # render/tiles.h
HERO_BG_PAL = 7                            # map_slides.c icon_attr


def bgr555(r, g, b):
    return (b << 10) | (g << 5) | r


# src/render/class_palettes.c class_obj_palettes
CLASS_OBJ = (
    (bgr555(0, 0, 0), bgr555(28, 22, 14), bgr555(14, 8, 4), bgr555(30, 28, 20)),
    (bgr555(0, 0, 0), bgr555(10, 24, 8), bgr555(4, 12, 4), bgr555(24, 30, 12)),
    (bgr555(0, 0, 0), bgr555(14, 10, 22), bgr555(6, 4, 12), bgr555(26, 24, 30)),
    (bgr555(0, 0, 0), bgr555(10, 20, 28), bgr555(4, 8, 18), bgr555(20, 30, 30)),
    (bgr555(0, 0, 0), bgr555(30, 26, 6), bgr555(12, 10, 2), bgr555(30, 14, 4)),
)
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def fmt(pal):
    return "[" + " ".join(f"({c & 31},{(c >> 5) & 31},{c >> 10})" for c in pal) + "]"


class Emu:
    def __init__(self, ram=None):
        self.pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
                        ram_file=io.BytesIO(ram if ram is not None else bytes(32 * 1024)))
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

    def _pal(self, ps, pd, slot):
        """Palette RAM, read between frames; restores the index register."""
        saved = self.m[ps]
        out = []
        for i in range(4):
            self.m[ps] = slot * 8 + i * 2
            lo = self.m[pd]
            self.m[ps] = slot * 8 + i * 2 + 1
            out.append((lo | (self.m[pd] << 8)) & 0x7FFF)
        self.m[ps] = saved & 0xBF
        return tuple(out)

    def obj_pal(self, slot):
        return self._pal(0xFF6A, 0xFF6B, slot)

    def bg_pal(self, slot):
        return self._pal(0xFF68, 0xFF69, slot)

    def bg_map(self):
        """(tile, attr) for every visible cell of the 0x9800 map."""
        return {(x, y): (self.m[0, 0x9800 + y * 32 + x], self.m[1, 0x9800 + y * 32 + x])
                for y in range(18) for x in range(20)}


def to_title(e, name):
    for _ in range(2400):
        if e.scr() == TITLE:
            break
        if e.scr() == INTRO:
            e.tick(30)
            e.tap("start")
        e.tick()
    check(e.scr() == TITLE, f"{name}: reached the title")
    e.tick(30)


def check_stage_and_map(e, cls, label, want, shot):
    """In a room: the stage hero is on OBJ `want`; SELECT's icon matches."""
    e.tick(180)
    check(e.m[PL] == cls, f"{label}: player class is {HEROES[cls]}")
    # The room is live: a hit or a status tints the hero for a while.
    for _ in range(240):
        room_oam = [e.oam(i) for i in range(4)]
        if all(o[3] & 7 == 1 for o in room_oam):
            break
        e.tick()
    room_pal = e.obj_pal(1)
    check(all(o[3] & 7 == 1 for o in room_oam), f"{label}: stage hero OAM uses OBJ 1 ({room_oam})")
    check(room_pal == want,
          f"{label}: stage hero OBJ 1 {fmt(room_pal)} equals class select {fmt(want)}")
    if CAPTURE:
        e.pb.screen.image.resize((480, 432), 0).save(Path(CAPTURE) / f"{shot}_stage.png")

    e.pb.button_press("select")
    entered = e.until(lambda: e.scr() == MAP, 180)
    e.pb.button_release("select")
    check(entered, f"{label}: SELECT opens the stage map")
    e.tick(90)
    cells = e.bg_map()
    big = [xy for xy, (t, _) in cells.items() if t == BGT_MAP_BIG_HERE]
    check(len(big) == 1, f"{label}: one hero icon on the map (at {big})")
    if big:
        x, y = big[0]
        quad = [cells.get((x + dx, y + dy)) for dy in (0, 1) for dx in (0, 1)]
        check(quad == [(BGT_MAP_BIG_HERE + k, quad[k][1]) for k in range(4)]
              and all(a & 7 == HERO_BG_PAL for _, a in quad),
              f"{label}: hero icon is a 2x2 on BG palette {HERO_BG_PAL} ({quad})")
    minis = [a for (t, a) in cells.values() if t == BGT_MAP_HERE]
    check(minis and all(a & 7 == HERO_BG_PAL for a in minis),
          f"{label}: YOU key mini uses BG palette {HERO_BG_PAL} ({minis})")
    icon_pal = e.bg_pal(HERO_BG_PAL)
    check(icon_pal[1:] == want[1:],
          f"{label}: map hero icon colours {fmt(icon_pal[1:])} equal class select "
          f"OBJ palette {fmt(want[1:])}")
    if CAPTURE:
        e.pb.screen.image.resize((480, 432), 0).save(Path(CAPTURE) / f"{shot}_map.png")


def hero(cls):
    name = HEROES[cls]
    want = CLASS_OBJ[cls]
    e = Emu()
    to_title(e, name)
    e.tap("start")
    check(e.until(lambda: e.scr() == CLASS_SELECT, 200), f"{name}: class select")
    e.tick(30)
    for _ in range(cls):
        e.tap("down")
        e.tick(6)
    e.tick(20)
    sel_pal = e.obj_pal(1)
    check(sel_pal == want, f"{name}: class select OBJ 1 {fmt(sel_pal)} is authored {fmt(want)}")
    e.tap("a")
    check(e.until(lambda: e.scr() == ROOM, 1200), f"{name}: reached the first room")
    check_stage_and_map(e, cls, f"{name} new game", sel_pal, f"{cls}_{name.lower()}_new")
    # The first room wrote the suspend save. Power-cycle and CONTINUE from
    # the title: no class select runs, so the map must not lean on its cache.
    ram = io.BytesIO()
    e.pb.stop(save=True, ram_file=ram)
    e = Emu(ram.getvalue())
    to_title(e, name)
    e.tap("a")
    check(e.until(lambda: e.scr() == ROOM, 600), f"{name}: Continue lands in the room")
    check_stage_and_map(e, cls, f"{name} Continue", sel_pal, f"{cls}_{name.lower()}_continue")
    e.pb.stop(save=False)


def main():
    for cls in range(len(HEROES)):
        hero(cls)
    if FAIL:
        print(f"{len(FAIL)} failure(s)")
        sys.exit(1)
    print("map hero icon palette OK")


if __name__ == "__main__":
    main()
