"""#1300 step 2b: quantize E/F renders to the spec's art budget with a PALETTE PLAN.

Same budget as step 2 (gbc_compose.py): 248x248, one palette per 8x8 tile, 4 colours a
palette, <= 128 unique tiles after flips, plus the game's floor. Five art palettes are the
spec's BG 1, 2, 3, 5 and 6 (§3). Step 2 fitted the five freely; the violet body took
three of them and the crow and fish became purple blobs. Here each palette is a FAMILY:

  BG 5  body      the violet scales (F: dimmed when SAFE, behind sprites)
  BG 6  heart     the heart, the flame trim, the tail tip (F: a HAZARD coil borrows it)
  BG 1  orange    the wolf (amber fur, cream muzzle)
  BG 3  yellow    the wasp (lemon, black stripes), the crow's gold beak
  BG 2  cool      the lizard (green), the fish (sky blue/white), the crow's white mask

A tile may take only a palette whose family accepts its saturated colours; a tile with none
(the crow's grey crest and white mask) takes a head palette, and a tile with white in it
never takes BG 5, which F dims. Within that, the least mapping error. The tile
cut (step 2's agglomerative merge) charges merges on the head palettes 3x, so it lands on
the repeated scales rather than the faces. No network, no keys.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hexa-composition/tools"))
import gbc_compose as gc  # noqa: E402

FAMILIES = ["body", "heart", "orange", "yellow", "cool"]
BG = {"body": 5, "heart": 6, "orange": 1, "yellow": 3, "cool": 2}
HEADS = (2, 3, 4)
PINK_FROM = 325          # hue where the heart/flame family starts (step 2c sets 305)


def hue_class(px):
    """Per pixel: family index by HSV hue, or -1 for low chroma (neutral)."""
    mx, mn = px.max(-1), px.min(-1)
    c = mx - mn
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    h = (np.degrees(np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)) + 360) % 360
    out = np.full(px.shape[:-1], -1)
    sat = (c > 60) & (mx > 70)
    out[sat & ((h >= 255) & (h < PINK_FROM))] = 0              # violet body
    out[sat & ((h >= PINK_FROM) | (h < 22))] = 1               # red/pink: heart, flame
    out[sat & ((h >= 22) & (h < 43))] = 2                      # orange, amber
    out[sat & ((h >= 43) & (h < 72))] = 3                      # yellow, gold
    out[sat & ((h >= 72) & (h < 255))] = 4                     # green .. sky blue
    return out


def plan_palettes(tl, art, rounds=6):
    idx = np.where(art)[0]
    flat = tl[idx].reshape(len(idx), -1, 3)
    cls = hue_class(flat)
    counts = np.stack([(cls == f).sum(1) for f in range(5)], 1)          # n,5
    allowed = counts >= 1
    whites = ((flat.min(-1) > 175).sum(1) >= 4)
    nosat = counts.sum(1) == 0
    allowed[np.ix_(nosat, list(HEADS))] = True      # grey/white/black (the crow's crest and
                                                    # mask) take a head palette, never the
                                                    # body's (dimmed in F) or the heart's
    # a tile mixing a head's colour with body violet goes to the head: faces beat scales
    lab = np.where(counts.sum(1) > 0, np.argmax(counts * np.array([1, 2, 3, 3, 3]), 1), 4)
    pals = np.zeros((5, 4, 3))
    for _ in range(rounds):
        for p in range(5):
            px = flat[lab == p].reshape(-1, 3)
            pals[p] = gc._fit4(px if len(px) else flat.reshape(-1, 3))
        err = np.stack([np.sqrt(((flat[:, :, None] - pals[p][None, None]) ** 2).sum(3).min(2)).sum(1)
                        for p in range(5)], 1)
        err[~allowed] = np.inf
        # keep the head families: a tile with a head's colour never falls back to body
        head = counts[:, list(HEADS)].sum(1) >= 3
        err[head, 0] = np.inf
        # white faces (the crow's mask, the fish's belly) never sit on BG 5: F dims BG 5
        err[whites, 0] = np.inf
        lab = err.argmin(1)
    # luminance order inside each palette: index 0 darkest .. 3 lightest, so a palette swap
    # (F's safe/hazard) maps shade to shade as a CGB palette write would
    for p in range(5):
        pals[p] = pals[p][np.argsort(pals[p] @ np.array([0.3, 0.59, 0.11]))]
    return idx, lab, pals


def merge_to_budget(ix, lab, pals, budget, head_weight=3.0, weighted=None):
    """gbc_compose.merge_to_budget with one change: merging a tile on a head palette costs
    head_weight times more (and its own rarity weight), so faces outlive scales."""
    keys = [(int(lab[k]), gc.canon(ix[k])) for k in range(len(ix))]
    groups = {}
    for k, key in enumerate(keys):
        groups.setdefault(key, []).append(k)
    order = list(groups)
    raw = n = len(order)
    members = [groups[q] for q in order]
    rgb = np.array([pals[q[0]][ix[groups[q][0]]] for q in order], dtype=np.float32)
    flips = np.stack([rgb, rgb[:, :, ::-1], rgb[:, ::-1, :], rgb[:, ::-1, ::-1]], 1)
    D = np.full((n, n), np.inf, dtype=np.float32)
    F = np.zeros((n, n), dtype=np.int8)
    for i in range(n):
        d = np.sqrt(((flips - rgb[i][None, None]) ** 2).sum(-1)).mean((2, 3))
        D[i] = d.min(1)
        F[i] = d.argmin(1)
        D[i, i] = np.inf
    cnt = np.array([len(m) for m in members], dtype=np.float32)
    keep = HEADS if weighted is None else weighted
    wgt = np.array([head_weight if q[0] in keep else 1.0 for q in order], dtype=np.float32)
    alive = np.ones(n, bool)
    added, live = 0.0, n
    while live > budget:
        cost = D * (cnt * wgt)[:, None]
        cost[~alive] = np.inf
        cost[:, ~alive] = np.inf
        i, j = np.unravel_index(np.argmin(cost), cost.shape)
        added += float(D[i, j]) * cnt[i]
        src = flips[j, F[i, j]]
        pal_j = order[j][0]
        idx_tile = ((src[:, :, None] - pals[pal_j][None, None]) ** 2).sum(3).argmin(2)
        for m in members[i]:
            ix[m] = idx_tile
            lab[m] = pal_j
        members[j] = members[j] + members[i]
        cnt[j] += cnt[i]
        wgt[j] = max(wgt[j], wgt[i])
        alive[i] = False
        live -= 1
    return ix, lab, raw, int(alive.sum()), float(added / max(1, len(ix)))


def quantize(path, budget=gc.TILE_BUDGET):
    a = gc.load_square(path)
    tl = gc.tiles_of(a)
    is_floor, floor_c = gc.floor_mask(tl)
    art = ~is_floor
    idx, lab, pals = plan_palettes(tl, art)
    ix = gc.index_tiles(tl, idx, lab, pals)
    ix, lab, raw, final, merge_err = merge_to_budget(ix, lab, pals, budget)
    return {"tl": tl, "is_floor": is_floor, "idx": idx, "lab": lab, "ix": ix, "pals": pals,
            "raw_unique": raw, "unique": final, "merge_err": round(merge_err, 2),
            "art_tiles": int(art.sum()), "floor_tiles": int(is_floor.sum())}


def floor_tile():
    ft = np.zeros((gc.T, gc.T, 3))
    ft[:] = gc.FLOOR_RGB[0]
    ft[3, 3] = ft[3, 4] = ft[4, 3] = ft[4, 4] = gc.FLOOR_RGB[1]
    return ft


def compose(q, pals=None, tile_pal=None):
    """The 248x248 image; pals/tile_pal override palettes (a palette write) or a tile's
    palette (an attribute write) without touching tile data."""
    pals = q["pals"] if pals is None else pals
    lab = q["lab"] if tile_pal is None else tile_pal
    out = np.zeros_like(q["tl"])
    out[q["is_floor"]] = floor_tile()
    for k, t in enumerate(q["idx"]):
        out[t] = pals[lab[k]][q["ix"][k]]
    return Image.fromarray(gc.from_tiles(out).astype(np.uint8))


def hex_pals(pals):
    return {f"BG{BG[FAMILIES[p]]} {FAMILIES[p]}": [f"#{int(c[0]):02x}{int(c[1]):02x}{int(c[2]):02x}"
                                                  for c in pals[p]] for p in range(5)}


if __name__ == "__main__":
    q = quantize(sys.argv[1])
    compose(q).resize((744, 744), Image.NEAREST).save(sys.argv[2])
    print(q["raw_unique"], "->", q["unique"], "err", q["merge_err"], np.bincount(q["lab"], minlength=5))
