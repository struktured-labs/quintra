"""#1300 step 6: quantize a pre-fight scene render to the vignette budget (gen_vignettes.py):
a 112x96 picture (14x12 tiles), 6 BG palettes of 4 colours (one per tile), <= 128 unique tiles
after flip-dedup. Adapted from lane 3's step-2 composition quantizer (gbc_compose.py).

Original docstring:
Quantize a whole-beast composition render to the #1300 step-0 GBC budget.

The sanctum is 248x248 px (31x31 BG tiles). Budget (spec 2026-12-15-hexa-dragmar-epic.md §5/§8):
  - 5 BG art palettes of 4 colours each, one palette per 8x8 tile;
  - walkable floor from at most 2 floor patterns (the game's own floor, palette 0, not art);
  - unique art tiles after flip-dedup <= TILE_BUDGET (128 here: 52 of the 180 stay free for the
    limbs' wind-up/strike poses and the tail frames that step 3 adds).

quantize(path) -> dict with the GBC-legal image, counts and losses. No network, no keys.
"""
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 112, 96
T = 8
NTX, NTY = W // T, H // T
NT = NTX
ART_PALETTES = 6
TILE_BUDGET = 128
FLOOR_RGB = [(0x1A, 0x1A, 0x35), (0x24, 0x24, 0x48)]   # the sanctum's dark floor (two shades)


def load_square(path):
    """The render, centre-cropped square, sampled (nearest, block centres) to 248x248 and
    snapped to the CGB's 15-bit colour. No blended in-between colours, and no global colour
    cut: a head drawn in a few hundred pixels keeps its hue (a median cut gave the floor's
    navy shades the slots and erased the heads)."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    ch = min(h, w * H // W)          # centre crop to the picture's 7:6
    cw = ch * W // H
    im = im.crop(((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch))
    return gbc5(np.asarray(im.resize((W, H), Image.NEAREST), dtype=np.float32)).astype(np.float32)


def tiles_of(a):
    """(31*31, 8, 8, 3) tiles, row-major."""
    return a.reshape(NTY, T, NTX, T, 3).transpose(0, 2, 1, 3, 4).reshape(NTX * NTY, T, T, 3)


def from_tiles(t):
    return t.reshape(NTY, NTX, T, T, 3).transpose(0, 2, 1, 3, 4).reshape(H, W, 3)


def floor_mask(tl, thresh=34.0, frac=0.85):
    """Tiles that are floor: >= frac of pixels within thresh of the floor's mode colour.
    The floor's colour is learned from the border tiles' darkest common colour."""
    flat = tl.reshape(len(tl), -1, 3)
    border = [i for i in range(len(tl)) if i // NT in (0, NT - 1) or i % NT in (0, NT - 1)]
    px = flat[border].reshape(-1, 3)
    q = (px // 16).astype(int)
    keys, counts = np.unique(q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2], return_counts=True)
    mode = keys[np.argmax(counts)]
    sel = (q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]) == mode
    floor_c = px[sel].mean(0)
    d = np.linalg.norm(flat - floor_c, axis=2)
    return (d < thresh).mean(1) >= frac, floor_c


def kmeans(x, k, iters=20, seed=0):
    rng = np.random.default_rng(seed)
    if len(x) <= k:
        c = np.vstack([x, np.repeat(x[:1], k - len(x), 0)]) if len(x) else np.zeros((k, x.shape[1]))
        return c
    # k-means++ init
    c = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        d = np.min(((x[:, None] - np.array(c)[None]) ** 2).sum(2), 1)
        c.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0 else x[rng.integers(len(x))])
    c = np.array(c)
    for _ in range(iters):
        lab = ((x[:, None] - c[None]) ** 2).sum(2).argmin(1)
        for j in range(k):
            if (lab == j).any():
                c[j] = x[lab == j].mean(0)
    return c


def gbc5(c):
    """Snap to the CGB's 15-bit colour (5 bits a channel)."""
    return np.round(np.clip(c, 0, 255) / 255 * 31) * 255 / 31


def _hue_feat(flat):
    """Per tile: the chroma-weighted mean hue (as a 2-vector) of its most colourful pixels,
    plus mean brightness. Clusters tiles by WHAT COLOUR they are, not how bright."""
    mx, mn = flat.max(2), flat.min(2)
    chroma = mx - mn
    r, g, b = flat[..., 0], flat[..., 1], flat[..., 2]
    hue = np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)
    wgt = chroma ** 2 + 1e-3
    hx = (np.cos(hue) * wgt).sum(1) / wgt.sum(1)
    hy = (np.sin(hue) * wgt).sum(1) / wgt.sum(1)
    sat = chroma.mean(1) / 255
    return np.stack([hx * (0.3 + sat) * 120, hy * (0.3 + sat) * 120, mx.mean(1) * 0.3], 1)


