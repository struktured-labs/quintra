"""Read song mode's generated track index (src/audio/songs/song_index.h, #1528).

song_header(track) gives a converted track's row count, loop row and rows
bank as the emitter wrote them, so a ROM test can check the cart is playing
that song without pinning numbers a re-convert would change.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "src/audio/songs/song_index.h"
LAYER_SONG = 0x08               # music_song.h


def song_header(track: int) -> dict:
    text = INDEX.read_text()
    tracks = [int(t) for t in re.search(
        r"song_index_track\[\d+\] = \{([^}]*)\}", text).group(1).split(",")]
    slugs = re.findall(r"&song_(\w+)", re.search(
        r"song_index_header\[\d+\] = \{([^}]*)\}", text).group(1))
    if track not in tracks:
        raise KeyError(f"track {track} has no song in {INDEX.name}")
    slug = slugs[tracks.index(track)]
    m = re.search(rf"song_{slug} = \{{ song_{slug}_rows, (\d+), (\d+), 0x([0-9A-F]+), (\d+),", text)
    return {"slug": slug, "rows": int(m.group(1)), "loop": int(m.group(2)),
            "row_frames_q12": int(m.group(3), 16), "bank": int(m.group(4))}
