"""Drum onsets from a take's drum stem, each classified into a kit class.

Onsets: librosa's spectral-flux onset detector on the stem (no backtrack),
so each time is the attack. Class: from the 60 ms after the onset, the
share of energy below 150 Hz (body), 150 Hz - 2 kHz (shell), above 5 kHz
(sizzle), the spectral centroid, and how long the hit takes to fall 20 dB
(decay). The rules are deliberately readable; every hit's features are
kept so a listener can audit a call. Simultaneous hits are one onset here;
the profile decides which piece the single noise channel plays.
"""
from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from .ir import Hit

SR = 22_050
HOP = 128


@dataclass
class Onset:
    t: float
    cls: str
    strength: float
    low: float
    mid: float
    high: float
    centroid: float
    decay: float


def _features(y: np.ndarray, i0: int) -> tuple[float, float, float, float, float]:
    win = y[i0:i0 + int(0.06 * SR)]
    if len(win) < 256:
        win = np.pad(win, (0, 256 - len(win)))
    spec = np.abs(np.fft.rfft(win * np.hanning(len(win)))) ** 2
    f = np.fft.rfftfreq(len(win), 1 / SR)
    tot = spec.sum() + 1e-12
    low = spec[f < 150].sum() / tot
    mid = spec[(f >= 150) & (f < 2000)].sum() / tot
    high = spec[f >= 5000].sum() / tot
    centroid = float((spec * f).sum() / tot)
    # Decay: time for the 5 ms RMS envelope to fall 20 dB below its peak.
    tail = y[i0:i0 + int(0.8 * SR)]
    hop = int(0.005 * SR)
    env = np.array([np.sqrt(np.mean(tail[k:k + hop] ** 2) + 1e-12)
                    for k in range(0, max(1, len(tail) - hop), hop)])
    peak = env[:8].max() if len(env) else 1e-6
    below = np.nonzero(env[np.argmax(env[:8]):] < peak * 0.1)[0]
    decay = (below[0] if len(below) else len(env)) * 0.005
    return low, mid, high, centroid, decay


def classify(low: float, mid: float, high: float, centroid: float, decay: float) -> str:
    """Rules fitted on a take with Suno's own labelled drum MIDI (Blood Hydra
    v1, offset 0.21 s): a pure kick is ~0.98 low band; a snare 0.27-0.60
    mid, 0.07-0.15 high, centroid 0.9-2 kHz; a layered kick+snare sits
    between and is called a kick (the louder body); hats are >0.6 high."""
    if low > 0.85:
        return "kick"
    if high > 0.35:
        if decay > 0.35:
            return "crash"
        if decay > 0.12:
            return "open_hat"
        return "closed_hat"
    if low > 0.6:
        return "kick"
    if 0.3 < low and high < 0.03 and mid > 0.4 and centroid < 800:
        # A tonal shell with no crack: a tom, by brightness.
        return "tom_lo" if centroid < 400 else ("tom_mid" if centroid < 600 else "tom_hi")
    if centroid > 3500 and decay < 0.08:
        return "clap"
    return "snare"


def detect(path: str, delta: float = 0.07) -> list[Onset]:
    y, _ = librosa.load(path, sr=SR, mono=True)
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    frames = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP,
                                        backtrack=False, units="frames", delta=delta)
    peak = float(env.max()) or 1.0
    out = []
    for fr in frames:
        t = float(librosa.frames_to_time(fr, sr=SR, hop_length=HOP))
        i0 = max(0, int(t * SR) - int(0.005 * SR))
        low, mid, high, centroid, decay = _features(y, i0)
        out.append(Onset(t, classify(low, mid, high, centroid, decay),
                         float(env[fr]) / peak, low, mid, high, centroid, decay))
    return out


def to_hits(onsets: list[Onset], grid) -> list[Hit]:
    return [Hit(row=grid.row_of(o.t), cls=o.cls, strength=o.strength)
            for o in onsets if grid.row_of(o.t) >= 0]
