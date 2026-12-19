"""The take's own time grid: a constant tempo, a first downbeat, and rows.

A row is 1/rows_per_beat of a beat (default 4: sixteenths). Bars are
beats_per_bar beats. The grid never shifts to fit: GBC bar k is compared
with take bar k, so any drift shows up in the gate instead of being hidden.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Grid:
    bpm: float
    t0: float                 # seconds of the first downbeat in the take
    rows_per_beat: int = 4
    beats_per_bar: int = 4

    @property
    def row_sec(self) -> float:
        return 60.0 / self.bpm / self.rows_per_beat

    @property
    def rows_per_bar(self) -> int:
        return self.rows_per_beat * self.beats_per_bar

    @property
    def bar_sec(self) -> float:
        return self.row_sec * self.rows_per_bar

    def row_of(self, t: float) -> int:
        """Nearest row to a time (may be negative before the first downbeat)."""
        return int(math.floor((t - self.t0) / self.row_sec + 0.5))

    def time_of(self, row: float) -> float:
        return self.t0 + row * self.row_sec

    def bar_of(self, t: float) -> int:
        return int(math.floor((t - self.t0) / self.bar_sec))

    def bars_spanning(self, t_end: float) -> int:
        """Bars from the first downbeat that cover the take up to t_end."""
        return max(1, int(math.ceil((t_end - self.t0) / self.bar_sec - 1e-9)))

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(d: dict) -> "Grid":
        return Grid(**d)
