"""Melody v3 for any take: the Briar v3 pipeline (melody.py) with the take's
own grid and latencies measured instead of hand-fitted.

Briar v3 (rcm/briar-expressive-driver 72b542e47) fitted Briar's 16th grid by a
one-off sweep (165.155 BPM, phase 0.3365 s) and read each stem's onset latency
off a residual plot. Here both are measured per take:

- fit_grid: the 16th grid (BPM and phase) that best fits the drum and `other`
  onsets, searched near the take's drum grid (grid.json's drum_bpm/drum_t0),
  so a bar still starts where the drum grid put it;
- latency: each stem's median onset residual against that grid;
- Drift: the take's slide from that grid, bar by bar (Suno is not on a
  click), so the arrangement runs on the take's own 16ths;
- place: each note stays on its 16th when that sounds within half a row of
  the take's onset, else it goes to the nearest 32nd row, so no note is more
  than half a row off, and a tight take keeps every voice on the 16th;
- merge_retriggers: a transcription's same-pitch double trigger (under
  50 ms) is one note.

The cart's row clock runs 0.025% fast against the frames it renders and
starts about half a frame early (measured on Briar, a property of the driver,
not of a take), so the IR asks for a slightly slower BPM and puts console time
0 CONSOLE_LEAD later than the musical phase; snapping stays on the phase.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from . import melody, transcribe, voices
from .grid import Grid
from .ir import Song
from .salience import PitchEnergy

CONSOLE_SPEED = 1.00025
CONSOLE_LEAD = 0.016
DRUM_SOFT_BELOW = 0.06
LEAD_DP = dict(onset_bonus=1.2, hold_bonus=0.9, leap_k=0.22, height_k=0.03, hold_by="event")
BPM_SPAN = 0.002          # search +-0.2% around the drum grid's tempo
CLIP = 0.03               # an onset further than 30 ms off any 16th costs 30 ms


@dataclass
class FitGrid:
    bpm: float            # the take's tempo
    phase: float          # seconds: a 16th (and the first bar) starts here
    lat_other: float      # median onset residual of each stem, seconds
    lat_bass: float
    lat_drums: float
    cost: float           # mean clipped |residual|, seconds


def _resid(ts: np.ndarray, bpm: float, phase: float) -> np.ndarray:
    six = 60.0 / bpm / 4
    r = (ts - phase) / six
    return (r - np.round(r)) * six


def fit_grid(drum_ts, other_ts, bass_ts, bpm0: float, t0_0: float) -> FitGrid:
    """The 16th grid nearest (bpm0, t0_0) that the drum and `other` onsets fit
    best, and each stem's latency against it. The phase is searched within
    half a 16th of t0_0, so the downbeat the drum grid chose stays the bar."""
    ts = np.concatenate([np.asarray(drum_ts, float), np.asarray(other_ts, float)])
    best = None
    for bpm in np.arange(bpm0 * (1 - BPM_SPAN), bpm0 * (1 + BPM_SPAN), 0.005):
        six = 60.0 / bpm / 4
        phases = np.arange(t0_0 - six / 2, t0_0 + six / 2, 0.0005)
        r = (ts[None, :] - phases[:, None]) / six
        d = np.minimum(np.abs((r - np.round(r)) * six), CLIP).mean(axis=1)
        i = int(np.argmin(d))
        if best is None or d[i] < best[0]:
            best = (float(d[i]), float(bpm), float(phases[i]))
    cost, bpm, phase = best
    med = lambda x: float(np.median(_resid(np.asarray(x, float), bpm, phase))) if len(x) else 0.0
    return FitGrid(bpm, phase, med(other_ts), med(bass_ts), med(drum_ts), cost)


class Drift:
    """A take's tempo drift against its fitted grid. Suno takes are not on a
    click: one drifts up to +25 ms and jumps phase (Void, bar ~60), another
    swings -40..+22 ms (the den). d(t) is the local offset of the take's
    16ths from the fitted grid, tracked bar by bar (a window of +-1 bar, each
    offset searched within half a 16th of the last, so it can move past a
    wrap). The lines are arranged on the take's own 16ths (t - offset - d),
    so the pedal finder and the lead tracker see the take's beats and read
    its stems where it is; place() then puts each note on its console row."""

    def __init__(self, ts, bpm: float, phase: float, duration: float):
        ts = np.sort(np.asarray(ts, float))
        six = 60.0 / bpm / 4
        bar = 16 * six
        centers = np.arange(phase, duration + bar, bar)
        prev, vals = 0.0, []
        for c in centers:
            w = ts[(ts >= c - bar) & (ts < c + bar)]
            if len(w) >= 6:
                cand = np.arange(prev - six / 2, prev + six / 2, 0.001)
                r = (w[None, :] - phase - cand[:, None]) / six
                cost = np.minimum(np.abs((r - np.round(r)) * six), CLIP).mean(axis=1)
                prev = float(cand[int(np.argmin(cost))])
            vals.append(prev)
        v = np.asarray(vals)
        if len(v) >= 3:                       # a median of 3 drops one-bar flukes
            v = np.array([np.median(v[max(0, i - 1):i + 2]) for i in range(len(v))])
        self.t, self.v, self.six = centers, v - np.median(v), six

    def __call__(self, t: float) -> float:
        return float(np.interp(t, self.t, self.v))

    def offset(self, ts, phase: float) -> float:
        """A stem's constant latency once the drift is removed."""
        ts = np.asarray(ts, float)
        if not len(ts):
            return 0.0
        d = (ts - phase - np.interp(ts, self.t, self.v)) / self.six
        return float(np.median((d - np.round(d)) * self.six))


