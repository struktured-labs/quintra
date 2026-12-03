#!/usr/bin/env python3
"""Continue after a Game Over restores every OBJ palette (#425).

room.c keeps `room_stage_seen`, the last stage whose OBJ identity (OBJ 6 +
stage sprite tiles) it uploaded, and skips the upload when the next room is
in the same stage. Game Over and the title then overwrite the OBJ palettes
(the title tableau caches OBJ 0/6/7 as black). A warm title CONTINUE into a
suspend record past that stage's foyer therefore kept OBJ 6 black: the
stage's monsters drew as black silhouettes. A cold boot was fine because
the 0xFF initializer forced the upload.

For each hero:
  * start a run, enter a stage-0 room with monsters (local room five, past
    the foyer, which would otherwise force the upload) and snapshot all 8
    OBJ palettes plus the battery's suspend record,
  * die (HP 0) and let the cartridge play the death beat into GAME OVER,
  * keep the suspend record in the battery (as a battery that outlived the
    death would), press START to the title, choose CONTINUE,
  * assert OBJ 1 is the class palette, every OBJ palette an on-screen
    sprite uses is non-black, and all 8 match the fresh room load.

QUINTRA_CAPTURE_DIR=<dir> saves fresh/continue screenshots per hero.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_stage_states import (  # noqa: E402
    advance_to_court, boot_to_stage, select_rom_topology, symbol_addresses)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
CAPTURE = os.environ.get("QUINTRA_CAPTURE_DIR")
TITLE, ROOM, GAMEOVER = 1, 5, 11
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
        self.m[0x0000] = 0x0A
        self.m[0x4000] = 0
        data = bytes(self.m[0xA000:0xC000])
        self.m[0x0000] = 0
        return data

    def restore_battery(self, data):
        self.m[0x0000] = 0x0A
        self.m[0x4000] = 0
        for i, b in enumerate(data):
            self.m[0xA000 + i] = b
        self.m[0x0000] = 0

    def shot(self, name):
        if CAPTURE:
            self.pb.screen.image.save(str(Path(CAPTURE) / name))


def hero(cls, addrs):
    name = HEROES[cls]
    pb, _, _ = boot_to_stage(ROM, addrs, 0, "normal", cls)
    e = Emu(pb, addrs)
    try:
        room = advance_to_court(pb, addrs, 0)
        e.tick(90)
        check(e.scr() == ROOM and e.m[addrs["_player"]] == cls,
              f"{name}: run in stage-0 room {room}")
        fresh = e.obj_pals()
        used = e.oam_pals()
        e.shot(f"{name.lower()}-fresh.png")
        check(fresh[1] == CLASS_OBJ[cls],
              f"{name}: fresh room OBJ 1 {fmt(fresh[1])} is the class palette")
        check(STAGE_OBJ in used,
              f"{name}: a monster on screen uses OBJ {STAGE_OBJ} (OAM uses {used})")
        save = e.battery()
        check(save[:2] == b"QS", f"{name}: room entry wrote a suspend record")

        e.m[addrs["_player"] + 2] = 0   # HP 0: the cartridge plays its death beat
        check(e.until(lambda: e.scr() == GAMEOVER, 600), f"{name}: death reaches GAME OVER")
        e.tick(60)
        e.restore_battery(save)
        e.tap("start")
        check(e.until(lambda: e.scr() == TITLE, 300), f"{name}: GAME OVER returns to the title")
        e.tick(90)
        e.tap("a")
        check(e.until(lambda: e.scr() == ROOM, 600), f"{name}: title CONTINUE enters the room")
        e.tick(240)
        cont = e.obj_pals()
        cont_used = e.oam_pals()
        e.shot(f"{name.lower()}-continue.png")
        check(e.m[addrs["_run_state"] + 1] == room, f"{name}: continued into room {room}")
        check(cont[1] == CLASS_OBJ[cls],
              f"{name}: continue OBJ 1 {fmt(cont[1])} is the class palette {fmt(CLASS_OBJ[cls])}")
        black = [s for s in cont_used if not any(cont[s])]
        check(not black, f"{name}: no sprite on screen uses a black OBJ palette "
                         f"(used {cont_used}, black {black})")
        for slot in range(8):
            check(cont[slot] == fresh[slot],
                  f"{name}: continue OBJ {slot} {fmt(cont[slot])} == fresh room {fmt(fresh[slot])}")
    finally:
        pb.stop(save=False)


def main():
    if CAPTURE:
        Path(CAPTURE).mkdir(parents=True, exist_ok=True)
    addrs = symbol_addresses(ROM)
    select_rom_topology(ROM)
    for cls in range(len(HEROES)):
        hero(cls, addrs)
    if FAIL:
        print(f"{len(FAIL)} failure(s)")
        sys.exit(1)
    print("continue OBJ palettes OK")


if __name__ == "__main__":
    main()
