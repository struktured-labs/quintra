"""#1300 step 2c sheet: the full 40x36 arena (SAFE coils dim, 1-2 HAZARD coils gold with BG
priority) with the 160x144 camera window at four positions, and those windows at 1x.

Hazard coils are bands around the heart (angle0, angle1, r0, r1) in tiles, angle 0 = east,
90 = south, on BG 5 body cells only; SAFE = BG 5 written dim; HAZARD = BG 6 + priority (the
CGB rule: BG colours 1-3 cover the hero, colour 0 lets it show)."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import q2c  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hexa-composition-ef/tools"))
import ef_sheet as es  # noqa: E402

HERO = es.HERO
BGC = (24, 24, 40)
CAM = (160, 144)


def font(n):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)


def geometry(q):
    t = q["idx"]
    ty, tx = t // q2c.NX, t % q2c.NX
    heart = (q["lab"] == 1) & (abs(ty - q2c.NY / 2) < 8) & (abs(tx - q2c.NX / 2) < 8)
    cy, cx = ty[heart].mean(), tx[heart].mean()
    return ty, tx, cy, cx


def hazard_mask(q, arcs):
    ty, tx, cy, cx = geometry(q)
    r = np.hypot(ty - cy, tx - cx)
    a = (np.degrees(np.arctan2(ty - cy, tx - cx)) + 360) % 360
    m = np.zeros(len(ty), bool)
    for a0, a1, r0, r1 in arcs:
        ins = (a >= a0) & (a < a1) if a0 < a1 else (a >= a0) | (a < a1)
        m |= ins & (r >= r0) & (r < r1)
    return m & (q["lab"] == 0)


def paste_hero(arr, at, cover=None):
    hero = np.asarray(Image.open(HERO).convert("RGBA"))
    x, y = at
    for j in range(16):
        for i in range(16):
            if hero[j, i, 3] >= 128 and not (cover is not None and cover[y + j, x + i]):
                arr[y + j, x + i] = hero[j, i, :3]


def render(q, arcs, heroes):
    pals = q["pals"].copy()
    pals[0] = es.dim(pals[0])
    pals[0][0] = q["pals"][0][0]            # the dim write keeps the shared colour 0
    hz = hazard_mask(q, arcs)
    tp = q["lab"].copy()
    tp[hz] = 1
    arr = np.asarray(q2c.compose(q, pals=pals, tile_pal=tp)).copy()
    cover = q2c.cell_map(q, hz) & (q2c.index_map(q) > 0)
    for h in heroes:
        paste_hero(arr, tuple(h), cover)
    return Image.fromarray(arr), int(hz.sum()), pals


def sheet(cfg, out):
    q = q2c.quantize(cfg["raw"], cfg.get("budget", q2c.BUDGET))
    img, ncells, pals = render(q, cfg["arcs"], cfg["heroes"])
    img.save(out / f"{cfg['id']}_arena.png")
    cams = cfg["cams"]
    colors = [(255, 90, 90), (90, 220, 255), (255, 230, 90), (140, 255, 140)]
    S = 3
    big = img.resize((q2c.W * S, q2c.H * S), Image.NEAREST)
    d = ImageDraw.Draw(big)
    for k, (x, y) in enumerate(cams):
        for w in range(3):
            d.rectangle([x * S - w, y * S - w, (x + CAM[0]) * S + w - 1, (y + CAM[1]) * S + w - 1],
                        outline=colors[k])
        d.text((x * S + 8, y * S + 6), str(k + 1), fill=colors[k], font=font(28))
    crops = [img.crop((x, y, x + CAM[0], y + CAM[1])) for x, y in cams]
    pad, gap = 24, 16
    cw, ch = CAM[0] * 2, CAM[1] * 2
    right = pad + big.width + 32
    Wsh = right + 2 * cw + gap + pad
    Hsh = max(76 + big.height, 106 + 2 * (ch + 30) + gap) + 40 + 30 + CAM[1] + pad
    sh = Image.new("RGB", (Wsh, Hsh), BGC)
    d = ImageDraw.Draw(sh)
    d.text((pad, 14), f"F, 2x2 arena ({q2c.NX}x{q2c.NY} tiles): full map at 3x", fill=(255, 230, 150), font=font(26))
    d.text((pad, 46), f"{q['unique']} unique body tiles of 768 (raw {q['raw_unique']}).  Bright = HAZARD "
           f"coils ({ncells} cells, BG 6 + priority); dim = SAFE.  Boxes = the camera.",
           fill=(200, 200, 220), font=font(16))
    sh.paste(big, (pad, 76))
    d.text((right, 76 - 4), "The four camera windows at 2x", fill=(255, 230, 150), font=font(20))
    for k, c in enumerate(crops):
        x, y = right + (k % 2) * (cw + gap), 106 + (k // 2) * (ch + 30)
        d.text((x, y), f"camera {k + 1}", fill=colors[k], font=font(18))
        sh.paste(c.resize((cw, ch), Image.NEAREST), (x, y + 24))
    y = max(76 + big.height, 106 + 2 * (ch + 30) + gap) + 24
    d.text((pad, y), "The same four windows at 1x, the real Game Boy screen (the hero is 16x16):",
           fill=(255, 230, 150), font=font(20))
    for k, c in enumerate(crops):
        x = pad + k * (CAM[0] + 24)
        sh.paste(c, (x, y + 34))
        d.rectangle([x - 2, y + 32, x + CAM[0] + 1, y + 34 + CAM[1] + 1], outline=colors[k], width=2)
    sh.save(out / f"{cfg['id']}_sheet.png")
    stats = {"id": cfg["id"], "raw": cfg["raw"], "budget": cfg.get("budget", q2c.BUDGET),
             "unique_tiles": q["unique"], "raw_unique": q["raw_unique"], "merge_err": q["merge_err"],
             "art_cells": q["art_cells"], "hazard_cells": ncells, "cams": cams,
             "palettes": es.eq.hex_pals(q["pals"]), "safe_BG5": es.eq.hex_pals(pals)["BG5 body"]}
    (out / f"{cfg['id']}_stats.json").write_text(json.dumps(stats, indent=1))
    return stats


if __name__ == "__main__":
    cfgs = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for c in cfgs:
        s = sheet(c, out)
        print(s["id"], s["unique_tiles"], s["raw_unique"], s["merge_err"], s["hazard_cells"])