def merge_retriggers(events, window: float = voices.CHORD_WINDOW):
    """One note for a transcription double trigger: a same-pitch onset within
    `window` of the last joins it (Basic Pitch splits one attack into two
    22 ms apart; on a 16th grid they straddle a slot and become two notes)."""
    out, last = [], {}
    for e in sorted(events, key=lambda e: e.t):
        i = last.get(e.midi)
        if i is not None and e.t - out[i].t < window:
            p = out[i]
            out[i] = replace(p, end=max(p.end, e.end), velocity=max(p.velocity, e.velocity))
            continue
        last[e.midi] = len(out)
        out.append(e)
    return out


def sources(events, grid: Grid, lat, key) -> dict:
    """(row, key) -> the take time of the event the arrangement snapped
    there (the loudest, if several): where that note really is."""
    out: dict = {}
    for e in events:
        r = melody.snap(e.t, grid, lat)
        k = (r, key(e))
        v = getattr(e, "velocity", getattr(e, "strength", 0))
        if k not in out or v > out[k][0]:
            out[k] = (v, e.t)
    return {k: t for k, (_, t) in out.items()}


def place(line, grid: Grid, src: dict, key, alt=None, bias: float = 0.0):
    """Each note on the row the console plays it. A note stays on its 16th
    when that sounds within half a row of the take's onset; otherwise (a
    loose or drifting take: Suno is not on a click) it moves to the 32nd
    row nearest the onset. No note is then more than half a row from the
    take, and the take's tight passages keep every voice on the 16th.
    The console sounds row r at grid.time_of(r) - CONSOLE_LEAD. bias: a
    stem's constant lag behind the others (its transcription's latency, the
    bass's against `other`'s), taken off its onsets first, so a late
    transcription does not push it behind the voices sharing its 16th."""
    half = grid.row_sec / 2
    out = []
    for n in sorted(line, key=lambda n: n.row):
        t = src.get((n.row, key(n)))
        if t is None and alt is not None:
            t = next((src[(n.row, a)] for a in alt(n) if (n.row, a) in src), None)
        if t is not None:
            t -= bias
        r = n.row
        if t is not None and abs(grid.time_of(r) - CONSOLE_LEAD - t) > half:
            r = int(round((t + CONSOLE_LEAD - grid.t0) / grid.row_sec))
        if hasattr(n, "length"):
            out.append(replace(n, row=r, length=max(1, n.row + n.length - r)))
        else:
            out.append(replace(n, row=r))
    out.sort(key=lambda n: n.row)
    if out and hasattr(out[0], "length"):
        for i in range(len(out) - 1):
            if out[i].row + out[i].length > out[i + 1].row:
                out[i] = replace(out[i], length=max(1, out[i + 1].row - out[i].row))
        out = [n for i, n in enumerate(out) if i + 1 >= len(out) or n.row < out[i + 1].row]
    return out


def styles(bar_gain: list[float]) -> list[int]:
    """Per-bar style (music_song.h): lead 50% duty on loud bars, 25% elsewhere
    (never the thin 12.5%); CH1 12.5%; lead sustain pace 7; CH1 plucks at
    pace 2; delayed vibrato on."""
    return [(0x80 if g >= 0.86 else 0x40) | 0x04 | 0x01 for g in bar_gain]


