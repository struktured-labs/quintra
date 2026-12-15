"""#1300 step 2b: F's safe/hazard states and the E/F contact sheet.

F's states are ONE drawing, two ways, exactly as the CGB would do it:
  SAFE    every coil on BG 5 rewritten dim (a palette write); the hero draws OVER them.
  HAZARD  1-2 coils' map cells take BG 6, the heart's hot palette, with the attribute
          PRIORITY bit (attribute writes, no tile data): BG colours 1-3 cover the hero,
          colour 0 lets it show, which is the CGB's BG-over-OBJ rule.
Hazard coils are bands around the heart: (angle0, angle1, r0, r1) in tiles, angle 0 =
east, 90 = south.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ef_quant as eq  # noqa: E402
import gbc_compose as gc  # noqa: E402

HERO = Path("/home/struktured/projects/sprite-eval/examples/refs/quintra/wolfkin_native.png")


def dim(pal, k=0.5):
    """Safe coils: toward the floor's navy and grey, snapped to CGB colour."""
    floor = np.array(gc.FLOOR_RGB[1], float)
    grey = pal.mean(1, keepdims=True)
    return gc.gbc5((pal * 0.55 + grey * 0.45) * (1 - k) + floor * k)


def bands(q, arcs):
    t = q["idx"]
    ty, tx = t // gc.NT, t % gc.NT
    heart = (q["lab"] == 1) & (abs(ty - 15) < 6) & (abs(tx - 15) < 6)
    cy, cx = ty[heart].mean(), tx[heart].mean()
    r = np.hypot(ty - cy, tx - cx)
    a = (np.degrees(np.arctan2(ty - cy, tx - cx)) + 360) % 360
    m = np.zeros(len(t), bool)
    for a0, a1, r0, r1 in arcs:
        inside = (a >= a0) & (a < a1) if a0 < a1 else (a >= a0) | (a < a1)
        m |= inside & (r >= r0) & (r < r1)
    return m & (q["lab"] == 0)


def index_map(q):
    """Per pixel: BG colour index (0..3), or -1 on floor."""
    out = np.full((gc.NT * gc.NT, gc.T, gc.T), -1, np.int8)
    for k, t in enumerate(q["idx"]):
        out[t] = q["ix"][k]
    return out.reshape(gc.NT, gc.NT, gc.T, gc.T).transpose(0, 2, 1, 3).reshape(gc.H, gc.W)


def prio_map(q, tiles):
    out = np.zeros((gc.NT * gc.NT, gc.T, gc.T), bool)
    out[q["idx"][tiles]] = True
    return out.reshape(gc.NT, gc.NT, gc.T, gc.T).transpose(0, 2, 1, 3).reshape(gc.H, gc.W)


def paste_hero(img, at, cover=None):
    """The 16x16 hero; cover (bool HxW) = BG pixels drawn over it (priority, colour 1-3)."""
    a = np.asarray(img).copy()
    hero = np.asarray(Image.open(HERO).convert("RGBA"))
    x, y = at
    for j in range(16):
        for i in range(16):
            if hero[j, i, 3] < 128:
                continue
            if cover is not None and cover[y + j, x + i]:
                continue
            a[y + j, x + i] = hero[j, i, :3]
    return Image.fromarray(a)


def f_states(q, arcs, hero_at):
    pals = q["pals"].copy()
    pals[0] = dim(pals[0])                          # BG 5: every coil safe and dim
    safe = paste_hero(eq.compose(q, pals=pals), hero_at)
    hz = bands(q, arcs)
    tile_pal = q["lab"].copy()
    tile_pal[hz] = 1                                # BG 6 + priority on the hazard coils
    hazard_bg = eq.compose(q, pals=pals, tile_pal=tile_pal)
    cover = prio_map(q, hz) & (index_map(q) > 0)
    hazard = paste_hero(hazard_bg, hero_at, cover)
    return safe, hazard, int(hz.sum())


def main():
    cfg = json.loads(Path(sys.argv[1]).read_text())
    out = Path(cfg["out"])
    out.mkdir(parents=True, exist_ok=True)
    stats = {}
    for c in cfg["e"]:
        q = eq.quantize(c["raw"])
        im = paste_hero(eq.compose(q), tuple(c.get("hero_at", [116, 200])))
        im.save(out / f"{c['id']}.png")
        stats[c["id"]] = {"raw_unique": q["raw_unique"], "unique": q["unique"],
                          "merge_err": q["merge_err"], "palettes": eq.hex_pals(q["pals"])}
    for c in cfg["f"]:
        q = eq.quantize(c["raw"])
        safe, hazard, n = f_states(q, c["arcs"], tuple(c["hero_at"]))
        safe.save(out / f"{c['id']}_safe.png")
        hazard.save(out / f"{c['id']}_hazard.png")
        pals = q["pals"].copy()
        pals[0] = dim(pals[0])
        stats[c["id"]] = {"raw_unique": q["raw_unique"], "unique": q["unique"],
                          "merge_err": q["merge_err"], "hazard_cells": n,
                          "palettes": eq.hex_pals(q["pals"]), "safe_body_BG5": eq.hex_pals(pals)["BG5 body"]}
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: {kk: v[kk] for kk in ("unique", "raw_unique", "merge_err")} for k, v in stats.items()}))


if __name__ == "__main__":
    main()
