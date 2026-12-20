"""One take -> song IR: grid, lines and drums, full length, pitches as played.

Inputs are files a project already has: the take (for its duration), the
Demucs stems directory (drums.wav), and Basic Pitch (or Suno stem) MIDI for
the `other` and `bass` stems. The grid is the take's own tempo and first
downbeat. Nothing is windowed, re-moded, substituted or rearranged.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from . import drums, transcribe, voices
from .grid import Grid
from .ir import Song
from .salience import PitchEnergy

DRUM_DELTA = 0.03


GAIN_PERCENTILE = 95


def bar_gain(take: Path, grid: Grid, bars: int, percentile: float = GAIN_PERCENTILE) -> list[float]:
    """Each bar's RMS over the take's loud bars (its 95th-percentile bar),
    capped at 1. A lower reference flattens every loud bar to full and
    loses the steps between loud sections (Kilnback's bars 4 and 9)."""
    y, sr = sf.read(str(take), always_2d=True)
    y = y.mean(axis=1)
    rms = []
    for b in range(bars):
        a = int((grid.t0 + b * grid.bar_sec) * sr)
        z = int((grid.t0 + (b + 1) * grid.bar_sec) * sr)
        seg = y[max(0, a):min(len(y), z)]
        rms.append(float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0)
    ref = float(np.percentile(rms, percentile)) or 1.0
    return [round(min(1.0, r / ref), 4) for r in rms]


@dataclass
class TakeInputs:
    name: str
    take: Path            # the full mix (wav)
    drums: Path           # the drum stem
    other_midi: Path
    bass_midi: Path
    bpm: float
    t0: float
    stems: Path | None = None   # holds other.wav and bass.wav; default: beside the drum stem


def convert(inp: TakeInputs, rows_per_beat: int = 8) -> tuple[Song, dict]:
    """The IR and the reference the gate scores against (seconds). Rows are
    32nds by default: a drum onset lands within 24 ms of its row, so with a
    frame of console jitter it stays inside the gate's 50 ms window."""
    grid = Grid(bpm=inp.bpm, t0=inp.t0, rows_per_beat=rows_per_beat)
    duration = sf.info(str(inp.take)).duration
    rows = grid.bars_spanning(duration) * grid.rows_per_bar
    other = transcribe.read_midi(inp.other_midi)
    bass_ev = transcribe.read_midi(inp.bass_midi)
    stems = inp.stems or inp.drums.parent
    pe_other = PitchEnergy.of(stems / "other.wav")
    pe_bass = PitchEnergy.of(stems / "bass.wav")
    bass = voices.bass_line(bass_ev, grid, pe_bass)
    lead, counter = voices.lead_and_counter(other, grid, bass, pe_other)
    onsets = drums.detect(str(inp.drums), delta=DRUM_DELTA)
    song = Song(name=inp.name, grid=grid, rows=rows, duration=duration,
                lead=[n for n in lead if n.row < rows],
                counter=[n for n in counter if n.row < rows],
                bass=[n for n in bass if n.row < rows],
                drums=[h for h in drums.to_hits(onsets, grid) if h.row < rows],
                notes={"other_midi": str(inp.other_midi), "bass_midi": str(inp.bass_midi),
                       "drums": str(inp.drums), "drum_delta": DRUM_DELTA,
                       "stems": str(stems),
                       "before_first_downbeat": {
                           "lead_skyline": sum(1 for t, _ in voices.skyline_reference(other) if t < grid.t0 - grid.row_sec / 2),
                           "drums": sum(1 for o in onsets if o.t < grid.t0 - grid.row_sec / 2)}})
    song.bar_gain = bar_gain(inp.take, grid, song.bars)
    merged: list[int] = []
    reference = {
        "lead": voices.lead_reference(other, grid, pe_other),
        "lead_skyline": voices.skyline_reference(other, merged),   # #1528's, reported
        "lead_merged": merged[0],
        "chord_window": voices.CHORD_WINDOW,
        "bass": voices.bass_reference(bass_ev, grid, pe_bass),
        "drums": [(o.t, o.cls) for o in onsets],
        "duration": duration,
    }
    return song, reference
