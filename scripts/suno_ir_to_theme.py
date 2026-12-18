#!/usr/bin/env python3
"""Suno take -> a music_themes.py entry (the Blood Hydra Suno pilot).

Input: two song IR files from suno-ai's hum-to-chip transcriber
(`python -m tools.quintra.cli compose <stem.wav> --bpm N --grid 16`), one for
the lead (Demucs "other" stem) and one for the bass stem. Output: a theme in
music_compose.py's notation, eight 16-row bars and four bass notes a bar:

  - finds the 8-bar window of the lead with the most note onsets (the hook,
    usually), or starts at --bar;
  - snaps every onset to a sixteenth row from the IR's own bpm;
  - folds each pitch by octaves into the lead range C5-E6 / bass C3-B3;
  - writes a held note as the note then `-` ties, silence as `.`;
  - takes the bass note sounding at each beat (or the nearest before it).

Then the adaptation a Quintra boss theme needs (music_compose.py check):
  --from-key/--to-key  transpose the take's tonic to the stage's (D -> A);
  --shift N            the transposition itself, overriding the nearest key
                       (each bar is then moved by whole octaves as one
                       phrase, and only notes still out of range fold);
  --scale              snap every pitch class into the stage mode, e.g.
                       "0 2 3 5 7 8 11" relative to the tonic (harmonic minor);
  --quote BAR:TOKENS   lay a stage leitmotif cell over the start of a bar
                       (repeatable), so the boss recalls its dungeon;
and a tie that would open a bar (the form plays bars out of order) becomes
the note it held. Arranging by ear comes after this faithful first draft.

    python3 scripts/suno_ir_to_theme.py LEAD.song.json BASS.song.json \\
        --name "Blood Hydra (Suno pilot)" [--bar N] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
LEAD_LO, LEAD_HI = 72, 88        # C5 .. E6 in music_compose.py's numbering
BASS_LO, BASS_HI = 48, 59        # C3 .. B3
ROWS, BARS = 16, 8


def midi(freq: float) -> int:
    # music_compose.py numbers C5 as 72 (MIDI C5 is 72 too: A4 = 69 = 440 Hz).
    return round(69 + 12 * math.log2(freq / 440.0))


def fold(n: int, lo: int, hi: int) -> int:
    while n < lo:
        n += 12
    while n > hi:
        n -= 12
    return n if n >= lo else n + 12 if n + 12 <= hi else lo


def name(n: int) -> str:
    return f"{NAMES[n % 12]}{n // 12 - 1}"


def notes(path: Path, channel: str = "pulse1"):
    ir = json.loads(path.read_text())
    six = 60.0 / ir["bpm"] / 4
    out = []
    for nt in ir["channels"][channel]["notes"]:
        row = round(nt["start_sec"] / six)
        rows = max(1, round(nt["length_sec"] / six))
        out.append((row, rows, midi(nt["freq_hz"])))
    return ir["bpm"], sorted(out)


def adapt(n: int, shift: int, tonic: int | None, scale: list[int] | None) -> int:
    n += shift
    if scale is None or tonic is None:
        return n
    rel = (n - tonic) % 12
    if rel in scale:
        return n
    # Nearest scale tone, ties go down (a lowered tone keeps minor colour).
    for d in (-1, 1, -2, 2):
        if (rel + d) % 12 in scale:
            return n + d
    return n


def phrase_octave(pitches: list[int], lo: int, hi: int) -> int:
    """The one octave shift that lands most of a phrase in lo..hi.

    Folding each note on its own keeps the pitch classes but not the line: a
    pedal under its figure ends up on top of it. Moving the window as one,
    then folding only what still sticks out, keeps the contour.
    """
    if not pitches:
        return 0
    mid = (lo + hi) / 2
    def score(k):
        moved = [p + 12 * k for p in pitches]
        inside = sum(lo <= p <= hi for p in moved)
        return (inside, -abs(sum(moved) / len(moved) - mid))
    return 12 * max(range(-4, 5), key=score)


def lead_bars(lead, start_bar: int, fix=lambda n: n) -> list[str]:
    grid: list[str] = ["."] * (ROWS * BARS)
    base = start_bar * ROWS
    # One octave per bar: a bar is the phrase unit (the form replays bars out
    # of order), and an 8-bar window can span more than the lead's 17 semitones.
    octave = [phrase_octave([fix(n) for row, _, n in lead
                             if (row - base) // ROWS == b and row >= base],
                            LEAD_LO, LEAD_HI) for b in range(BARS)]
    for row, rows, n in lead:
        r = row - base
        if not 0 <= r < len(grid):
            continue
        grid[r] = name(fold(fix(n) + octave[r // ROWS], LEAD_LO, LEAD_HI))
        for k in range(1, rows):
            if r + k < len(grid) and grid[r + k] == ".":
                grid[r + k] = "-"
    # A tie must follow a note: a tie left after a later onset overwrote its
    # note is a rest.
    held = None
    for i, t in enumerate(grid):
        if t == "-" and (i == 0 or grid[i - 1] == "."):
            grid[i] = "."
        elif t == "-" and i % ROWS == 0:
            grid[i] = held        # a bar never opens on a tie
        if grid[i] not in ("-", "."):
            held = grid[i]
    return [" ".join(grid[b * ROWS:(b + 1) * ROWS]) for b in range(BARS)]


def bass_bars(bass, start_bar: int, fallback: str, fix=lambda n: n) -> list[str]:
    out = []
    last = None
    for b in range(BARS):
        beats = []
        for q in range(4):
            row = (start_bar + b) * ROWS + q * 4
            here = [n for r, rows, n in bass if r <= row < r + max(rows, 4)]
            before = [n for r, _, n in bass if r <= row]
            pick = here[-1] if here else (before[-1] if before else last)
            last = pick
            beats.append(name(fold(fix(pick), BASS_LO, BASS_HI)) if pick is not None else fallback)
        out.append(" ".join(beats))
    return out


def best_window(lead) -> int:
    onsets = {}
    for row, _, _ in lead:
        onsets[row // ROWS] = onsets.get(row // ROWS, 0) + 1
    last = max(onsets) if onsets else 0
    return max(range(0, max(1, last - BARS + 2)),
               key=lambda s: sum(onsets.get(s + k, 0) for k in range(BARS)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lead", type=Path)
    ap.add_argument("bass", type=Path)
    ap.add_argument("--name", default="Blood Hydra (Suno pilot)")
    ap.add_argument("--bar", type=int, help="first bar of the window (default: densest)")
    ap.add_argument("--json", type=Path, help="also write the theme as JSON here")
    ap.add_argument("--from-key", help="the take's tonic, e.g. D")
    ap.add_argument("--to-key", help="the stage's tonic, e.g. A")
    ap.add_argument("--shift", type=int,
                    help="semitones to transpose, overriding the nearest-key shift")
    ap.add_argument("--scale", help='mode as semitones over the tonic, e.g. "0 2 3 5 7 8 11"')
    ap.add_argument("--quote", action="append", default=[],
                    help='BAR:TOKENS, e.g. 0:"A5 . C6 E6 G#5" (bars count from 0)')
    a = ap.parse_args()
    bpm, lead = notes(a.lead)
    _, bass = notes(a.bass)
    start = a.bar if a.bar is not None else best_window(lead)
    shift, tonic = 0, None
    if a.from_key and a.to_key:
        shift = (NAMES.index(a.to_key) - NAMES.index(a.from_key)) % 12
        if shift > 6:
            shift -= 12
    if a.shift is not None:
        shift = a.shift
    if a.to_key:
        tonic = NAMES.index(a.to_key)
    scale = [int(x) for x in a.scale.split()] if a.scale else None
    fix = lambda n: adapt(n, shift, tonic, scale)
    bars = lead_bars(lead, start, fix)
    for q in a.quote:
        b, toks = q.split(":", 1)
        row = bars[int(b)].split()
        cell = toks.split()
        row[:len(cell)] = cell
        bars[int(b)] = " ".join(row)
    theme = dict(name=a.name, bpm=bpm, start_bar=start, shift=shift, scale=scale,
                 bars=bars, bass=bass_bars(bass, start, a.to_key + "3" if a.to_key else "A3", fix))
    if a.json:
        a.json.write_text(json.dumps(theme, indent=1))
    print(f"# {a.name}: bars {start}-{start + BARS - 1} of the take at {bpm:g} bpm")
    print("bars=[")
    for b in theme["bars"]:
        print(f'    "{b}",')
    print("],")
    print("bass=[" + ", ".join(f'"{b}"' for b in theme["bass"]) + "],")


if __name__ == "__main__":
    main()
