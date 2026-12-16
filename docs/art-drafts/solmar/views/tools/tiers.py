"""Solmar's gear-tier colours (#1302 follow-up), from gpt-image-2.6-sunburst recolours.

  tiers.py refs            the reference sheets (Spark A big; the five heroes at tiers 0-3)
  tiers.py gen --n 3       renders: Spark A recoloured for tiers I, II, III in one row
  tiers.py extract         each render column -> 3 GBC colours (outline, body, accent) -> palettes.json

Spend goes to the shared sprite-eval ledger; OPENAI_API_KEY comes from the environment, never printed.
"""
import argparse
import base64
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sprite_eval.spend import Ledger, usage_cost

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "tiers"
REFS = HERE / "refs"
MODEL = "gpt-image-2.6-sunburst"
RUN_MAX_USD = 3.0
HEROES = ["wolfkin", "sauran", "corvin", "picsean", "vespine"]
# src/render/class_palettes.c: body, outline, highlight (BGR555 components as R,G,B 0..31)
BASE = {
    "wolfkin": ((28, 22, 14), (14, 8, 4), (30, 28, 20)),
    "sauran": ((10, 24, 8), (4, 12, 4), (24, 30, 12)),
    "corvin": ((14, 10, 22), (6, 4, 12), (26, 24, 30)),
    "picsean": ((10, 20, 28), (4, 8, 18), (20, 30, 30)),
    "vespine": ((30, 26, 6), (12, 10, 2), (30, 14, 4)),
}
TIERS = {
    "wolfkin": [((8, 17, 30), (3, 7, 17), (30, 23, 13)), ((29, 8, 7), (13, 3, 3), (31, 22, 10)), ((30, 30, 27), (18, 14, 7), (31, 25, 7))],
    "sauran": [((7, 18, 29), (3, 8, 16), (18, 30, 10)), ((28, 7, 6), (12, 3, 3), (19, 30, 9)), ((29, 30, 25), (12, 18, 7), (30, 25, 6))],
    "corvin": [((8, 15, 28), (3, 5, 14), (25, 18, 31)), ((27, 6, 8), (11, 2, 5), (26, 18, 31)), ((29, 29, 31), (14, 10, 19), (31, 24, 8))],
    "picsean": [((6, 17, 30), (2, 7, 17), (15, 30, 31)), ((28, 7, 8), (12, 2, 4), (14, 29, 31)), ((29, 31, 31), (8, 15, 20), (31, 25, 7))],
    "vespine": [((8, 17, 29), (3, 7, 15), (31, 24, 5)), ((29, 7, 5), (13, 3, 2), (31, 23, 4)), ((31, 30, 24), (17, 12, 3), (31, 24, 4))],
}
SOLMAR = ((0xf7, 0xad, 0x31), (0x5a, 0x29, 0x10), (0xf7, 0x52, 0xc5))   # body, outline, accent (RGB)


def c8(v):
    return tuple(round(x * 255 / 31) for x in v)


def c5(rgb):
    return tuple(int(round(x * 31 / 255)) for x in rgb)


def font(n):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)


def recolour(im, src, dst):
    """src/dst: (body, outline, accent) RGB triples."""
    a = np.asarray(im.convert("RGBA")).copy()
    out = a.copy()
    for s, d in zip(src, dst):
        m = (np.abs(a[..., :3].astype(int) - np.array(s)).sum(-1) < 12) & (a[..., 3] > 0)
        out[m, :3] = d
    return Image.fromarray(out)


def hero_tier(h, tier, view="native"):
    im = Image.open(REFS / f"{h}_{view}.png")
    if tier == 0:
        return im
    return recolour(im, [c8(c) for c in BASE[h]], [c8(c) for c in TIERS[h][tier - 1]])


def cmd_refs(_):
    OUT.mkdir(exist_ok=True)
    big = Image.new("RGB", (1024, 1024), (0, 0, 0))
    sp = Image.open(REFS / "solmar_idle.png").convert("RGBA").resize((640, 640), Image.NEAREST)
    big.paste(sp, (192, 192), sp)
    big.save(OUT / "ref_solmar.png")
    sheet = Image.new("RGB", (1024, 1024), (0, 0, 0))
    d = ImageDraw.Draw(sheet)
    for t, name in enumerate(["BASE", "TIER I (blue)", "TIER II (red)", "TIER III (pearl-gold)"]):
        d.text((24, 20 + t * 250), name, fill=(255, 255, 255), font=font(28))
        for k, h in enumerate(HEROES):
            im = hero_tier(h, t).convert("RGBA").resize((176, 176), Image.NEAREST)
            sheet.paste(im, (24 + k * 198, 60 + t * 250), im)
    sheet.save(OUT / "ref_heroes_tiers.png")


PROMPT = """Retro Game Boy Color hero sprite sheet, true low-resolution pixel art shown enlarged with big crisp square pixels, no anti-aliasing, no gradients, no glow, flat solid black background.
The FIRST reference is SOLMAR, a cute 16x16 dragon hero, in his base colours (warm sun amber body, dark brown outline, bright magenta accent on the horns, wings, belly band and chest spark).
The SECOND reference shows the game's five other heroes in their base colours and their three GEAR TIERS: each tier recolours the whole sprite in the same three-colour scheme. TIER I is blue armour (a blue body, a dark navy outline) and the hero KEEPS its own accent colour; TIER II is red armour (a red body, a dark maroon outline) and the hero KEEPS its own accent colour; TIER III is the shared pearl-gold champion look (a pale pearl-white body, a darker outline, a gold accent).
Draw EXACTLY THREE copies of Solmar in one row, each in its own square of equal size, with a wide gap between them: left = TIER I, middle = TIER II, right = TIER III. Every copy is the SAME pixels as the first reference (the same pose, shape and pixel layout), ONLY recoloured: each copy uses exactly three colours plus the black background (an outline colour, one body colour, one accent colour), placed exactly where the reference has its outline, body and accent colours.
He must stay instantly recognisable as Solmar, cute and appealing, and each tier must read at a glance like the other heroes' tier of the same number. {variant}
No text, no labels, no borders."""
VARIANTS = ["", "Keep the magenta accent bright and clear in tiers I and II.",
            "Make the tiers bold and saturated so they read at 1x on a dark dungeon floor."]


