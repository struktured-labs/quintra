"""Independent budget check of the final 2c arena on its pixels (no hero): unique tiles after
flips (by palette index, the data VRAM stores), <= 4 colours a tile, every tile inside one of its
palettes, colour 0 shared by all, and the HAZARD state changes attributes only."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import q2c  # noqa: E402
import sheet2c  # noqa: E402

es = sheet2c.es


def shapes(img, pals):
    t = q2c.tiles_of(np.asarray(img).astype(np.float32)).astype(int)
    ft = es.eq.floor_tile().astype(int)
    out, bad, attrs = set(), [], []
    for k, tile in enumerate(t):
        if (tile == ft).all():
            attrs.append(-1)
            continue
        cols = set(map(tuple, tile.reshape(-1, 3)))
        if len(cols) > 4:
            bad.append((k, "colours", len(cols)))
        fits = [i for i in range(len(pals)) if cols <= set(map(tuple, pals[i].astype(int)))]
        if not fits:
            bad.append((k, "palette"))
            attrs.append(-2)
            continue
        pal = [tuple(c) for c in pals[fits[0]].astype(int)]
        ix = np.array([[pal.index(tuple(p)) for p in row] for row in tile])
        out.add(min(f.tobytes() for f in (ix, ix[:, ::-1], ix[::-1], ix[::-1, ::-1])))
        attrs.append(fits[0])
    return out, bad, attrs


cfg = json.loads(Path(sys.argv[1]).read_text())[0]
q = q2c.quantize(cfg["raw"], cfg.get("budget", q2c.BUDGET))
pals = q["pals"].copy()
pals[0] = es.dim(pals[0])
pals[0][0] = q["pals"][0][0]
hz = sheet2c.hazard_mask(q, cfg["arcs"])
tp = q["lab"].copy()
tp[hz] = 1
safe = q2c.compose(q, pals=pals)
haz = q2c.compose(q, pals=pals, tile_pal=tp)
s_safe, b_safe, a_safe = shapes(safe, pals)
s_haz, b_haz, a_haz = shapes(haz, pals)
shared0 = len({tuple(p[0].astype(int)) for p in pals}) == 1
changed = sum(1 for a, b in zip(a_safe, a_haz) if a != b)
print(f"SAFE: {len(s_safe)} unique tiles after flips, {len(b_safe)} violations")
print(f"HAZARD: {len(s_haz)} unique tiles, {len(b_haz)} violations; same tile set: {s_safe == s_haz}; "
      f"{changed} cells change palette (hazard cells {int(hz.sum())})")
print(f"colour 0 shared by all 5 palettes: {shared0}; art cells {q['art_cells']} of {q2c.NX * q2c.NY}")
ok = (len(s_safe) <= q2c.BUDGET and not b_safe and not b_haz and s_safe == s_haz and shared0
      and changed == int(hz.sum()))
print("ALL OK" if ok else "FAIL")
