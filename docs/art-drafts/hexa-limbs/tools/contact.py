"""Contact sheet for #1300 step 3, plus an independent recount of the tile budget from the saved
final cells (final/*.pkl), not from assemble.py's own numbers."""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base as B  # noqa: E402
import arrow as A  # noqa: E402
from boxes import BOXES  # noqa: E402

HERE = B.HERE
LIMBS = ("wolf", "crow", "wasp", "lizard", "fish", "tail")
NAMES = {"wolf": "Wolf head", "crow": "Crow head", "wasp": "Wasp head", "lizard": "Lizard head",
         "fish": "Fish head", "tail": "Flame tail"}
BG, FG, DIM, GOLD = (20, 20, 34), (235, 235, 240), (170, 170, 185), (255, 220, 140)


def font(n, bold=False):
    return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf", n)


def recount(q):
    body = B.body_tiles(q)
    per, allnew = {}, set()
    for limb in LIMBS:
        per[limb] = {}
        limb_set = set()
        for pose in ("telegraph", "attack"):
            cells = pickle.loads((HERE / f"final/{limb}_{pose}.pkl").read_bytes())
            g = B.cell_grid(q)
            x0, y0, x1, y1 = BOXES[limb]
            assert all(x0 <= tx < x1 and y0 <= ty < y1 for ty, tx in cells), "cell outside box"
            for (ty, tx), v in cells.items():
                if v[0] == "art":
                    assert v[2].shape == (8, 8) and v[2].min() >= 0 and v[2].max() <= 3
            new = {B.canon(ix) for k, p, ix in cells.values() if k == "art" and B.canon(ix) not in body}
            changed = sum(1 for (ty, tx), v in cells.items()
                          if v[0] != g[ty][tx][0] or (v[0] == "art" and (v[1] != g[ty][tx][1] or not np.array_equal(v[2], g[ty][tx][2]))))
            per[limb][pose] = {"new_tiles": len(new), "map_cells_changed": changed}
            limb_set |= new
        per[limb]["limb_unique_new"] = len(limb_set)
        allnew |= limb_set
    return per, len(allnew), len(body)


def composite(q, pose):
    g = [row[:] for row in B.cell_grid(q)]
    for limb in LIMBS:
        for (ty, tx), v in pickle.loads((HERE / f"final/{limb}_{pose}.pkl").read_bytes()).items():
            g[ty][tx] = v
    return B.render_grid(g, q["pals"])


