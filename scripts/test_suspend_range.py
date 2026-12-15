#!/usr/bin/env python3
"""A suspend record with a valid checksum but out-of-range fields is refused (#540).

The 8-bit additive checksum lets ~1 in 256 random corruptions through, and
every compensating byte pair. sram_load_run therefore range-checks the fields
that index tables or choose a world. A refused record is wiped, so the title
drops its CONTINUE line instead of offering an A that does nothing.

One real battery image comes from a fresh run's foyer save. Each case mutates
one field, re-seals the checksum, cold-boots, and presses A at the title.
"""
import re
import tempfile
from pathlib import Path

from pyboy import PyBoy
from quintra_sram import SUSPEND_BANK, sram_read

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
SCREEN_TITLE, SCREEN_ROOM = 1, 5

# run_state / player byte offsets inside the record (fixed suspend ABI).
RS_WORLD_MODE, RS_WORLD_SCREEN, RS_DIFFICULTY = 17, 18, 26
PL_CLASS, PL_HP_MAX, PL_HP = 0, 1, 2
HDR = 5


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, SCREEN = addr("_run_state"), addr("_player"), addr("_loop_current_screen")


def tick(pb, n):
    for _ in range(n):
        pb.tick()


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    tick(pb, held)
    pb.button_release(button)
    tick(pb, released)


def sram(pb, lo, hi):
    return sram_read(pb, SUSPEND_BANK, lo, hi - lo)


def sealed(image):
    rs_len, pl_len = image[3], image[4]
    n = rs_len + pl_len
    return (image[:2] == b"QS"
            and image[HDR + n] == sum(image[HDR:HDR + n]) & 0xFF)


def make_image(td):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    tick(pb, 240)
    press(pb, "start")
    tick(pb, 30)
    press(pb, "a")
    # Peek only every 60 frames: poking the MBC RAM gate while the game is
    # mid-save would drop its writes and tear the very record under test.
    image = b""
    for _ in range(10):
        tick(pb, 60)
        if pb.memory[SCREEN] != SCREEN_ROOM:
            continue
        image = sram(pb, 0xA000, 0xA000 + 0x200)
        if sealed(image):
            break
    assert image and sealed(image), "fresh run never sealed a foyer suspend"
    # The record must mirror WRAM at the offsets this test pokes.
    rs_len = image[3]
    for off in (RS_WORLD_MODE, RS_WORLD_SCREEN, RS_DIFFICULTY):
        assert image[HDR + off] == pb.memory[RS + off], f"run_state offset {off} drifted"
    for off in (PL_CLASS, PL_HP_MAX, PL_HP):
        assert image[HDR + rs_len + off] == pb.memory[PL + off], f"player offset {off} drifted"
    battery = Path(td) / "base.sav"
    with battery.open("w+b") as f:
        pb.stop(save=True, ram_file=f)
    return bytearray(battery.read_bytes())


def boot_with(td, base, edits):
    image = bytearray(base)
    rs_len, pl_len = image[3], image[4]
    for (region, off), value in edits.items():
        image[HDR + (0 if region == "rs" else rs_len) + off] = value
    n = rs_len + pl_len
    image[HDR + n] = sum(image[HDR:HDR + n]) & 0xFF
    battery = Path(td) / "case.sav"
    battery.write_bytes(bytes(image))
    with battery.open("rb") as f:
        pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=f)
    tick(pb, 240)
    assert pb.memory[SCREEN] == SCREEN_TITLE, "cold boot did not reach the title"
    press(pb, "a")
    tick(pb, 60)
    return pb


def main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="quintra-range-") as td:
        base = make_image(td)
        hp_max = base[HDR + base[3] + PL_HP_MAX]

        pb = boot_with(td, base, {})
        if pb.memory[SCREEN] != SCREEN_ROOM:
            failures.append("control: an untouched record did not resume")
        pb.stop(save=False)

        pb = boot_with(td, base, {("pl", PL_HP): 255})
        if pb.memory[SCREEN] != SCREEN_ROOM:
            failures.append("hp 255: should resume with HP clamped, not be refused")
        elif pb.memory[PL + PL_HP] > hp_max:
            failures.append(f"hp 255: resumed with hp {pb.memory[PL + PL_HP]} > max {hp_max}")
        pb.stop(save=False)

        rejects = {
            "class_id 5": {("pl", PL_CLASS): 5},
            "class_id 200": {("pl", PL_CLASS): 200},
            "difficulty 7": {("rs", RS_DIFFICULTY): 7},
            "world_mode 2": {("rs", RS_WORLD_MODE): 2},
            "world_screen 200": {("rs", RS_WORLD_MODE): 1, ("rs", RS_WORLD_SCREEN): 200},
            "world_screen 60": {("rs", RS_WORLD_MODE): 1, ("rs", RS_WORLD_SCREEN): 60},
            "hp_max 0": {("pl", PL_HP_MAX): 0},
        }
        for name, edits in rejects.items():
            pb = boot_with(td, base, edits)
            if pb.memory[SCREEN] != SCREEN_TITLE:
                failures.append(f"{name}: resumed (screen {pb.memory[SCREEN]}) instead of refusing")
            elif sram(pb, 0xA000, 0xA002) == b"QS":
                failures.append(f"{name}: refused but the record was not wiped")
            else:
                # The CONTINUE line is gone: START now starts a new run.
                press(pb, "start")
                tick(pb, 30)
                if pb.memory[SCREEN] == SCREEN_TITLE:
                    failures.append(f"{name}: title did not take START after the refusal")
            pb.stop(save=False)

        # Legal Riftwild screens past the 6x6 fields stay accepted: the last
        # den room (36 + 2*4 + 3), the last secret merchant cave (48 + 2) and
        # the hidden dungeons' reward rooms: the fairy ring's (51 + 2, #1274)
        # and the secret rocks' (54 + 2, 57 + 2, #1278).
        for legal in (47, 50, 53, 56, 59):
            pb = boot_with(td, base, {("rs", RS_WORLD_MODE): 1, ("rs", RS_WORLD_SCREEN): legal})
            if pb.memory[SCREEN] == SCREEN_TITLE and sram(pb, 0xA000, 0xA002) != b"QS":
                failures.append(f"world_screen {legal} (a legal den/cave screen) was refused")
            pb.stop(save=False)

    if failures:
        for f in failures:
            print("  FAIL", f)
        raise SystemExit(f"[suspend-range] {len(failures)} failure(s)")
    print("[suspend-range] PASS valid record resumes; hp clamps; class/difficulty/"
          "world_mode/world_screen/hp_max out of range refuse, wipe, and drop CONTINUE")


if __name__ == "__main__":
    main()
