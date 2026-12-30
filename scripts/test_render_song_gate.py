#!/usr/bin/env python3
"""Song gate reads the played row even when a frame ends mid-update (#1528)."""
from types import SimpleNamespace

import numpy as np

from render_song_gate import SongRender, console_events


def capture(shift, wrong_bar=False):
    # A partial last bar exercises wrap without relying on a full bar of rows.
    rows = 259
    names = ("player", "music_row", "render_track", "render_request", "music_layers",
             "music_song_row", "music_song_loop", "music_song_cur", "music_song_count",
             "music_song_gain", "music_song_bar_shift", "music_form_step", "music_pattern_row")
    rig = SongRender.__new__(SongRender)
    rig.nr51 = None
    rig.pin = {}
    rig.sym = sym = {"_" + name: i * 8 for i, name in enumerate(names)}
    mem = bytearray(65536)
    mem[sym["_music_layers"]] = 8
    mem[sym["_music_song_bar_shift"]] = shift

    def put16(name, value):
        mem[sym[name]:sym[name] + 2] = value.to_bytes(2, "little")

    put16("_music_song_count", rows)
    frames = iter(range(rows + 1))

    def tick():
        n = next(frames)
        row = n % rows
        mem[sym["_music_form_step"]] = 0 if wrong_bar and row == 128 else row >> shift
        mem[sym["_music_pattern_row"]] = row % (1 << shift)
        mem[sym["_music_row"]] = (n + 1) & 255
        # Sample after music_row++ but before ++music_song_row at the
        # Crystal Colossus failure and on the last row before looping.
        cursor = row if row in (128, rows - 1) else (row + 1) % rows
        put16("_music_song_row", cursor)

    rig.pb = SimpleNamespace(memory=mem, tick=tick,
                             sound=SimpleNamespace(ndarray=np.zeros((1, 2), dtype=np.int8)))
    played = rig.play(0, rows)["played"]
    return console_events(played, rows, 1 << shift)


if __name__ == "__main__":
    for shift in (4, 5):
        capture(shift)
    try:
        capture(5, wrong_bar=True)
    except RuntimeError as exc:
        assert "row order broke at played row 128:" in str(exc), exc
    else:
        raise AssertionError("gate accepted a repeated bar")
    print("[render-song-gate] PASS split updates, loop wrap and repeated bar detection")
