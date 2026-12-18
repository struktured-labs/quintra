#!/usr/bin/env python3
"""Readable score notation -> Quintra's compact C score tables (#1283).

A theme is eight one-bar sections (A-H), 16 sixteenth-note rows each:
  a note  D5, F#5, Bb5, C6 (lead range C5-E6; flats are spelled as sharps)
  -       tie: the previous note keeps sounding (no retrigger)
  .       rest: the lead is cut
and one bass note a beat (four a bar, range C3-B3), plus a 32-section form
over the eight bars. A form section is a bar letter A-H, then optional
effects (#1430, music_score.h FX_*):
  1 2 3  key lift: the section sounds that many semitones up
  d      dense drums: kick on 1 and 3, snare on 2 and 4, sixteenth hats, fills
  x      doubled lead: CH1 plays the lead an octave below
  t      tapping: CH1 taps a fast chord arpeggio under the lead
e.g. "A", "C2x", "A3td". A-D are the opening (`<name>_melody` / `_bass`), E-H the
development (`<kind>_development_melody[stage]`), as the sequencer reads them.

`check` runs the music contract (test_music.py's score rules: mode and
character tones, ties and rests, rhythmic variety, the stage leitmotif
balance, unrelated-track overlap, the loop seam) over the themes together
with every other score in the ROM, so a theme is judged as it will ship.
`write` then rewrites the generated C regions. Built for the boss themes
first; stage themes take the same path later (a `stage` theme set).

    python3 scripts/music_compose.py check boss
    python3 scripts/music_compose.py write boss
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

PC = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7,
      "G#": 8, "A": 9, "A#": 10, "B": 11}
FLAT = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}
TOKEN = {v: k.replace("#", "S") for k, v in PC.items()}
LEAD_LO, LEAD_HI = 12 * 6 + 0, 12 * 7 + 4      # C5 .. E6 (MIDI)
BASS_LO, BASS_HI = 12 * 4 + 0, 12 * 4 + 11     # C3 .. B3


def parse_note(text: str) -> int:
    m = re.fullmatch(r"([A-G](?:#|b)?)(\d)", text)
    if not m:
        raise ValueError(f"bad note {text!r}")
    name = FLAT.get(m.group(1), m.group(1))
    return 12 * (int(m.group(2)) + 1) + PC[name]


def c_token(midi: int) -> str:
    return f"T_{TOKEN[midi % 12]}{midi // 12 - 1}"


def bar_tokens(bar: str) -> list[str]:
    cells = bar.split()
    if len(cells) != 16:
        raise ValueError(f"a bar is 16 rows, got {len(cells)}: {bar!r}")
    out = []
    for cell in cells:
        if cell == "-":
            out.append("T_HOLD")
        elif cell == ".":
            out.append("T_REST")
        else:
            midi = parse_note(cell)
            if not LEAD_LO <= midi <= LEAD_HI:
                raise ValueError(f"lead note {cell} outside C5-E6")
            out.append(c_token(midi))
    return out


def bass_tokens(beats: str) -> list[str]:
    cells = beats.split()
    if len(cells) != 4:
        raise ValueError(f"a bass bar is 4 beats, got {len(cells)}: {beats!r}")
    out = []
    for cell in cells:
        midi = parse_note(cell)
        if not BASS_LO <= midi <= BASS_HI:
            raise ValueError(f"bass note {cell} outside C3-B3")
        out.append(c_token(midi))
    return out


FX = {"d": 0x08, "x": 0x10, "t": 0x20}


def form_section(cell) -> tuple[int, int]:
    """A form cell -> (motif 0-7, its effect bits)."""
    if isinstance(cell, int):
        return cell, 0
    m = re.fullmatch(r"([A-H])([123]?)([dxt]*)", cell)
    if not m:
        raise ValueError(f"bad form section {cell!r}")
    fx = (int(m.group(2) or 0) << 6)
    if "x" in m.group(3) and "t" in m.group(3):
        # The frantic layer turns a doubled section into a tapped one and back
        # (music.c): an authored section is one or the other.
        raise ValueError(f"form section {cell!r} is both doubled and tapped")
    for flag in m.group(3):
        fx |= FX[flag]
    return ord(m.group(1)) - ord("A"), fx


def theme_tables(theme: dict) -> dict:
    bars = [bar_tokens(b) for b in theme["bars"]]
    bass = [bass_tokens(b) for b in theme["bass"]]
    if len(bars) != 8 or len(bass) != 8:
        raise ValueError(f"{theme['name']}: eight bars of lead and bass")
    sections = [form_section(c) for c in theme["form"]]
    form = [m for m, _ in sections]
    form_bytes = [m | fx for m, fx in sections]
    return dict(opening=sum(bars[:4], []), development=sum(bars[4:], []),
                bass_a=sum(bass[:4], []), bass_b=sum(bass[4:], []), form=form,
                form_bytes=form_bytes, form_cells=list(theme["form"]))


# ---- the music contract, as test_music.py judges the shipped scores ----

def contract(kind: str, tables: list[dict]) -> list[str]:
    import test_music as tm
    fails = []
    stage_open = tm.opening_melodies("src/audio/music_stage_score.c")
    dev_src = (ROOT / "src/audio/music_development_score.c").read_text()
    stage_dev = tm.note_tracks(dev_src, "stage_development_melody")
    stage_scores = [stage_open[s] + stage_dev[s] for s in range(9)]
    mine = [tuple(t["opening"]) + tuple(t["development"]) for t in tables]
    all_rhythms, cells = [], []
    for s in range(9):
        scale = tm.STAGE_SCALES[s]
        character = {tm.PITCH_CLASS[n] for n in tm.CHARACTER_TONES[s]}
        for label, score in (("stage", stage_scores[s]), (kind, mine[s])):
            pitches = {p for n in score if (p := tm.token_pitch(n)) is not None}
            outside = sorted(p for p in pitches if not scale & (1 << p))
            if label == kind:
                if outside:
                    fails.append(f"{kind} {s} leaves its mode: {outside}")
                if not character <= pitches:
                    fails.append(f"{kind} {s} lacks character tones {character - pitches}")
                if len(pitches) < 6:
                    fails.append(f"{kind} {s} has {len(pitches)} pitches")
                if score.count("T_HOLD") < 6:
                    fails.append(f"{kind} {s} has {score.count('T_HOLD')} ties")
                if score.count("T_REST") < 10:
                    fails.append(f"{kind} {s} has {score.count('T_REST')} rests")
                rh = tm.rhythmic_sections(score)
                if len(set(rh)) < 4:
                    fails.append(f"{kind} {s} has {len(set(rh))} rhythm profiles")
                if tuple("NNNNNNNNNNNNNNNR") in rh:
                    # test_music: no bar of fifteen straight attacks and a rest.
                    fails.append(f"{kind} {s} has a bar of continuous retriggers")
                for i, n in enumerate(score):
                    if n == "T_HOLD" and (i % 16 == 0 or score[i - 1] == "T_REST"):
                        fails.append(f"{kind} {s} orphan tie at row {i}")
            all_rhythms.extend(tm.rhythmic_sections(score))
            cells.append((label, s, tm.melodic_trigrams(score)))
        sc = tm.melodic_trigrams(stage_open[s])
        bc = tm.melodic_trigrams(mine[s][:64])
        overlap = len(sc & bc) / min(len(sc), len(bc))
        if not 0.15 <= overlap <= 0.65:
            fails.append(f"{kind} {s} leitmotif overlap {overlap:.2f} (want 0.15-0.65)")
        form = tables[s]["form"]
        if len(form) != 32 or set(form) != set(range(8)) or form[:16] == form[16:]:
            fails.append(f"{kind} {s} form must be 32 sections over all 8, halves differ")
        score = mine[s]
        ending = score[form[-1] * 16:(form[-1] + 1) * 16]
        restart = score[form[0] * 16:(form[0] + 1) * 16]
        last = next(tm.token_midi(n) for n in reversed(ending) if tm.token_midi(n) is not None)
        first = next(tm.token_midi(n) for n in restart if tm.token_midi(n) is not None)
        if abs(first - last) > 12 or (ending[-1] != "T_REST" and (first - last) not in (-12, 0, 12)):
            fails.append(f"{kind} {s} loop seam {first - last:+d}")
    profiles = len(set(all_rhythms))
    reuse = max(all_rhythms.count(p) for p in set(all_rhythms))
    if profiles < 50:
        fails.append(f"rhythm profiles {profiles}/144 (want >= 50)")
    if reuse > 20:
        fails.append(f"one rhythm used {reuse}/144 times (want <= 20)")
    worst, pair = 0.0, None
    for i in range(len(cells)):
        for j in range(i + 1, len(cells)):
            (lk, ls, lc), (rk, rs, rc) = cells[i], cells[j]
            if ls == rs and lk != rk:
                continue
            o = len(lc & rc) / min(len(lc), len(rc))
            if o > worst:
                worst, pair = o, (lk, ls, rk, rs)
    if worst > 0.35:
        fails.append(f"unrelated tracks {pair} share {worst:.0%}")
    forms = {tuple(t["form"]) for t in tables}
    if len(forms) != 9:
        fails.append("forms overlap")
    print(f"[compose] {kind}: rhythm profiles {profiles}/144 (max reuse {reuse}), "
          f"unrelated max {worst:.0%} {pair}")
    for s in range(9):
        sc = tm.melodic_trigrams(stage_open[s])
        bc = tm.melodic_trigrams(mine[s][:64])
        print(f"  {s} {THEMES_BY_KIND[kind][s]['name']}: leitmotif "
              f"{len(sc & bc) / min(len(sc), len(bc)):.2f}")
    return fails


# ---- C emission ----

def rows(tokens: list[str], per: int = 8, indent: str = "    ") -> str:
    out = []
    for i in range(0, len(tokens), per):
        chunk = tokens[i:i + per]
        out.append(indent + ",".join(chunk[:4]) + ("," if len(chunk) > 4 else "")
                   + (" " + ",".join(chunk[4:]) if len(chunk) > 4 else "") + ",")
    return "\n".join(out)


def replace_block(text: str, decl: str, body: str) -> str:
    pat = re.compile(re.escape(decl) + r" = \{\n.*?\n\};", re.S)
    if not pat.search(text):
        raise ValueError(f"missing {decl}")
    return pat.sub(lambda _m: f"{decl} = {{\n{body}\n}};", text, count=1)


def write_boss(themes: list[dict], tables: list[dict]) -> None:
    names = ["boss"] + [f"boss{k}" for k in range(2, 10)]
    out = ["#pragma bank 7", "#include <gb/gb.h>", "", '#include "audio/music_score.h"',
           "", "BANKREF(music_boss_score)", "",
           "// GENERATED by scripts/music_compose.py from scripts/music_themes.py",
           "// (#1283, round 2 #1430): edit the themes there, then `music_compose.py write boss`.",
           "// Each Colossus has its own robot-master theme: A-D here, E-H in",
           "// music_development_score.c, quoting its stage's opening motif."]
    for name, theme, t in zip(names, themes, tables):
        out += ["", f"// {theme['name']}: {theme['lore']}",
                f"const u8 {name}_melody[64] = {{", rows(t["opening"]), "};",
                f"const u8 {name}_bass[16] = {{", rows(t["bass_a"]), "};"]
    (ROOT / "src/audio/music_boss_score.c").write_text("\n".join(out) + "\n")
    dev = ROOT / "src/audio/music_development_score.c"
    text = dev.read_text()
    mel = "\n".join(f"    {{ // {th['name']}: bridge and development\n"
                    f"{rows(t['development'], indent='        ')}\n    }},"
                    for th, t in zip(themes, tables))
    bass = "\n".join("    { " + ",".join(t["bass_b"][:4]) + ", " + ",".join(t["bass_b"][4:8])
                     + ", " + ",".join(t["bass_b"][8:12]) + ", " + ",".join(t["bass_b"][12:])
                     + " }," for t in tables)
    forms = "\n".join(
        f"    // {th['name']}: {' '.join(str(c) for c in t['form_cells'])}\n"
        "    { " + ", ".join(",".join(f"0x{x:02X}" if x > 7 else str(x)
                                     for x in t["form_bytes"][i:i + 4])
                         for i in range(0, 32, 4)) + " },"
        for th, t in zip(themes, tables))
    text = replace_block(text, "const u8 boss_development_melody[MUSIC_STAGE_COUNT][64]", mel)
    text = replace_block(text, "const u8 boss_development_bass[MUSIC_STAGE_COUNT][16]", bass)
    text = replace_block(text, "const u8 boss_forms[MUSIC_STAGE_COUNT][MUSIC_FORM_SECTIONS]", forms)
    dev.write_text(text)


THEMES_BY_KIND: dict = {}


def main() -> int:
    from music_themes import BOSS_THEMES
    THEMES_BY_KIND["boss"] = BOSS_THEMES
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("check", "write"))
    ap.add_argument("kind", choices=("boss",))
    args = ap.parse_args()
    themes = THEMES_BY_KIND[args.kind]
    tables = [theme_tables(t) for t in themes]
    fails = contract(args.kind, tables)
    for f in fails:
        print("  FAIL", f)
    if fails:
        return 1
    if args.action == "write":
        write_boss(themes, tables)
        print("[compose] wrote src/audio/music_boss_score.c and the boss tables in "
              "src/audio/music_development_score.c")
    return 0


if __name__ == "__main__":
    sys.exit(main())
