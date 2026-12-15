"""Independent budget check on the final pixels (hero not pasted)."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ef_quant as eq  # noqa: E402
import ef_sheet as es  # noqa: E402
import gbc_compose as gc  # noqa: E402


def check(img, pals, name):
    a = np.asarray(img).astype(int)
    tl = gc.tiles_of(a.astype(np.float32)).astype(int)
    ft = eq.floor_tile().astype(int)
    pal_sets = [set(map(tuple, p.astype(int))) for p in pals]
    art, shapes, bad = 0, set(), []
    for k, t in enumerate(tl):
        if (t == ft).all():
            continue
        art += 1
        cols = set(map(tuple, t.reshape(-1, 3)))
        if len(cols) > 4:
            bad.append((k, "colours", len(cols)))
        fits = [i for i, s in enumerate(pal_sets) if cols <= s]
        if not fits:
            bad.append((k, "palette"))
            continue
        # the tile data the hardware stores: each pixel's index in its palette, flip-invariant
        pal = [tuple(c) for c in pals[fits[0]].astype(int)]
        ix = np.array([[pal.index(tuple(p)) for p in row] for row in t])
        shapes.add(min(f.tobytes() for f in (ix, ix[:, ::-1], ix[::-1], ix[::-1, ::-1])))
    print(f"{name}: art tiles {art}, unique shapes after flips {len(shapes)}, violations {len(bad)} {bad[:3]}")
    return len(shapes) <= gc.TILE_BUDGET and not bad


ok = True
cfg = json.loads(Path(sys.argv[1]).read_text())
for c in cfg["e"]:
    q = eq.quantize(c["raw"])
    ok &= check(eq.compose(q), q["pals"], c["id"])
for c in cfg["f"]:
    q = eq.quantize(c["raw"])
    pals = q["pals"].copy()
    pals[0] = es.dim(pals[0])
    hz = es.bands(q, c["arcs"])
    tp = q["lab"].copy()
    tp[hz] = 1
    ok &= check(eq.compose(q, pals=pals), pals, c["id"] + " safe")
    ok &= check(eq.compose(q, pals=pals, tile_pal=tp), pals, c["id"] + " hazard")
    print(f"  {c['id']}: hazard cells {int(hz.sum())}, all on BG5 body tiles: {bool((q['lab'][hz] == 0).all())}")
print("ALL OK" if ok else "FAIL")
