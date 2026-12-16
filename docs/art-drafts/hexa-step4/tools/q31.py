"""#1300 step 4 option 1: the approved F (c_r2_0) re-quantized to 31x31 cells (248x248, the arena
engine's size: the hardware map holds it whole) at a resident-tile budget the cart can hold.
Reuses q2c's palettes and merge; only the world size and budget change. No network, no keys."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import q2c  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "hexa-step4"
RAW = Path(__file__).resolve().parents[1] / "run1/raw/c_r2_0.png"
q2c.W = q2c.H = 248
q2c.NX = q2c.NY = 31


SAFE_BG5 = ["#181831", "#41315a", "#624a7b", "#836a94"]   # c_r2_0_stats.json: the body at rest


def run(budget):
    q = q2c.quantize(str(RAW), budget)
    pals = q["pals"].copy()
    pals[0] = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in SAFE_BG5], float)
    im = q2c.compose(q, pals=pals)
    im.save(OUT / f"f31_b{budget}.png")
    return q, im


if __name__ == "__main__":
    budgets = [int(b) for b in sys.argv[1:]] or [150, 180]
    shots = []
    stats = {}
    for b in budgets:
        q, im = run(b)
        stats[b] = {"unique": int(q["unique"]), "raw_unique": int(q["raw_unique"]),
                    "merge_err": q["merge_err"], "art_cells": q["art_cells"]}
        print(b, stats[b], flush=True)
        shots.append((f"31x31, {q['unique']} tiles (err {q['merge_err']})", im))
    ref = Image.open(Path(__file__).resolve().parents[1] / "final/c_r2_0_arena.png").convert("RGB")
    panels = [("approved 40x36, 447 tiles", ref)] + shots
    s = 2
    w = sum(p.width * s for _, p in panels) + 20 * (len(panels) + 1)
    h = max(p.height * s for _, p in panels) + 40
    sheet = Image.new("RGB", (w, h), (24, 24, 49))
    d = ImageDraw.Draw(sheet)
    x = 20
    for label, p in panels:
        sheet.paste(p.resize((p.width * s, p.height * s), Image.NEAREST), (x, 30))
        d.text((x, 8), label, fill=(240, 240, 240))
        x += p.width * s + 20
    sheet.save(OUT / "f31_compare.png")
    (OUT / "f31_stats.json").write_text(json.dumps(stats, indent=1))
