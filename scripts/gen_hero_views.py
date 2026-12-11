#!/usr/bin/env python3
"""Quantize a GPT Image 2 hero turnaround sheet into 16x16 OBJ grids.

The sheet (gpt-image-2.6-sunburst via scripts/gpt_sprite_gen.py) holds N
frames in a row of one hero, drawn as enlarged pixel art. Unlike
gen_specialist_art.py, which resamples a free-form render, this recovers the
render's own pixel grid: it estimates the art-pixel pitch and phase from the
colour edges, samples the middle of every art pixel, and maps it to the
nearest colour of the hero's OBJ palette (transparent, body 1, outline 2,
highlight 3). Outline cells that touch no body cell (the render's soft glow)
are dropped. Frames are split as equal-width columns, cropped to their
largest connected body, shrunk to fit if over 16 art pixels, bottom-aligned
on row 15, centred on the feet, and given a 1-px outline like the native
art. walk_beats() / side_beats() derive the two stride beats of a view.

  python3 scripts/gen_hero_views.py SHEET.png CLASS NAME [NAME ...] \
      [--png OUT.png] [--skip K]

--skip K ignores the first K frames (a copy of the reference view).
Prints one 16-row grid per NAME, ready for hero_dirs.rs.
"""
import argparse
import sys

import numpy as np
from PIL import Image

# class_obj_palettes (src/render/class_palettes.c): body, outline, highlight.
PALETTES = {
    "wolfkin": ((28, 22, 14), (14, 8, 4), (30, 28, 20)),
    "sauran": ((10, 24, 8), (4, 12, 4), (24, 30, 12)),
    "corvin": ((14, 10, 22), (6, 4, 12), (26, 24, 30)),
    "picsean": ((10, 20, 28), (4, 8, 18), (20, 30, 30)),
    "vespine": ((30, 26, 6), (12, 10, 2), (30, 14, 4)),
}


def pitch_phase(edges, lo=12.0, hi=64.0):
    """Best (pitch, phase) so that edge positions fall on phase + k*pitch."""
    best = (0.0, 0.0, 0.0)
    e = np.asarray(edges, float)
    for p in np.arange(lo, hi, 0.25):
        r = np.mod(e, p)
        # circular mean of the residues gives the phase
        ang = r / p * 2 * np.pi
        c, s = np.cos(ang).mean(), np.sin(ang).mean()
        score = np.hypot(c, s) * (1 - 0.002 * p)  # mild bias to finer grids
        if score > best[0]:
            best = (score, p, (np.arctan2(s, c) % (2 * np.pi)) / (2 * np.pi) * p)
    return best[1], best[2]


def edges(a, axis):
    d = np.abs(np.diff(a, axis=axis)).sum(-1)
    strong = d > 90
    idx = np.where(strong)
    return idx[axis] + 1


def palette_rgb(cls):
    body, ink, hi = PALETTES[cls]
    to8 = lambda c: np.array([v * 255 / 31 for v in c])
    return np.stack([np.zeros(3), to8(body), to8(ink), to8(hi)])


def sample(sheet, cls):
    a = np.array(Image.open(sheet).convert("RGB")).astype(float)
    px, phx = pitch_phase(edges(a, 1))
    py, phy = pitch_phase(edges(a, 0))
    p = (px + py) / 2                      # square art pixels
    xs = np.arange(phx + p / 2, a.shape[1], p)
    ys = np.arange(phy + p / 2, a.shape[0], p)
    pal = palette_rgb(cls)
    grid = np.zeros((len(ys), len(xs)), int)
    q = max(1, int(p * 0.2))
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            yi, xi = int(y), int(x)
            blk = a[max(yi - q, 0):yi + q + 1, max(xi - q, 0):xi + q + 1]
            c = np.median(blk.reshape(-1, 3), 0)
            if c.max() < 40:               # background / faint glow
                continue
            grid[j, i] = int(np.argmin(((pal - c) ** 2).sum(1)))
    # Drop outline/glow cells that touch no body or highlight cell.
    solid = (grid == 1) | (grid == 3)
    pad = np.pad(solid, 1)
    near = np.zeros_like(solid)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            near |= pad[1 + dy:1 + dy + solid.shape[0], 1 + dx:1 + dx + solid.shape[1]]
    grid[(grid == 2) & ~near] = 0
    return grid, p


