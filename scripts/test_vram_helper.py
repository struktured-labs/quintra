#!/usr/bin/env python3
"""quintra_vram reads and writes a VRAM bank without touching VBK (#1307).

Before #1307 tests selected the attribute bank themselves and then wrote 0
back. If a frame had ended mid-upload with VBK=1, that 0 sent the game's
next attribute write into the tile map (#572's trap, made by the test; it
turned #1288's CI red). This boots the cart, plants a different pattern in
each bank of the BG map, sets VBK=1 the way an interrupted upload leaves it,
and checks that:
  - vram() reads bank 1 and bank 0 and leaves VBK at 1;
  - each bank's bytes match what the game sees through VBK;
  - a range that ends at 0xA000 works (PyBoy rejects that banked slice);
  - vram_write() changes only the named bank, and leaves VBK alone;
  - the old idiom is the bug: it leaves VBK at 0, not the game's 1.
check_vbk_pokes.py keeps the old idiom out of scripts/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pyboy import PyBoy  # noqa: E402

from quintra_vram import vram, vram_write  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
VBK = 0xFF4F
MAP = (0x9800, 0x9A40)    # 18 BG map rows of 32

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        fails += 1


def bank_selected(pb):
    return pb.memory[VBK] & 1


def plant(pb, bank, lo, hi, salt):
    """Fill `bank` through VBK, the way the game writes it."""
    pb.memory[VBK] = bank  # vbk-intent: plant a known pattern via VBK
    for a in range(lo, hi):
        pb.memory[a] = (a * salt + bank) & 0xFF


def through_vbk(pb, bank, lo, hi):
    """What the game reads with `bank` selected: the reference."""
    pb.memory[VBK] = bank  # vbk-intent: the reference reads via VBK on purpose
    return [pb.memory[a] for a in range(lo, hi)]


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    pb.tick(600, False)          # a running CGB cart, past boot

    # Both banks hold known, different bytes, so a read of the wrong bank
    # cannot pass by accident. Nothing ticks after this.
    plant(pb, 0, *MAP, salt=3)
    plant(pb, 1, *MAP, salt=7)
    plant(pb, 0, 0x9FF0, 0xA000, salt=5)
    plant(pb, 1, 0x9FF0, 0xA000, salt=11)
    tiles_ref = through_vbk(pb, 0, *MAP)
    attrs_ref = through_vbk(pb, 1, *MAP)
    check(sum(t != a for t, a in zip(tiles_ref, attrs_ref)) > 500,
          "the two banks hold different bytes")

    # A frame that ended mid-upload: the game has the attribute bank selected.
    pb.memory[VBK] = 1  # vbk-intent: model an interrupted attribute upload
    attrs = vram(pb, 1, *MAP)
    tiles = vram(pb, 0, *MAP)
    one = vram(pb, 1, MAP[0])
    check(bank_selected(pb) == 1, "vram() leaves the game's VBK=1 alone")
    check(attrs == attrs_ref, "vram(bank 1) matches the attribute map")
    check(tiles == tiles_ref, "vram(bank 0) matches the tile map")
    check(one == attrs_ref[0], "vram() single-byte read names its bank")

    end0 = vram(pb, 0, 0x9FF0, 0xA000)
    end1 = vram(pb, 1, 0x9FF0, 0xA000)
    check(len(end0) == len(end1) == 16 and end0 != end1
          and end0 == through_vbk(pb, 0, 0x9FF0, 0xA000)
          and end1 == through_vbk(pb, 1, 0x9FF0, 0xA000),
          "a range that ends at 0xA000 reads all 16 bytes of each bank")
    pb.memory[VBK] = 1  # vbk-intent: back to the interrupted-upload state

    # Writes: only the named bank changes, and VBK stays put.
    cell = MAP[0] + 5
    old0, old1 = vram(pb, 0, cell), vram(pb, 1, cell)
    vram_write(pb, 1, cell, old1 ^ 0x07)
    check(vram(pb, 1, cell) == old1 ^ 0x07 and vram(pb, 0, cell) == old0
          and bank_selected(pb) == 1,
          "vram_write(bank 1) changes bank 1 only and leaves VBK=1")
    vram_write(pb, 0, cell, [old0 ^ 0x01, vram(pb, 0, cell + 1)])
    check(vram(pb, 0, cell) == old0 ^ 0x01 and vram(pb, 1, cell) == old1 ^ 0x07
          and bank_selected(pb) == 1,
          "vram_write(bank 0, list) changes bank 0 only and leaves VBK=1")
    vram_write(pb, 0, cell, old0)
    vram_write(pb, 1, cell, old1)

    for bad in ((2, MAP[0], MAP[0] + 1), (0, 0x7FFF, 0x8001),
                (1, 0x9FFF, 0xA001)):
        try:
            vram(pb, *bad)
            check(False, f"vram{bad} is rejected")
        except ValueError:
            check(True, f"vram{bad} is rejected")

    # The idiom #1307 removes: select bank 1, read, write 0 back. It leaves
    # VBK at 0 when the game had 1 selected.
    pb.memory[VBK] = 1  # vbk-intent: the game's interrupted-upload state
    pb.memory[VBK] = 1  # vbk-intent: the old idiom selects the attribute bank
    _ = [pb.memory[a] for a in range(*MAP)]
    pb.memory[VBK] = 0  # vbk-intent: the old idiom's guess, shown wrong
    check(bank_selected(pb) == 0,
          "the old idiom leaves VBK=0 where the game had 1 (the #1307 bug)")

    pb.stop(save=False)
    if fails:
        print(f"FAIL: {fails} check(s)")
        return 1
    print("PASS: test_vram_helper")
    return 0


if __name__ == "__main__":
    sys.exit(main())
