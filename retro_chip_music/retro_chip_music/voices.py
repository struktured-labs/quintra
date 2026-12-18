"""Split transcribed stems into a lead, a counter-line and a bass.

The lead is the sounding top voice of the `other` stem (#1565). A note
keeps the lead until its own transcribed end; a lower onset while it rings
goes to the counter's pool, and only an onset at or above it, or one after
it ends, takes over. Onsets within CHORD_WINDOW are one attack, and its
highest note is the candidate. With the stem's pitch energy (salience):

- a note more than WEAK_DB below the strongest pitch then is dropped;
- a same-pitch repeat with no re-attack in the stem is one held note;
- a 1-row lead note off the contour (3+ semitones from both neighbours)
  is absorbed by the note before it;
- a 1-row lead rest, or a 2-row one while the note still rings, is held.

A lead candidate below E3 while a higher note sounds is a chord tone and
goes to the pool. The counter-line is taken from the pool: at each onset
row a note strictly below the lead sounding then, preferring a pitch class
the lead and bass are not already sounding (a fourth voice that doubles
them adds no harmony), and among those the note nearest the previous
counter note (voice-leading). It holds through a repeated chord tone
instead of re-attacking it. The bass stem is monophonic in practice; the
lowest onset of a row wins, and a split repeat is held.

The gate's lead reference is the same top voice, in seconds (lead_reference).
Every choice is on the take's own grid and pitches are untouched.
"""
from __future__ import annotations

from collections import defaultdict

from dataclasses import replace

from .grid import Grid
from .ir import Note
from .salience import PitchEnergy
from .transcribe import Event

MIN_VELOCITY = 20        # Basic Pitch's faint ghost notes
LOW_LEAD = 52            # E3: below it, a lead candidate under a higher note is a chord tone
BLIP_STEP = 3
# Onsets this close are one attack (a chord, a roll, a flam): the 32nd grid
# is 48 ms, so one console voice cannot play two of them (#1528, grokbot).
CHORD_WINDOW = 0.050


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


def _attacks(evs: list[Event]) -> list[list[Event]]:
    """Onsets grouped into attacks: each within CHORD_WINDOW of its first."""
    groups, i = [], 0
    while i < len(evs):
        j = i
        while j + 1 < len(evs) and evs[j + 1].t - evs[i].t <= CHORD_WINDOW:
            j += 1
        groups.append(evs[i:j + 1])
        i = j + 1
    return groups


def top_voice(events: list[Event], row_sec: float, pe: PitchEnergy | None = None
              ) -> tuple[list[Event], list[Event]]:
    """(lead, pool) in seconds: the sounding top voice, each lead event's
    end cut at the next lead onset and split repeats merged; the pool is
    every other kept event (the counter's candidates)."""
    evs = sorted((e for e in events if e.velocity >= MIN_VELOCITY), key=lambda e: (e.t, -e.midi))
    if pe is not None:
        evs = [e for e in evs if not pe.weak(e.midi, e.t, min(e.end, e.t + 0.1))]
    lead: list[Event] = []
    pool: list[Event] = []
    eps = row_sec / 2
    high = [e for e in evs if e.midi >= LOW_LEAD]
    for group in _attacks(evs):
        top = max(group, key=lambda e: e.midi)
        pool += [e for e in group if e is not top]
        low_chord = top.midi < LOW_LEAD and any(
            e.t < top.t and e.end > top.t + eps for e in high)
        cur = lead[-1] if lead else None
        under = cur is not None and top.t < cur.end - eps and top.midi < cur.midi
        if low_chord or under:
            pool.append(top)
            continue
        if cur is not None and cur.end > top.t:
            lead[-1] = replace(cur, end=top.t)
        lead.append(top)
    merged: list[Event] = []
    for e in lead:
        p = merged[-1] if merged else None
        if (p is not None and pe is not None and e.midi == p.midi
                and e.t - p.end <= row_sec and not pe.reattacked(e.midi, e.t)):
            merged[-1] = replace(p, end=max(p.end, e.end))
        else:
            merged.append(e)
    return merged, pool


def _quantize(evs: list[Event], grid: Grid) -> list[tuple[Event, Note]]:
    """Events -> (event, note) on the grid, monophonic: a note ends at its
    own end or the next onset; of two onsets on one row the later stays."""
    out: list[tuple[Event, Note]] = []
    for e in evs:
        r = grid.row_of(e.t)
        if r < 0:
            continue
        end = max(r + 1, grid.row_of(e.end))
        if out and out[-1][1].row == r:
            out.pop()
        if out:
            pev, pn = out[-1]
            out[-1] = (pev, replace(pn, length=max(1, min(pn.length, r - pn.row))))
        out.append((e, Note(row=r, length=end - r, midi=e.midi, velocity=e.velocity)))
    return out


