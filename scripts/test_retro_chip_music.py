#!/usr/bin/env python3
"""Unit contracts for retro_chip_music's core (#1528), no ROM and no audio.

  grid     rows sit on the take's own tempo and first downbeat;
  voices   the lead is the sounding top voice (a lower onset under a held
           note is not lead), split repeats are held, blips and weak notes
           go, short rests are held, the counter holds a repeated chord
           tone and stays under the lead, the bass keeps every attacked
           onset; 50 ms groups one attack (#1565);
  gbc      lanes encode note/hold/rest, fold only out-of-range notes,
           one drum a row by priority, soft hits, the #1503 kit order;
  score    lead and drum matching are one-to-one inside their windows;
  gate     on synthetic bars: alignment is fixed (a shifted console fails),
           a pair across a bar edge stays in one bar, loudness reads the
           gain played, and what the render sounds is gated (heard_r, #1557);
  dc       the DC block levels ignore an offset (#1557);
  calib    density-compensated gains are heard following the take (#1557).

  uv run --with numpy python scripts/test_retro_chip_music.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "retro_chip_music"))
sys.path.insert(0, str(ROOT / "scripts"))
from retro_chip_music import score, voices                # noqa: E402
from retro_chip_music.grid import Grid                    # noqa: E402
from retro_chip_music.ir import Hit, Note, Song           # noqa: E402
from retro_chip_music.profiles import gbc                 # noqa: E402
from retro_chip_music.transcribe import Event             # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        failures.append(what)


def grid_checks() -> None:
    print("grid")
    g = Grid(bpm=150.0, t0=0.5, rows_per_beat=8)
    check(abs(g.row_sec - 0.05) < 1e-12, f"150 BPM 32nds are 50 ms ({g.row_sec})")
    check(g.rows_per_bar == 32, "a 4/4 bar is 32 rows")
    check(g.row_of(0.5) == 0 and g.row_of(0.524) == 0 and g.row_of(0.526) == 1,
          "rows round to the nearest row from the first downbeat")
    check(g.bars_spanning(0.5 + 3 * g.bar_sec + 0.01) == 4, "a partial last bar counts")


def voice_checks() -> None:
    print("voices")
    g = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)
    ev = [Event(0.0, 0.2, 72, 90), Event(0.0, 0.2, 64, 80), Event(0.0, 0.2, 60, 70),
          Event(0.1, 0.3, 74, 90), Event(0.1, 0.3, 62, 80),
          Event(0.2, 0.4, 76, 90), Event(0.2, 0.4, 65, 80), Event(0.2, 0.4, 50, 80)]
    lead, counter = voices.lead_and_counter(ev, g)
    check([n.midi for n in lead] == [72, 74, 76], f"lead is the top of each onset {lead}")
    check([n.midi for n in counter] == [64, 62, 65],
          f"counter follows the nearest inner voice {[n.midi for n in counter]}")
    check(lead[0].length == 2, f"a lead note holds to the next onset ({lead[0].length})")
    # Void Lord bar 7 (#1528): after a low pedal (D3) the counter used to
    # walk to D4 under an A4 lead, doubling the D bass, and the F# chord
    # tone went unplayed. A pitch class the lead and bass are not sounding wins.
    pedal = [Event(0.0, 0.1, 72, 90), Event(0.0, 0.1, 50, 80),
             Event(0.1, 0.3, 69, 90), Event(0.1, 0.3, 66, 80), Event(0.1, 0.3, 62, 80)]
    from retro_chip_music.ir import Note as _Note
    _, c2 = voices.lead_and_counter(pedal, g, [_Note(row=0, length=8, midi=38)])
    check([n.midi for n in c2] == [50, 66],
          f"the counter takes the chord tone nobody else plays, not a doubling ({[n.midi for n in c2]})")
    _, c3 = voices.lead_and_counter(pedal, g)
    check([n.midi for n in c3] == [50, 62],
          f"control: without the bass line, voice-leading picks D4 ({[n.midi for n in c3]})")
    bass = voices.bass_line([Event(0.0, 0.05, 40, 90), Event(0.05, 0.1, 43, 90)], g)
    check([n.midi for n in bass] == [40, 43], "the bass keeps an eighth-note figure")
    roll = [Event(1.0, 1.2, 37, 90), Event(1.034, 1.2, 68, 90), Event(1.2, 1.3, 70, 90)]
    merged: list[int] = []
    ref = voices.skyline_reference(roll, merged)
    check([m for _, m in ref] == [68, 70] and merged == [1],
          f"a 34 ms roll is one attack, its top note ({ref}, merged {merged})")
    faint = voices.skyline_reference([Event(0.0, 0.1, 80, 10)])
    check(faint == [], "ghost notes below the velocity floor are not lead")


def _energy(segs, dur=2.0):
    """A synthetic stem: (midi, a, b, dB) segments on a -80 dB floor, 10 ms hops."""
    import numpy as np
    from retro_chip_music.salience import MIDI_LO, N_BINS, PitchEnergy
    db = np.full((N_BINS, int(dur / 0.01)), -80.0)
    for m, a, b, lvl in segs:
        db[m - MIDI_LO, int(round(a / 0.01)):int(round(b / 0.01))] = lvl
    return PitchEnergy(db=db, hop_sec=0.01)


def tight_checks() -> None:
    print("tight voices (#1565)")
    g = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)           # 50 ms rows
    held = [Event(0.0, 0.4, 76, 90), Event(0.1, 0.2, 60, 80)]
    lead, counter = voices.lead_and_counter(held, g)
    check([(n.midi, n.length) for n in lead] == [(76, 8)] and [n.midi for n in counter] == [60],
          f"a lower onset under a ringing lead note goes to the counter ({lead}, {counter})")
    check(voices.lead_reference(held, g) == [(0.0, 76)], "the gate's lead reference is that top voice")
    check([m for _, m in voices.skyline_reference(held)] == [76, 60],
          "control: the #1528 skyline hands the lead to the lower onset")
    up = [Event(0.0, 0.4, 72, 90), Event(0.1, 0.3, 76, 90)]
    check([n.midi for n in voices.lead_and_counter(up, g)[0]] == [72, 76],
          "an onset above the held note takes the lead")
    pad = [Event(0.0, 0.1, 76, 90), Event(0.0, 0.6, 60, 70), Event(0.2, 0.4, 45, 80)]
    check([n.midi for n in voices.lead_and_counter(pad, g)[0]] == [76],
          "a note below E3 under a sounding higher note is a chord tone, not lead")
    check([n.midi for n in voices.lead_and_counter([pad[0], pad[2]], g)[0]] == [76, 45],
          "control: alone, a low note can be the lead")

    split = [Event(0.0, 0.2, 72, 90), Event(0.2, 0.4, 72, 90)]
    flat = _energy([(72, 0.0, 0.4, -10.0)])
    hit = _energy([(72, 0.0, 0.16, -10.0), (72, 0.16, 0.2, -30.0), (72, 0.2, 0.4, -10.0)])
    check([(n.midi, n.length) for n in voices.lead_and_counter(split, g, pe=flat)[0]] == [(72, 8)],
          "a repeat with no re-attack in the stem is one held note")
    check(len(voices.lead_and_counter(split, g, pe=hit)[0]) == 2,
          "control: a repeat the stem re-attacks stays two notes")
    check(voices.lead_reference(split, g, flat) == [(0.0, 72)],
          "the reference holds the split note too (a held console note matches)")
    bsplit = [Event(0.0, 0.2, 40, 90), Event(0.2, 0.4, 40, 90)]
    check(len(voices.bass_line(bsplit, g, _energy([(40, 0.0, 0.4, -10.0)]))) == 1
          and len(voices.bass_line(bsplit, g)) == 2,
          "the bass holds a split repeat (without stem evidence it keeps both)")

    weak = [Event(0.0, 0.4, 72, 90), Event(0.1, 0.3, 60, 80)]
    _, c = voices.lead_and_counter(weak, g, pe=_energy([(72, 0.0, 0.4, -10.0), (60, 0.1, 0.3, -30.0)]))
    check(c == [], "a note 20 dB under the strongest pitch is a ghost, not a voice")
    _, c = voices.lead_and_counter(weak, g, pe=_energy([(72, 0.0, 0.4, -10.0), (60, 0.1, 0.3, -15.0)]))
    check([n.midi for n in c] == [60], "control: a note 5 dB under it is a voice")

    # 75 ms rows: a 1-row note is longer than the 50 ms chord window here.
    g = Grid(bpm=100.0, t0=0.0, rows_per_beat=8)
    R = g.row_sec
    blip = [Event(0, 2 * R, 72, 90), Event(2 * R, 3 * R, 79, 90), Event(3 * R, 6 * R, 74, 90)]
    e3 = _energy([(72, 0, 2 * R, -10.0), (79, 2 * R, 3 * R, -10.0), (74, 3 * R, 6 * R, -10.0)])
    lead, _ = voices.lead_and_counter(blip, g, pe=e3)
    check([(n.midi, n.length) for n in lead] == [(72, 3), (74, 3)],
          f"a one-row note off the contour is absorbed by the note before it ({lead})")
    check([m for _, m in voices.lead_reference(blip, g, e3)] == [72, 74], "and leaves the reference")
    near = [Event(0, 2 * R, 72, 90), Event(2 * R, 3 * R, 73, 90), Event(3 * R, 6 * R, 74, 90)]
    e4 = _energy([(72, 0, 2 * R, -10.0), (73, 2 * R, 3 * R, -10.0), (74, 3 * R, 6 * R, -10.0)])
    check([n.midi for n in voices.lead_and_counter(near, g, pe=e4)[0]] == [72, 73, 74],
          "control: a one-row passing note on the contour stays")

    gap1 = [Event(0, 2 * R, 72, 90), Event(3 * R, 6 * R, 74, 90)]
    e5 = _energy([(72, 0, 2 * R, -10.0), (74, 3 * R, 6 * R, -10.0)])
    check(voices.lead_and_counter(gap1, g, pe=e5)[0][0].length == 3, "a one-row rest is held")
    gap2 = [Event(0, 2 * R, 72, 90), Event(4 * R, 6 * R, 74, 90)]
    ring = _energy([(72, 0, 4 * R, -10.0), (74, 4 * R, 6 * R, -10.0)])
    dead = _energy([(72, 0, 2 * R, -10.0), (74, 4 * R, 6 * R, -10.0)])
    check(voices.lead_and_counter(gap2, g, pe=ring)[0][0].length == 4,
          "a two-row rest while the note still rings is held")
    check(voices.lead_and_counter(gap2, g, pe=dead)[0][0].length == 2,
          "control: a two-row rest after the note dies stays a rest")
    gap3 = [Event(0, 2 * R, 72, 90), Event(5 * R, 7 * R, 74, 90)]
    check(voices.lead_and_counter(gap3, g, pe=_energy([(72, 0, 5 * R, -10.0), (74, 5 * R, 7 * R, -10.0)]))[0][0].length == 2,
          "a three-row rest stays a rest even while the note rings")
    back = [Event(0, 2 * R, 72, 90), Event(2 * R, 3 * R, 79, 90), Event(3 * R, 6 * R, 72, 90)]
    eb = _energy([(72, 0, 6 * R, -10.0), (79, 2 * R, 3 * R, -10.0)])   # 72 rings under the blip
    check([(n.midi, n.length) for n in voices.lead_and_counter(back, g, pe=eb)[0]] == [(72, 6)],
          "a blip inside a held note leaves one note, not a split repeat")

    g = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)
    # Review of #1573: a re-attack is read at the note's onset, not its row.
    # At 80 BPM a row is 94 ms; an onset 0.49 row early sits 46 ms before its
    # row, past the 40 ms rise window, so the row time would miss the attack.
    g80 = Grid(bpm=80.0, t0=0.0, rows_per_beat=8)
    R80 = g80.row_sec
    rep = [Event(0.0, 1.4 * R80, 40, 90), Event(1.51 * R80, 4 * R80, 40, 90)]
    dip = _energy([(40, 0.0, 0.10, -10.0), (40, 0.10, 1.51 * R80, -30.0), (40, 1.51 * R80, 4 * R80, -10.0)])
    check(len(voices.bass_line(rep, g80, dip)) == 2,
          "a repeat re-attacked 46 ms before its row is two notes (read at the onset)")
    check(len(voices.bass_line(rep, g80, _energy([(40, 0.0, 4 * R80, -10.0)]))) == 1,
          "control: the same repeat with no re-attack is held")
    check(len(voices.bass_reference(rep, g80, _energy([(40, 0.0, 4 * R80, -10.0)]))) == 1,
          "the bass reference holds the split repeat too")
    # Review: only transcribed notes can make a note a ghost.
    alone = [Event(0.0, 0.4, 60, 90)]
    lead = voices.lead_and_counter(alone, g, pe=_energy([(60, 0.0, 0.4, -20.0), (72, 0.0, 0.4, -5.0)]))[0]
    check([n.midi for n in lead] == [60], "an untranscribed louder bin (overtone, pad) does not silence the only note")
    both = [Event(0.0, 0.4, 72, 90), Event(0.0, 0.4, 60, 80)]
    _, c = voices.lead_and_counter(both, g, pe=_energy([(60, 0.0, 0.4, -20.0), (72, 0.0, 0.4, -5.0)]))
    check(c == [], "control: a transcribed note 15 dB louder still makes it a ghost")
    # Review: of two lead onsets on one row the earlier goes to the counter.
    g60 = Grid(bpm=60.0, t0=0.0, rows_per_beat=8)          # 125 ms rows
    same = [Event(0.0, 0.5, 72, 90), Event(0.06, 0.5, 76, 90)]
    lead, c = voices.lead_and_counter(same, g60)
    check([n.midi for n in lead] == [76] and [n.midi for n in c] == [72],
          f"two lead onsets on one row: the later leads, the earlier joins the counter ({lead}, {c})")

    chord = [Event(0.0, 0.1, 76, 90), Event(0.0, 0.1, 64, 80), Event(0.1, 0.2, 77, 90),
             Event(0.1, 0.2, 64, 80), Event(0.2, 0.3, 79, 90), Event(0.2, 0.3, 64, 80)]
    _, c = voices.lead_and_counter(chord, g)
    check([(n.midi, n.length) for n in c] == [(64, 6)],
          f"the counter holds a repeated chord tone instead of re-attacking it ({c})")


def lead_window_checks() -> None:
    print("lead window (#1565)")
    for bpm in (100.0, 129.25, 150.0):
        g = Grid(bpm=bpm, t0=0.0, rows_per_beat=8)
        check(score.lead_tol(g) == g.row_sec, f"at {bpm} BPM the window is one row, unchanged ({score.lead_tol(g):.4f})")
    hexa = Grid(bpm=187.464, t0=0.0, rows_per_beat=8)
    check(abs(score.lead_tol(hexa) - 0.050) < 1e-12, f"at 187 BPM it is 50 ms, not a {hexa.row_sec * 1000:.1f} ms row")
    off = 1.01 * hexa.row_sec                               # Hexa bar 32's B5
    check(score.match_lead([(1.0, 83)], [(1.0 - off, 83)], score.lead_tol(hexa)) == [True],
          "Hexa: an onset 1.01 rows (40.5 ms) early is the same note")
    check(score.match_lead([(1.0, 83)], [(1.0 - off, 83)], hexa.row_sec) == [False],
          "control: the old one-row window missed it")
    g150 = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)
    check(score.match_lead([(1.0, 72)], [(1.0 - 0.051, 72)], score.lead_tol(g150)) == [False],
          "at 150 BPM an onset 51 ms off still misses")
    check(score.match_lead([(1.0, 83)], [(1.0 - 0.051, 83)], score.lead_tol(hexa)) == [False],
          "and at 187 BPM so does one 51 ms off")


def gbc_checks() -> None:
    print("gbc profile")
    fx = (ROOT / "src/audio/music_fx.c").read_text()
    enum = re.search(r"enum \{\s*(DR_KICK_PUNCH.*?)DR_COUNT", fx, re.S).group(1)
    names = [n.strip().lower()[3:] for n in enum.replace("\n", " ").split(",") if n.strip()]
    check(names == list(gbc.KIT), "the kit is music_fx.c's DR_* order (#1459/#1503)")
    g = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)
    song = Song("t", g, rows=64, duration=10.0,
                lead=[Note(0, 3, 69), Note(4, 1, 100)],     # 100 is above G6
                bass=[Note(0, 2, 20)],                       # below C1
                drums=[Hit(0, "closed_hat"), Hit(0, "kick"), Hit(8, "snare", 0.1)],
                bar_gain=[1.0, 0.5])
    lanes = gbc.lay_out(song)
    check(lanes.lead[:5] == [69 - 22, gbc.HOLD, gbc.HOLD, gbc.REST, 88 - 22],
          f"note, holds, rest, then 100 folded to 88 ({lanes.lead[:5]})")
    check(lanes.bass[0] == 32 - 22, f"a bass below C1 folds up an octave ({lanes.bass[0]})")
    folds = [(f["voice"], f["shift"]) for f in lanes.folds]
    check(sorted(folds) == [("bass", 12), ("lead", -12)], f"every fold is logged {folds}")
    check(gbc.piece_of(lanes.drum[0]) == "kick_punch" and lanes.collisions[0]["dropped"] == ["closed_hat"],
          "a kick over a hat plays the kick, and the drop is logged")
    check(lanes.drum[8] & 0x80 and gbc.piece_of(lanes.drum[8]) == "snare_crisp",
          "a weak snare plays soft")
    check(lanes.gains == [15, 8, 15, 15], f"bar gains scale to 15 and pad to 4 ({lanes.gains})")
    check(len(lanes.interleaved()) == 64 * 4, "four bytes a row")


def score_checks() -> None:
    print("score")
    ref = [(0.0, 60), (0.5, 62), (1.0, 64)]
    out = [(0.02, 60), (0.52, 50), (1.0, 76)]
    hit = score.match_lead(ref, out, 0.05, fold_ok=lambda m: m > 70)
    check(hit == [True, False, False], f"pitch must match; a fold counts only where forced {hit}")
    hit = score.match_lead(ref, out, 0.05, fold_ok=lambda m: m >= 64)
    check(hit == [True, False, True], "an octave counts where the profile had to fold")
    once = score.match_lead([(0.0, 60), (0.01, 60)], [(0.0, 60)], 0.05)
    check(once == [True, False], "one console onset satisfies one take onset")
    pairs = score.match_drums([(0.0, "kick"), (0.5, "snare")],
                              [(0.04, "kick_punch"), (0.56, "snare_crisp")])
    check(pairs == [(0, 0)], f"drums match only inside 50 ms ({pairs})")
    novel = score.novelty(__import__("numpy").vstack(
        [[1.0, 0.0]] * 8 + [[0.0, 1.0]] * 8))
    check(int(novel.argmax()) == 8, f"novelty peaks where the bars change ({novel.argmax()})")


def gate_checks() -> None:
    import numpy as np
    print("gate (synthetic, no audio)")
    g = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)          # 50 ms rows, 1.6 s bars
    bars = 8
    rows = np.arange(0, bars * 32, 4)                     # an eighth-note line
    lead = [(float(r) * g.row_sec, 60 + int(r) % 12) for r in rows]
    drums = [(float(r) * g.row_sec, "kick") for r in rows[::2]]
    energy = np.linspace(0.5, 1.0, bars)
    feats = np.ones((bars, 13))
    ref = {"lead": lead, "bass": [], "drums": drums, "duration": bars * g.bar_sec}

    def console(shift_rows: float) -> dict:
        d = shift_rows * g.row_sec
        return {"lead": [(t + d, m) for t, m in lead],
                "drums": [(t + d, "kick_punch") for t, _ in drums],
                "seconds": bars * g.bar_sec, "bars": bars, "features": feats,
                "rms": energy * 0.3, "gains": [int(5 + 10 * e) for e in energy]}
    v = score.gate("aligned", g, ref, console(0), Path("unused"),
                   take_features=(energy, feats))
    check(v.passed, f"the aligned console passes ({v.failures})")
    v = score.gate("shifted", g, ref, console(1.5), Path("unused"),
                   take_features=(energy, feats))
    check(v.lead_agg == 0 and v.drum_f1 == 0 and not v.passed,
          f"a console 1.5 rows late fails: no offset search ({v.lead_agg}, {v.drum_f1})")
    # The take's hit 30 ms before bar 2 (in bar 1 by the gate's half-row
    # rounding), the console's on the downbeat (bar 2): one matched pair.
    v = score.gate("edge", g, dict(ref, drums=[(t - 0.03 if t == 2 * g.bar_sec else t, c)
                                              for t, c in drums]), console(0), Path("unused"),
                   take_features=(energy, feats))
    check(max(r.drum_f1 for r in v.bars) <= 1.0,
          f"a pair across a bar edge counts in one bar (max bar F1 {max(r.drum_f1 for r in v.bars)})")
    flat = dict(console(0), gains=[15] * bars)
    v = score.gate("flat", g, ref, flat, Path("unused"), take_features=(energy, feats))
    check(v.loudness_r == 0.0 and v.passed,
          f"cart gain vs take r is reported, not gated (#1557 grokbot call: r {v.loudness_r}, {v.failures})")
    v = score.gate("deaf", g, ref, dict(console(0), rms=np.full(bars, 0.3)), Path("unused"),
                   take_features=(energy, feats))
    check(v.heard_r == 0.0 and any("heard loudness" in f for f in v.failures),
          f"a render that never changes level fails the heard rule (#1557: {v.failures})")
    v = score.gate("half-heard", g, ref, dict(console(0), rms=0.3 + 0.01 * np.sin(np.arange(bars))
                                               + 0.02 * energy), Path("unused"),
                   take_features=(energy, feats))
    check(v.heard_r < score.HEARD_R and any("heard loudness" in f for f in v.failures),
          f"a render that barely follows the take fails at heard_r {v.heard_r:.2f} < {score.HEARD_R}")
    check(not score.LOUD_R_GATED, "the gain rule stays reported only (#1557 grokbot call)")


def dc_checks() -> None:
    import numpy as np
    print("DC block (#1557)")
    sr = 22_050
    t = np.arange(sr * 2) / sr
    for hz in (55, 220, 880):
        tone = 0.2 * np.sin(2 * np.pi * hz * t)
        a = score.dc_block(tone, sr)[sr // 10:-sr // 10]
        b = score.dc_block(tone + 0.4, sr)[sr // 10:-sr // 10]
        r_t, r_a = float(np.sqrt(np.mean(tone ** 2))), float(np.sqrt(np.mean(a ** 2)))
        check(np.allclose(a, b, atol=1e-9) and abs(r_a / r_t - 1) < 0.1,
              f"a constant offset does not move the RMS of a {hz} Hz tone "
              f"({r_a:.4f} vs {r_t:.4f}, raw with offset {float(np.sqrt(np.mean((tone + 0.4) ** 2))):.4f})")
    pulse = np.where((t * 440) % 1 < 0.5, 0.3, 0.0)             # a unipolar square, as CH2 plays
    blocked = score.dc_block(pulse, sr)[sr // 10:-sr // 10]
    check(abs(float(blocked.mean())) < 1e-3 and abs(float(np.sqrt(np.mean(blocked ** 2))) - 0.15) < 0.01,
          f"a unipolar pulse keeps its swing and loses its offset "
          f"(RMS {float(np.sqrt(np.mean(blocked ** 2))):.3f}, raw {float(np.sqrt(np.mean(pulse ** 2))):.3f})")
    try:
        import librosa  # noqa: F401
        import soundfile as sf
    except ImportError:
        print("  skip bar_features on audio files (needs librosa, soundfile)")
        return
    from quintra_tmp import tmp_path
    tone = 0.2 * np.sin(2 * np.pi * 220 * np.arange(sr * 4) / sr)
    p0, p1 = tmp_path("rcm_dc0.wav"), tmp_path("rcm_dc1.wav")
    sf.write(p0, tone, sr)
    sf.write(p1, tone + 0.4, sr)
    r0, f0 = score.bar_features(p0, [0.0, 1.0, 2.0, 3.0, 4.0])
    r1, f1 = score.bar_features(p1, [0.0, 1.0, 2.0, 3.0, 4.0])
    p0.unlink(); p1.unlink()
    check(np.allclose(r0, r1, rtol=0.01) and np.allclose(f0[:, :12], f1[:, :12], atol=0.01),
          f"bar_features reads a tone on an offset as the tone, RMS and chroma ({r0.round(4)} vs {r1.round(4)})")


def calibration_checks() -> None:
    import numpy as np
    from retro_chip_music import calibration
    print("calibration (#1557, density compensation)")
    rng = np.random.default_rng(7)
    bars = 48
    # Gentle dynamics against a busy arrangement: what a bar sounds at full
    # gain swings more with its notes than the take does with its mix.
    take = np.concatenate([np.full(16, 0.7), np.full(16, 1.0), np.full(16, 0.85)]) + rng.normal(0, 0.03, bars)
    density = rng.uniform(0.4, 1.6, bars)            # notes a bar: not the take's shape
    full = 0.1 * density
    cal = {"take": take.tolist(), "full": full.tolist()}
    g = np.asarray(calibration.gains(cal))
    heard = g / 15 * full
    r_flat = float(np.corrcoef(full, take)[0, 1])
    r_raw = float(np.corrcoef(np.clip(np.round(15 * take / take.max()), 1, 15) / 15 * full, take)[0, 1])
    r = float(np.corrcoef(heard, take)[0, 1])
    check(r > 0.7 and r > r_raw + 0.2,
          f"compensated gains are heard following the take (r {r:.2f}; full gain {r_flat:.2f}, "
          f"gains from take RMS alone {r_raw:.2f})")
    check(g.max() == 15 and g.min() >= 1, f"the loudest bars stay at 15, none drops to 0 ({g.min()}..{g.max()})")
    check(heard.mean() / full.mean() >= calibration.FLOOR - 1e-9,
          f"the mean level keeps the floor ({heard.mean() / full.mean():.2f} >= {calibration.FLOOR})")
    quiet = dict(cal, take=np.where(np.arange(bars) < 4, 0.0, take).tolist())
    check(calibration.gains(quiet)[:4] == [0, 0, 0, 0], "a silent take bar is gain 0")
    check(calibration.gains(cal) == list(g), "the same calibration gives the same gains")
    try:
        calibration.gains(dict(cal, take=[float("nan")] + cal["take"][1:]))
        check(False, "a calibration with a NaN level is refused")
    except ValueError:
        check(True, "a calibration with a NaN level is refused")
    # The pass render: a bar that sounded at half its share gets its gain raised.
    pg = list(g)
    sounded = (np.asarray(pg) / 15 * full)
    b = int(np.argmin(g))
    sounded[b] *= 0.5
    eff = calibration.effective_full(dict(cal, pass_gains=pg, **{"pass": sounded.tolist()}))
    others = np.arange(bars) != b
    check(g[b] > 0 and abs(eff[b] / full[b] - 0.5) < 1e-6 and np.allclose(eff[others], full[others]),
          f"a bar that sounded at half its share is predicted at half by the pass render "
          f"(bar {b}: {eff[b] / full[b]:.2f} of full; the others unchanged)")
    from retro_chip_music.ir import Song
    from retro_chip_music.grid import Grid
    song = Song(name="cal", grid=Grid(bpm=120.0, t0=0.0, rows_per_beat=8), rows=bars * 32, duration=bars * 2.0,
                bar_gain=[0.5] * bars)
    check(gbc.bar_gains(song, full_gain=True)[:bars] == [15] * bars, "--full-gain plays every bar at 15")
    check(gbc.bar_gains(song, cal)[:bars] == list(g), "a stored calibration sets the emitted gains")
    try:
        gbc.bar_gains(song, dict(cal, take=cal["take"][:-1], full=cal["full"][:-1]))
        check(False, "a calibration of the wrong length is refused")
    except ValueError:
        check(True, "a calibration of the wrong length is refused")


def section_checks() -> None:
    import numpy as np
    print("sections (rule (c), synthetic chroma)")
    bars = 16

    def song(change_at: int, to: int) -> np.ndarray:
        """13-column bar features: chroma of C major until change_at, then
        the triad on pitch class `to` (log RMS column flat)."""
        f = np.zeros((bars, 13))
        for b in range(bars):
            root = 0 if b < change_at else to
            for k in (0, 4, 7):
                f[b, (root + k) % 12] = 1.0
            f[b, :12] /= np.linalg.norm(f[b, :12])
        return f
    take = song(8, 5)                                       # C -> F at bar 8
    check(score.boundaries(take[:, :12]) == [8], f"the take's section start is found ({score.boundaries(take[:, :12])})")
    same = score.section_agreement([8], take, song(8, 5))[0][1]
    check(same > 0.99, f"a console that changes with the take agrees (cos {same:.2f})")
    for k in (-2, 2):
        late = score.section_agreement([8], take, song(8 + k, 5))[0][1]
        check(late < score.SECTION_COS, f"a console {abs(k)} bars {'late' if k > 0 else 'early'} fails (cos {late:.2f})")
    one = score.section_agreement([8], take, song(9, 5))[0][1]
    check(one >= score.SECTION_COS,
          f"tolerance, pinned: a console 1 bar late still follows the change (cos {one:.2f})")
    back = song(8, 5)[::-1].copy()                          # F -> C where the take goes C -> F
    opp = score.section_agreement([8], take, back)[0][1]
    check(opp < -0.9, f"a console changing the opposite way scores a real negative cos ({opp:.2f})")
    wrong = score.section_agreement([8], take, song(8, 7))[0][1]
    check(wrong < score.SECTION_COS, f"a console that changes to the wrong harmony fails (cos {wrong:.2f})")
    flat = score.section_agreement([8], take, song(99, 5))[0][1]
    check(flat == 0.0, f"a console that never changes scores 0 (cos {flat})")
    # Through the gate: the same take, the console late by 2 bars.
    g = Grid(bpm=150.0, t0=0.0, rows_per_beat=8)
    rows = np.arange(0, bars * 32, 4)
    lead = [(float(r) * g.row_sec, 60 + int(r) % 12) for r in rows]
    drums = [(float(r) * g.row_sec, "kick") for r in rows[::2]]
    energy = np.linspace(0.5, 1.0, bars)
    ref = {"lead": lead, "bass": [], "drums": drums, "duration": bars * g.bar_sec}
    def out(feats):
        return {"lead": lead, "drums": [(t, "kick_punch") for t, _ in drums],
                "seconds": bars * g.bar_sec, "bars": bars, "features": feats,
                "rms": energy * 0.3, "gains": [int(5 + 10 * e) for e in energy]}
    v = score.gate("sec-ok", g, ref, out(song(8, 5)), Path("unused"), take_features=(energy, take))
    check(v.passed and v.sections[0][0] == 8, f"the gate passes a console that follows the section ({v.failures})")
    v = score.gate("sec-late", g, ref, out(song(10, 5)), Path("unused"), take_features=(energy, take))
    check(any("section" in f for f in v.failures), f"the gate fails a console 2 bars late ({v.failures})")
    v = score.gate("sec-opp", g, ref, out(back), Path("unused"), take_features=(energy, take))
    msg = next((f for f in v.failures if "section" in f), "")
    check(msg.endswith("{8: -1.000}"), f"the failure prints the cosine floored to 3 places ({msg})")


def melody_v3_checks() -> None:
    """#1588: Melody v3 for any take (melody_convert) and the bank packer."""
    import numpy as np
    from retro_chip_music import melody_convert as mc
    from song_emit_quintra import pack
    rng = np.random.default_rng(7)
    # fit_grid finds a take's 16th grid near its drum grid.
    bpm, phase, six = 150.0, 0.30, 60.0 / 150.0 / 4
    ts = phase + six * np.sort(rng.choice(np.arange(400), 300, replace=False)) + rng.normal(0, 0.008, 300)
    f = mc.fit_grid(ts + 0.010, ts, ts, 150.1, 0.31)
    # The phase is fitted to both stems at once, so phase + a stem's latency
    # is that stem's grid, and the latencies differ by the stems' offset.
    check(abs(f.bpm - bpm) < 0.02 and abs(f.phase + f.lat_other - phase) < 0.003,
          f"fit_grid recovers 150 BPM and the `other` grid at 0.300 ({f.bpm:.3f}, {f.phase + f.lat_other:.4f})")
    check(abs((f.lat_drums - f.lat_other) - 0.010) < 0.003,
          f"the drums' latency is 10 ms over `other`'s ({1000 * (f.lat_drums - f.lat_other):.1f} ms)")
    # Drift follows a take that slides 40 ms over 40 bars.
    bar = 16 * six
    slots = np.arange(0, 40 * 16)
    tt = phase + slots * six + 0.040 * slots / len(slots)
    d = mc.Drift(tt, bpm, phase, tt[-1])
    check(abs((d(tt[-50]) - d(tt[50])) - 0.040 * 540 / 640) < 0.006,
          f"Drift tracks a 40 ms slide bar by bar ({1000 * (d(tt[-50]) - d(tt[50])):.1f} ms over 540 16ths)")
    # Past a wrap: a 120 ms slide is more than half a 16th (50 ms); the tracker follows it.
    tt = phase + slots * six + 0.120 * slots / len(slots)
    d = mc.Drift(tt, bpm, phase, tt[-1])
    check(abs((d(tt[-50]) - d(tt[50])) - 0.120 * 540 / 640) < 0.010,
          f"Drift follows a slide past half a 16th ({1000 * (d(tt[-50]) - d(tt[50])):.1f} ms, want 101)")
    # place: a note stays on its 16th within half a row of the take, else it
    # moves to the nearest 32nd row; the line stays monophonic.
    g = Grid(bpm=150.0, t0=0.0 + mc.CONSOLE_LEAD, rows_per_beat=8)
    half = g.row_sec / 2
    line = [Note(row=8, length=4, midi=60), Note(row=12, length=4, midi=62)]
    src = {(8, 60): 8 * g.row_sec + 0.4 * half, (12, 62): 12 * g.row_sec + 1.6 * half}
    out = mc.place(line, g, src, lambda n: n.midi)
    check([n.row for n in out] == [8, 13], f"place keeps a near 16th and moves a far one a row ({out})")
    check(out[0].row + out[0].length <= out[1].row, "placed notes do not overlap")
    # A note moved earlier into the one before cuts it; two on one row keep the later.
    line = [Note(row=8, length=4, midi=60), Note(row=12, length=4, midi=62), Note(row=14, length=2, midi=64)]
    src = {(8, 60): 8 * g.row_sec, (12, 62): 10.9 * g.row_sec, (14, 64): 11.1 * g.row_sec}
    out = mc.place(line, g, src, lambda n: n.midi)
    check([(n.row, n.midi) for n in out] == [(8, 60), (11, 64)] and out[0].length == 3,
          f"place: a moved note cuts the one before, and of two on a row the later stays ({out})")
    # bias: a stem transcribed 1.6 half-rows late stays on its 16th once its lag is taken off.
    out = mc.place([Note(row=12, length=4, midi=40)], g, {(12, 40): 12 * g.row_sec + 1.6 * half},
                   lambda n: n.midi, bias=1.6 * half)
    check([n.row for n in out] == [12], f"place with the stem's lag removed keeps its 16th ({out})")
    hits = mc.place([Hit(row=4, cls="kick")], g, {(4, "kick"): 4 * g.row_sec - 1.4 * half}, lambda h: h.cls)
    check([h.row for h in hits] == [3], f"a drum hit moves the same way ({hits})")
    # A transcription double trigger (22 ms) is one note; 60 ms apart are two.
    ev = [Event(1.000, 1.2, 71, 80), Event(1.022, 1.3, 71, 90), Event(1.5, 1.6, 71, 80), Event(1.56, 1.7, 71, 80)]
    m = mc.merge_retriggers(ev)
    check(len(m) == 3 and m[0].end == 1.3 and m[0].velocity == 90,
          f"merge_retriggers joins a 22 ms double trigger, keeps a 60 ms repeat ({m})")
    # pack: first fit, largest first, highest bank first; fails when full.
    where = pack([12000, 9000, 6000, 4000, 3000], [63, 62, 61])
    check(where == [63, 62, 62, 63, 61], f"pack: first fit, largest first, highest bank first ({where})")
    used = {}
    for size, b in zip([12000, 9000, 6000, 4000, 3000], where):
        used[b] = used.get(b, 0) + size
    check(all(v <= 16384 for v in used.values()), f"no bank holds more than 16 KiB ({used})")
    try:
        pack([16000, 16000], [63])
        check(False, "pack refuses songs that do not fit")
    except SystemExit:
        check(True, "pack refuses songs that do not fit")


def main() -> int:
    grid_checks()
    melody_v3_checks()
    voice_checks()
    tight_checks()
    lead_window_checks()
    gbc_checks()
    score_checks()
    gate_checks()
    section_checks()
    dc_checks()
    calibration_checks()
    if failures:
        print(f"[retro-chip-music] FAIL {len(failures)}: {failures}")
        return 1
    print("[retro-chip-music] PASS grid, voices, GBC lanes and gate matching")
    return 0


if __name__ == "__main__":
    sys.exit(main())
