#!/usr/bin/env python3
"""Write the 16x16 specialist bodies (#502) into quintra-assets grids.rs.

  python3 scripts/specialist_frames_to_grids.py RUN_DIR [--pick name=ID ...] [--write]

RUN_DIR is a sprite-eval output folder (tools/sprite_eval/quintra-specialists.yaml),
with one subfolder per specialist. The chosen candidate's idle frame becomes
frame A. By default that is the run's winner; --pick hex_walker=C picks
candidate C instead. Frame B is derived from A:
  - walkers (Hex Walker, Fuse Hurler): one foot lifts, the other row-shifted;
  - floaters (Veil Magus, Zag Dart): the body bobs up a pixel.
Without --write it prints the grids.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRIDS_RS = ROOT / "tools/crates/quintra-assets/src/grids.rs"
SPECIALISTS = {"veil_magus": "float", "hex_walker": "walk", "zag_dart": "float", "fuse_hurler": "walk"}


def frame_a(run, name, pick):
    d = run / name
    cid = pick or json.loads((d / "scores.json").read_text()).get("winner")
    if not cid:
        sys.exit(f"{name}: no winner in {d}/scores.json; pass --pick {name}=ID")
    rows = json.loads((d / "candidates" / f"{cid}.json").read_text())["frames"][0]
    if len(rows) != 16 or any(len(r) != 16 for r in rows):
        sys.exit(f"{name}/{cid}: not 16x16")
    return cid, rows


def bob(rows):
    """Floaters: the whole body one pixel higher, or lower if it touches the top."""
    if not rows[0].strip("."):
        return rows[1:] + ["." * 16]
    if not rows[-1].strip("."):
        return ["." * 16] + rows[:-1]
    # Full height (the robed Veil Magus): the hem (bottom four rows) sways a
    # pixel right instead.
    if any(r[-1] != "." for r in rows[12:]):
        sys.exit("floater fills all 16 rows and its hem touches the right edge")
    return rows[:12] + ["." + r[:-1] for r in rows[12:]]


def step(rows):
    """Walkers: the left half of the bottom three rows lifts one pixel."""
    out = [list(r) for r in rows]
    for x in range(8):
        col = [rows[y][x] for y in range(13, 16)]
        for k, y in enumerate(range(13, 16)):
            out[y][x] = col[k + 1] if k + 1 < 3 else "."
    return ["".join(r) for r in out]


def rust_block(const, rows):
    body = "\n".join(f'    "{r}",' for r in rows)
    return f"pub const {const}: [&str; 16] = [\n{body}\n];"


def replace(src, const, rows):
    pat = re.compile(rf"pub const {const}: \[&str; \d+\] = \[.*?\n\];", re.S)
    if len(pat.findall(src)) != 1:
        sys.exit(f"grids.rs: expected one {const} block")
    return pat.sub(lambda _m: rust_block(const, rows), src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--pick", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    picks = dict(p.split("=", 1) for p in a.pick)
    src = GRIDS_RS.read_text()
    for name, kind in SPECIALISTS.items():
        cid, fa = frame_a(a.run, name, picks.get(name))
        fb = step(fa) if kind == "walk" else bob(fa)
        const = name.upper()
        print(f"{name}: candidate {cid} ({kind})")
        for ra, rb in zip(fa, fb):
            print(f"  {ra}   {rb}")
        src = replace(src, const, fa)
        src = replace(src, const + "_B", fb)
    if a.write:
        GRIDS_RS.write_text(src)
        print(f"wrote {GRIDS_RS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