def lead_line(events: list[Event], grid: Grid, pe: PitchEnergy | None = None
              ) -> tuple[list[tuple[Event, Note]], list[Event]]:
    """The lead as (take event, console note) pairs after the blip and rest
    rules, and the counter's pool."""
    lead, pool = top_voice(events, grid.row_sec, pe)
    q = _quantize(lead, grid)
    if pe is None:
        return q, pool
    keep: list[tuple[Event, Note]] = []
    for i, (e, n) in enumerate(q):
        prev = keep[-1][1] if keep else None
        nxt = q[i + 1][1] if i + 1 < len(q) else None
        blip = (n.length == 1 and prev is not None and abs(n.midi - prev.midi) >= BLIP_STEP
                and (nxt is None or abs(n.midi - nxt.midi) >= BLIP_STEP)
                and prev.row + prev.length == n.row)
        if blip:
            keep[-1] = (keep[-1][0], replace(prev, length=prev.length + 1))
            pool.append(e)
            continue
        keep.append((e, n))
    for i in range(len(keep) - 1):
        (e, n), nxt = keep[i], keep[i + 1][1]
        gap = nxt.row - (n.row + n.length)
        ring = gap == 2 and pe.ringing(
            n.midi, grid.time_of(n.row + n.length), grid.time_of(nxt.row),
            pe.level(n.midi, grid.time_of(n.row), grid.time_of(n.row + n.length)))
        if gap == 1 or ring:
            keep[i] = (e, replace(n, length=n.length + gap))
    # An absorbed blip or a held rest can leave a split note's halves side by
    # side: hold it (its second event leaves the reference too).
    held: list[tuple[Event, Note]] = []
    for e, n in keep:
        if held and held[-1][1].midi == n.midi and n.row - (held[-1][1].row + held[-1][1].length) <= 1 \
                and not pe.reattacked(n.midi, grid.time_of(n.row)):
            pev, pn = held[-1]
            held[-1] = (pev, replace(pn, length=n.row + n.length - pn.row))
        else:
            held.append((e, n))
    return held, pool


def lead_and_counter(events: list[Event], grid: Grid, bass: list[Note] | None = None,
                     pe: PitchEnergy | None = None) -> tuple[list[Note], list[Note]]:
    """bass: the bass line, so the counter can avoid doubling its pitch class.
    pe: the `other` stem's pitch energy (the salience rules; None skips them)."""
    pairs, pool = lead_line(events, grid, pe)
    lead = [n for _, n in pairs]
    rows = _rows(pool, grid)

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
    for r in sorted(rows):
        cap = lead_at.get(r, 128)
        cands = [c for c in rows[r] if c[0] < cap]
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
    return lead, _hold_repeats(_line(counter_on))


def _hold_repeats(line: list[Note], grid: Grid | None = None, pe: PitchEnergy | None = None
                  ) -> list[Note]:
    """Join a same-pitch note to the one before it when it follows within a
    row. With pe, only when the stem shows no re-attack (a split note);
    without it (the counter), always: a repeated chord tone is held."""
    out: list[Note] = []
    for n in line:
        p = out[-1] if out else None
        if (p is not None and n.midi == p.midi and n.row - (p.row + p.length) <= 1
                and (pe is None or not pe.reattacked(n.midi, grid.time_of(n.row)))):
            out[-1] = replace(p, length=n.row + n.length - p.row)
        else:
            out.append(n)
    return out


def bass_line(events: list[Event], grid: Grid, pe: PitchEnergy | None = None) -> list[Note]:
    """pe: the bass stem's pitch energy; with it, split repeats are held."""
    rows = _rows(events, grid)
    line = _line([(r, *min(rows[r])) for r in sorted(rows)])
    return _hold_repeats(line, grid, pe) if pe is not None else line


def lead_reference(events: list[Event], grid: Grid, pe: PitchEnergy | None = None
                   ) -> list[tuple[float, int]]:
    """The take's lead the gate scores against: the onsets, in the take's own
    seconds, of the top voice the converter plays (lead_line's events)."""
    return [(e.t, e.midi) for e, _ in lead_line(events, grid, pe)[0]]


def skyline_reference(events: list[Event], merged: list[int] | None = None
                   ) -> list[tuple[float, int]]:
    """The #1528 lead reference, reported beside the #1565 one: the onset
    skyline over onsets within CHORD_WINDOW of the first of them. `merged`, when given, gets one count: onsets folded into another."""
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
