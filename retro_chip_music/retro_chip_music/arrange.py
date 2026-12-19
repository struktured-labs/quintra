"""Chiptune arrangement & expressiveness pass for GBC/console song mode.

Takes a converted Song IR + source stems/MIDI and applies authentic console
chiptune voicing and articulation without losing the take's melody, length,
dynamics, or drum kit:
  - Salience-guided lead denoising (drops stray low chord-bleed and faint
    overtone leaps) + bit-7 staccato/pluck articulation on crisp rhythmic
    attacks while held notes sing with musical decay and delayed vibrato.
  - Purposeful CH1 chiptune accompaniment: tight plucked chord-tone arpeggios
    on driving bars and sparser plucked counter-harmony on quieter bars,
    strictly below the lead.
  - Clean CH3 wave bass with bit-7 staccato punch on driving pulses.
  - Per-bar style byte (duty-cycle contrast 12.5%/25%/50%, envelope decay,
    delayed vibrato) following the song's energy arc.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import replace

from .grid import Grid
from .ir import Note, Song
from .salience import PitchEnergy
from .transcribe import Event
from .voices import CHORD_WINDOW, MIN_VELOCITY, _attacks


def salience_lead_and_pool(
    events: list[Event], grid: Grid, pe: PitchEnergy
) -> tuple[list[tuple[Event, Note]], list[Event]]:
    """Salience-guided top-voice lead extraction."""
    evs = sorted((e for e in events if e.velocity >= MIN_VELOCITY), key=lambda e: (e.t, -e.midi))
    evs = [e for e in evs if not pe.weak(e.midi, e.t, min(e.end, e.t + 0.1))]
    if not evs:
        return [], []

    upper = sorted(e.midi for e in evs if e.midi >= 52)
    med_lead = upper[len(upper) // 2] if upper else 64
    lead_floor = 55 if med_lead >= 64 else 52

    lead: list[Event] = []
    pool: list[Event] = []
    eps = grid.row_sec / 2

    for group in _attacks(evs):
        hi_cands = [e for e in group if e.midi >= lead_floor]
        if not hi_cands:
            pool.extend(group)
            continue

        prev_m = lead[-1].midi if lead else med_lead
        best_lvl = max(pe.level(e.midi, e.t, min(e.end, e.t + 0.12)) for e in hi_cands)

        def score_cand(e: Event) -> float:
            lvl = pe.level(e.midi, e.t, min(e.end, e.t + 0.12))
            reg_bonus = 0.12 * (e.midi - lead_floor)
            leap_pen = 0.45 * max(0, abs(e.midi - prev_m) - 5)
            return lvl + reg_bonus - leap_pen

        top = max(hi_cands, key=score_cand)
        if pe.level(top.midi, top.t, min(top.end, top.t + 0.12)) < best_lvl - 4.0:
            top = max(hi_cands, key=lambda e: (pe.level(e.midi, e.t, min(e.end, e.t + 0.12)), e.midi))

        pool.extend(e for e in group if e is not top)

        cur = lead[-1] if lead else None
        under = cur is not None and top.t < cur.end - eps and top.midi < cur.midi
        if under:
            pool.append(top)
            continue
        if cur is not None and cur.end > top.t:
            lead[-1] = replace(cur, end=top.t)
        lead.append(top)

    merged: list[Event] = []
    for e in lead:
        p = merged[-1] if merged else None
        if (p is not None and e.midi == p.midi
                and e.t - p.end <= grid.row_sec and not pe.reattacked(e.midi, e.t)):
            merged[-1] = replace(p, end=max(p.end, e.end))
        else:
            merged.append(e)

    q: list[tuple[Event, Note]] = []
    for e in merged:
        r = grid.row_of(e.t)
        if r < 0:
            continue
        end = max(r + 1, grid.row_of(e.end))
        if q and q[-1][1].row == r:
            q.pop()
        if q:
            pev, pn = q[-1]
            q[-1] = (pev, replace(pn, length=max(1, min(pn.length, r - pn.row))))
        q.append((e, Note(row=r, length=end - r, midi=e.midi, velocity=e.velocity)))

    keep: list[tuple[Event, Note]] = []
    for i, (e, n) in enumerate(q):
        prev = keep[-1][1] if keep else None
        nxt = q[i + 1][1] if i + 1 < len(q) else None
        is_blip = (
            n.length <= 2
            and prev is not None
            and abs(n.midi - prev.midi) >= (3 if n.length == 1 else 9)
            and (nxt is None or abs(n.midi - nxt.midi) >= (3 if n.length == 1 else 9))
            and prev.row + prev.length == n.row
        )
        if is_blip:
            keep[-1] = (keep[-1][0], replace(prev, length=prev.length + n.length))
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

    held: list[tuple[Event, Note]] = []
    for e, n in keep:
        if (held and held[-1][1].midi == n.midi
                and n.row - (held[-1][1].row + held[-1][1].length) <= 1
                and not pe.reattacked(n.midi, grid.time_of(n.row))):
            pev, pn = held[-1]
            held[-1] = (pev, replace(pn, length=n.row + n.length - pn.row))
        else:
            held.append((e, n))

    return held, pool


def articulate_lead(lead: list[Note]) -> list[Note]:
    """Tag CH2 lead notes with bit-7 pluck/staccato articulation where musical."""
    out: list[Note] = []
    for i, n in enumerate(lead):
        nxt = lead[i + 1] if i + 1 < len(lead) else None
        is_short = n.length <= 2
        is_repeated_pulse = (
            nxt is not None
            and nxt.midi == n.midi
            and n.length <= 4
            and nxt.row <= n.row + n.length + 1
        )
        out.append(replace(n, artic=bool(is_short or is_repeated_pulse)))
    return out


def arrange_chiptune_counter(
    song: Song, pool: list[Event], lead: list[Note], bass: list[Note]
) -> list[Note]:
    """Purposeful CH1 chiptune arpeggio & counter-melody accompaniment."""
    rpb = song.grid.rows_per_bar
    half = max(8, rpb // 2)

    lead_at: dict[int, int] = {}
    for n in lead:
        for r in range(n.row, min(song.rows, n.row + n.length)):
            lead_at[r] = n.midi

    bass_at: dict[int, int] = {}
    for n in bass:
        for r in range(n.row, min(song.rows, n.row + n.length)):
            bass_at[r] = n.midi

    pool_pcs: dict[int, Counter[int]] = {}
    for e in pool:
        r = song.grid.row_of(e.t)
        if 0 <= r < song.rows:
            hb = r // half
            pool_pcs.setdefault(hb, Counter())[e.midi % 12] += max(1, int(e.velocity))

    counter: list[Note] = []
    arp_pattern = (0, 1, 2, 1)

    for hb in range(-(-song.rows // half)):
        r_start = hb * half
        r_end = min(song.rows, r_start + half)
        bar = r_start // rpb
        gain = song.bar_gain[bar] if bar < len(song.bar_gain) else 0.9

        if gain < 0.35:
            continue

        b_pcs = Counter(bass_at[r] % 12 for r in range(r_start, r_end) if r in bass_at)
        l_pcs = Counter(lead_at[r] % 12 for r in range(r_start, r_end) if r in lead_at)
        p_pcs = pool_pcs.get(hb, Counter())

        if b_pcs:
            root_pc = b_pcs.most_common(1)[0][0]
        elif p_pcs:
            root_pc = p_pcs.most_common(1)[0][0]
        elif l_pcs:
            root_pc = l_pcs.most_common(1)[0][0]
        else:
            continue

        combined = p_pcs + l_pcs
        third_cands = [(combined[(root_pc + iv) % 12], iv) for iv in (3, 4, 5, 2, 10)]
        best_third_iv = max(third_cands)[1] if max(third_cands)[0] > 0 else 3
        fifth_iv = 7 if combined[(root_pc + 7) % 12] >= combined[(root_pc + 6) % 12] else 6

        chord_pcs = [root_pc, (root_pc + best_third_iv) % 12, (root_pc + fifth_iv) % 12]
        step = 2 if gain >= 0.86 else 4
        base_oct = 48

        idx = 0
        for r in range(r_start, r_end, step):
            if r not in lead_at and r not in bass_at and (r + 1) not in lead_at:
                continue
            cap = lead_at.get(r, 76) - 2
            pc = chord_pcs[arp_pattern[idx % len(arp_pattern)]]
            idx += 1
            m = base_oct + pc
            while m + 12 <= min(74, cap):
                m += 12
            while m > cap and m - 12 >= 48:
                m -= 12
            if m > cap:
                continue
            counter.append(Note(row=r, length=step, midi=m, velocity=90, artic=True))

    return counter


def articulate_bass(bass: list[Note]) -> list[Note]:
    """Tag driving CH3 wave bass pulses with bit-7 staccato punch."""
    if not bass:
        return []
    out: list[Note] = []
    for i, n in enumerate(bass):
        nxt = bass[i + 1] if i + 1 < len(bass) else None
        is_driving = (
            n.length <= 4
            and nxt is not None
            and nxt.row <= n.row + n.length + 1
        )
        out.append(replace(n, artic=bool(is_driving)))
    return out


def compute_bar_styles(song: Song) -> list[int]:
    """Derive per-bar GBC style bytes (duty contrast, decay pace, vibrato) from bar_gain."""
    styles: list[int] = []
    for b in range(song.bars):
        g = song.bar_gain[b] if b < len(song.bar_gain) else 0.9
        if g < 0.84:
            styles.append(0x00 | 0x00 | 0x08 | 0x02 | 0x01)   # 0x0B: 12.5% lead, 12.5% arp, pace 3, vib
        elif g < 0.93:
            styles.append(0x40 | 0x00 | 0x04 | 0x02 | 0x01)   # 0x47: 25% lead, 12.5% arp, pace 5, vib
        else:
            styles.append(0x80 | 0x10 | 0x04 | 0x00 | 0x01)   # 0x95: 50% lead, 25% arp, pace 5, vib
    return styles


def enhance_song(
    song: Song, other_events: list[Event], pe_other: PitchEnergy
) -> tuple[Song, list[tuple[float, int]]]:
    """Return an expressive chiptune Song IR + aligned lead reference."""
    pairs, pool = salience_lead_and_pool(other_events, song.grid, pe_other)
    lead_raw = [n for _, n in pairs if n.row < song.rows]
    lead_art = articulate_lead(lead_raw)
    bass_art = articulate_bass(song.bass)
    counter_arp = arrange_chiptune_counter(song, pool, lead_art, bass_art)
    enhanced = replace(
        song,
        lead=lead_art,
        counter=counter_arp,
        bass=bass_art,
        bar_style=compute_bar_styles(song),
    )
    lead_ref = [(e.t, e.midi) for e, n in pairs if n.row < song.rows]
    return enhanced, lead_ref
