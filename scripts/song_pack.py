#!/usr/bin/env python3
"""A song's rows, packed (rom-space): 255 common rows once, then a byte a row.

  bytes 0..1019   the dictionary: 255 rows of four lanes, most used first
  from 1020 on    a byte a row: a dictionary entry, or 255 and the row itself

A song has 300 to 1,000 different rows among its 1,000 to 3,000, so this is
a little over half the size. music_song.c reads it, one row at a time.

  python3 scripts/song_pack.py FILE...   repack raw song files in place
"""
import re
import sys
from collections import Counter
from pathlib import Path

LANES = 4
ENTRIES = 255
STREAM = ENTRIES * LANES        # music_song.h: SONG_PACK_STREAM
MARK = "// Packed by scripts/song_pack.py: 255 common rows, then a byte a row."


def pack(data: bytes) -> bytes:
    if not data or len(data) % LANES:
        raise ValueError("a song is whole rows")
    rows = [bytes(data[i:i + LANES]) for i in range(0, len(data), LANES)]
    # Ties break on the row itself, so the output does not depend on order.
    common = sorted(Counter(rows).items(), key=lambda r: (-r[1], r[0]))[:ENTRIES]
    where = {row: i for i, (row, _) in enumerate(common)}
    book = b"".join(row for row, _ in common).ljust(STREAM, b"\0")
    return book + b"".join(
        bytes([where[r]]) if r in where else bytes([ENTRIES]) + r for r in rows)


def unpack(packed: bytes) -> bytes:
    out, i = bytearray(), STREAM
    while i < len(packed):
        k = packed[i]
        at = i + 1 if k == ENTRIES else k * LANES
        out += packed[at:at + LANES]
        i += 1 + LANES * (k == ENTRIES)
    if len(out) % LANES:
        raise ValueError("cut short inside a row")
    return bytes(out)


ROWS = re.compile(r"(const u8 song_\w+_rows\[)(\d+)(\] = \{\n)(.*?)(\n\};)", re.S)


def table(text: str) -> bytes:
    """The packed rows of one song file."""
    return bytes(int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", ROWS.search(text)[4]))


def c_bytes(data: bytes) -> str:
    return ",\n".join("    " + ",".join(f"0x{b:02X}" for b in data[k:k + 16])
                      for k in range(0, len(data), 16))


def main() -> int:
    for name in sys.argv[1:]:
        path = Path(name)
        text = path.read_text()
        if MARK in text:
            raise SystemExit(f"{path}: already packed")
        raw = table(text)
        out = pack(raw)
        assert unpack(out) == raw
        path.write_text(ROWS.sub(
            lambda m: f"{MARK}\n{m[1]}{len(out)}{m[3]}{c_bytes(out)}{m[5]}", text))
        print(f"{path.name}: {len(raw)} -> {len(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
