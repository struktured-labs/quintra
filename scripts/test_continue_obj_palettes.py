#!/usr/bin/env python3
"""Continue after a Game Over restores every OBJ palette (#425).

room.c keeps `room_stage_seen`, the last stage whose OBJ identity (OBJ 6 +
stage sprite tiles) it uploaded, and skips the upload when the next room is
in the same stage. Game Over and the title then overwrite the OBJ palettes
(the title tableau caches OBJ 0/6/7 as black). A warm title CONTINUE into a
suspend record past that stage's foyer therefore kept OBJ 6 black: the
stage's monsters drew as black silhouettes. A cold boot was fine because
the 0xFF initializer forced the upload.

Regressed in #58 (052207fe), when the title began caching OBJ 6 as black;
#6 fixed only the cold-boot half.

For each hero in stages 1, 5 and 9 (STAGES):
  * start a run and enter the stage's court (local room five, past the foyer,
    which would otherwise force the upload); snapshot all 8 OBJ palettes and
    the battery's suspend record. This is the fresh room load,
  * SELECT map -> back and START pack -> back (the room resume path),
  * die (HP 0) through GAME OVER, keep the suspend record in the battery (as
    a battery that outlived the death would), title CONTINUE,
  * cold boot the same battery and CONTINUE from the power-on title.
After every path: no on-screen sprite uses a black OBJ palette, all 8 OBJ
palettes equal the fresh room load, and in stage 1 OBJ 1 is the class palette.

QUINTRA_CAPTURE_DIR=<dir> saves fresh/continue screenshots per hero.
"""
import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from make_stage_states import (  # noqa: E402
    advance_to_court, boot_to_stage, select_rom_topology, symbol_addresses)
from quintra_sram import sram_bank, sram_write, suspend_complete  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
CAPTURE = os.environ.get("QUINTRA_CAPTURE_DIR")
TITLE, ROOM, MAP, INVENTORY, GAMEOVER = 1, 5, 8, 9, 11
STAGES = (0, 4, 8)   # first, middle and last dungeon (0-based)
HEROES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
STAGE_OBJ = 6   # boss_stage_pal: the stage's mini-boss / monster palette


def bgr555(r, g, b):
    return (b << 10) | (g << 5) | r


# src/render/class_palettes.c (same table as test_hero_palette_stage_start)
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
    def __init__(self, pb, addrs):
        self.pb, self.m, self.a = pb, pb.memory, addrs

    def scr(self):
        return self.m[self.a["_loop_current_screen"]]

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

    def obj_pals(self):
        """All 8 OBJ palettes, read between frames; restores OCPS."""
        saved = self.m[0xFF6A]
        out = []
        for slot in range(8):
            pal = []
            for i in range(4):
                self.m[0xFF6A] = slot * 8 + i * 2
                lo = self.m[0xFF6B]
                self.m[0xFF6A] = slot * 8 + i * 2 + 1
                pal.append((lo | (self.m[0xFF6B] << 8)) & 0x7FFF)
            out.append(tuple(pal))
        self.m[0xFF6A] = saved & 0xBF
        return out

    def oam_pals(self):
        """OBJ palettes used by visible sprites (OAM y in 1..159)."""
        return sorted({self.m[0xFE00 + 4 * i + 3] & 7 for i in range(40)
                       if 0 < self.m[0xFE00 + 4 * i] < 160})

    def battery(self):
        return sram_bank(self.pb, 0)

    def restore_battery(self, data):
        sram_write(self.pb, 0, 0xA000, data)

    def shot(self, name):
        if CAPTURE:
            self.pb.screen.image.save(str(Path(CAPTURE) / name))


def compare(e, name, path, fresh, room, cls, stage, shot):
    """Assert the current room's OBJ palettes equal the fresh room load."""
    pals = e.obj_pals()
    used = e.oam_pals()
    e.shot(shot)
    check(e.scr() == ROOM and e.m[e.a["_run_state"] + 1] == room,
          f"{name}: {path} is back in room {room}")
    if stage == 0:
        # A fresh run has earned no upgrade tier: the class-select colours.
        check(pals[1] == CLASS_OBJ[cls],
              f"{name}: {path} OBJ 1 {fmt(pals[1])} is the class palette")
    black = [s for s in used if not any(pals[s])]
    check(not black, f"{name}: {path}: no on-screen sprite uses a black OBJ "
                     f"palette (used {used}, black {black})")
    stale = [s for s in range(8) if pals[s] != fresh[s]]
    check(not stale, f"{name}: {path}: all 8 OBJ palettes equal the fresh room "
                     f"load (differ: {[(s, fmt(pals[s]), fmt(fresh[s])) for s in stale]})")


