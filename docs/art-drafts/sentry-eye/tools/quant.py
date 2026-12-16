"""Quantize a Glare Sentry render into the game's tiles (#1377).

The render is sampled to a 16x16 sprite on its own bounding box, then split:
  body quarter  8x8, BG floor palette: 0 darkest outline, 1 stone, 2 floor (outside the
                dome), 3 the light rim. The four quadrants are folded into one quarter by
                majority vote (the game draws the 2x2 from one quarter with X/Y flips), and
                the middle 8x8 (the eye) is left dark: the eye OBJ covers it.
  eye           8x8 OBJ, the white of the eye with the pupil filled in as white
                (OBJ colours: 0 clear, 1 sclera, 2 outline, 3 shine).
  pupil         8x8 OBJ, the render's pupil (2) with its shine (3), centred.

  quant.py RENDER... -> quant/<stem>.json + quant/<stem>.png (preview at 1x/6x on the floor)
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "quant"
# Ember Depths' live palettes (refs/vram_s2.png probe) for previews only.
FLOOR = [(24, 8, 8), (65, 24, 16), (90, 49, 24), (123, 82, 49)]
CALM = [None, (230, 230, 213), (106, 106, 123), (246, 164, 148)]
HOT = [None, (255, 98, 98), (131, 32, 32), (255, 213, 49)]


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def sample16(path):
    a = np.asarray(Image.open(path).convert("RGB"), float)
    bg = np.median(np.concatenate([a[:8, :8].reshape(-1, 3), a[-8:, -8:].reshape(-1, 3)]), 0)
    # art = clearly away from the background and not the dim glow halo
    m = (np.linalg.norm(a - bg, axis=2) > 60) & (a.max(-1) > 70)
    ys, xs = np.where(m)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    side = max(y1 - y0, x1 - x0)
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    step = side / 16
    out = np.zeros((16, 16, 3))
    art = np.zeros((16, 16), bool)
    for j in range(16):
        for i in range(16):
            y = int(cy - side / 2 + (j + 0.5) * step)
            x = int(cx - side / 2 + (i + 0.5) * step)
            r = max(1, int(step / 4))
            patch = a[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].reshape(-1, 3)
            c = np.median(patch, 0)
            out[j, i] = c
            art[j, i] = np.linalg.norm(c - bg) > 60 and c.max() > 70
    return out, art


def kmeans1d(v, k=3, it=30):
    c = np.percentile(v, np.linspace(10, 90, k))
    for _ in range(it):
        a = np.abs(v[:, None] - c[None]).argmin(1)
        c = np.array([v[a == n].mean() if (a == n).any() else c[n] for n in range(k)])
    return np.sort(c)


def eye_box(path):
    """Bounding box (full-res) of the largest near-white blob in the middle of the art: the
    sclera (the pupil's little shine is a separate, smaller blob)."""
    from collections import deque
    a = np.asarray(Image.open(path).convert("RGB"), float)
    L = a @ [0.299, 0.587, 0.114]
    white = (L > 232) & (a.max(-1) - a.min(-1) < 30)
    h, w = white.shape
    seen = np.zeros_like(white)
    best = None
    for sy in range(int(h * 0.3), int(h * 0.7), 4):
        for sx in range(int(w * 0.3), int(w * 0.7), 4):
            if not white[sy, sx] or seen[sy, sx]:
                continue
            q = deque([(sy, sx)])
            seen[sy, sx] = True
            pts = []
            while q:
                y, x = q.popleft()
                pts.append((y, x))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and white[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
            if best is None or len(pts) > len(best):
                best = pts
    ys = np.array([p[0] for p in best]); xs = np.array([p[1] for p in best])
    return a, ys.min(), ys.max() + 1, xs.min(), xs.max() + 1


def fill_holes(mask):
    """mask with its enclosed holes filled (flood the outside from the border)."""
    from collections import deque
    h, w = mask.shape
    out = np.zeros_like(mask)
    q = deque()
    for y in range(h):
        for x in (0, w - 1):
            if not mask[y, x] and not out[y, x]:
                out[y, x] = True; q.append((y, x))
    for x in range(w):
        for y in (0, h - 1):
            if not mask[y, x] and not out[y, x]:
                out[y, x] = True; q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not mask[ny, nx] and not out[ny, nx]:
                out[ny, nx] = True; q.append((ny, nx))
    return ~out


def coverage(mask, cy, cx, step, n):
    """n x n grid of cell coverage fractions of mask, centred on (cy, cx)."""
    g = np.zeros((n, n))
    for j in range(n):
        for i in range(n):
            y0 = int(cy + (j - n / 2) * step); y1 = int(cy + (j + 1 - n / 2) * step)
            x0 = int(cx + (i - n / 2) * step); x1 = int(cx + (i + 1 - n / 2) * step)
            cell = mask[max(0, y0):max(0, y1), max(0, x0):max(0, x1)]
            g[j, i] = cell.mean() if cell.size else 0.0
    return g


def eye_from_box(path):
    """eye (sclera 1, outline 2) and pupil (2, shine 3) 8x8 tiles, sampled by coverage of the
    render's own round sclera and pupil masks: the sclera fills the middle 6x6, its outline is
    the ring of cells around it."""
    a, y0, y1, x0, x1 = eye_box(path)
    L = a @ [0.299, 0.587, 0.114]
    white = (L > 232) & (a.max(-1) - a.min(-1) < 30)
    sub = white[y0:y1, x0:x1]
    sclera = np.zeros_like(white)
    sclera[y0:y1, x0:x1] = fill_holes(sub)
    side = max(y1 - y0, x1 - x0)
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    step = side / 6.0
    cov = coverage(sclera, cy, cx, step, 8)
    eye = np.where(cov > 0.5, 1, 0)
    ring = np.zeros_like(eye)
    for j in range(8):
        for i in range(8):
            if eye[j, i]:
                continue
            if any(0 <= j + dj < 8 and 0 <= i + di < 8 and eye[j + dj, i + di]
                   for dj, di in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                ring[j, i] = 2
    eye = eye + ring
    # the pupil: the dark mass inside the sclera; its shine: white inside the pupil's disc
    inside = sclera & ~white
    pmask = inside & (L < 110)
    shine_m = np.zeros_like(white)
    ys, xs = np.where(pmask)
    pup = np.zeros((8, 8), int)
    if len(ys):
        pcy, pcx = (ys.min() + ys.max() + 1) / 2, (xs.min() + xs.max() + 1) / 2
        disc = fill_holes(pmask[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
        full = np.zeros_like(white)
        full[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = disc
        shine_m = full & white
        pc = coverage(full, pcy, pcx, step, 8)
        sc = coverage(shine_m, pcy, pcx, step, 8)
        pup = np.where(pc > 0.5, 2, 0)
        pup = np.where((pup == 2) & (sc > 0.25), 3, pup)
        # the cone dot: the eye itself at half size, white with its outline ring, so the sight
        # line reads as the eye's own glints and stays visible on dark floors
        dc = coverage(sclera, cy, cx, step * 2, 8)
        dot = np.where(dc > 0.4, 1, 0)
        dring = np.zeros_like(dot)
        for j in range(8):
            for i in range(8):
                if not dot[j, i] and any(0 <= j + dj < 8 and 0 <= i + di < 8 and dot[j + dj, i + di]
                                         for dj, di in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                    dring[j, i] = 2
        dot = dot + dring
    else:
        dot = np.zeros((8, 8), int)
    return eye, pup, dot


def classify(px, art):
    """Per pixel of the 16x16: 'bg', 'outline', 'stone', 'rim' (the eye middle is the OBJ's).
    The render's outline is as dark as its background, so the silhouette is the filled bright
    region grown by one pixel, and that grown ring is the outline."""
    L = px @ [0.299, 0.587, 0.114]
    filled = fill_holes(art)
    grown = filled.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        grown |= np.roll(np.roll(filled, dy, 0), dx, 1)
    lab = np.full((16, 16), "bg", object)
    ring = art.copy()
    ring[4:12, 4:12] = False
    c = kmeans1d(L[ring], 2)
    for j in range(16):
        for i in range(16):
            if not grown[j, i]:
                continue
            if not art[j, i]:
                lab[j, i] = "outline"
            else:
                lab[j, i] = ("stone", "rim")[int(np.abs(L[j, i] - c).argmin())]
    return lab


BODY = {"bg": 2, "outline": 0, "stone": 1, "rim": 3}


def fold_quarter(lab):
    q = np.zeros((8, 8), int)
    for j in range(8):
        for i in range(8):
            votes = [BODY[lab[j, i]], BODY[lab[j, 15 - i]], BODY[lab[15 - j, i]], BODY[lab[15 - j, 15 - i]]]
            vals, counts = np.unique(votes, return_counts=True)
            best = vals[counts == counts.max()]
            # ties go to the darker index (crisper outline)
            q[j, i] = int(best.min())
    # the eye hole: the quarter's inner 4x4 corner sits under the eye OBJ
    for j in range(4, 8):
        for i in range(4, 8):
            q[j, i] = 0
    return q


def eye_tiles(lab):
    eye = np.zeros((8, 8), int)
    pupil = np.zeros((8, 8), int)
    for j in range(8):
        for i in range(8):
            l = lab[j + 4, i + 4]
            if l in ("white", "pupil", "shine"):
                eye[j, i] = 1
            elif l == "outline":
                eye[j, i] = 2
    # pupil: the pupil/shine pixels, re-centred in the tile
    pts = [(j, i, lab[j, i]) for j in range(16) for i in range(16) if lab[j, i] in ("pupil", "shine")]
    if pts:
        cy = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
        cx = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
        for j, i, l in pts:
            y, x = int(round(j - cy + 3.5)), int(round(i - cx + 3.5))
            if 0 <= y < 8 and 0 <= x < 8:
                pupil[y, x] = 3 if l == "shine" else 2
    return eye, pupil


def preview(q, eye, pupil, scale=6):
    """The 2x2 body from flips, the eye and pupil on top, on a floor patch: calm and hot."""
    def body():
        im = np.zeros((16, 16, 3), np.uint8)
        for j in range(16):
            for i in range(16):
                qj = j if j < 8 else 15 - j
                qi = i if i < 8 else 15 - i
                im[j, i] = FLOOR[q[qj, qi]]
        return im
    outs = []
    for pal, dx in ((CALM, 0), (HOT, 0), (CALM, 2)):
        im = body()
        for tile, ox in ((eye, 0), (pupil, dx)):
            for j in range(8):
                for i in range(8):
                    if tile[j, i] and 0 <= i + 4 + ox < 16:
                        im[j + 4, i + 4 + ox] = pal[tile[j, i]]
        # floor ring around it
        big = np.zeros((24, 24, 3), np.uint8)
        big[:] = FLOOR[2]
        big[4:20, 4:20] = im
        outs.append(big)
    strip = np.concatenate(outs, 1)
    im = Image.fromarray(strip)
    return im, im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def main():
    OUT.mkdir(exist_ok=True)
    for p in sys.argv[1:]:
        p = Path(p)
        px, art = sample16(p)
        lab = classify(px, art)
        q = fold_quarter(lab)
        eye, pupil, dot = eye_from_box(p)
        data = {"source": p.name, "body_quarter": q.tolist(), "eye": eye.tolist(), "pupil": pupil.tolist(),
                "dot": dot.tolist()}
        (OUT / f"{p.stem}.json").write_text(json.dumps(data))
        one, big = preview(q, eye, pupil)
        sheet = Image.new("RGB", (big.width, big.height + one.height + 6), (20, 20, 30))
        sheet.paste(big, (0, 0))
        sheet.paste(one, (0, big.height + 6))
        sheet.save(OUT / f"{p.stem}.png")
        print(p.stem, "pupil px", int((pupil > 0).sum()), "eye px", int((eye > 0).sum()))


if __name__ == "__main__":
    main()
