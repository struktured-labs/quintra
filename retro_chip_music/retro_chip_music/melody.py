"""Melody-forward arrangement (Briar v3): a singing lead on a 16th grid.

The expressive pass (arrange.py) took the lead as the salient top note of
each attack. On a tapped texture (a pedal note alternating 16ths with the
melody tones, Briar's) that hands the lead to the pedal every other 16th, and
octave ghosts of the synth's harmonics make it leap. This pass:

- snaps every line to the take's 16th grid (two 32nd rows), with each stem's
  measured onset latency removed first, so lead, bass and drums attack on
  the same row as the beat they belong to;
- finds each window's pedal (the pitch re-attacked on many 16ths at the
  bottom of the texture) and keeps the lead off it;
- tracks the lead with dynamic programming over 16th slots: an onset scores
  its salience, height and continuity (leap costs, octave alternates of a
  candidate are offered when the stem sounds them nearly as loud), and a
  held note scores while the stem still sounds it, so the lead sings legato
  through the taps instead of rests;
- gives CH1 the tapped figure itself (the pedal and the pool's inner notes)
  as quiet plucks below the lead;
- marks bass and lead staccato only where the stem's own energy has
  released before the next onset.

Everything stays on the take's pitches and grid; only the choice of which
transcribed note plays on which channel changes.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import replace

from .grid import Grid
from .ir import Hit, Note
from .salience import PitchEnergy
from .transcribe import Event
from .voices import CHORD_WINDOW, MIN_VELOCITY

SNAP = 2                 # rows a 16th (32nd rows)
LEAD_FLOOR = 52          # E3: the lead's lowest candidate
PEDAL_WINDOW = 2         # bars a pedal window spans
PEDAL_SHARE = 0.28       # of the window's onset slots
OCT_ALT_DB = 3.0         # an octave alternate this close in level is offered


def lat_at(lat, t: float) -> float:
    """A stem's latency at take time t: a constant, or a function of t (a
    take whose tempo drifts, melody_convert.Drift)."""
    return lat(t) if callable(lat) else lat


class _AtTake:
    """The stem's energy read where the take is: a grid time t plus the
    stem's latency there. The lines are arranged on the grid, but a take that
    drifts from it (melody_convert.Drift) sounds a slot's note up to a 16th
    or more away from the slot's grid time."""

    def __init__(self, pe: PitchEnergy, lat):
        self.pe, self.lat = pe, lat

    def _t(self, t: float) -> float:
        return t + lat_at(self.lat, t)

    def level(self, midi: int, a: float, b: float) -> float:
        d = lat_at(self.lat, a)
        return self.pe.level(midi, a + d, b + d)

    def reattacked(self, midi: int, t: float) -> bool:
        return self.pe.reattacked(midi, self._t(t))


def snap(t: float, grid: Grid, lat=0.0) -> int:
    q = SNAP * grid.row_sec
    return SNAP * int(math.floor((t - lat_at(lat, t) - grid.t0) / q + 0.5))


def _slots(events: list[Event], grid: Grid, rows: int, lat: float) -> dict[int, list[Event]]:
    by: dict[int, dict[int, Event]] = defaultdict(dict)
    for e in events:
        r = snap(e.t, grid, lat)
        if 0 <= r < rows:
            p = by[r].get(e.midi)
            if p is None or e.velocity > p.velocity:
                by[r][e.midi] = e
    return {r: sorted(d.values(), key=lambda e: -e.midi) for r, d in by.items()}


