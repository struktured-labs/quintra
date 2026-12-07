#!/usr/bin/env python3
"""Death pop-up skull: PNG -> CGB tiles/map/attrs/palettes C include.

Source art: assets/death/skull.png (gpt-image-2.6-sunburst, lane 14 design
mockup), any size. It is box-downscaled to 160x144, quantized per 8x8 tile
to <= 7 BG palettes of 4 RGB555 colours, near-duplicate tiles are merged to
<= MAX_TILES, and exact duplicates are folded including H/V flips.

Output: src/game/death_skull_art.inc (included by death_screen.c). Run by
hand after an art change: `uv run --with numpy --with pillow python
scripts/gen_death_skull.py`. The .inc is checked in.
"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets/death/skull.png"
OUT = ROOT / "src/game/death_skull_art.inc"
W, H = 160, 144
NPAL = 7
MAX_TILES = 240


def to555(c):
    return np.round(np.asarray(c, float) / 255 * 31).astype(int)


def kmeans(X, k, iters=12, seed=0):
    rng = np.random.default_rng(seed)
    if len(X) <= k:
        return np.vstack([X, np.repeat(X[:1], k - len(X), 0)]).astype(float)
    C = [X[rng.integers(len(X))]]
    for _ in range(k - 1):
        d = np.min(((X[:, None] - np.array(C)[None]) ** 2).sum(2), 1)
        C.append(X[rng.choice(len(X), p=d / d.sum())] if d.sum() > 0 else X[0])
    C = np.array(C, float)
    for _ in range(iters):
        lab = np.argmin(((X[:, None] - C[None]) ** 2).sum(2), 1)
        for j in range(k):
            if (lab == j).any():
                C[j] = X[lab == j].mean(0)
    return C


def load():
    im = Image.open(SRC).convert("RGB")
    w, h = im.size
    # Crop to the 10:9 screen aspect, anchored near the bottom so the
    # baked-in YOU FELL banner stays whole.
    th = int(round(w * H / W))
    if th <= h:
        top = max(0, h - th - h // 60)
        im = im.crop((0, top, w, top + th))
    return np.asarray(im.resize((W, H), Image.BOX), float)


def quantize(a):
    th, tw = H // 8, W // 8
    tiles = a.reshape(th, 8, tw, 8, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 64, 3)
    feats = np.concatenate([tiles.mean(1), tiles.std(1)], 1)
    lab = np.argmin(((feats[:, None] - kmeans(feats, NPAL)[None]) ** 2).sum(2), 1)
    pals = np.zeros((NPAL, 4, 3))
    for _ in range(8):
        for j in range(NPAL):
            px = tiles[lab == j].reshape(-1, 3)
            if len(px):
                sub = px[np.random.default_rng(j).choice(len(px), min(len(px), 4000), replace=False)]
                pals[j] = kmeans(sub, 4, seed=j)
        err = np.stack([((tiles[:, :, None] - pals[j][None, None]) ** 2).sum(3).min(2).sum(1)
                        for j in range(NPAL)], 1)
        lab = err.argmin(1)
    pals = np.array([[to555(c) for c in p] for p in pals])
    # Sort each palette dark -> light so colour 0 is the darkest.
    order = np.argsort(pals.sum(2), 1)
    pals = np.take_along_axis(pals, order[:, :, None], 1)
    pal_rgb = pals * 255 / 31
    idx = np.zeros((len(tiles), 64), int)
    for j in range(NPAL):
        m = lab == j
        if m.any():
            idx[m] = ((tiles[m][:, :, None] - pal_rgb[j][None, None]) ** 2).sum(3).argmin(2)
    return pals, lab, idx.reshape(-1, 8, 8)


def merge(lab, idx, pals):
    """Greedy merge of the most similar same-palette tiles to <= MAX_TILES."""
    keys = {}
    uid = np.zeros(len(idx), int)
    reps = []
    for i, t in enumerate(idx):
        k = (lab[i], t.tobytes())
        if k not in keys:
            keys[k] = len(reps)
            reps.append(i)
        uid[i] = keys[k]
    n = len(reps)
    if n <= MAX_TILES:
        return idx
    rgb = np.array([pals[lab[r]][idx[r]].reshape(-1) for r in reps], float)
    RL = lab[reps]
    D = ((rgb[:, None] - rgb[None]) ** 2).sum(2)
    D[RL[:, None] != RL[None]] = np.inf
    np.fill_diagonal(D, np.inf)
    parent = list(range(n))
    cnt = np.bincount(uid, minlength=n)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    iu = np.triu_indices(n, 1)
    alive = n
    for o in np.argsort(D[iu]):
        if alive <= MAX_TILES:
            break
        i, j = iu[0][o], iu[1][o]
        ri, rj = find(i), find(j)
        if ri == rj or not np.isfinite(D[i, j]):
            continue
        if cnt[ri] < cnt[rj]:
            ri, rj = rj, ri
        parent[rj] = ri
        cnt[ri] += cnt[rj]
        alive -= 1
    out = idx.copy()
    for i in range(len(idx)):
        out[i] = idx[reps[find(uid[i])]]
    return out


def encode(t):
    b = []
    for row in t:
        lo = hi = 0
        for x, v in enumerate(row):
            if v & 1:
                lo |= 0x80 >> x
            if v & 2:
                hi |= 0x80 >> x
        b += [int(lo), int(hi)]
    return b


def main():
    pals, lab, idx = quantize(load())
    idx = merge(lab, idx, pals)
    uniq = {}
    data = []
    tmap, attr = [], []
    for i, t in enumerate(idx):
        found = None
        for flip, v in ((0, t), (0x20, t[:, ::-1]), (0x40, t[::-1]), (0x60, t[::-1, ::-1])):
            k = v.tobytes()
            if k in uniq:
                found = (uniq[k], flip)
                break
        if found is None:
            uniq[t.tobytes()] = len(uniq)
            data += encode(t)
            found = (uniq[t.tobytes()], 0)
        tmap.append(found[0])
        attr.append(int(lab[i]) | found[1] | 0x08)   # VRAM bank 1
    n = len(uniq)
    assert n <= 255, n
    L = ["// AUTO-GENERATED by scripts/gen_death_skull.py from assets/death/skull.png.",
         "// DO NOT EDIT. Tiles load to BG VRAM bank 1 from index 0.",
         f"#define DS_SKULL_TILES {n}", ""]

    def arr(name, typ, vals, per=16):
        L.append(f"static const {typ} {name}[{len(vals)}] = {{")
        for i in range(0, len(vals), per):
            L.append("    " + ", ".join(vals[i:i + per]) + ",")
        L.append("};")
    arr("ds_skull_tile_data", "u8", [f"0x{v:02X}" for v in data])
    arr("ds_skull_map", "u8", [str(v) for v in tmap], 20)
    arr("ds_skull_attr", "u8", [f"0x{v:02X}" for v in attr], 20)
    pv = []
    for p in pals:
        for r, g, b in p:
            pv.append(f"BGR555({r}, {g}, {b})")
    arr("ds_skull_pal", "u16", pv, 4)
    OUT.write_text("\n".join(L) + "\n")
    print(f"wrote {OUT}: {n} tiles, {NPAL} palettes")


if __name__ == "__main__":
    main()