def _fit4(px):
    """4 colours for a pixel set, weighting each DISTINCT colour by sqrt(its count) so rare
    saturated colours (eyes, a head's fur) keep a slot against a sea of body pixels."""
    cols, cnt = np.unique(px.astype(np.int32), axis=0, return_counts=True)
    if len(cols) <= 4:
        return gbc5(np.vstack([cols, np.repeat(cols[:1], 4 - len(cols), 0)]).astype(float))
    w = np.sqrt(cnt)
    best, be = None, None
    for seed in range(3):
        c = kmeans(cols.astype(float), 4, seed=seed)
        for _ in range(15):
            lab = ((cols[:, None] - c[None]) ** 2).sum(2).argmin(1)
            for j in range(4):
                m = lab == j
                if m.any():
                    c[j] = (cols[m] * w[m, None]).sum(0) / w[m].sum()
        e = (((cols[:, None] - c[None]) ** 2).sum(2).min(1) * cnt).sum()
        if be is None or e < be:
            best, be = c, e
    return gbc5(best)


def tile_palettes(tl, art, rounds=8, restarts=4):
    """Fit ART_PALETTES 4-colour palettes and assign one to each art tile: init by hue
    clusters, then Lloyd (refit palettes, reassign tiles by mapping error); best of restarts."""
    idx = np.where(art)[0]
    flat = tl[idx].reshape(len(idx), -1, 3)
    feat = _hue_feat(flat)
    best = None
    for rs in range(restarts):
        # farthest-point seeds on the hue features: a colour family with only a few tiles
        # (one head) still gets a seed; restarts vary the first seed
        order = np.argsort(-np.linalg.norm(feat[:, :2], axis=1))
        seeds = [feat[order[rs % max(1, len(order))]]]
        for _ in range(1, ART_PALETTES):
            d = np.min(((feat[:, None] - np.array(seeds)[None]) ** 2).sum(2), 1)
            seeds.append(feat[int(d.argmax())])
        lab = ((feat[:, None] - np.array(seeds)[None]) ** 2).sum(2).argmin(1)
        pals = np.zeros((ART_PALETTES, 4, 3))
        for _ in range(rounds):
            for p in range(ART_PALETTES):
                px = flat[lab == p].reshape(-1, 3)
                pals[p] = _fit4(px if len(px) else flat.reshape(-1, 3))
            err = np.zeros((len(idx), ART_PALETTES))
            for p in range(ART_PALETTES):
                err[:, p] = np.sqrt(((flat[:, :, None] - pals[p][None, None]) ** 2).sum(3).min(2)).sum(1)
            lab = err.argmin(1)
        tot = err[np.arange(len(idx)), lab].sum()
        if best is None or tot < best[0]:
            best = (tot, lab.copy(), pals.copy())
    return idx, best[1], best[2]


def index_tiles(tl, idx, lab, pals):
    """Each art tile as (palette, 8x8 colour indices)."""
    flat = tl[idx]
    out = np.zeros((len(idx), T, T), dtype=np.int8)
    for k in range(len(idx)):
        p = pals[lab[k]]
        out[k] = ((flat[k][:, :, None] - p[None, None]) ** 2).sum(3).argmin(2)
    return out


def canon(ix):
    """The flip-invariant key of an index tile (smallest of the 4 flips)."""
    forms = [ix, ix[:, ::-1], ix[::-1, :], ix[::-1, ::-1]]
    return min(f.tobytes() for f in forms)


