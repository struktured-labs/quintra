#!/usr/bin/env python3
"""The #1565 tightness numbers for converted songs (IR files).

    song_tightness.py IR.json [IR.json ...] [--out FILE.json]

Each IR names its transcription and drum stem; the other and bass stems sit
beside the drum stem (Demucs). Prints one line a song and writes the dicts.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "retro_chip_music"))
from retro_chip_music import tightness, transcribe  # noqa: E402
from retro_chip_music.ir import Song  # noqa: E402
from retro_chip_music.salience import PitchEnergy  # noqa: E402

COLS = ("lead_notes", "stolen_pct", "short_pct", "blips", "lead_split_repeats",
        "bass_split_repeats", "ringing_rests", "median_lead_rows", "leap_pct", "melody_agree_pct",
        "counter_on_lead_onset_pct")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("irs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    res = {}
    for p in a.irs:
        song = Song.load(p)
        stems = Path(song.notes["drums"]).parent
        m = tightness.measure(song, transcribe.read_midi(Path(song.notes["other_midi"])),
                              PitchEnergy.of(stems / "other.wav"), PitchEnergy.of(stems / "bass.wav"),
                              transcribe.read_midi(Path(song.notes["bass_midi"])))
        res[song.name] = m
        print(song.name, " ".join(f"{k}={m[k]}" for k in COLS), flush=True)
    if a.out:
        a.out.write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