def convert_melody(inp, drum_grid: tuple[float, float] | None = None,
                   lead_dp: dict | None = None, pe_cache: Path | None = None,
                   follow_drift: bool = True, place_notes: bool = True) -> tuple[Song, dict]:
    """A take through Melody v3. drum_grid: (bpm, t0) of the drum stem's grid
    to search near (default: the take's inp.bpm / inp.t0)."""
    from . import convert, drums          # audio deps: only when converting
    stems = inp.stems or inp.drums.parent
    other = merge_retriggers(transcribe.read_midi(inp.other_midi))
    bass_ev = merge_retriggers(transcribe.read_midi(inp.bass_midi))
    ons = drums.detect(str(inp.drums), delta=convert.DRUM_DELTA)

    def pe_of(stem: str) -> PitchEnergy:
        if pe_cache is not None:
            import pickle
            c = pe_cache / f"{inp.name}-{stem}.pkl"
            if c.exists():
                return pickle.loads(c.read_bytes())
            pe = PitchEnergy.of(stems / f"{stem}.wav")
            c.parent.mkdir(parents=True, exist_ok=True)
            c.write_bytes(pickle.dumps(pe))
            return pe
        return PitchEnergy.of(stems / f"{stem}.wav")

    pe_o, pe_b = pe_of("other"), pe_of("bass")
    loud = [e.t for e in other if e.velocity >= 40]
    bass_ts = [e.t for e in bass_ev if e.velocity >= voices.MIN_VELOCITY]
    bpm0, t00 = drum_grid or (inp.bpm, inp.t0)
    fit = fit_grid([o.t for o in ons], loud, bass_ts, bpm0, t00)
    grid = Grid(bpm=fit.bpm / CONSOLE_SPEED, t0=fit.phase + CONSOLE_LEAD, rows_per_beat=8)

    import soundfile as sf
    duration = sf.info(str(inp.take)).duration
    drum_ts = [o.t for o in ons]
    if follow_drift:
        drift = Drift(np.concatenate([drum_ts, loud]), fit.bpm, fit.phase, duration)
        offs = [drift.offset(x, fit.phase) for x in (loud, bass_ts, drum_ts)]
        lat_o, lat_b, lat_d = ((lambda t, o=o: o - CONSOLE_LEAD + drift(t)) for o in offs)
    else:
        drift = None
        lat_o, lat_b, lat_d = (x - CONSOLE_LEAD for x in (fit.lat_other, fit.lat_bass, fit.lat_drums))
    rows = grid.bars_spanning(duration) * grid.rows_per_bar
    lead, lead_ref, ped = melody.lead_dp(other, grid, rows, pe_o, lat_o, **(lead_dp or LEAD_DP))
    lead = melody.articulate(lead, grid, pe_o, lat=lat_o)
    bass = melody.pulse_bass(melody.bass_snap(bass_ev, grid, rows, pe_b, lat_b))
    counter = melody.counter_taps(other, grid, rows, lead, bass, ped, pe_o, lat_o, prefer_top=True)
    hits = melody.drums_snap(ons, grid, rows, lat_d, DRUM_SOFT_BELOW)
    if place_notes:
        pitch = lambda n: n.midi
        o_src = sources([e for e in other if e.velocity >= voices.MIN_VELOCITY], grid, lat_o, pitch)
        octv = lambda n: (n.midi - 12, n.midi + 12)
        lead = place(lead, grid, o_src, pitch, octv)
        counter = place(counter, grid, o_src, pitch, octv)
        b_bias = (offs[1] - offs[0]) if drift is not None else (fit.lat_bass - fit.lat_other)
        bass = place(bass, grid, sources([e for e in bass_ev if e.velocity >= voices.MIN_VELOCITY],
                                         grid, lat_b, pitch), pitch, bias=b_bias)
        hits = place(hits, grid, sources(ons, grid, lat_d, lambda h: h.cls), lambda h: h.cls)
        lead, counter, bass = ([n for n in x if 0 <= n.row < rows] for x in (lead, counter, bass))
        hits = [h for h in hits if 0 <= h.row < rows]
    song = Song(name=inp.name, grid=grid, rows=rows, duration=duration,
                lead=lead, counter=counter, bass=bass, drums=hits,
                notes={"other_midi": str(inp.other_midi), "bass_midi": str(inp.bass_midi),
                       "drums": str(inp.drums), "drum_delta": convert.DRUM_DELTA,
                       "stems": str(stems), "arranger": "melody.py (Melody v3)",
                       "grid_fit": {"bpm": fit.bpm, "phase": fit.phase, "cost_ms": 1000 * fit.cost,
                                    "searched_near": [bpm0, t00]},
                       "latency": ({"other": lat_o, "bass": lat_b, "drums": lat_d} if drift is None else
                                   {"offsets": offs, "drift_ms": [round(1000 * x, 1) for x in drift.v]}),
                       "pedals": {str(k): v for k, v in ped.items()}})
    song.bar_gain = convert.bar_gain(inp.take, grid, song.bars)
    song.bar_style = styles(song.bar_gain)
    merged: list[int] = []
    ref = {"lead": lead_ref,
           "lead_skyline": voices.skyline_reference(other, merged),
           "lead_merged": merged[0] if merged else 0, "chord_window": voices.CHORD_WINDOW,
           "bass": [(e.t, e.midi) for e in bass_ev if e.velocity >= voices.MIN_VELOCITY],
           "drums": [(o.t, o.cls) for o in ons], "duration": duration}
    return song, ref