def pedals(slots: dict[int, list[Event]], grid: Grid, rows: int) -> dict[int, int]:
    """Bar -> pedal MIDI pitch (absent when the window has none)."""
    rpb = grid.rows_per_bar
    out: dict[int, int] = {}
    bars = -(-rows // rpb)
    for b in range(bars):
        lo, hi = max(0, b - PEDAL_WINDOW // 2) * rpb, min(rows, (b + PEDAL_WINDOW // 2 + 1) * rpb)
        cnt: Counter[int] = Counter()
        n_slots = 0
        allp = []
        for r in range(lo, hi, SNAP):
            if r in slots:
                n_slots += 1
                for e in slots[r]:
                    cnt[e.midi] += 1
                    allp.append(e.midi)
        if not cnt or n_slots < 6:
            continue
        allp.sort()
        med = allp[len(allp) // 2]
        m, c = cnt.most_common(1)[0]
        if c >= PEDAL_SHARE * n_slots and m <= med:
            out[b] = m
    return out


def lead_dp(events: list[Event], grid: Grid, rows: int, pe: PitchEnergy,
            lat: float = 0.0, onset_bonus: float = 1.6, hold_bonus: float = 0.35,
            leap_k: float = 0.22, height_k: float = 0.06, pedal_pen: float = 3.0,
            ring_db: float = 9.0, hold_by: str = "event"
            ) -> tuple[list[Note], list[tuple[float, int]], dict[int, int]]:
    """(lead notes, reference onsets (take seconds, midi), pedal by bar).
    onset_bonus: what a new note earns (lower: fewer, longer notes);
    hold_bonus: a held note's score a 16th while the stem still sounds it."""
    evs = [e for e in events if e.velocity >= MIN_VELOCITY
           and not pe.weak(e.midi, e.t, min(e.end, e.t + 0.1))]
    slots = _slots(evs, grid, rows, lat)
    ped = pedals(slots, grid, rows)
    rpb = grid.rows_per_bar
    gp = _AtTake(pe, lat)       # energy at a grid time, read where the take is
    n = -(-rows // SNAP)

    # Candidates per slot: (midi, score, event or None for an octave alternate).
    cands: list[list[tuple[int, float, Event | None]]] = [[] for _ in range(n)]
    for r, es in slots.items():
        s = r // SNAP
        t = grid.time_of(r)
        hi = [e for e in es if e.midi >= LEAD_FLOOR]
        if not hi:
            continue
        lv = {e.midi: gp.level(e.midi, t, t + grid.row_sec * 3) for e in hi}
        top = max(lv.values())
        pm = ped.get(r // rpb)
        has_other = any(e.midi != pm for e in hi)
        seen = set()
        for e in hi:
            base = (lv[e.midi] - top) / 6.0 + height_k * (e.midi - LEAD_FLOOR)
            if pm is not None and e.midi == pm and has_other:
                base -= pedal_pen
            cands[s].append((e.midi, base, e))
            seen.add(e.midi)
            for alt in (e.midi - 12, e.midi + 12):
                if alt < LEAD_FLOOR or alt > 91 or alt in seen:
                    continue
                la = gp.level(alt, t, t + grid.row_sec * 3)
                if la >= lv[e.midi] - OCT_ALT_DB:
                    cands[s].append((alt, (la - top) / 6.0 + height_k * (alt - LEAD_FLOOR) - 0.4, None))
                    seen.add(alt)

    def leap(a: int, b: int) -> float:
        d = abs(a - b)
        c = 0.0 if d <= 2 else leap_k * (d - 2)
        if d > 7:
            c += 0.9 + 0.15 * (d - 7)
        if d == 12:
            c += 0.8
        return c

    REST = -1
    ONSET_BONUS = onset_bonus
    # dp: pitch -> (score, backpointer list index)
    trail: list[dict[int, tuple[int, bool]]] = []   # per slot: state -> (prev state, onset?)
    cur: dict[int, float] = {REST: 0.0}
    peak: dict[int, float] = {}            # each live state's attack level
    ends: dict[int, float] = {}            # each live state's transcribed end (grid time)
    for s in range(n):
        t0 = grid.time_of(s * SNAP)
        t1 = grid.time_of(s * SNAP + SNAP)
        nxt: dict[int, float] = {}
        back: dict[int, tuple[int, bool]] = {}
        # Hold (or stay resting).
        for p, sc in cur.items():
            if p == REST:
                v = sc - (0.3 if cands[s] else 0.0)
            else:
                # Held while its transcribed note still sounds (Basic Pitch
                # models harmonics; the CQT alone hears a tapped B3's 3rd
                # harmonic as a ringing F#5). hold_by="cqt": while the
                # note's own energy stays within ring_db of its attack.
                if hold_by == "event":
                    sounding = t0 < ends.get(p, -1.0) - 0.25 * (t1 - t0)
                else:
                    ring = gp.level(p, t0, t1)
                    sounding = ring >= peak.get(p, ring) - ring_db
                v = sc + (hold_bonus if sounding else -0.25)
            if v > nxt.get(p, -1e9):
                nxt[p], back[p] = v, (p, False)
        # Onsets.
        best_prev = max(cur.items(), key=lambda kv: kv[1])
        for m, base, _e in cands[s]:
            bp, bv = None, -1e9
            for p, sc in cur.items():
                v = sc + ONSET_BONUS + base - (0.0 if p == REST else leap(p, m))
                if p == m:
                    if not gp.reattacked(m, t0):
                        continue        # a split note: holding covers it
                    v -= 0.6
                if v > bv:
                    bp, bv = p, v
            if bv > nxt.get(m, -1e9):
                nxt[m], back[m] = bv, (bp, True)
        # A rest after a while of nothing.
        if not cands[s]:
            v = best_prev[1] - 0.4
            if v > nxt.get(REST, -1e9):
                nxt[REST], back[REST] = v, (best_prev[0], False)
        # Prune; an onset state's attack level is this slot's.
        cur = dict(sorted(nxt.items(), key=lambda kv: -kv[1])[:24])
        for p in cur:
            if p != REST and back[p][1]:
                peak[p] = gp.level(p, t0, t1)
                src = next((e for m, _b, e in cands[s] if m == p and e is not None), None) or \
                    next((e for m, _b, e in cands[s] if e is not None and abs(e.midi - p) == 12), None)
                ends[p] = (src.end - lat_at(lat, src.end)) if src is not None else t1
        trail.append({k: back[k] for k in cur})
    # Backtrack.
    state = max(cur.items(), key=lambda kv: kv[1])[0]
    path: list[tuple[int, bool]] = [None] * n   # type: ignore[list-item]
    for s in range(n - 1, -1, -1):
        prev, onset = trail[s][state]
        path[s] = (state, onset)
        state = prev
    notes: list[Note] = []
    ref: list[tuple[float, int]] = []
    for s, (p, onset) in enumerate(path):
        r = s * SNAP
        if p == REST:
            continue
        if onset and notes and notes[-1].midi == p and notes[-1].row + notes[-1].length == r and ref \
                and ref[-1][1] == p:
            # A re-attack whose take onset is within one attack (CHORD_WINDOW)
            # of the last is the same note heard twice (an octave alternate
            # 22 ms after the real onset, Hexa bar 45): hold it instead.
            ev = next((e for m, _b, e in cands[s] if m == p and e is not None), None) or \
                next((e for m, _b, e in cands[s] if e is not None and abs(e.midi - p) == 12), None)
            if ev is not None and ev.t - ref[-1][0] < CHORD_WINDOW:
                notes[-1] = replace(notes[-1], length=notes[-1].length + SNAP)
                continue
        if onset or not notes or notes[-1].midi != p or notes[-1].row + notes[-1].length != r:
            ev = next((e for m, _b, e in cands[s] if m == p and e is not None), None)
            notes.append(Note(row=r, length=SNAP, midi=p, velocity=ev.velocity if ev else 90))
            if ev is not None:
                ref.append((ev.t, p))
            elif onset:
                # An octave alternate: the take's onset is the candidate's own.
                src = next((e for m, _b, e in cands[s] if e is not None and abs(e.midi - p) == 12), None)
                if src is not None:
                    ref.append((src.t, p))
        else:
            notes[-1] = replace(notes[-1], length=notes[-1].length + SNAP)
    notes = [replace(x, length=min(x.length, rows - x.row)) for x in notes if x.row < rows]
    return notes, ref, ped


def articulate(line: list[Note], grid: Grid, pe: PitchEnergy, max_rows: int = 6,
               drop_db: float = 9.0, lat=0.0) -> list[Note]:
    """Staccato (bit 7) where the stem's own energy for the note has fallen
    drop_db under its attack peak by 60% of the note's length: the take
    released it. Long notes (> max_rows) always sing."""
    pe = _AtTake(pe, lat)
    out = []
    for n in line:
        art = False
        if n.length <= max_rows:
            a = grid.time_of(n.row)
            peak = pe.level(n.midi, a, a + grid.row_sec)
            mid = grid.time_of(n.row + 0.6 * n.length)
            late = pe.level(n.midi, mid, grid.time_of(n.row + n.length))
            art = late < peak - drop_db
        out.append(replace(n, artic=art))
    return out


def counter_taps(events: list[Event], grid: Grid, rows: int, lead: list[Note],
                 bass: list[Note], ped: dict[int, int], pe: PitchEnergy, lat: float = 0.0,
                 prefer_top: bool = False) -> list[Note]:
    """CH1: the tapped figure under the lead, one pluck a 16th at most.
    At a slot, prefer the window's pedal, else the inner note nearest the
    previous one; never the lead's pitch or above it."""
    evs = [e for e in events if e.velocity >= MIN_VELOCITY
           and not pe.weak(e.midi, e.t, min(e.end, e.t + 0.1))]
    slots = _slots(evs, grid, rows, lat)
    lead_at: dict[int, Note] = {}
    for n in lead:
        for r in range(n.row, n.row + n.length):
            lead_at[r] = n
    rpb = grid.rows_per_bar
    out: list[Note] = []
    prev = None
    for r in sorted(slots):
        ln = lead_at.get(r)
        cap = ln.midi if ln else 128
        cs = [e for e in slots[r] if e.midi < cap and (ln is None or e.midi % 12 != ln.midi % 12 or e.midi != ln.midi)]
        cs = [e for e in cs if e.midi >= 43]
        if not cs:
            continue
        pm = ped.get(r // rpb)
        if prefer_top and (ln is None or ln.row != r):
            # The lead holds over this tap: CH1 plays the slot's top tone
            # under it, so the tapped figure is heard literally beneath.
            pick = cs[0]
        else:
            pick = next((e for e in cs if e.midi == pm), None)
        if pick is None:
            pick = min(cs, key=lambda e: (abs(e.midi - prev) if prev else 0, -e.velocity))
        m = pick.midi
        while m >= cap and m - 12 >= 43:
            m -= 12
        if m >= cap:
            continue
        out.append(Note(row=r, length=SNAP, midi=m, velocity=pick.velocity, artic=True))
        prev = m
    # Let a pluck ring until the next (the envelope decays it anyway).
    for i in range(len(out) - 1):
        out[i] = replace(out[i], length=max(SNAP, min(8, out[i + 1].row - out[i].row)))
    return out


def bass_snap(events: list[Event], grid: Grid, rows: int, pe: PitchEnergy, lat: float = 0.0,
              merge_repeats: bool = False) -> list[Note]:
    """The bass stem on the 16th grid: the lowest onset of a slot; each note
    runs to its own end or the next. merge_repeats holds a same-pitch repeat
    the stem's CQT shows no re-attack for; off by default, because at bass
    pitches (E2 = 82 Hz) the CQT cannot resolve an 8th-note re-strike, and
    merging turned Briar's driving 8th pedal into held notes."""
    evs = [e for e in events if e.velocity >= MIN_VELOCITY]
    slots = _slots(evs, grid, rows, lat)
    out: list[Note] = []
    keys = sorted(slots)
    for i, r in enumerate(keys):
        e = min(slots[r], key=lambda e: e.midi)
        end = max(r + SNAP, snap(e.end, grid, lat))
        nxt = keys[i + 1] if i + 1 < len(keys) else rows
        if merge_repeats and out and out[-1].midi == e.midi and out[-1].row + out[-1].length >= r \
                and not _AtTake(pe, lat).reattacked(e.midi, grid.time_of(r)):
            out[-1] = replace(out[-1], length=min(end, nxt) - out[-1].row)
            continue
        out.append(Note(row=r, length=max(SNAP, min(end, nxt) - r), midi=e.midi, velocity=e.velocity))
    return out


def drums_snap(onsets, grid: Grid, rows: int, lat: float, soft_below: float) -> list[Hit]:
    """Drum onsets on the 16th grid after the detector's latency. A hit
    under soft_below of the loudest is soft; louder ones play full."""
    out = []
    for o in onsets:
        r = snap(o.t, grid, lat)
        if 0 <= r < rows:
            out.append(Hit(row=r, cls=o.cls, strength=1.0 if o.strength >= soft_below else 0.0))
    return out


def pulse_bass(line: list[Note], max_rows: int = 4) -> list[Note]:
    """Staccato (bit 7) on a bass note of an 8th or less that the next note
    re-strikes straight away: the driver's short wave gate separates a
    pulsing pedal into chugs; a held or last note rings."""
    out = []
    for i, n in enumerate(line):
        nxt = line[i + 1] if i + 1 < len(line) else None
        art = n.length <= max_rows and nxt is not None and nxt.row <= n.row + n.length
        out.append(replace(n, artic=art))
    return out
