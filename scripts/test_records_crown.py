#!/usr/bin/env python3
"""Records shows the Farfold Crown trophy once it is earned (#256 slice 4).

#736 sets META_FLAG_FARFOLD_CROWN (0x08 in the meta flags, SRAM bank 1
byte 11) when a run ends with all nine Farfold relics. The title's Records
page (SELECT) now reads it:

  * a blank cart, or one without the bit: row 3 is empty, so the page does
    not announce the trophy before it is earned;
  * with the bit (and the meta checksum, byte 12 = sum of bytes 0..11):
    row 3 reads FARFOLD CROWN, and the other records rows are unchanged;
  * the bit survives a power cycle: the line is still there after a reboot
    with the same cart RAM.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as T  # noqa: E402

META_FLAGS, META_SUM = 11, 12
CROWN = 0x08
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def open_records(e):
    check(e.until(lambda: e.scr() == T.TITLE, 3000) >= 0, "title reached")
    e.tick(20)
    e.tap("select")
    e.tick(20)
    check(e.shows(2, 5, "- RECORDS -"), "SELECT opens Records")


def set_crown(e):
    m = e.m
    # A blank cart has no meta block yet (the first finished run writes
    # it). Write a minimal valid v2 one: 'Q' 'M' 2, zero best/runs/wins,
    # no win time (0xFFFF), flags; sram_meta.c meta_reset.
    if [m[1, 0xA000 + i] for i in range(3)] != [ord("Q"), ord("M"), 2]:
        block = [ord("Q"), ord("M"), 2, 0, 0, 0, 0, 0, 0, 0xFF, 0xFF, 0]
        for i, v in enumerate(block):
            m[1, 0xA000 + i] = v
    m[1, 0xA000 + META_FLAGS] = m[1, 0xA000 + META_FLAGS] | CROWN
    m[1, 0xA000 + META_SUM] = sum(m[1, 0xA000 + i] for i in range(META_SUM)) & 0xFF


def page(e):
    return [e.row(y) for y in range(18)]


def main():
    e = T.Emu()
    open_records(e)
    plain = page(e)
    check(e.row(3) == T.font_tiles(" " * 20), f"no trophy line before it is earned: {e.row(3)}")
    e.tap("b")
    e.tick(20)

    # Earn it (set_crown writes a valid meta block if the cart has none).
    set_crown(e)
    e.tap("select")
    e.tick(20)
    check(e.shows(3, 3, "FARFOLD CROWN"), f"row 3 reads FARFOLD CROWN: {e.row(3)}")
    crowned = page(e)
    # A valid meta block can add FAST WIN etc. only from real values; this
    # one holds zeros and no win time, so only row 3 may differ.
    other = [y for y in range(18) if y != 3 and crowned[y] != plain[y]]
    check(not other, f"no other Records row changed (rows {other})")
    sram = bytes(e.m[1, 0xA000 + i] for i in range(64))
    e.pb.stop(save=False)

    # Power cycle with the same cart RAM.
    e = T.Emu()
    for i, b in enumerate(sram):
        e.m[1, 0xA000 + i] = b
    open_records(e)
    check(e.shows(3, 3, "FARFOLD CROWN"), "the trophy survives a power cycle")
    e.pb.stop(save=False)

    if FAIL:
        print(f"[records-crown] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[records-crown] PASS Records shows FARFOLD CROWN only once earned; other rows unchanged; survives a reboot")
    return 0


if __name__ == "__main__":
    sys.exit(main())
