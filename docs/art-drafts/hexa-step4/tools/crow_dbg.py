import sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
import q2c
q2c.W = q2c.H = 248; q2c.NX = q2c.NY = 31
RAW = Path(__file__).resolve().parents[1] / "run1/raw/c_r2_0.png"
OUT = Path(__file__).resolve().parents[2] / "hexa-step4"
src = Image.open(RAW).convert("RGB").resize((248, 248), Image.NEAREST)
q = q2c.quantize(str(RAW), 150)
im = q2c.compose(q)
box = (96, 0, 160, 56)
lab = np.full(31 * 31, -1); lab[q["idx"]] = q["lab"]
labs = lab.reshape(31, 31)[0:7, 12:20]
print("palette family per tile (rows 0..6, cols 12..19), -1 floor:")
print(labs)
pan = [src.crop(box), Image.fromarray(q2c.from_tiles(q["tl"]).astype(np.uint8)).crop(box), im.crop(box)]
s = Image.new("RGB", (3 * 64 * 6 + 40, 56 * 6), (30, 30, 30))
for k, p in enumerate(pan):
    s.paste(p.resize((64 * 6, 56 * 6), Image.NEAREST), (k * (64 * 6 + 20), 0))
s.save(OUT / "crow_dbg.png")
