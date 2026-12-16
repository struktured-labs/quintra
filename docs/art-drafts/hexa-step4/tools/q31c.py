"""#1300 step 4: F at 31x31 / 150 tiles with the CROW FIX (Carmelo, Dec 15 11:03 PM).

At 31x31 the crow's face lost to the merge: its lower face tiles took the body palette
(white became violet) and its upper face the cool palette. Here every crow-head tile (the
crow's box, tiles with pale-white or beak-yellow pixels) takes BG 3, the yellow family:
navy, rose, beak yellow and a pale pink-white, which holds the eye, the beak and the face in
one palette per tile. BG 3 is refitted with the crow in it, and crow tiles are weighted so
the tile cut lands on the repeated scales, never the face. Everything else is q2c as-is.
No network, no keys."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import q2c  # noqa: E402
eq, gc = q2c.eq, q2c.gc

OUT = Path(__file__).resolve().parents[2] / "hexa-step4"
RAW = Path(__file__).resolve().parents[1] / "run1/raw/c_r2_0.png"
q2c.W = q2c.H = 248
q2c.NX = q2c.NY = 31
CROW_ROWS, CROW_COLS = range(0, 6), range(12, 19)
YELLOW = 3
SAFE_BG5 = ["#181831", "#41315a", "#624a7b", "#836a94"]


def merge(ix, lab, pals, budget, weight):
    """eq.merge_to_budget with a per-tile weight (the crow's tiles cost far more to merge)."""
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
    wgt = np.array([max(weight[m] for m in members[k]) for k in range(n)], dtype=np.float32)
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


def quantize(budget, crow_fix=True, crow_weight=40.0):
    tl = q2c.tiles_of(q2c.load(str(RAW)))
    is_floor = q2c.floor_mask(tl)
    idx, lab, pals = eq.plan_palettes(tl, ~is_floor)
    pals[:, 0] = gc.gbc5(np.array(gc.FLOOR_RGB[0], float))
    pals[1] = q2c.heart_palette(tl, idx, lab, pals[1])
    weight = np.array([1.0] * len(idx))
    head_fams = (1, 2, 3, 4)
    weight[np.isin(lab, head_fams)] = 3.0
    crow = np.zeros(len(idx), bool)
    if crow_fix:
        flat = tl[idx].reshape(len(idx), -1, 3)
        pale = (flat.min(-1) > 175).sum(1) >= 3
        cls = eq.hue_class(flat)
        beak = (cls == YELLOW).sum(1) >= 3
        r, c = idx // q2c.NX, idx % q2c.NX
        crow = np.isin(r, list(CROW_ROWS)) & np.isin(c, list(CROW_COLS)) & (pale | beak)
        lab[crow] = YELLOW
        px = flat[lab == YELLOW].reshape(-1, 3)
        fit = gc._fit4(px)
        fit = fit[np.argsort(fit @ np.array([0.3, 0.59, 0.11]))]
        fit[0] = pals[YELLOW][0]                     # the shared navy stays colour 0
        pals[YELLOW] = fit
        weight[crow] = crow_weight
    ix = gc.index_tiles(tl, idx, lab, pals)
    ix, lab, raw, final, err = merge(ix, lab, pals, budget, weight)
    return {"tl": tl, "is_floor": is_floor, "idx": idx, "lab": lab, "ix": ix, "pals": pals,
            "raw_unique": raw, "unique": final, "merge_err": round(err, 2),
            "art_cells": int((~is_floor).sum()), "crow_tiles": int(crow.sum())}


def render(q):
    pals = q["pals"].copy()
    pals[0] = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in SAFE_BG5], float)
    return q2c.compose(q, pals=pals)


if __name__ == "__main__":
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    before = quantize(budget, crow_fix=False)
    after = quantize(budget, crow_fix=True)
    ib, ia = render(before), render(after)
    ia.save(OUT / f"f31c_b{budget}.png")
    ref = Image.open(Path(__file__).resolve().parents[1] / "final/c_r2_0_arena.png").convert("RGB")
    s, box = 6, (96, 0, 160, 56)
    rbox = (124, 0, 206, 72)     # the crow in the approved 320x288
    crops = [("approved", ref.crop(rbox).resize((64 * s, 56 * s), Image.NEAREST)),
             ("31x31 before", ib.crop(box).resize((64 * s, 56 * s), Image.NEAREST)),
             ("31x31 crow fix", ia.crop(box).resize((64 * s, 56 * s), Image.NEAREST))]
    sheet = Image.new("RGB", (3 * (64 * s + 20) + 20, 56 * s + 40), (24, 24, 49))
    d = ImageDraw.Draw(sheet)
    for k, (t, p) in enumerate(crops):
        x = 20 + k * (64 * s + 20)
        sheet.paste(p, (x, 30))
        d.text((x, 8), t, fill=(240, 240, 240))
    sheet.save(OUT / "crow_fix.png")
    full = Image.new("RGB", (2 * 248 * 2 + 60, 248 * 2 + 40), (24, 24, 49))
    d = ImageDraw.Draw(full)
    for k, (t, p) in enumerate([("31x31 150 before", ib), ("31x31 150 crow fix", ia)]):
        full.paste(p.resize((496, 496), Image.NEAREST), (20 + k * 516, 30))
        d.text((20 + k * 516, 8), t, fill=(240, 240, 240))
    full.save(OUT / "f31c_compare.png")
    stats = {k: {"unique": q["unique"], "merge_err": q["merge_err"], "crow_tiles": q["crow_tiles"]}
             for k, q in (("before", before), ("after", after))}
    (OUT / "f31c_stats.json").write_text(json.dumps(stats, indent=1))
    print(stats)
