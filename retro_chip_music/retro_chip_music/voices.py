"""Split transcribed stems into a lead, a counter-line and a bass.

The `other` stem is usually polyphonic. The lead is its onset skyline: at
each onset row the highest note that starts there, held to its own end or
the next lead onset. The counter-line is taken from what is left: at each
onset row a note strictly below the lead sounding then, preferring a pitch
class the lead and bass are not already sounding (a fourth voice that
doubles them adds no harmony), and among those the note nearest the
previous counter note (voice-leading continuity). The bass stem is
monophonic in practice; the lowest onset of a row wins, and every onset is
kept (eighth-note figures survive).

Every choice is on the take's own grid and pitches are untouched.
"""
from __future__ import annotations

from collections import defaultdict

from .grid import Grid
from .ir import Note
from .transcribe import Event

MIN_VELOCITY = 20        # Basic Pitch's faint ghost notes


def _rows(events: list[Event], grid: Grid) -> dict[int, list[tuple[int, int, int]]]:
    """Onsets by row: (midi, end_row, velocity), loudest first per pitch."""
    by_row: dict[int, dict[int, tuple[int, int]]] = defaultdict(dict)
    for e in events:
        if e.velocity < MIN_VELOCITY:
            continue
        r = grid.row_of(e.t)
        if r < 0:
            continue
        end = max(r + 1, grid.row_of(e.end))
        prev = by_row[r].get(e.midi)
        if prev is None or e.velocity > prev[1]:
            by_row[r][e.midi] = (end, e.velocity)
    return {r: sorted(((m, end, v) for m, (end, v) in d.items()), reverse=True)
            for r, d in by_row.items()}


def _line(onsets: list[tuple[int, int, int, int]]) -> list[Note]:
    """(row, midi, end, velocity) onsets -> monophonic notes, each held to
    its end or the next onset."""
    onsets.sort()
    notes = []
    for i, (r, m, end, v) in enumerate(onsets):
        nxt = onsets[i + 1][0] if i + 1 < len(onsets) else end
        notes.append(Note(row=r, length=max(1, min(end, nxt) - r), midi=m, velocity=v))
    return notes


def lead_and_counter(events: list[Event], grid: Grid, bass: list[Note] | None = None
                     ) -> tuple[list[Note], list[Note]]:
    """bass: the bass line, so the counter can avoid doubling its pitch class."""
    rows = _rows(events, grid)
    lead_on = []
    rest: dict[int, list[tuple[int, int, int]]] = {}
    for r in sorted(rows):
        top, *others = rows[r]
        lead_on.append((r, *top))
        if others:
            rest[r] = others
    lead = _line(lead_on)

    # The lead sounding at each row, to keep the counter strictly below it.
    lead_at: dict[int, int] = {}
    for n in lead:
        for r in range(n.row, n.row + n.length):
            lead_at[r] = n.midi
    bass_at: dict[int, int] = {}
    for n in bass or []:
        for r in range(n.row, n.row + n.length):
            bass_at[r] = n.midi
    counter_on = []
    prev = None
    for r in sorted(rest):
        cap = lead_at.get(r, 128)
        cands = [c for c in rest[r] if c[0] < cap]
        if not cands:
            continue
        sounding = {cap % 12} | ({bass_at[r] % 12} if r in bass_at else set())
        fresh = [c for c in cands if c[0] % 12 not in sounding]
        cands = fresh or cands
        if prev is None:
            pick = cands[0]                         # the highest inner voice
        else:
            pick = min(cands, key=lambda c: (abs(c[0] - prev), -c[2]))
        counter_on.append((r, *pick))
        prev = pick[0]
    return lead, _line(counter_on)


def bass_line(events: list[Event], grid: Grid) -> list[Note]:
    rows = _rows(events, grid)
    return _line([(r, *min(rows[r])) for r in sorted(rows)])


# Onsets this close are one attack (a chord, a roll, a flam): the 32nd grid
# is 48 ms, so one console voice cannot play two of them (#1528, grokbot).
CHORD_WINDOW = 0.050


def lead_reference(events: list[Event], merged: list[int] | None = None
                   ) -> list[tuple[float, int]]:
    """The take's lead in seconds, before any grid: the onset skyline over
    onsets within CHORD_WINDOW of the first of them. The gate scores against
    this. `merged`, when given, gets one count: onsets folded into another."""
    evs = sorted((e for e in events if e.velocity >= MIN_VELOCITY), key=lambda e: e.t)
    out: list[tuple[float, int]] = []
    i = 0
    while i < len(evs):
        j = i
        while j + 1 < len(evs) and evs[j + 1].t - evs[i].t <= CHORD_WINDOW:
            j += 1
        top = max(evs[i:j + 1], key=lambda e: e.midi)
        out.append((top.t, top.midi))
        i = j + 1
    if merged is not None:
        merged.append(len(evs) - len(out))
    return out