def frames(grid, n):
    """Split the sheet into n equal-width columns (the prompt asks for n
    equal squares in one row) and crop each to its largest connected body,
    so stray specks and glow fragments are dropped."""
    from collections import deque
    out = []
    w = grid.shape[1]
    for k in range(n):
        f = grid[:, int(k * w / n):int((k + 1) * w / n)].copy()
        seen = np.zeros(f.shape, bool)
        best = []
        for y0, x0 in zip(*np.where(f > 0)):
            if seen[y0, x0]:
                continue
            comp, q = [], deque([(y0, x0)])
            seen[y0, x0] = True
            while q:
                y, x = q.popleft()
                comp.append((y, x))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < f.shape[0] and 0 <= xx < f.shape[1] \
                                and f[yy, xx] > 0 and not seen[yy, xx]:
                            seen[yy, xx] = True
                            q.append((yy, xx))
            if len(comp) > len(best):
                best = comp
        if not best:
            sys.exit(f"frame {k} is empty")
        keep = np.zeros(f.shape, bool)
        for y, x in best:
            keep[y, x] = True
        f[~keep] = 0
        ys, xs = np.where(keep)
        out.append(f[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    return out


def shrink(f):
    """Resample a frame larger than 16 art pixels to fit (nearest centre),
    then drop outline cells that no longer touch a solid cell."""
    h, w = f.shape
    k = max(h, w) / 16
    H, W = min(16, round(h / k)), min(16, round(w / k))
    g = np.array([[f[min(h - 1, int((y + 0.5) * h / H)), min(w - 1, int((x + 0.5) * w / W))]
                   for x in range(W)] for y in range(H)])
    solid = (g == 1) | (g == 3)
    pad = np.pad(solid, 1)
    near4 = pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
    g[(g == 2) & ~near4] = 0
    return g


def fit16(f):
    ys = np.where((f > 0).any(1))[0]
    f = f[ys[0]:ys[-1] + 1]
    h, w = f.shape
    if h > 16 or w > 16:
        f = shrink(f)
        h, w = f.shape
    out = np.zeros((16, 16), int)
    # centre on the feet (bottom quarter), clamp inside the cell
    feet = np.where((f[-max(1, h // 4):] > 0).any(0))[0]
    cx = (feet[0] + feet[-1] + 1) / 2
    x0 = int(round(8 - cx))
    x0 = min(max(x0, 0), 16 - w)
    out[16 - h:, x0:x0 + w] = f
    # Like the native art, every solid cell's open side gets an outline.
    solid = (out == 1) | (out == 3)
    pad = np.pad(solid, 1)
    near4 = pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
    out[(out == 0) & near4] = 2
    return out


def to_rows(g):
    return ["".join("." if v == 0 else str(v) for v in row) for row in g]


def preview(grids, cls, path, scale=8):
    pal = palette_rgb(cls).astype(int)
    im = Image.new("RGB", (len(grids) * 18 * scale, 18 * scale), (150, 150, 160))
    for k, g in enumerate(grids):
        for y in range(16):
            for x in range(16):
                if g[y][x] != ".":
                    c = tuple(pal[int(g[y][x])])
                    for yy in range(scale):
                        for xx in range(scale):
                            im.putpixel(((k * 18 + 1 + x) * scale + xx, (1 + y) * scale + yy), c)
    im.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("cls", choices=sorted(PALETTES))
    ap.add_argument("names", nargs="+")
    ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--png")
    a = ap.parse_args()
    grid, p = sample(a.sheet, a.cls)
    fs = frames(grid, len(a.names) + a.skip)[a.skip:]
    rows = [to_rows(fit16(f)) for f in fs]
    print(f"// pitch {p:.2f}px", file=sys.stderr)
    for name, r in zip(a.names, rows):
        print(name)
        print("\n".join(r))
    if a.png:
        preview(rows, a.cls, a.png)


if __name__ == "__main__":
    main()


def walk_beats(rows):
    """Two stride beats from an idle view, the way the native walk frames
    trade the lead: one foot lifts (rows 12-15 of that leg become the leg's
    top row, then its foot row, then air). Beat A lifts the left foot, B the
    right; the split column is midway between the two feet on row 15."""
    g = [list(r) for r in rows]
    feet = [x for x, ch in enumerate(g[15]) if ch in "13"]
    if not feet:
        feet = [x for x, ch in enumerate(g[14]) if ch in "13"]
    gaps = [(feet[i + 1] - feet[i], i) for i in range(len(feet) - 1)]
    if gaps and max(gaps)[0] > 1:
        i = max(gaps)[1]
        split = (feet[i] + feet[i + 1] + 1) // 2
    else:
        split = 8
    beats = []
    for side in ("left", "right"):
        b = [r[:] for r in g]
        cols = range(0, split) if side == "left" else range(split, 16)
        for x in cols:
            col = [g[y][x] for y in range(12, 16)]
            b[12][x], b[13][x], b[14][x], b[15][x] = col[0], col[3], ".", "."
        beats.append(["".join(r) for r in b])
    return beats


def rs_block(name, rows):
    lines = [f'"{r}"' for r in rows]
    out = [f"pub const {name}: [&str; 16] = ["]
    for k in range(0, 16, 4):
        out.append("    " + ", ".join(lines[k:k + 4]) + ",")
    out.append("];")
    return "\n".join(out)


def side_beats(rows):
    """Profile gait from an idle side view: beat A spreads the legs (rows
    14-15 behind the body's centre step back a column, those ahead step
    forward), beat B is the passing pose with the legs drawn up one row."""
    g = [list(r) for r in rows]
    solid = [x for y in (14, 15) for x, ch in enumerate(g[y]) if ch != "."]
    c = (min(solid) + max(solid) + 1) / 2 if solid else 8
    a = [r[:] for r in g]
    for y in (14, 15):
        row = ["."] * 16
        for x, ch in enumerate(g[y]):
            if ch == ".":
                continue
            nx = x - 1 if x < c else x + 1
            if 0 <= nx < 16:
                row[nx] = ch
        a[y] = row
    b = [r[:] for r in g]
    b[12], b[13], b[14] = g[12], g[14], g[15]
    b[15] = ["."] * 16
    # re-trace outline on the changed rows
    out = []
    for grid in (a, b):
        for y in range(12, 16):
            for x in range(16):
                if grid[y][x] == "." and any(
                        0 <= y + dy < 16 and 0 <= x + dx < 16 and grid[y + dy][x + dx] in "13"
                        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                    grid[y][x] = "2"
        out.append(["".join(r) for r in grid])
    return out