def main():
    q = B.load()
    per, total, nbody = recount(q)
    (HERE / "final/budget.json").write_text(json.dumps({"body_tiles": nbody, "limb_new_unique": total,
                                                        "per_limb": per}, indent=1))
    idle = Image.open(HERE / "refs/base_clean.png").convert("RGB")
    tele, atk = composite(q, "telegraph"), composite(q, "attack")
    tele.save(HERE / "final/arena_telegraph.png")
    atk.save(HERE / "final/arena_attack.png")

    W = 1960
    s = Image.new("RGB", (W, 3000), BG)
    d = ImageDraw.Draw(s)
    y = 18
    d.text((24, y), "Hexa Dragmar: limb poses (#1300 step 3). Draft for review, not wired in.", fill=FG, font=font(30, True))
    y += 44
    d.text((24, y), "Approved 2x2 F body unchanged. Each head and the tail: IDLE (the base) / TELEGRAPH (wind-up) / ATTACK. "
           "gpt-image-2.6-sunburst via sprite-eval, quantized onto the base's own five BG palettes.", fill=DIM, font=font(17))
    y += 40
    # whole arena, 2x, three states
    for k, (t, im) in enumerate((("ALL IDLE", idle), ("ALL TELEGRAPH", tele), ("ALL ATTACK", atk))):
        x = 24 + k * 652
        d.text((x, y), t, fill=GOLD, font=font(18, True))
        s.paste(im.resize((640, 576), Image.NEAREST), (x, y + 26))
    y += 26 + 576 + 30
    # per limb rows: 3x crops + 1x
    col = 0
    row_y = y
    for i, limb in enumerate(LIMBS):
        x0, y0, x1, y1 = BOXES[limb]
        pad = 1
        box = (max(0, (x0 - pad) * 8), max(0, (y0 - pad) * 8), min(320, (x1 + pad) * 8), min(288, (y1 + pad) * 8))
        crops = [idle.crop(box)] + [Image.open(HERE / f"final/{limb}_{p}.png").convert("RGB").crop(box) for p in ("telegraph", "attack")]
        w, h = crops[0].size
        sc = 2 if limb == "tail" else 3
        bx = 24 + col * 980
        p = per[limb]
        d.text((bx, row_y), f"{NAMES[limb]}", fill=GOLD, font=font(20, True))
        d.text((bx + 160, row_y + 3), f"new tiles: telegraph {p['telegraph']['new_tiles']}, attack {p['attack']['new_tiles']}, "
               f"limb total {p['limb_unique_new']} (shared)", fill=DIM, font=font(15))
        for k, (lab, im) in enumerate(zip(("IDLE", "TELEGRAPH", "ATTACK"), crops)):
            cx = bx + k * (w * sc + 14)
            d.text((cx, row_y + 28), lab, fill=FG, font=font(14))
            s.paste(im.resize((w * sc, h * sc), Image.NEAREST), (cx, row_y + 46))
            s.paste(im, (cx, row_y + 46 + h * sc + 8))
        hh = 46 + h * sc + 8 + h + 28
        if col == 1:
            row_y += max(hh, last_h)
        last_h = hh
        col = 1 - col
    y = row_y + 10
    # arrow
    d.text((24, y), "Off-screen head warning arrow (16x16 OBJ, 3 colours + transparent; 3 drawn directions, OBJ flips give all 8)",
           fill=GOLD, font=font(20, True))
    y += 32
    grids = json.loads((HERE / "arrow/grids.json").read_text())["raw_1"]
    gg = {k: np.array([[".123".index(c) for c in r] for r in v]) for k, v in grids.items()}
    eight = [gg["right"], gg["down_right"], gg["down"], gg["down_right"][:, ::-1], gg["right"][:, ::-1],
             gg["down_right"][::-1, ::-1], gg["down"][::-1], gg["down_right"][::-1]]
    ft = Image.fromarray(np.tile(B.eq.floor_tile().astype(np.uint8), (12, 12, 1)))
    for k, g8 in enumerate(eight):
        x = 24 + k * 120
        s.paste(ft.crop((0, 0, 96, 96)), (x, y))
        a6 = A.img(g8, 5)
        s.paste(a6, (x + 8, y + 8), a6)
        s.paste(ft.crop((0, 0, 32, 32)), (x + 32, y + 104))
        a1 = A.img(g8, 1)
        s.paste(a1, (x + 40, y + 112), a1)
    # the arrow at 1x on the real arena edge, next to the wasp's side
    ctx = tele.copy()
    a1 = A.img(gg["right"], 1)
    ctx.paste(a1, (300, 40), a1)
    s.paste(ctx.resize((320, 288)), (24 + 8 * 120 + 20, y - 10))
    d.text((24 + 8 * 120 + 350, y), "1x in the arena (right edge,\nwasp head off-screen to the right)", fill=DIM, font=font(15))
    y += 300
    # budget + sound note
    lines = [
        f"Tile budget: body {nbody} unique tiles; limb poses add {total} unique tiles (all 12 poses resident together, deduplicated across limbs).",
        f"Against the brief's ~320 tiles left after the body: {total} used, about {320 - total} left for the floor (2 patterns) and the HUD. Idle is the base art: 0 new tiles.",
        "A pose change only rewrites map + attribute cells (counts above in final/budget.json); tile data never changes mid-fight.",
        "Every tile uses one of the base's five art palettes (body, heart, orange, yellow, cool); no new palette.",
        "Sound cue (note, not built): a short rising 3-note chirp on the telegraph frame of whichever head is off-screen,",
        "pitched per head (wolf low, crow, wasp high, lizard, fish), the tail a low whoosh; it starts with the telegraph, so the",
        "warning keeps at least ARENA_CUE_MIN_WARN = 30 ticks before the hit, the same window as the arrow.",
    ]
    for ln in lines:
        d.text((24, y), ln, fill=FG, font=font(17))
        y += 26
    s = s.crop((0, 0, W, y + 20))
    s.save(HERE / "contact_sheet.png")
    print(HERE / "contact_sheet.png", s.size, "body", nbody, "new", total)
    print(json.dumps(per))


if __name__ == "__main__":
    main()
