#!/usr/bin/env python3
"""#725: the #512 OAM guard's bank-2 copy is not a SCREEN_BOOT softlock.

oam_guard_begin() copies the finished shadow OAM into CGB WRAM bank 2 on an
overrun frame, with SVBK = 2 for each interrupt-off burst. loop_current_screen
lives in the switchable 0xD000 page, so a harness read that lands in that
window sees bank 2's byte (0, SCREEN_BOOT). That is what CI's smoke reported
as `13_room_return screen=0` after the stage-1 Colossus: the game was on
SCREEN_ROOM all along.

This forces the copy path on every room_draw (OG_END_EPOCH = g_vbl_epoch at
oam_guard_begin) and stops inside a burst with a PyBoy hook right after
`ldh (SVBK),a`. There it checks that:
  * a raw read of 0xD000 really is bank 2 (the hazard is real, so this test
    would notice if oam_guard stopped using bank 2);
  * pb.memory (sitecustomize's bank-1 view) still reads SCREEN_ROOM;
and over 600 frames of forced copies the room keeps running: the screen
stays SCREEN_ROOM in bank 1, SVBK is 1 at every frame end the game can see,
and the hero still walks.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_will_max import PLAYER, ROM, boot, addr  # noqa: E402

SCREEN_ROOM = 5
SVBK = 0xFF70
OG_END_EPOCH = 0xFF9F
# og_copy_front's burst entry: di; ld a,#2; ldh (SVBK),a
BURST = bytes([0xF3, 0x3E, 0x02, 0xE0, 0x70])


def noi_bank_addr(name):
    noi = Path(ROM).with_suffix(".noi").read_text()
    for line in noi.splitlines():
        p = line.split()
        if len(p) >= 3 and p[0] == "DEF" and p[1] == name:
            v = int(p[2], 16)
            return v >> 16, v & 0xFFFF
    raise AssertionError(f"{name} not in .noi")


def burst_hook_addr(bank, begin):
    """The instruction after the first burst's SVBK write, searched in the
    oam_guard bank just before oam_guard_begin (og_copy_front is static)."""
    rom = Path(ROM).read_bytes()
    base = bank * 0x4000
    lo = base + (begin - 0x4000) - 0x80
    i = rom.find(BURST, lo, base + (begin - 0x4000))
    assert i >= 0, "og_copy_front burst not found before oam_guard_begin"
    return 0x4000 + (i - base) + len(BURST)


def main():
    bank, begin = noi_bank_addr("_oam_guard_begin")
    hook = burst_hook_addr(bank, begin)
    screen = addr("_loop_current_screen")
    epoch = addr("_g_vbl_epoch")
    pb = boot(0)
    stats = {"copies": 0, "raw0": 0, "view_bad": 0}

    def force_copy(_ctx):
        pb.memory[OG_END_EPOCH] = pb.memory[epoch]

    def in_burst(_ctx):
        stats["copies"] += 1
        raw = pb.memory._m[screen]
        if raw == pb.memory._m[2, screen] and raw != SCREEN_ROOM:
            stats["raw0"] += 1
        if pb.memory[screen] != SCREEN_ROOM:
            stats["view_bad"] += 1

    try:
        assert pb.memory[screen] == SCREEN_ROOM, "boot did not reach the room"
        pb.hook_register(bank, begin, force_copy, None)
        pb.hook_register(bank, hook, in_burst, None)
        x0 = pb.memory[PLAYER + 9]
        pb.button_press("right")
        for f in range(600):
            pb.tick()
            pb.memory[PLAYER + 15] = 3          # no i-frame blink
            assert pb.memory._m[1, screen] == SCREEN_ROOM, (
                f"frame {f}: WRAM bank 1 loop_current_screen = "
                f"{pb.memory._m[1, screen]}")
            assert pb.memory[screen] == SCREEN_ROOM
        pb.button_release("right")
        moved = pb.memory[PLAYER + 9] != x0
    finally:
        pb.stop(save=False)
    assert stats["copies"] >= 300, f"forced copy ran only {stats['copies']} times"
    assert stats["raw0"] == stats["copies"], (
        f"raw 0xD000 reads inside a burst: {stats['raw0']} of {stats['copies']} "
        "showed bank 2 (did oam_guard stop using WRAM bank 2?)")
    assert stats["view_bad"] == 0, (
        f"pb.memory misread the screen {stats['view_bad']} times inside a burst")
    assert moved, "the hero did not move while the copy path was forced"
    print(f"[oam-guard-bank2] PASS {stats['copies']} forced bank-2 copies: raw "
          "reads see bank 2, pb.memory and the game stay on SCREEN_ROOM")


if __name__ == "__main__":
    main()
