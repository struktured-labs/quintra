#!/usr/bin/env python3
"""Unit contracts for retro_chip_music's core (#1528), no ROM and no audio.

  grid     rows sit on the take's own tempo and first downbeat;
  voices   the lead is the onset skyline, the counter stays under it, the
           bass keeps every onset; 50 ms groups one attack;
  gbc      lanes encode note/hold/rest, fold only out-of-range notes,
           one drum a row by priority, soft hits, the #1503 kit order;
  score    lead and drum matching are one-to-one inside their windows;
  gate     on synthetic bars: alignment is fixed (a shifted console fails),
           a pair across a bar edge stays in one bar, loudness reads the
           gain played (heard_r reported beside it).

  uv run --with numpy python scripts/test_retro_chip_music.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "retro_chip_music"))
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
    bass = voices.bass_line([Event(0.0, 0.05, 40, 90), Event(0.05, 0.1, 43, 90)], g)
    check([n.midi for n in bass] == [40, 43], "the bass keeps an eighth-note figure")
    roll = [Event(1.0, 1.2, 37, 90), Event(1.034, 1.2, 68, 90), Event(1.2, 1.3, 70, 90)]
    merged: list[int] = []
    ref = voices.lead_reference(roll, merged)
    check([m for _, m in ref] == [68, 70] and merged == [1],
          f"a 34 ms roll is one attack, its top note ({ref}, merged {merged})")
    faint = voices.lead_reference([Event(0.0, 0.1, 80, 10)])
    check(faint == [], "ghost notes below the velocity floor are not lead")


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
    check(any("loudness" in f for f in v.failures),
          "a cart that plays one gain throughout fails the loudness rule")
    v = score.gate("deaf", g, ref, dict(console(0), rms=np.full(bars, 0.3)), Path("unused"),
                   take_features=(energy, feats))
    check(v.heard_r == 0.0 and v.passed,
          "a render that never changes level reports heard_r 0 (reported, not gated)")


def main() -> int:
    grid_checks()
    voice_checks()
    gbc_checks()
    score_checks()
    gate_checks()
    if failures:
        print(f"[retro-chip-music] FAIL {len(failures)}: {failures}")
        return 1
    print("[retro-chip-music] PASS grid, voices, GBC lanes and gate matching")
    return 0


if __name__ == "__main__":
    sys.exit(main())
