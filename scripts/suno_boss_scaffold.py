#!/usr/bin/env python3
"""Drop a Suno take into a Colossus theme (#1509, after the Blood Hydra pilot).

For one boss of music_themes.BOSS_THEMES, this turns a take into candidate
themes on round 2's form and judges each with the real boss contract
(music_compose.contract, the same check `music_compose.py check boss` runs):

  show BOSS                      the boss's stage, mode, character tones,
                                 round-2 hook and form, current leitmotif
  apply BOSS --arrangement F     write an arranged theme (JSON: lore,
                                 bars, bass; form stays round 2's) into
                                 scripts/music_themes.py, then judge it
  drop BOSS --lead L --bass B    one take (Suno MIDI stems, or a pilot IR)
       [--climax-lead L2 --climax-bass B2]
                                 a second take for the development, as the
                                 pilot mixed two
       [--bpm N] [--t0 SEC] [--from-key K] [--shift S] [--climax-shift S2]
       [--hook-bar N] [--climax-bar N] [--out DIR]

Run with `uv run --with mido` (the MIDI reader needs mido), after a `make`:
test_music, imported for the stage modes, reads rom/working/quintra.noi.
For a .json IR input, --bpm and --t0 are ignored (the IR carries its own
grid); for a stem, a note that starts before --t0 is dropped, not cut.

`drop` transposes each take by the shift that lands most of its notes in
the stage's mode (or --shift; or, with --from-key, the shift that puts the
take's tonic on the stage's, mapping its scale degrees onto the stage
mode's), snaps the rest into it, takes the hook from
the densest 4 bars of the take's first half (or --hook-bar) and the climax from the densest 4 bars
of the take's last 40% (or --climax-bar), and folds each bar by octaves as
one phrase (suno_ir_to_theme.py). It then writes three candidates:

  suno         Suno's hook (A-D) and Suno's climax (E-H), Suno's bass
  keep_hook    round 2's hook and bass (A-D), Suno's climax (E-H): the
               design call when Suno's hook is weaker than round 2's
  keep_dev     Suno's hook (A-D), round 2's development (E-H)

each on the boss's round-2 form, with the contract's failures for that
boss, its leitmotif overlap and its rests/ties. Arranging (rests, a
leitmotif quote, the loop seam) is still done by hand on the chosen one,
as in the pilot; this gets a take to that point in one command.

Boss names match on a case-insensitive prefix ("crystal", "briar", ...).
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import music_compose as mc          # noqa: E402
import suno_ir_to_theme as conv     # noqa: E402
import test_music as tm             # noqa: E402
from music_themes import BOSS_THEMES  # noqa: E402

STAGE_TONIC = (2, 4, 9, 7, 5, 2, 0, 9, 0)   # D E A G F D C A C (test_music.STAGE_SCALES)


def boss_index(name: str) -> int:
    hits = [i for i, t in enumerate(BOSS_THEMES)
            if t["name"].lower().startswith(name.lower())]
    if len(hits) != 1:
        raise SystemExit(f"{name!r} matches {[BOSS_THEMES[i]['name'] for i in hits]}")
    return hits[0]


def scale_rel(s: int) -> list[int]:
    mask, tonic = tm.STAGE_SCALES[s], STAGE_TONIC[s]
    return sorted((p - tonic) % 12 for p in range(12) if mask & (1 << p))


def load(path: Path, pick: str, bpm: float | None, t0: float = 0.0):
    """(bpm, [(row, rows, midi)]) from a Suno .mid stem or a song IR .json.

    For a stem, row 0 is the take's downbeat at t0 seconds (from the drum
    stem's beat grid); notes before it are dropped."""
    if path.suffix == ".json":
        return conv.notes(path)
    import suno_midi_to_ir as m2i
    if bpm is None:
        raise SystemExit(f"{path}: a MIDI stem needs --bpm")
    six = 60.0 / bpm / 4
    line = m2i.one_line(m2i.midi_notes(path), pick, 0.03, 0.05)
    rows = ((round((s - t0) / six), max(1, round(d / six)), n) for s, d, n in line)
    return bpm, sorted(r for r in rows if r[0] >= 0)


