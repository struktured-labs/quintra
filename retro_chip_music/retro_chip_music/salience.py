"""Pitch energy in a stem: is a note re-attacked, still ringing, or weak? (#1565)

A constant-Q spectrogram of the Demucs stem, one bin a semitone, in dB.
The converter and the gate ask it questions about the audio, never about
console output, so a filter that uses it cannot learn from what it scores:

- rise(midi, t): how far the pitch's energy climbs across t. A transcribed
  repeat with no climb is one held note that Basic Pitch split in two.
- ringing(midi, a, b, peak): the pitch stays within RING_DB of its peak
  through [a, b], so a rest there would cut a sounding note.
- weak(midi, t0, t1): the pitch is more than WEAK_DB below the strongest
  pitch sounding then: a transcription ghost, not a voice.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

MIDI_LO = 24                 # C1
N_BINS = 84                  # to B7
HOP = 256
SR = 22050
REATTACK_DB = 3.0            # a rise under this is no new attack
RING_DB = 6.0
WEAK_DB = 12.0
WINDOW = 0.040               # seconds either side of an attack


@dataclass
class PitchEnergy:
    db: np.ndarray           # (N_BINS, frames)
    hop_sec: float

    @staticmethod
    def of(stem: Path) -> "PitchEnergy":
        import librosa
        y, _ = librosa.load(str(stem), sr=SR, mono=True)
        c = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.midi_to_hz(MIDI_LO),
                               n_bins=N_BINS, bins_per_octave=12))
        return PitchEnergy(db=librosa.amplitude_to_db(c, ref=np.max, top_db=80.0),
                           hop_sec=HOP / SR)

    def _f(self, t: float) -> int:
        return int(np.clip(round(t / self.hop_sec), 0, self.db.shape[1] - 1))

    def _row(self, midi: int) -> np.ndarray | None:
        k = midi - MIDI_LO
        return self.db[k] if 0 <= k < N_BINS else None

    def level(self, midi: int, a: float, b: float) -> float:
        """The pitch's peak dB over [a, b]."""
        r = self._row(midi)
        if r is None:
            return -80.0
        fa, fb = self._f(a), self._f(b)
        return float(r[fa:max(fa + 1, fb + 1)].max())

    def rise(self, midi: int, t: float, w: float = WINDOW) -> float:
        """Peak just after t minus the mean just before it, in dB."""
        r = self._row(midi)
        if r is None:
            return 99.0
        f, n = self._f(t), max(1, int(round(w / self.hop_sec)))
        before = r[max(0, f - n):f]
        if len(before) == 0:
            return 99.0
        return float(r[f:f + n + 1].max() - before.mean())

    def reattacked(self, midi: int, t: float) -> bool:
        return self.rise(midi, t) >= REATTACK_DB

    def ringing(self, midi: int, a: float, b: float, peak: float) -> bool:
        """The pitch stays within RING_DB of `peak` from a up to b (b, the
        next onset, excluded)."""
        r = self._row(midi)
        if r is None:
            return False
        fa, fb = self._f(a), self._f(b)
        return bool(r[fa:max(fa + 1, fb)].min() >= peak - RING_DB)

    def weak(self, midi: int, a: float, b: float) -> bool:
        """More than WEAK_DB below the strongest pitch over [a, b]."""
        fa, fb = self._f(a), self._f(b)
        top = float(self.db[:, fa:max(fa + 1, fb + 1)].max())
        return self.level(midi, a, b) < top - WEAK_DB
