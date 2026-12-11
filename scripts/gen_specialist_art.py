#!/usr/bin/env python3
"""Quantize a GPT Image sprite sheet into OBJ grids in quintra-assets grids.rs.

The sheet holds N frames side by side (GPT Image 2, gpt-image-2.6-sunburst,
via scripts/gpt_sprite_gen.py) on a dark or white background. All frames get
one scale and one anchor (bottom centre of the lowest fifth), so a two-frame
walk never jumps. Each output cell takes the majority of body / accent / ink
in its source block. Ink cells next to colour become the outline (index 2),
interior thin ink is kept as outline, and everything else is transparent.

Index convention (matches the OBJ palettes): 1 body, 2 outline/dark,
3 accent/highlight, '.' transparent.

  python3 scripts/gen_specialist_art.py SHEET.png SIZE CONST_A [CONST_B ...] \
      [--write] [--png OUT.png]

Without --write it prints the grids; with --write it replaces the named
`pub const NAME: [&str; SIZE]` blocks in tools/crates/quintra-assets/src/grids.rs.
"""
import argparse
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
GRIDS_RS = ROOT / "tools/crates/quintra-assets/src/grids.rs"


def classify(a):
    """0 background, 1 body, 2 ink/outline, 3 accent.

    Body vs accent is a 2-means split of the coloured pixels in RGB, so a
    bright body colour (lime) is not mistaken for the accent: the larger
    cluster is the body.
    """
    white = a.min(-1) > 225
    dark = a.max(-1) < 110
    colour = ~white & ~dark
    cls = np.zeros(a.shape[:2], int)
    if white.mean() > 0.3:                    # white sheet: black ink is outline
        cls[dark] = 2
    px = a[colour].astype(float)
    c0, c1 = px[px.sum(1).argmin()], px[px.sum(1).argmax()]
    for _ in range(12):
        d0 = ((px - c0) ** 2).sum(1)
        d1 = ((px - c1) ** 2).sum(1)
        lab = d1 < d0
        c0, c1 = px[~lab].mean(0), px[lab].mean(0)
    big = 1 if lab.sum() > (~lab).sum() else 0
    cls[colour] = np.where(lab == bool(big), 1, 3)
    return cls


def frame_runs(cls, n):
    cols = np.where(((cls == 1) | (cls == 3)).any(0))[0]
    runs, s0, p0 = [], cols[0], cols[0]
    gap = max(8, cls.shape[1] // 64)
    for x in cols[1:]:
        if x - p0 > gap:
            runs.append((s0, p0 + 1))
            s0 = x
        p0 = x
    runs.append((s0, p0 + 1))
    runs = sorted(runs, key=lambda q: q[1] - q[0], reverse=True)[:n]
    if len(runs) != n:
        sys.exit(f"expected {n} frames, found {len(runs)} column runs")
    return sorted(runs)


def quantize(sheet, size, n):
    a = np.array(Image.open(sheet).convert("RGB")).astype(int)
    cls = classify(a)
    white_sheet = (cls == 2).any()
    runs = frame_runs(cls, n)
    boxes = []
    for x0, x1 in runs:
        m = (cls[:, x0:x1] == 1) | (cls[:, x0:x1] == 3)
        ys, xs = np.where(m)
        top, bot = ys.min(), ys.max() + 1
        base = ys > bot - (bot - top) * 0.2
        ax = x0 + (xs[base].min() + xs[base].max() + 1) / 2
        boxes.append((x0 + xs.min(), x0 + xs.max() + 1, top, bot, ax))
    inner = size - 2
    up = max(bt - tp for _, _, tp, bt, _ in boxes)
    left = max(ax - l for l, _, _, _, ax in boxes)
    right = max(rr - ax for _, rr, _, _, ax in boxes)
    cell = max(up / inner, (left + right) / inner)
    acol = 1 + left / cell + (inner - (left + right) / cell) / 2
    out = []
    for (x0, x1), (_, _, _, bt, ax) in zip(runs, boxes):
        own = np.zeros_like(cls)
        own[:, x0:x1] = cls[:, x0:x1]
        grid = np.zeros((size, size), int)
        ink = np.zeros((size, size))
        for y in range(size):
            for x in range(size):
                sy0 = bt - (size - 1 - y) * cell
                sx0 = ax + (x - acol) * cell
                iy0, iy1 = int(round(sy0)), int(round(sy0 + cell))
                ix0, ix1 = int(round(sx0)), int(round(sx0 + cell))
                if iy1 <= 0 or ix1 <= 0 or iy0 >= own.shape[0] or ix0 >= own.shape[1]:
                    continue
                blk = own[max(iy0, 0):iy1, max(ix0, 0):ix1]
                c = np.bincount(blk.ravel(), minlength=4) / max(blk.size, 1)
                ink[y, x] = c[2] if white_sheet else c[0] + c[2]
                if c[1] + c[3] >= 0.45:
                    grid[y, x] = 3 if c[3] >= c[1] else 1
                elif not white_sheet and c[2] >= 0.4:
                    grid[y, x] = 2
        o = grid.copy()
        ink_keep = 0.50 if white_sheet else 0.30
        for y in range(1, size - 1):
            for x in range(1, size - 1):
                if grid[y, x] and ink[y, x] >= ink_keep and all(
                        grid[y + dy, x + dx] for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                    o[y, x] = 2
        for y in range(size):
            for x in range(size):
                if grid[y, x]:
                    continue
                if any(grid[yy, xx] in (1, 3)
                       for yy in range(max(0, y - 1), min(size, y + 2))
                       for xx in range(max(0, x - 1), min(size, x + 2))):
                    o[y, x] = 2
        out.append(["".join("." if v == 0 else str(int(v)) for v in row) for row in o])
    return out


def write_rs(name, size, rows):
    src = GRIDS_RS.read_text()
    pat = re.compile(r"pub const %s: \[&str; %d\] = \[\n.*?\n\];" % (re.escape(name), size), re.S)
    body = "pub const %s: [&str; %d] = [\n%s\n];" % (
        name, size, "\n".join(f'    "{r}",' for r in rows))
    new, k = pat.subn(body, src)
    if k != 1:
        sys.exit(f"{name}: expected one [&str; {size}] const in grids.rs, found {k}")
    GRIDS_RS.write_text(new)


def preview(frames, out, colours=((0, 0, 0), (168, 248, 80), (16, 56, 24), (248, 176, 48))):
    size = len(frames[0])
    s = 12
    im = Image.new("RGB", (len(frames) * (size + 2) * s, (size + 2) * s), (140, 150, 140))
    for f, rows in enumerate(frames):
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch != ".":
                    for dy in range(s):
                        for dx in range(s):
                            im.putpixel(((f * (size + 2) + 1 + x) * s + dx, (1 + y) * s + dy),
                                        colours[int(ch)])
    im.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("size", type=int)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--png")
    a = ap.parse_args()
    frames = quantize(a.sheet, a.size, len(a.names))
    for name, rows in zip(a.names, frames):
        print(name)
        print("\n".join(rows))
        if a.write:
            write_rs(name, a.size, rows)
    if a.png:
        preview(frames, a.png)


if __name__ == "__main__":
    main()
