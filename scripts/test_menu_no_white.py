#!/usr/bin/env python3
"""Opening the Pack or the Compass in a fight never flashes white (#1919).

The pages were built with the LCD off, which a CGB draws as white: the Compass
for half a second. They build behind lcd_veil.c's black now. From a boss fight
and from a dungeon room, the Compass, every page of the Pack and the way back
into the room:

  * the LCD is never off, and no frame is near white;
  * the page comes up as fast as it did, give or take (BUILD frames);
  * its palettes are whole in hardware terms (white_watch.py drops what a CGB
    would), sprites are on where the page has icons and off where it has none.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with numpy --with pillow python scripts/test_menu_no_white.py
"""
import os
import sys

from test_boss_identity import PL, ROM, addr, enter_boss
from white_watch import WhiteWatch

NOI = ROM.with_suffix(".noi").read_text()
SCREEN, VEIL = addr("_loop_current_screen"), addr("_palette_veil")
ROOM = 5
BUILD = 80                                   # frames a page may stay black
SHOTS = os.environ.get("QUINTRA_MENU_SHOTS")
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    failures += not ok


class Menu:
    def __init__(self, stage):
        self.pb, _ = enter_boss(stage, keep_open=True)
        self.m, self.watch = self.pb.memory, WhiteWatch(self.pb, NOI)
        self.stage = stage
        for _ in range(60):
            self.tick()

    def tick(self):
        self.m[PL + 2], self.m[PL + 15] = self.m[PL + 1], 60
        self.pb.tick()
        self.watch.frame()

    def press(self, key, name, room, sprites):
        """Press, wait for the page, and judge every frame on the way."""
        self.pb.button_press(key)
        off = white = dark = 0
        built = False
        for f in range(150):
            if f == 3:
                self.pb.button_release(key)
            self.tick()
            on = self.m[0xFF40] & 0x80
            off += not on
            white += self.watch.share > 0.8
            px = self.pb.screen.ndarray[:, :, :3]
            black = bool((px.max(axis=2) < 24).mean() > 0.98)
            blank = black or not on or self.watch.share > 0.8
            dark += blank
            built |= blank
            if built and not blank and not self.m[VEIL] and (self.m[SCREEN] == ROOM) == room:
                break
        for _ in range(24):
            self.tick()
        lost = self.watch.model.lost(bg=range(8))
        icons = bool(self.m[0xFF40] & 2)
        check(built and not off and not white and dark <= BUILD and not lost and icons == sprites,
              f"stage {self.stage + 1}, {name}: LCD off {off}, white {white}, black {dark} frames, "
              f"palettes lost {lost}, sprites {'on' if icons else 'off'}")
        if SHOTS:
            self.pb.screen.image.convert("RGB").save(
                f"{SHOTS}/{self.stage}-{name.replace(' ', '_')}.png")


def main():
    for stage in (1, 3):
        g = Menu(stage)
        g.press("select", "the Compass", False, False)
        g.press("select", "back from the Compass", True, True)
        g.press("start", "the Pack", False, True)
        # SELECT walks its pages round to the first; two have no icons.
        for name, icons in PAGES:
            g.press("select", f"the Pack, {name}", False, icons)
        g.press("start", "back from the Pack", True, True)
        g.pb.stop(save=False)
    print(f"[menu-no-white] {'FAIL ' + str(failures) if failures else 'PASS'}")
    return 1 if failures else 0


PAGES = (("page 2", True), ("page 3", True), ("page 4", True),
         ("page 5", False), ("page 6", False), ("page 7", True))

if __name__ == "__main__":
    sys.exit(main())
