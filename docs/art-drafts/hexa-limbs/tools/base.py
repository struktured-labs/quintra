"""The approved 2x2 F base (#1300 step 2c, c_r2_0), quantized once and cached.

Everything step 3 adds must fit on top of it: the same five art palettes, the 447 body tiles
already in VRAM (a pose cell whose tile is already there costs nothing), and the floor tile.
"""
import pickle
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
C2 = HERE.parent / "hexa-composition-2x2"
sys.path.insert(0, str(C2 / "tools"))
import q2c  # noqa: E402

eq = q2c.eq
T, NX, NY = q2c.T, q2c.NX, q2c.NY
RAW = C2 / "run1/raw/c_r2_0.png"
CACHE = HERE / "refs/base_q.pkl"
PAL_NAMES = ["BG5 body", "BG6 heart", "BG1 orange", "BG3 yellow", "BG2 cool"]


def load():
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    q = q2c.quantize(RAW)
    CACHE.write_bytes(pickle.dumps(q))
    return q


def canon(ix):
    """A tile as VRAM stores it: palette indices, the same under any of the 4 flips."""
    ix = np.asarray(ix, np.int8)
    return min(f.tobytes() for f in (ix, ix[:, ::-1], ix[::-1], ix[::-1, ::-1]))


def body_tiles(q):
    return {canon(t) for t in q["ix"]}


def cell_grid(q):
    """Per arena cell (ty, tx): ('floor', None, None) or ('art', palette, index tile)."""
    g = [[("floor", None, None)] * NX for _ in range(NY)]
    for k, t in enumerate(q["idx"]):
        g[t // NX][t % NX] = ("art", int(q["lab"][k]), q["ix"][k])
    return g


def render_grid(g, pals, floor_tile=None):
    """Image of a cell grid (rows of cells) with the given palettes."""
    ft = eq.floor_tile() if floor_tile is None else floor_tile
    h, w = len(g), len(g[0])
    out = np.zeros((h * T, w * T, 3), np.float32)
    for y in range(h):
        for x in range(w):
            kind, p, ix = g[y][x]
            out[y * T:(y + 1) * T, x * T:(x + 1) * T] = ft if kind == "floor" else pals[p][ix]
    return Image.fromarray(out.astype(np.uint8))


if __name__ == "__main__":
    q = load()
    print("body unique", len(body_tiles(q)), "art cells", q["art_cells"])
    render_grid(cell_grid(q), q["pals"]).save(HERE / "refs/base_clean.png")