def merge_to_budget(ix, lab, pals, budget):
    """Agglomerative: repeatedly make the cheapest merge (mean per-pixel RGB error, best of 4
    flips, times the tiles it changes) until <= budget unique tiles. One-off detail (faces)
    survives; repeated texture absorbs the cuts. Returns remapped tiles, raw/final unique
    counts and the mean per-pixel RGB error the merges added over all art tiles."""
    keys = [(int(lab[k]), canon(ix[k])) for k in range(len(ix))]
    groups = {}
    for k, key in enumerate(keys):
        groups.setdefault(key, []).append(k)
    order = list(groups)
    raw = len(order)
    n = raw
    members = [groups[q] for q in order]
    rgb = np.array([pals[q[0]][ix[groups[q][0]]] for q in order], dtype=np.float32)   # n,8,8,3
    flips = np.stack([rgb, rgb[:, :, ::-1], rgb[:, ::-1, :], rgb[:, ::-1, ::-1]], 1)   # n,4,8,8,3
    # D[i, j, f]: mean pixel distance from tile i to flip f of tile j
    D = np.full((n, n), np.inf, dtype=np.float32)
    F = np.zeros((n, n), dtype=np.int8)
    for i in range(n):
        d = np.sqrt(((flips - rgb[i][None, None]) ** 2).sum(-1)).mean((2, 3))         # n,4
        D[i] = d.min(1)
        F[i] = d.argmin(1)
        D[i, i] = np.inf
    cnt = np.array([len(m) for m in members], dtype=np.float32)
    pal_share = np.bincount(lab, minlength=len(pals)).astype(np.float32)
    rare = np.array([np.clip(len(lab) / (len(pals) * max(1.0, pal_share[q[0]])), 1.0, 4.0)
                     for q in order], dtype=np.float32)
    alive = np.ones(n, bool)
    added = 0.0
    live = n
    while live > budget:
        cost = D * (cnt * rare)[:, None]   # moving i's members onto j; rare palettes cost more
        cost[~alive] = np.inf
        cost[:, ~alive] = np.inf
        i, j = np.unravel_index(np.argmin(cost), cost.shape)
        added += float(D[i, j]) * cnt[i]
        src = flips[j, F[i, j]]
        pal_j = order[j][0]
        pal = pals[pal_j]
        idx_tile = ((src[:, :, None] - pal[None, None]) ** 2).sum(3).argmin(2)
        for m in members[i]:
            ix[m] = idx_tile
            lab[m] = pal_j
        members[j] = members[j] + members[i]
        cnt[j] += cnt[i]
        alive[i] = False
        live -= 1
    return ix, lab, raw, int(alive.sum()), float(added / max(1, len(ix)))


def quantize(path, budget=TILE_BUDGET, floor_tile=None):
    a = load_square(path)
    tl = tiles_of(a)
    is_floor = np.zeros(len(tl), bool)      # a scene is all art
    floor_c = np.zeros(3)
    art = ~is_floor
    idx, lab, pals = tile_palettes(tl, art)
    ix = index_tiles(tl, idx, lab, pals)
    pal_err = float(np.mean([np.sqrt(((tl[idx[k]] - pals[lab[k]][ix[k]]) ** 2).sum(2)).mean()
                             for k in range(len(idx))])) if len(idx) else 0.0
    ix, lab, raw, final, merge_err = merge_to_budget(ix, lab, pals, budget)
    out = np.zeros_like(tl)
    # floor: the game's two-shade floor pattern (or a checker of the learned floor colour)
    if floor_tile is None:
        ft = np.zeros((T, T, 3))
        ft[:] = FLOOR_RGB[0]
        ft[3, 3] = ft[3, 4] = ft[4, 3] = ft[4, 4] = FLOOR_RGB[1]
    else:
        ft = floor_tile
    out[is_floor] = ft
    for k, t in enumerate(idx):
        out[t] = pals[lab[k]][ix[k]]
    img = Image.fromarray(from_tiles(out).astype(np.uint8))
    return {
        "image": img,
        "floor_tiles": int(is_floor.sum()),
        "art_tiles": int(art.sum()),
        "raw_unique": raw,
        "unique": final,
        "palette_err": round(pal_err, 2),
        "merge_err": round(merge_err, 2),
        "palettes": [[f"#{int(c[0]):02x}{int(c[1]):02x}{int(c[2]):02x}" for c in p] for p in pals],
        "floor_rgb": [int(v) for v in floor_c],
    }


def with_hero(img, hero_png, at=(116, 200)):
    """Paste a 16x16 hero sprite (RGBA) at its true scale, for size reference."""
    out = img.copy()
    hero = Image.open(hero_png).convert("RGBA")
    out.paste(hero, at, hero)
    return out


if __name__ == "__main__":
    import json
    import sys
    r = quantize(sys.argv[1])
    r["image"].resize((W * 3, H * 3), Image.NEAREST).save(sys.argv[2])
    print(json.dumps({k: v for k, v in r.items() if k != "image"}))
