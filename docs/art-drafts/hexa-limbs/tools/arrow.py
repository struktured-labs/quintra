"""The off-screen head warning arrow (#1300 step 3): a 16x16 OBJ sprite (2x2 tiles, 3 colours +
transparent) in three directions, right / down / down-right; OBJ flips give the other five.
gpt-image-2.6-sunburst renders a sheet, each third is sampled to 16x16 and mapped to the
warning palette (BG 6's plum / hot pink / cream, the hazard coils' colours).

  arrow.py gen --n 2    renders
  arrow.py quant        -> arrow/<id>_<dir>.png (16x16) and arrow/sheet.png
"""
import argparse
import base64
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limbs as L  # noqa: E402

HERE = L.HERE
OUT = HERE / "arrow"
PAL = np.array([(106, 24, 115), (255, 106, 213), (255, 246, 172)], float)   # outline, body, highlight
DIRS = ("right", "down", "down_right")
PROMPT = """Retro Game Boy Color sprite sheet, true low-resolution pixel art shown enlarged with big crisp square pixels, no anti-aliasing, no gradients, no glow, flat solid black background.
Three 16x16 pixel WARNING ARROW sprites in one row, each in its own square of equal size with a wide gap between them: left = pointing RIGHT, middle = pointing DOWN, right = pointing diagonally DOWN-RIGHT.
Each arrow is a chunky, cute, rounded arrowhead (a fat triangle with a short thick stem) with a bold 1-pixel dark plum outline, a hot pink body and a pale cream highlight stripe and a tiny cream "!" spark on the body. Exactly three colours plus the black background. It must read instantly at 16x16 pixels on a dark navy floor as "danger is coming from this direction". The three arrows are the same design, only rotated. No text, no labels, no borders.{v}"""
VAR = ["", " Make it bold and simple, like a Kirby's Dream Land 2 HUD marker."]


def cmd_gen(a):
    OUT.mkdir(exist_ok=True)
    led = L.ledger()
    from openai import OpenAI
    client = OpenAI()
    for k in range(a.n):
        p = OUT / f"raw_{k}.png"
        if p.exists():
            continue
        led.check(extra=0.3)
        resp = None
        for attempt in range(3):
            try:
                resp = client.images.generate(model=L.MODEL, prompt=PROMPT.format(v=VAR[k % len(VAR)]),
                                              size="1536x1024", quality="high", n=1)
                break
            except Exception as ex:  # noqa: BLE001
                print(f"  arrow {k} attempt {attempt + 1}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
                time.sleep(5 * (attempt + 1))
        if resp is None:
            continue
        est = L.usage_cost("image", getattr(resp, "usage", None)) or 0.3
        led.record("openai", L.MODEL, f"hexa limbs #1300 arrow {k}", {"images": 1}, est)
        L.add_spend(est)
        p.write_bytes(base64.b64decode(resp.data[0].b64_json))
        print(f"  arrow {k}: ${est:.2f}", flush=True)


def to16(region):
    """The arrow's bright pixels (hot pink and cream; the render's glow and outline are dim),
    sampled on a square 16x16 grid around their bounding box, minus one pixel of margin for the
    outline; then cream vs pink by luminance, and a 1-pixel plum ring added outside as the outline.
    Values: 0 transparent, 1 outline, 2 body, 3 highlight."""
    bright = region.max(-1) > 150
    ys, xs = np.where(bright)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    side = max(y1 - y0, x1 - x0)
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    step = side / 14                       # 14 px of art + the 1-px outline each side
    out = np.zeros((16, 16), int)
    for j in range(14):
        for i in range(14):
            y = int(cy - side / 2 + (j + 0.5) * step)
            x = int(cx - side / 2 + (i + 0.5) * step)
            if not (0 <= y < region.shape[0] and 0 <= x < region.shape[1]):
                continue
            c = np.median(region[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3), 0)
            if c.max() <= 150:
                continue
            out[j + 1, i + 1] = 3 if c.min() > 150 else 2      # cream has every channel high
    art = out > 0
    ring = np.zeros_like(art)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        ring |= np.roll(np.roll(art, dy, 0), dx, 1)
    out[ring & ~art] = 1
    return out


def img(g, scale=1):
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y in range(16):
        for x in range(16):
            if g[y, x]:
                im.putpixel((x, y), tuple(int(v) for v in PAL[g[y, x] - 1]) + (255,))
    return im.resize((16 * scale, 16 * scale), Image.NEAREST)


def cmd_quant(_):
    ft = L.B.eq.floor_tile().astype(np.uint8)
    floor = Image.fromarray(np.tile(ft, (5, 5, 1)))
    res = {}
    for p in sorted(OUT.glob("raw_[0-9].png")):
        a = np.asarray(Image.open(p).convert("RGB"), float)
        w = a.shape[1] // 3
        grids = {d: to16(a[:, k * w:(k + 1) * w]) for k, d in enumerate(DIRS)}
        for d, g in grids.items():
            img(g).save(OUT / f"arrow{p.stem[4:]}_{d}.png")
        res[p.stem] = {d: ["".join(".123"[v] for v in row) for row in g] for d, g in grids.items()}
    (OUT / "grids.json").write_text(json.dumps(res, indent=1))
    # review sheet: each candidate's three arrows + all eight directions by flips, 4x and 1x on the floor
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
    s = Image.new("RGB", (900, 40 + 150 * len(res)), (24, 24, 40))
    d = ImageDraw.Draw(s)
    for r, (cid, grids) in enumerate(res.items()):
        y = 20 + r * 150
        d.text((10, y), f"candidate {chr(65 + r)}: 8 directions (OBJ flips) at 4x and 1x on the floor", fill=(255, 230, 150), font=f)
        g = {k: np.array([[".123".index(c) for c in row] for row in v]) for k, v in grids.items()}
        eight = [g["right"], g["down_right"], g["down"], g["down_right"][:, ::-1], g["right"][:, ::-1],
                 g["down_right"][::-1, ::-1], g["down"][::-1], g["down_right"][::-1]]
        for k, gg in enumerate(eight):
            x = 10 + k * 106
            bg = floor.resize((80, 80), Image.NEAREST)
            s.paste(bg, (x, y + 22))
            a4 = img(gg, 4)
            s.paste(a4, (x + 8, y + 30), a4)
            s.paste(floor.crop((0, 0, 24, 24)), (x + 28, y + 108))
            a1 = img(gg, 1)
            s.paste(a1, (x + 32, y + 112), a1)
    s.save(OUT / "sheet.png")
    print(OUT / "sheet.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--n", type=int, default=2)
    a = ap.parse_args()
    {"gen": cmd_gen, "quant": cmd_quant}[a.cmd](a)


if __name__ == "__main__":
    main()
