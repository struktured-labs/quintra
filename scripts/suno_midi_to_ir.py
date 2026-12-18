#!/usr/bin/env python3
"""Suno's own stem MIDI -> the song IR suno_ir_to_theme.py reads.

Suno's "Get stems / MIDI" export (suno stems-download --format MIDI) gives one
.mid per stem (Synth, Keyboard, Bass, Drums for a chiptune take). It is exact
in timing and pitch but polyphonic: chords and doubled octaves. A GBC voice is
one note at a time, so this keeps one line:

  --pick top     the highest note starting at each onset (a lead skyline);
  --pick bottom  the lowest (a bass line);

onsets within --merge seconds count as one, notes shorter than --min seconds
are dropped (ghost notes), and each kept note is cut at the next onset.

    python3 scripts/suno_midi_to_ir.py "Blood Hydra (v1) (Synth).mid" \\
        --pick top --bpm 160 -o lead.song.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import mido


def midi_notes(path: Path) -> list[tuple[float, float, int]]:
    mf = mido.MidiFile(path)
    tempo, t, on, out = 500000, 0.0, {}, []
    for msg in mido.merge_tracks(mf.tracks):
        t += mido.tick2second(msg.time, mf.ticks_per_beat, tempo)
        if msg.type == "set_tempo":
            tempo = msg.tempo
        elif msg.type == "note_on" and msg.velocity:
            on[(msg.channel, msg.note)] = t
        elif msg.type in ("note_off", "note_on") and (msg.channel, msg.note) in on:
            s = on.pop((msg.channel, msg.note))
            out.append((s, t - s, msg.note))
    return sorted(out)


def one_line(ns, pick: str, merge: float, min_len: float):
    groups: list[list[tuple[float, float, int]]] = []
    for n in ns:
        if n[1] < min_len:
            continue
        if groups and n[0] - groups[-1][0][0] <= merge:
            groups[-1].append(n)
        else:
            groups.append([n])
    line = []
    for g in groups:
        s = g[0][0]
        n = max(g, key=lambda x: x[2]) if pick == "top" else min(g, key=lambda x: x[2])
        line.append([s, n[1], n[2]])
    for a, b in zip(line, line[1:]):
        a[1] = min(a[1], b[0] - a[0])
    return line


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mid", type=Path)
    ap.add_argument("--pick", choices=["top", "bottom"], required=True)
    ap.add_argument("--bpm", type=float, required=True)
    ap.add_argument("--merge", type=float, default=0.03)
    ap.add_argument("--min", type=float, default=0.05)
    ap.add_argument("-o", "--out", type=Path, required=True)
    a = ap.parse_args()
    line = one_line(midi_notes(a.mid), a.pick, a.merge, a.min)
    notes = [dict(freq_hz=440.0 * 2 ** ((n - 69) / 12), start_sec=round(s, 4),
                  length_sec=round(d, 4), midi=n) for s, d, n in line]
    ch = dict(notes=notes)
    a.out.write_text(json.dumps(dict(bpm=a.bpm, source=a.mid.name, pick=a.pick,
                                     channels=dict(pulse1=ch, wave=ch)), indent=1))
    print(f"{a.mid.name}: {len(notes)} notes ({a.pick}) -> {a.out}")


if __name__ == "__main__":
    main()
