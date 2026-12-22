"""Console-neutral song IR.

A song is its grid, its length, three note lines and a drum line, all in
rows of the take's own grid. Notes keep their real MIDI pitch: a profile
folds only where its hardware forces it, and records each fold.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .grid import Grid

# Drum classes the classifier names (drums.py) and profiles map to pieces.
DRUM_CLASSES = ("kick", "snare", "clap", "closed_hat", "open_hat", "crash",
                "ride", "tom_hi", "tom_mid", "tom_lo")


@dataclass
class Note:
    row: int        # onset row
    length: int     # rows it sounds (>= 1)
    midi: int
    velocity: int = 100
    artic: bool = False


@dataclass
class Hit:
    row: int
    cls: str        # one of DRUM_CLASSES
    strength: float = 1.0   # 0..1, relative onset strength (soft hits)


@dataclass
class Song:
    name: str
    grid: Grid
    rows: int                       # the song's length in rows
    duration: float                 # the take's duration in seconds
    lead: list[Note] = field(default_factory=list)
    counter: list[Note] = field(default_factory=list)
    bass: list[Note] = field(default_factory=list)
    drums: list[Hit] = field(default_factory=list)
    loop_row: int = 0
    # Each bar's loudness, 0..1 of the take's loud bars (its 95th-percentile
    # bar RMS): the console follows the take's dynamics, its fades included.
    bar_gain: list[float] = field(default_factory=list)
    bar_style: list[int] = field(default_factory=list)
    notes: dict = field(default_factory=dict)   # provenance: stems, models, decisions

    @property
    def bars(self) -> int:
        return -(-self.rows // self.grid.rows_per_bar)

    def to_json(self) -> dict:
        d = asdict(self)
        d["grid"] = self.grid.to_json()
        return d

    @staticmethod
    def from_json(d: dict) -> "Song":
        return Song(
            name=d["name"], grid=Grid.from_json(d["grid"]), rows=d["rows"],
            duration=d["duration"],
            lead=[Note(**n) for n in d["lead"]],
            counter=[Note(**n) for n in d["counter"]],
            bass=[Note(**n) for n in d["bass"]],
            drums=[Hit(**h) for h in d["drums"]],
            loop_row=d.get("loop_row", 0), bar_gain=d.get("bar_gain", []),
            bar_style=d.get("bar_style", []),
            notes=d.get("notes", {}))

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_json(), indent=1))

    @staticmethod
    def load(path: Path) -> "Song":
        return Song.from_json(json.loads(path.read_text()))