def best_shift(notes, s: int) -> int:
    """The transposition (-6..+5) that puts the most note time in the
    stage's mode; ties go to the smaller move."""
    mask = tm.STAGE_SCALES[s]
    def fit(k):
        return sum(rows for _, rows, n in notes if mask & (1 << ((n + k) % 12)))
    return max(range(-6, 6), key=lambda k: (fit(k), -abs(k)))


def densest(notes, lo_bar: int, hi_bar: int, width: int = 4) -> int:
    per = {}
    for row, _, _ in notes:
        per[row // 16] = per.get(row // 16, 0) + 1
    hi_bar = max(lo_bar, hi_bar - width + 1)
    return max(range(lo_bar, hi_bar + 1),
               key=lambda b: sum(per.get(b + k, 0) for k in range(width)))


NAMES = "C C# D D# E F F# G G# A A# B".split()
MODES = {"m": [0, 2, 3, 5, 7, 8, 10], "": [0, 2, 4, 5, 7, 9, 11],
         "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
         "lydian": [0, 2, 4, 6, 7, 9, 11], "hminor": [0, 2, 3, 5, 7, 8, 11]}
TAKE_MODE: list[int] | None = None   # set by --from-key


FLATS = {"DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#", "CB": "B", "FB": "E"}


def parse_key(key: str) -> tuple[int, list[int]]:
    """'D#m' / 'Ebm' -> natural minor; 'F#' -> major; 'D:hminor' -> that
    mode (one of MODES, 'minor' and 'major' accepted)."""
    root, _, mode = key.strip().partition(":")
    mode = {"minor": "m", "major": ""}.get(mode.lower(), mode.lower())
    if root.endswith("m") and len(root) > 1:
        if _ and mode not in ("", "m"):
            raise SystemExit(f"--from-key {key!r}: give the mode once (D#m or D#:hminor)")
        root, mode = root[:-1], mode or "m"
    up = root[:1].upper() + root[1:].upper().replace("♯", "#").replace("♭", "B")
    up = FLATS.get(up, up)
    if up not in NAMES or mode not in MODES:
        raise SystemExit(f"--from-key {key!r}: want a root C..B with # or b, then m or "
                         f":{'/'.join(m or 'major' for m in MODES)}")
    return NAMES.index(up), MODES[mode]


def modal(n: int, shift: int, tonic: int, scale: list[int], degrees: bool = True) -> int:
    """Transpose by shift, then move a note of the take's mode to the same
    degree of the stage's mode (minor's b3 becomes Lydian's 3, its 4 the
    #4), keeping the octave; anything else snaps as conv.adapt does."""
    m = n + shift
    rel = (m - tonic) % 12
    if degrees and TAKE_MODE is not None and len(scale) == 7 and rel in TAKE_MODE:
        return m + scale[TAKE_MODE.index(rel)] - rel
    return conv.adapt(n, shift, tonic, scale)


def cut(lead, bass, s: int, shift: int, start: int, degrees: bool = True):
    """degrees: map the take's scale degrees (only meaningful when shift
    puts the --from-key tonic on the stage's; otherwise notes just snap)."""
    tonic, scale = STAGE_TONIC[s], scale_rel(s)
    fix = lambda n: modal(n, shift, tonic, scale, degrees)
    bars = conv.lead_bars(lead, start, fix)[:4]
    bassb = conv.bass_bars(bass, start, conv.name(48 + tonic), fix)[:4]
    return bars, bassb


def judge(s: int, theme: dict) -> dict:
    themes = copy.deepcopy(BOSS_THEMES)
    themes[s] = theme
    mc.THEMES_BY_KIND["boss"] = themes
    try:
        tables = [mc.theme_tables(t) for t in themes]
    except ValueError as e:
        return dict(fails=[str(e)], leitmotif=None, rests=None, ties=None)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fails = mc.contract("boss", tables)
    mine = [f for f in fails if f.startswith(f"boss {s} ") or "boss" not in f
            or f"'boss', {s}" in f]
    leit = None
    for line in out.getvalue().splitlines():
        if line.strip().startswith(f"{s} "):
            leit = float(line.rsplit(" ", 1)[1])
    score = tables[s]["opening"] + tables[s]["development"]
    return dict(fails=mine, leitmotif=leit, rests=score.count("T_REST"),
                ties=score.count("T_HOLD"))


def show(s: int) -> None:
    t = BOSS_THEMES[s]
    rel = scale_rel(s)
    names = [conv.NAMES[(STAGE_TONIC[s] + r) % 12] for r in rel]
    print(f"{s} {t['name']}: stage mode {conv.NAMES[STAGE_TONIC[s]]} "
          f"{' '.join(names)}  character {sorted(tm.CHARACTER_TONES[s])}")
    print(f"  lore: {t.get('lore', '')}")
    for k, b in zip("ABCDEFGH", t["bars"]):
        print(f"  {k}: {b}")
    print(f"  form: {' '.join(t['form'])}")
    print(f"  current: {judge(s, t)}")


def drop(s: int, a) -> int:
    r2 = BOSS_THEMES[s]
    bpm, lead = load(a.lead, "top", a.bpm, a.t0)
    _, bass = load(a.bass, "bottom", a.bpm, a.t0)
    clead, cbass = lead, bass
    if a.climax_lead:
        _, clead = load(a.climax_lead, "top", a.bpm, a.t0)
        _, cbass = load(a.climax_bass or a.bass, "bottom", a.bpm, a.t0)
    global TAKE_MODE
    key_shift = None
    if a.from_key:
        root, TAKE_MODE = parse_key(a.from_key)
        key_shift = (STAGE_TONIC[s] - root + 6) % 12 - 6    # -6..+5, the tonic onto the stage's
    shift = (a.shift if a.shift is not None
             else key_shift if key_shift is not None else best_shift(lead, s))
    cshift = (a.climax_shift if a.climax_shift is not None
              else shift if not a.climax_lead else best_shift(clead, s))
    last = max(r for r, _, _ in clead) // 16 if clead else 0
    hook_last = max(r for r, _, _ in lead) // 16
    hook_bar = a.hook_bar if a.hook_bar is not None else densest(lead, 0, hook_last // 2)
    climax_bar = a.climax_bar if a.climax_bar is not None else densest(clead, int(last * 0.6), last)
    hook_deg = key_shift is not None and shift == key_shift
    clim_deg = key_shift is not None and cshift == key_shift
    for label, on, sh in (("hook", hook_deg, shift), ("climax", clim_deg, cshift)):
        if key_shift is not None and not on:
            print(f"  note: {label} shift {sh:+d} is not the --from-key shift {key_shift:+d};"
                  f" its notes snap into the mode, no degree map")
    hook, hook_bass = cut(lead, bass, s, shift, hook_bar, hook_deg)
    clim, clim_bass = cut(clead, cbass, s, cshift, climax_bar, clim_deg)
    cands = {
        "suno": (hook + clim, hook_bass + clim_bass),
        "keep_hook": (r2["bars"][:4] + clim, r2["bass"][:4] + clim_bass),
        "keep_dev": (hook + r2["bars"][4:], hook_bass + r2["bass"][4:]),
    }
    out_dir = a.out or (Path.home() / "projects/quintra-artifacts/suno-chip/scaffold")
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = r2["name"].split()[0].lower()
    print(f"{s} {r2['name']}: hook bars {hook_bar}-{hook_bar + 3} shift {shift:+d}; "
          f"climax bars {climax_bar}-{climax_bar + 3} shift {cshift:+d}; take bpm {bpm:g}")
    report = {}
    for key, (bars, bassb) in cands.items():
        theme = dict(r2, name=r2["name"], bars=bars, bass=bassb)
        verdict = judge(s, theme)
        report[key] = dict(bars=bars, bass=bassb, **verdict)
        state = "PASS" if not verdict["fails"] else f"{len(verdict['fails'])} to arrange"
        print(f"  {key:9s} {state}; leitmotif {verdict['leitmotif']}, rests {verdict['rests']}, "
              f"ties {verdict['ties']}")
        for f in verdict["fails"]:
            print(f"      - {f}")
    meta = dict(boss=r2["name"], index=s, hook_bar=hook_bar, climax_bar=climax_bar,
                shift=shift, climax_shift=cshift, bpm=bpm,
                takes=[str(a.lead), str(a.bass), str(a.climax_lead or ""), str(a.climax_bass or "")])
    path = out_dir / f"{slug}.json"
    path.write_text(json.dumps(dict(meta=meta, candidates=report), indent=1))
    print(f"  -> {path}")
    return 0


def apply(s: int, path: Path) -> int:
    """Replace BOSS_THEMES[s]'s lore, bars and bass in music_themes.py with an
    arrangement file; the form is left as round 2 wrote it."""
    import importlib
    import music_themes as mt
    arr = json.loads(path.read_text())
    bars, bass = arr["bars"], arr["bass"]
    if len(bars) != 8 or len(bass) != 8:
        raise SystemExit(f"{path}: need 8 bars and 8 bass bars")
    for i, b in enumerate(bars):
        if len(b.split()) != 16:
            raise SystemExit(f"{path}: bar {'ABCDEFGH'[i]} has {len(b.split())} rows, not 16")
    for i, b in enumerate(bass):
        if len(b.split()) != 4:
            raise SystemExit(f"{path}: bass bar {'ABCDEFGH'[i]} has {len(b.split())} notes, not 4")
    candidate = dict(mt.BOSS_THEMES[s], bars=bars, bass=bass)
    try:
        mc.theme_tables(candidate)          # notes and ranges, before touching the file
    except ValueError as e:
        raise SystemExit(f"{path}: {e} (music_themes.py not changed)")
    src_path = ROOT / "scripts/music_themes.py"
    src = src_path.read_text()
    name = mt.BOSS_THEMES[s]["name"]
    start = src.index(f'dict(name="{name}",')
    end = src.index("form=", start)
    old = src[start:end]
    lore = arr.get("lore", mt.BOSS_THEMES[s]["lore"])
    pad = " " * 9
    new = (f'dict(name="{name}",\n{pad}lore={json.dumps(lore, ensure_ascii=False)},\n{pad}bars=[\n'
           + "".join(f'{pad}    "{b}",\n' for b in bars)
           + f"{pad}],\n{pad}bass=["
           + ", ".join(f'"{b}"' for b in bass[:4]) + ",\n" + pad + "      "
           + ", ".join(f'"{b}"' for b in bass[4:]) + f"],\n{pad}")
    src_path.write_text(src[:start] + new + src[end:])
    importlib.reload(mt)
    global BOSS_THEMES
    BOSS_THEMES = mt.BOSS_THEMES
    v = judge(s, dict(BOSS_THEMES[s]))
    print(f"{s} {name}: {'PASS' if not v['fails'] else str(len(v['fails'])) + ' to arrange'};"
          f" leitmotif {v['leitmotif']}, rests {v['rests']}, ties {v['ties']}")
    for f in v["fails"]:
        print(f"    - {f}")
    return 1 if v["fails"] else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("show", "drop", "apply"))
    ap.add_argument("boss")
    ap.add_argument("--lead", type=Path)
    ap.add_argument("--bass", type=Path)
    ap.add_argument("--climax-lead", type=Path)
    ap.add_argument("--climax-bass", type=Path)
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--t0", type=float, default=0.0,
                    help="seconds of the take's first downbeat (stems only)")
    ap.add_argument("--shift", type=int)
    ap.add_argument("--from-key",
                    help="the take's key (D#m, F#, D:hminor): its tonic moves onto the "
                         "stage's and its scale degrees onto the stage mode's")
    ap.add_argument("--climax-shift", type=int)
    ap.add_argument("--hook-bar", type=int)
    ap.add_argument("--climax-bar", type=int)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--arrangement", type=Path)
    a = ap.parse_args()
    s = boss_index(a.boss)
    if a.action == "show":
        show(s)
        return 0
    if a.action == "apply":
        if not a.arrangement:
            raise SystemExit("apply needs --arrangement")
        return apply(s, a.arrangement)
    if not (a.lead and a.bass):
        raise SystemExit("drop needs --lead and --bass")
    return drop(s, a)


if __name__ == "__main__":
    sys.exit(main())
