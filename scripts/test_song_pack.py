#!/usr/bin/env python3
"""Packed songs play the rows they were made from.

- pack and unpack give the rows back, for songs with few and many kinds of row;
- every song in the cartridge, driven at a row a frame through its end and
  over the loop, hands the player the same four lanes as the source file;
- a boss fight starts its song at row 0 of the packed stream.

  uv run --with pyboy python scripts/test_song_pack.py
"""
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import song_pack  # noqa: E402
from test_boss_identity import addr, enter_boss  # noqa: E402
from test_music_song_mode import LAYER_SONG, Rig  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SONGS = ROOT / "src/audio/songs"


def round_trip():
    rnd = random.Random(1)
    for kinds in (1, 255, 256, 900):
        book = [bytes(rnd.randrange(256) for _ in range(4)) for _ in range(kinds)]
        data = b"".join(rnd.choice(book) for _ in range(1200))
        assert song_pack.unpack(song_pack.pack(data)) == data, kinds
    print("[song-pack] round trip PASS")


def catalog():
    """slug -> (rows, bank, source lanes)."""
    index = (SONGS / "song_index.h").read_text()
    out = {}
    for slug, count, loop, bank in re.findall(
            r"song_(\w+) = \{ song_\w+_rows, (\d+), (\d+), 0x[0-9A-F]+, (\d+),", index):
        lanes = song_pack.unpack(song_pack.table((SONGS / f"song_{slug}.c").read_text()))
        out[slug] = (int(count), int(loop), int(bank), lanes)
    assert len(out) >= 11, sorted(out)
    return out


def play(rig, slug, count, loop, bank, lanes):
    """The song's packed rows at a row a frame, twice past its end."""
    # The Last Testament's last rows live in hexa_coda.inc, under its own track.
    count = min(count, len(lanes) // 4)
    rig.play([(1, 1, 1, 0)] * 4, q8=0x0100)
    rig.w8("_music_playing", 0)
    start = addr(f"_song_{slug}_rows")
    rig.w8("_music_song_bank", bank)
    rig.w16("_music_song_rows", start)
    rig.w16("_music_song_ptr", start + song_pack.STREAM)
    rig.w16("_music_song_row", 0)
    rig.w16("_music_song_count", count)
    rig.w16("_music_song_loop", loop)
    rig.w8("_music_playing", 1)
    m, cur = rig.pb.memory, addr("_music_song_cur")
    seen, last = 0, 0
    for _ in range(count + 200):
        rig.pb.tick(1, False)
        row = rig.row()
        if row == last:
            continue
        played = (row or count) - 1 if row != loop or last != count - 1 else count - 1
        got, want = bytes(m[cur + k] for k in range(4)), lanes[played * 4:played * 4 + 4]
        assert got == want, f"{slug} row {played}: played {got.hex()}, written {want.hex()}"
        seen += 1
        last = row
    assert seen >= count + 100, f"{slug}: {seen} rows of {count} and its loop"
    print(f"[song-pack] {slug}: {seen} rows PASS")


def boss():
    pb, _ = enter_boss(0, keep_open=True)
    m = pb.memory
    count, _, bank, lanes = catalog()["crystal_colossus"]
    assert m[addr("_music_layers")] & LAYER_SONG, "the Colossus plays its song"
    assert m[addr("_music_song_bank")] == bank
    row_at, cur = addr("_music_song_row"), addr("_music_song_cur")
    last, seen = None, 0
    for _ in range(400):
        pb.tick()
        row = m[row_at] + 256 * m[row_at + 1]
        if row and row != last and last is not None:
            got, want = bytes(m[cur + k] for k in range(4)), lanes[row * 4 - 4:row * 4]
            assert got == want, f"row {row - 1}: played {got.hex()}, written {want.hex()}"
            seen += 1
        last = row
    assert seen > 40, seen
    pb.stop(save=False)
    print(f"[song-pack] the Crystal Colossus's fight: {seen} rows PASS")


def main():
    round_trip()
    rig = Rig()
    try:
        for slug, song in catalog().items():
            play(rig, slug, *song)
    finally:
        rig.pb.stop(save=False)
    boss()
    print("[song-pack] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
