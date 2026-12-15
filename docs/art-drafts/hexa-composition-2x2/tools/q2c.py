"""#1300 step 2c: quantize a 2x2-screen arena (40x36 tiles, 320x288) to the GBC budget.

Budget (2c spec): 768 BG tiles in 2 banks, 8 BG palettes. Palettes as the epic spec §3 keeps
them: BG 0 floor, BG 4 floor marks (telegraphs), BG 7 left for the HUD; the art gets five:
  BG 5 body      the violet scales; SAFE coils show it written dim
  BG 6 heart     the heart, flame trim, tail tip; a HAZARD coil's cells take BG 6 (gold, bright)
                 with the priority bit, the same tile data, so the scales survive
  BG 1 orange    the wolf
  BG 3 yellow    the wasp, the crow's beak
  BG 2 cool      the lizard, the fish, the crow's white mask
Colour 0 of every palette is the floor's navy (a shared background colour). Each tile takes
only a palette its colours allow (ef_quant's families), and the unique-tile
merge charges head and heart-family tiles 3x, so repeated scales absorb the cut, not faces
or the tail fin. No network, no keys.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hexa-composition/tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hexa-composition-ef/tools"))
import gbc_compose as gc  # noqa: E402
import ef_quant as eq  # noqa: E402

W, H, T = 320, 288, 8
NX, NY = W // T, H // T            # 40 x 36
BUDGET = 448                       # body art; 768 - 448 = 320 for poses, floor, HUD
eq.PINK_FROM = 305                 # the tail fin's hot pink (~310) is flame, not body violet (~285)


def load(path):
    im = Image.open(path).convert("RGB").resize((W, H), Image.NEAREST)
    return gc.gbc5(np.asarray(im, dtype=np.float32)).astype(np.float32)


def tiles_of(a):
    return a.reshape(NY, T, NX, T, 3).transpose(0, 2, 1, 3, 4).reshape(NX * NY, T, T, 3)


def from_tiles(t):
    return t.reshape(NY, NX, T, T, 3).transpose(0, 2, 1, 3, 4).reshape(H, W, 3)


def floor_mask(tl, thresh=34.0, frac=0.85):
    flat = tl.reshape(len(tl), -1, 3)
    border = [i for i in range(len(tl)) if i // NX in (0, NY - 1) or i % NX in (0, NX - 1)]
    px = flat[border].reshape(-1, 3)
    q = (px // 16).astype(int)
    key = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    keys, counts = np.unique(key, return_counts=True)
    floor_c = px[key == keys[np.argmax(counts)]].mean(0)
    return (np.linalg.norm(flat - floor_c, axis=2) < thresh).mean(1) >= frac


def heart_palette(tl, idx, lab, pal):
    """BG 6: shared navy, a DARK red (the heart's outline, and a HAZARD coil's scale outlines,
    which sit on BG 5's slot 1), then two colours fitted to the rest of the heart family."""
    px = tl[idx[lab == 1]].reshape(-1, 3)
    floor = gc.gbc5(np.array(gc.FLOOR_RGB[0], float))
    px = px[np.linalg.norm(px - floor, axis=1) > 40]
    if len(px) < 8:
        return pal
    lum = px @ np.array([0.3, 0.59, 0.11])
    dark = px[lum <= np.percentile(lum, 12)].mean(0)
    rest = px[lum > np.percentile(lum, 25)]
    two = gc.kmeans(rest, 2)
    out = np.vstack([floor, gc.gbc5(dark), gc.gbc5(two)])
    return out[np.argsort(out @ np.array([0.3, 0.59, 0.11]))]


def quantize(path, budget=BUDGET):
    tl = tiles_of(load(path))
    is_floor = floor_mask(tl)
    idx, lab, pals = eq.plan_palettes(tl, ~is_floor)
    # shared colour 0: every palette's darkest slot IS the floor's navy, so an art tile's floor
    # pixels match the floor and no 8x8 block shows around the art (judges, round 2)
    pals[:, 0] = gc.gbc5(np.array(gc.FLOOR_RGB[0], float))
    pals[1] = heart_palette(tl, idx, lab, pals[1])
    ix = gc.index_tiles(tl, idx, lab, pals)
    # the heads AND the heart family (heart, flame trim, tail tip) outlive the scales
    ix, lab, raw, final, err = eq.merge_to_budget(ix, lab, pals, budget, weighted=(1, 2, 3, 4))
    return {"tl": tl, "is_floor": is_floor, "idx": idx, "lab": lab, "ix": ix, "pals": pals,
            "raw_unique": raw, "unique": final, "merge_err": round(err, 2),
            "art_cells": int((~is_floor).sum())}


def compose(q, pals=None, tile_pal=None):
    pals = q["pals"] if pals is None else pals
    lab = q["lab"] if tile_pal is None else tile_pal
    out = np.zeros_like(q["tl"])
    out[q["is_floor"]] = eq.floor_tile()
    for k, t in enumerate(q["idx"]):
        out[t] = pals[lab[k]][q["ix"][k]]
    return Image.fromarray(from_tiles(out).astype(np.uint8))


def index_map(q):
    out = np.full((NX * NY, T, T), -1, np.int8)
    for k, t in enumerate(q["idx"]):
        out[t] = q["ix"][k]
    return out.reshape(NY, NX, T, T).transpose(0, 2, 1, 3).reshape(H, W)


def cell_map(q, mask):
    out = np.zeros((NX * NY, T, T), bool)
    out[q["idx"][mask]] = True
    return out.reshape(NY, NX, T, T).transpose(0, 2, 1, 3).reshape(H, W)


if __name__ == "__main__":
    for b in (int(x) for x in sys.argv[2:] or [BUDGET]):
        q = quantize(sys.argv[1], b)
        print(f"budget {b}: art cells {q['art_cells']}, raw unique {q['raw_unique']} -> {q['unique']}, "
              f"merge err {q['merge_err']}, palettes per tile {np.bincount(q['lab'], minlength=5).tolist()}")