def cmd_gen(a):
    from openai import OpenAI
    led = Ledger(Path("~/.local/share/argon_usage.jsonl").expanduser(), 300.0, RUN_MAX_USD, "quintra-lane3")
    raw = OUT / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    client = OpenAI()
    for k in range(a.n):
        p = raw / f"tiers_{k}.png"
        if p.exists():
            continue
        led.check(extra=0.3)
        prompt = PROMPT.format(variant=VARIANTS[k % len(VARIANTS)])
        resp = None
        for attempt in range(3):
            files = [open(OUT / "ref_solmar.png", "rb"), open(OUT / "ref_heroes_tiers.png", "rb")]
            try:
                resp = client.images.edit(model=MODEL, image=files, prompt=prompt, size="1536x1024",
                                          quality="high", n=1)
                break
            except Exception as ex:  # noqa: BLE001 - report (never the key) and retry
                print(f"  gen {k} attempt {attempt + 1}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
                time.sleep(5 * (attempt + 1))
            finally:
                for f in files:
                    f.close()
        if resp is None:
            continue
        est = usage_cost("image", getattr(resp, "usage", None)) or 0.3
        led.record("openai", MODEL, f"solmar tiers #1302 {k}", {"images": 1}, est)
        p.write_bytes(base64.b64decode(resp.data[0].b64_json))
        (raw / f"tiers_{k}.prompt.txt").write_text(prompt)
        print(f"  tiers_{k}: ${est:.2f}", flush=True)


def kmeans(x, k, it=30):
    rng = np.random.default_rng(0)
    c = x[rng.choice(len(x), k, replace=False)].astype(float)
    for _ in range(it):
        lab = np.argmin(((x[:, None] - c[None]) ** 2).sum(-1), 1)
        c = np.array([x[lab == j].mean(0) if (lab == j).any() else c[j] for j in range(k)])
    lab = np.argmin(((x[:, None] - c[None]) ** 2).sum(-1), 1)
    return c, np.bincount(lab, minlength=k)


def columns(im):
    """Three sprite columns by the gaps in the non-black mask."""
    a = np.asarray(im.convert("RGB")).astype(int)
    fg = a.sum(-1) > 60
    colsum = fg.sum(0) > 2
    runs, x = [], 0
    while x < len(colsum):
        if colsum[x]:
            s = x
            while x < len(colsum) and colsum[x]:
                x += 1
            runs.append((s, x))
        x += 1
    if len(runs) != 3:   # the glow halos join the sprites: fall back to equal thirds
        w = a.shape[1] // 3
        runs = [(k * w, (k + 1) * w) for k in range(3)]
    return [a[:, s:e][fg[:, s:e]] for s, e in sorted(runs)[:3]]


def spark_grid():
    """Spark A idle as indices: 0 transparent, 1 body, 2 outline, 3 accent."""
    a = np.asarray(Image.open(REFS / "solmar_idle.png").convert("RGBA")).astype(int)
    g = np.zeros(a.shape[:2], int)
    for k, c in enumerate(SOLMAR):
        g[(np.abs(a[..., :3] - np.array(c)).sum(-1) < 12) & (a[..., 3] > 0)] = (1, 2, 3)[k]
    return g


def cmd_extract(_):
    """Each third of a render is Spark A recoloured: line up the bright (body + accent) bounding box
    with Spark A's, sample every art pixel's centre, and take the median colour of each index."""
    g = spark_grid()
    ys, xs = np.where((g == 1) | (g == 3))
    gy0, gy1, gx0, gx1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out = {}
    for p in sorted((OUT / "raw").glob("tiers_*.png")):
        a = np.asarray(Image.open(p).convert("RGB")).astype(float)
        w = a.shape[1] // 3
        pals = []
        for k in range(3):
            t = a[:, k * w:(k + 1) * w]
            lum5 = (t * 31 / 255) @ np.array([0.3, 0.59, 0.11])
            by, bx = np.where(lum5 > 14)
            y0, y1, x0, x1 = by.min(), by.max() + 1, bx.min(), bx.max() + 1
            py = (y1 - y0) / (gy1 - gy0)
            px = (x1 - x0) / (gx1 - gx0)
            cols = {1: [], 2: [], 3: []}
            for gy in range(16):
                for gx in range(16):
                    if g[gy, gx] == 0:
                        continue
                    cy = int(y0 + (gy - gy0 + 0.5) * py)
                    cx = int(x0 + (gx - gx0 + 0.5) * px)
                    if 0 <= cy < t.shape[0] and 0 <= cx < t.shape[1]:
                        cols[g[gy, gx]].append(t[cy, cx])
            med = {i: c5(np.median(np.array(v), 0)) for i, v in cols.items()}
            pals.append({"body": med[1], "outline": med[2], "accent": med[3], "pitch": round((py + px) / 2, 1)})
        out[p.stem] = pals
        print(p.stem, pals)
    (OUT / "palettes.json").write_text(json.dumps(out, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--n", type=int, default=3)
    a = ap.parse_args()
    {"refs": cmd_refs, "gen": cmd_gen, "extract": cmd_extract}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
