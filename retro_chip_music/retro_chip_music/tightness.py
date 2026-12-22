"""How tight an arrangement is: the #1565 numbers, from the IR and the stems.

Every count is over the lines the cart plays (the IR), checked against the
transcription and the stem audio:

- stolen: a lead note that drops 5+ semitones below the previous lead
  note while the transcription still sounds the previous pitch (the
  onset skyline handing the lead to a lower chord tone).
- short / blips: lead notes of one 16th (2 rows) or less / of one row.
- split repeats: a same-pitch note that follows another within a row
  with no re-attack in the stem: one held note played twice.
- ringing rests: a lead rest of 1/8 or less (4 rows) while the stem
  still sounds the note before it.
- continuity: median lead length in rows, share of steps of a 5th+.
- melody agreement: of the rows where the stem sounds (its loudest pitch
  from C3 up within 40 dB of the stem's peak), the share where the lead
  plays that pitch class. Audio only, so it checks the lead against what
  is heard, not against the transcription it was built from.
"""
from __future__ import annotations

from statistics import median

from .grid import Grid
from .ir import Note, Song
from .salience import PitchEnergy
from .transcribe import Event
from .voices import MIN_VELOCITY, _onset_times

STEAL_DROP = 5
SHORT_ROWS = 2
SHORT_REST_ROWS = 4
LEAP = 7


def _sounding(events: list[Event], midi: int, t: float) -> bool:
    return any(e.midi == midi and e.t < t - 0.01 and e.end > t + 0.01 for e in events)


def split_repeats(line: list[Note], grid: Grid, pe: PitchEnergy,
                  at: dict[tuple[int, int], float] | None = None) -> int:
    """`at`: (row, midi) -> the take's onset time, where the re-attack is read
    (the converter's own rule); a note without one is read at its row."""
    n = 0
    for p, q in zip(line, line[1:]):
        t = (at or {}).get((q.row, q.midi), grid.time_of(q.row))
        if q.midi == p.midi and q.row - (p.row + p.length) <= 1 and not pe.reattacked(q.midi, t):
            n += 1
    return n


def ringing_rests(line: list[Note], grid: Grid, pe: PitchEnergy) -> tuple[int, int]:
    """(short rests, of them cutting a ringing note)."""
    short = cut = 0
    for p, q in zip(line, line[1:]):
        gap = q.row - (p.row + p.length)
        if 1 <= gap <= SHORT_REST_ROWS:
            short += 1
            a, b = grid.time_of(p.row), grid.time_of(p.row + p.length)
            peak = pe.level(p.midi, a, b)
            if pe.ringing(p.midi, b, grid.time_of(q.row), peak):
                cut += 1
    return short, cut


MELODY_LO = 48
AUDIBLE_DB = -40.0


def melody_agreement(lead: list[Note], grid: Grid, pe: PitchEnergy) -> float:
    import numpy as np
    from .salience import MIDI_LO
    at = {}
    for n in lead:
        for r in range(n.row, n.row + n.length):
            at[r] = n.midi
    rows = max(at) + 1 if at else 0
    agree = heard = 0
    lo = MELODY_LO - MIDI_LO
    for r in range(rows):
        fa, fb = pe._f(grid.time_of(r)), pe._f(grid.time_of(r + 1))
        seg = pe.db[lo:, fa:max(fa + 1, fb)].mean(axis=1)
        k = int(np.argmax(seg))
        if seg[k] < AUDIBLE_DB:
            continue
        heard += 1
        agree += r in at and (at[r] - (MELODY_LO + k)) % 12 == 0
    return round(100 * agree / max(1, heard), 1)


def measure(song: Song, other: list[Event], pe_other: PitchEnergy,
            pe_bass: PitchEnergy, bass_ev: list[Event] | None = None) -> dict:
    g = song.grid
    ev = [e for e in other if e.velocity >= MIN_VELOCITY]
    lead = sorted(song.lead, key=lambda n: n.row)
    stolen = sum(1 for p, q in zip(lead, lead[1:])
                 if q.midi <= p.midi - STEAL_DROP and _sounding(ev, p.midi, g.time_of(q.row)))
    steps = [abs(q.midi - p.midi) for p, q in zip(lead, lead[1:])]
    short, cut = ringing_rests(lead, g, pe_other)
    lead_on = {n.row for n in lead}
    counter = sorted(song.counter, key=lambda n: n.row)
    n = max(1, len(lead))
    return {
        "lead_notes": len(lead),
        "stolen": stolen, "stolen_pct": round(100 * stolen / n, 1),
        "short_pct": round(100 * sum(1 for x in lead if x.length <= SHORT_ROWS) / n, 1),
        "blips": sum(1 for x in lead if x.length == 1),
        "lead_split_repeats": split_repeats(lead, g, pe_other, _onset_times(other, g)),
        "bass_notes": len(song.bass),
        "bass_split_repeats": split_repeats(sorted(song.bass, key=lambda x: x.row), g, pe_bass,
                                            _onset_times(bass_ev or [], g)),
        "counter_notes": len(counter),
        "counter_on_lead_onset_pct": round(100 * sum(1 for x in counter if x.row in lead_on)
                                           / max(1, len(counter)), 1),
        "short_rests": short, "ringing_rests": cut,
        "median_lead_rows": median(x.length for x in lead) if lead else 0,
        "melody_agree_pct": melody_agreement(lead, g, pe_other),
        "leap_pct": round(100 * sum(1 for s in steps if s >= LEAP) / max(1, len(steps)), 1),
    }