def run(cls, stage, addrs):
    name = f"{HEROES[cls]} stage {stage + 1}"
    tag = f"{HEROES[cls].lower()}-s{stage + 1}"
    pb, _, _ = boot_to_stage(ROM, addrs, stage, "normal", cls)
    e = Emu(pb, addrs)
    try:
        room = advance_to_court(pb, addrs, stage)
        e.tick(90)
        check(e.scr() == ROOM and e.m[addrs["_player"]] == cls,
              f"{name}: run in room {room}")
        fresh = e.obj_pals()
        used = e.oam_pals()
        e.shot(f"{tag}-fresh.png")
        check(len([s for s in used if s != 1]) >= 1,
              f"{name}: sprites besides the hero are on screen (OAM uses {used})")
        if stage == 0:
            check(fresh[1] == CLASS_OBJ[cls],
                  f"{name}: fresh room OBJ 1 {fmt(fresh[1])} is the class palette")
            # #425 blacked out OBJ {STAGE_OBJ} after Continue. Which monsters
            # this court rolls drifts with the RNG (it was a Shard Crab or
            # Facet Ram, now a Flutterbat and Hornets, #369), so prove the
            # slot itself is live here; compare() then requires every resume
            # path to reload it exactly.
            check(any(fresh[STAGE_OBJ]),
                  f"{name}: fresh room OBJ {STAGE_OBJ} {fmt(fresh[STAGE_OBJ])} "
                  f"carries the stage monster palette")
        black = [s for s in used if not any(fresh[s])]
        check(not black, f"{name}: fresh room uses no black OBJ palette ({black})")
        e.until(lambda: suspend_complete(e.battery()), 300)
        save = e.battery()
        check(save[:2] == b"QS", f"{name}: room entry wrote a suspend record")

        # SELECT map and START pack both return through the room resume path.
        for path, opener, screen in (("map return", "select", MAP),
                                     ("pack return", "start", INVENTORY)):
            e.tap(opener)
            check(e.until(lambda: e.scr() == screen, 120), f"{name}: {path}: screen opens")
            e.tick(40)
            e.tap("b")
            check(e.until(lambda: e.scr() == ROOM, 120), f"{name}: {path}: room resumes")
            e.tick(60)
            compare(e, name, path, fresh, room, cls, stage,
                    f"{tag}-{path.split()[0]}.png")

        e.m[addrs["_player"] + 2] = 0   # HP 0: the cartridge plays its death beat
        check(e.until(lambda: e.scr() == GAMEOVER, 600), f"{name}: death reaches GAME OVER")
        e.tick(60)
        e.restore_battery(save)
        # The animated Game Over (#189): the first press finishes the layout,
        # the next one returns to the title.
        for _ in range(3):
            e.tap("start")
            if e.until(lambda: e.scr() == TITLE, 60):
                break
        check(e.until(lambda: e.scr() == TITLE, 300), f"{name}: GAME OVER returns to the title")
        e.tick(90)
        e.tap("a")
        check(e.until(lambda: e.scr() == ROOM, 600), f"{name}: title CONTINUE enters the room")
        e.tick(240)
        compare(e, name, "continue after GAME OVER", fresh, room, cls, stage,
                f"{tag}-continue.png")
    finally:
        pb.stop(save=False)

    # Cold boot with the same battery: power-on title CONTINUE.
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
               ram_file=io.BytesIO(save + bytes(len(save) * 3)))
    e = Emu(pb, addrs)
    try:
        check(e.until(lambda: e.scr() == TITLE, 2400), f"{name}: cold boot reaches the title")
        e.tick(90)
        e.tap("a")
        check(e.until(lambda: e.scr() == ROOM, 600), f"{name}: cold CONTINUE enters the room")
        e.tick(240)
        compare(e, name, "cold-boot continue", fresh, room, cls, stage,
                f"{tag}-cold.png")
    finally:
        pb.stop(save=False)


def main():
    if CAPTURE:
        Path(CAPTURE).mkdir(parents=True, exist_ok=True)
    addrs = symbol_addresses(ROM)
    select_rom_topology(ROM)
    for stage in STAGES:
        for cls in range(len(HEROES)):
            run(cls, stage, addrs)
    if FAIL:
        print(f"{len(FAIL)} failure(s)")
        sys.exit(1)
    print("continue OBJ palettes OK")


if __name__ == "__main__":
    main()
