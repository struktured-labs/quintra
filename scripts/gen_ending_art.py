#!/usr/bin/env python3
"""Generate src/render/ending_art.{c,h}: the animated ending's scene (#326).

The art is GPT Image (gpt-image-2.6-sunburst) output from
scripts/gen_ending_gpt.py, quantized to GBC 4-colour cells. The quantized
grids are committed in scripts/ending_art_grids.json; the raw renders stay
out of the repo (tmp/ending_raw/).

  python3 scripts/gen_ending_art.py                  # JSON -> C
  python3 scripts/gen_ending_art.py --check          # fail if C is stale
  python3 scripts/gen_ending_art.py --png OUT.png    # night + dawn preview
  python3 scripts/gen_ending_art.py --from-gpt RAW   # RAW/*.png -> JSON

Scene (20x18 cells, BG palettes):
  rows 0-2  sky band 1 (pal 1)   rows 3-5  band 2 (pal 2)
  rows 6-8  sky band 3 (pal 3)   rows 9-10 band 4 (pal 4)
  rows 11-13 hills (pal 5)       rows 14-17 ground / text (pal 0)
Sky band colour 0 is the sky, 1 the stars (fades into the sky at dawn),
2 the Rift glow, 3 cream (Rift core and text). The Rift is a 2x9 cell strip
(cols 9-10, rows 2-10) drawn in its band's palette, with four shrink steps
and an empty fifth. The sunrise is a 17-step palette ramp, not tile swaps.

VRAM: BG tiles in bank 0 from index ENDING_BG_FIRST (after the font, 0..36,
and the punctuation scratch tiles, 40..48). OBJ tiles in VRAM bank 1 from
ENDING_OBJ_FIRST: the 24x24 sun (3x3, row-major) then two spark poses.
Every room entry reloads both ranges (scripts/test_ending.py checks VRAM
against a ROM without the ending).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRIDS = ROOT / "scripts" / "ending_art_grids.json"
OUT_C = ROOT / "src" / "render" / "ending_art.c"
OUT_H = ROOT / "src" / "render" / "ending_art.h"
BANK = 34

BG_FIRST = 49
OBJ_FIRST = 40
W, H = 20, 18
RIFT_X, RIFT_Y, RIFT_ROWS = 9, 2, 9
RIFT_W_PX, RIFT_H_PX = 16, RIFT_ROWS * 8
HILL_Y, HILL_ROWS = 11, 3
# Rift shrink steps: (height px, width scale) around the strip's centre.
RIFT_STEPS = ((72, 1.0), (48, 0.75), (32, 0.5), (16, 0.35))  # 8-px aligned: fewer tiles
STEPS = 17            # palette ramp steps, night (0) -> dawn (16)


def band_of(row):
    if row <= 2:
        return 1
    if row <= 5:
        return 2
    if row <= 8:
        return 3
    if row <= 10:
        return 4
    if row <= 13:
        return 5
    return 0


# ------------------------------------------------------------------ palettes
# (r, g, b) 5-bit. Night -> dawn per slot; slot 0 is the ground + text.
CREAM = (31, 30, 24)
NIGHT = {
    1: [(1, 1, 7), (20, 20, 28), (24, 8, 30), CREAM],
    2: [(3, 2, 10), (18, 18, 26), (24, 8, 30), CREAM],
    3: [(5, 3, 13), (16, 15, 24), (24, 8, 30), CREAM],
    4: [(8, 4, 15), (14, 12, 22), (24, 8, 30), CREAM],
    5: [(8, 4, 15), (5, 10, 7), (2, 6, 5), (1, 3, 3)],
    0: [(2, 6, 5), (5, 10, 7), (1, 3, 3), CREAM],
}
DAWN = {
    1: [(9, 10, 22), (9, 10, 22), (31, 31, 31), CREAM],
    2: [(20, 11, 21), (20, 11, 21), (31, 31, 31), CREAM],
    3: [(29, 17, 13), (29, 17, 13), (31, 31, 31), CREAM],
    4: [(31, 26, 16), (31, 26, 16), (31, 31, 31), CREAM],
    5: [(31, 26, 16), (14, 24, 8), (7, 16, 6), (3, 9, 4)],
    0: [(7, 16, 6), (14, 24, 8), (3, 9, 4), CREAM],
}
SLOTS = (0, 1, 2, 3, 4, 5)
OBJ_SUN = [(0, 0, 0), (31, 20, 2), (28, 9, 1), (31, 30, 20)]
OBJ_MAGENTA = [(0, 0, 0), (30, 6, 26), (16, 2, 14), (31, 26, 31)]
OBJ_STAR = [(0, 0, 0), (22, 22, 31), (14, 10, 26), (31, 31, 31)]


def ramp(slot, step):
    a, b = NIGHT[slot], DAWN[slot]
    return [tuple(int(round(x + (y - x) * step / (STEPS - 1))) for x, y in zip(ca, cb))
            for ca, cb in zip(a, b)]


def bgr555(c):
    r, g, b = c
    return (b << 10) | (g << 5) | r


def rgb8(c):
    return tuple(v * 255 // 31 for v in c)


# ------------------------------------------------------------------ grids

def load():
    return json.loads(GRIDS.read_text())


def grid(rows):
    return [[int(ch) for ch in r] for r in rows]


def scale_grid(g, h, wscale, out_w, out_h):
    """Nearest-neighbour shrink of the Rift around the strip centre."""
    sh, sw = len(g), len(g[0])
    w = max(2, int(round(sw * wscale)))
    out = [[0] * out_w for _ in range(out_h)]
    y0 = (out_h - h) // 2
    x0 = (out_w - w) // 2
    for y in range(h):
        for x in range(w):
            out[y0 + y][x0 + x] = g[y * sh // h][x * sw // w]
    return out


def tile_bytes(px):
    """8x8 colour indices -> 16 GB 2bpp bytes."""
    out = []
    for row in px:
        lo = hi = 0
        for x, v in enumerate(row):
            if v & 1:
                lo |= 0x80 >> x
            if v & 2:
                hi |= 0x80 >> x
        out += [lo, hi]
    return out


def cell(g, cx, cy):
    return [g[cy * 8 + y][cx * 8:cx * 8 + 8] for y in range(8)]


STARS = (  # (col, row, kind) kind 0 = dot, 1 = twinkle. Clear of the text
    (1, 0, 0), (4, 2, 1), (6, 0, 0), (15, 0, 1), (18, 2, 0),  # row, the
    (2, 4, 0), (5, 5, 0), (13, 3, 1), (16, 5, 0), (19, 4, 0),  # Rift and
    (0, 7, 1), (3, 8, 0), (14, 7, 0), (17, 8, 1), (1, 10, 0),  # the sun's
    (18, 10, 0), (12, 0, 0),                                   # path.
)
STAR_PX = (
    [[0] * 8 for _ in range(3)] + [[0, 0, 0, 1, 0, 0, 0, 0]] + [[0] * 8 for _ in range(4)],
    [[0, 0, 0, 0, 0, 0, 0, 0],
     [0, 0, 0, 1, 0, 0, 0, 0],
     [0, 0, 0, 1, 0, 0, 0, 0],
     [0, 1, 1, 1, 1, 1, 0, 0],
     [0, 0, 0, 1, 0, 0, 0, 0],
     [0, 0, 0, 1, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0],
     [0, 0, 0, 0, 0, 0, 0, 0]],
)


def build(g):
    pool = []          # list of 16-byte tiles
    index = {}

    def tid(px):
        b = tuple(tile_bytes(px))
        if b not in index:
            index[b] = BG_FIRST + len(pool)
            pool.append(b)
        return index[b]

    blank = tid([[0] * 8 for _ in range(8)])
    tmap = [[blank] * W for _ in range(H)]
    attr = [[band_of(y)] * W for y in range(H)]
    for x, y, k in STARS:
        tmap[y][x] = tid(STAR_PX[k])
    hills = grid(g["hills"])
    for cy in range(HILL_ROWS):
        for cx in range(W):
            tmap[HILL_Y + cy][cx] = tid(cell(hills, cx, cy))
    rift = grid(g["rift"])
    steps = []
    for h, ws in RIFT_STEPS:
        sg = scale_grid(rift, h, ws, RIFT_W_PX, RIFT_H_PX)
        steps.append([[tid(cell(sg, cx, cy)) for cx in range(2)] for cy in range(RIFT_ROWS)])
    steps.append([[blank, blank] for _ in range(RIFT_ROWS)])
    for cy in range(RIFT_ROWS):
        for cx in range(2):
            tmap[RIFT_Y + cy][RIFT_X + cx] = steps[0][cy][cx]
    assert BG_FIRST + len(pool) <= 128, f"BG pool too big: {len(pool)} tiles"
    # OBJ: sun 3x3 then two spark poses.
    sun = grid(g["sun"])
    obj = [tile_bytes(cell(sun, cx, cy)) for cy in range(3) for cx in range(3)]
    for pose in ("spark_a", "spark_b"):
        obj.append(tile_bytes(grid(g[pose])))
    return pool, tmap, attr, steps, obj, blank


def carr(name, data, per=16, typ="uint8_t"):
    lines = [f"const {typ} {name}[{len(data)}] = {{"]
    for i in range(0, len(data), per):
        lines.append("    " + ", ".join(
            (f"0x{v:04X}" if typ == "uint16_t" else f"0x{v:02X}") for v in data[i:i + per]) + ",")
    lines.append("};")
    return "\n".join(lines)


def emit():
    g = load()
    pool, tmap, attr, steps, obj, blank = build(g)
    ramp_words = [bgr555(c) for s in range(STEPS) for slot in SLOTS for c in ramp(slot, s)]
    h = f"""// Generated by scripts/gen_ending_art.py from scripts/ending_art_grids.json.
// Do not edit by hand. Art: GPT Image (gpt-image-2.6-sunburst), quantized.
#ifndef QUINTRA_RENDER_ENDING_ART_H
#define QUINTRA_RENDER_ENDING_ART_H

#include <gb/gb.h>
#include <stdint.h>

#define ENDING_ART_BANK {BANK}
#define ENDING_BG_FIRST {BG_FIRST}
#define ENDING_BG_COUNT {len(pool)}
#define ENDING_BG_BLANK {blank}
#define ENDING_OBJ_FIRST {OBJ_FIRST}
#define ENDING_OBJ_COUNT {len(obj)}
#define ENDING_OBJ_SUN {OBJ_FIRST}
#define ENDING_OBJ_SPARK_A {OBJ_FIRST + 9}
#define ENDING_OBJ_SPARK_B {OBJ_FIRST + 10}
#define ENDING_RIFT_X {RIFT_X}
#define ENDING_RIFT_Y {RIFT_Y}
#define ENDING_RIFT_ROWS {RIFT_ROWS}
#define ENDING_RIFT_STEPS {len(steps)}
#define ENDING_RAMP_STEPS {STEPS}
#define ENDING_RAMP_SLOTS {len(SLOTS)}

extern const uint8_t ending_bg_tiles[ENDING_BG_COUNT * 16];
extern const uint8_t ending_obj_tiles[ENDING_OBJ_COUNT * 16];
extern const uint8_t ending_map[20 * 18];
extern const uint8_t ending_attr[20 * 18];
// [step][row][col] tile ids for the Rift strip; the last step is empty sky.
extern const uint8_t ending_rift[ENDING_RIFT_STEPS * ENDING_RIFT_ROWS * 2];
// [step][slot 0..5][colour 0..3] BG palettes, night (0) to dawn (16).
extern const uint16_t ending_ramp[ENDING_RAMP_STEPS * ENDING_RAMP_SLOTS * 4];
extern const uint16_t ending_obj_sun_pal[4];
extern const uint16_t ending_obj_magenta_pal[4];
extern const uint16_t ending_obj_star_pal[4];

#endif
"""
    c = "\n\n".join([
        f"#pragma bank {BANK}\n// Generated by scripts/gen_ending_art.py from "
        "scripts/ending_art_grids.json.\n// Do not edit by hand.\n\n"
        "#include \"render/ending_art.h\"\n\nBANKREF(ending_art)",
        carr("ending_bg_tiles", [b for t in pool for b in t]),
        carr("ending_obj_tiles", [b for t in obj for b in t]),
        carr("ending_map", [v for r in tmap for v in r], 20),
        carr("ending_attr", [v for r in attr for v in r], 20),
        carr("ending_rift", [v for st in steps for r in st for v in r], 18),
        carr("ending_ramp", ramp_words, 8, "uint16_t"),
        carr("ending_obj_sun_pal", [bgr555(c) for c in OBJ_SUN], 4, "uint16_t"),
        carr("ending_obj_magenta_pal", [bgr555(c) for c in OBJ_MAGENTA], 4, "uint16_t"),
        carr("ending_obj_star_pal", [bgr555(c) for c in OBJ_STAR], 4, "uint16_t"),
    ]) + "\n"
    return h, c


def preview(out, scale=4):
    from PIL import Image
    g = load()
    pool, tmap, attr, steps, obj, blank = build(g)
    tiles = {BG_FIRST + i: t for i, t in enumerate(pool)}

    def px_of(tile_bytes_):
        rows = []
        for y in range(8):
            lo, hi = tile_bytes_[2 * y], tile_bytes_[2 * y + 1]
            rows.append([((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1) for x in range(8)])
        return rows

    frames = []
    for step, rift_step, sun_y in ((0, 0, None), (3, 2, None), (8, 4, 76), (16, 4, 60)):
        im = Image.new("RGB", (160, 144))
        m = [r[:] for r in tmap]
        for cy in range(RIFT_ROWS):
            for cx in range(2):
                m[RIFT_Y + cy][RIFT_X + cx] = steps[rift_step][cy][cx]
        pals = {s: ramp(s, step) for s in SLOTS}
        for cy in range(H):
            for cx in range(W):
                p = px_of(tiles[m[cy][cx]])
                pal = pals[attr[cy][cx]]
                for y in range(8):
                    for x in range(8):
                        im.putpixel((cx * 8 + x, cy * 8 + y), rgb8(pal[p[y][x]]))
        if sun_y is not None:
            for t in range(9):
                p = px_of(obj[t])
                for y in range(8):
                    for x in range(8):
                        sx, sy = 68 + (t % 3) * 8 + x, sun_y + (t // 3) * 8 + y
                        under = im.getpixel((sx, sy))
                        cy, cx = sy // 8, sx // 8
                        bgc = px_of(tiles[m[cy][cx]])[sy % 8][sx % 8]
                        if p[y][x] and bgc == 0:
                            im.putpixel((sx, sy), rgb8(OBJ_SUN[p[y][x]]))
                        else:
                            im.putpixel((sx, sy), under)
        for k, pose in enumerate((obj[9], obj[10])):
            p = px_of(pose)
            for y in range(8):
                for x in range(8):
                    if p[y][x]:
                        im.putpixel((60 + k * 32 + x, 30 + y), rgb8(OBJ_STAR[p[y][x]]))
        frames.append(im)
    sheet = Image.new("RGB", (len(frames) * 164, 144), (40, 40, 40))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * 164, 0))
    sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST).save(out)
    print(f"[ending-art] {len(pool)} BG tiles, {len(obj)} OBJ tiles -> {out}")


# ------------------------------------------------------------------ GPT quantizer

def from_gpt(raw):
    import numpy as np
    from PIL import Image
    raw = Path(raw)

    def rgb(name):
        return np.asarray(Image.open(raw / f"{name}.png").convert("RGB")).astype(int)

    def lum(a):
        return (a[..., 0] * 3 + a[..., 1] * 6 + a[..., 2]) / 10

    def bbox(mask):
        ys, xs = np.where(mask)
        return ys.min(), ys.max() + 1, xs.min(), xs.max() + 1

    def down(cls, w, h, empty=0.5, prio=(3, 2, 1)):
        """Area-vote a class map down to w x h; rarer bright classes win ties."""
        sh, sw = cls.shape
        out = np.zeros((h, w), int)
        for y in range(h):
            for x in range(w):
                blk = cls[y * sh // h:max(y * sh // h + 1, (y + 1) * sh // h),
                          x * sw // w:max(x * sw // w + 1, (x + 1) * sw // w)]
                cnt = np.bincount(blk.ravel(), minlength=4) / blk.size
                if cnt[0] >= empty:
                    continue
                best = max(prio, key=lambda k: (cnt[k] * (1.6 if k == 3 else 1.0)))
                out[y, x] = best
        return out

    rows = lambda a: ["".join(str(int(v)) for v in r) for r in a]
    out = {"note": "Colour indices quantized from gpt-image-2.6-sunburst renders "
                   "(scripts/gen_ending_gpt.py) by scripts/gen_ending_art.py --from-gpt. "
                   "rift: 0 sky 1 dim edge 2 glow 3 core; sun/spark: 0 clear 1 body "
                   "2 rim 3 highlight; hills: 0 sky 1 ridge 2 body 3 shadow."}

    # Rift: thin vertical crack -> 16x72, widened 3x so it reads at GBC size.
    a = rgb("rift")
    L = lum(a)
    cls = np.zeros(L.shape, int)
    spread = a.max(-1) - a.min(-1)
    cls[L > 40] = 1
    cls[(L > 70) & (a[..., 2] > 150)] = 2
    cls[(L > 200) & (spread < 60)] = 3
    y0, y1, x0, x1 = bbox(cls > 0)
    crop = cls[y0:y1, x0:x1]
    hpx = RIFT_H_PX
    wpx = 12
    g = down(crop, wpx, hpx, empty=0.6)
    pad = np.zeros((hpx, RIFT_W_PX), int)
    pad[:, (RIFT_W_PX - wpx) // 2:(RIFT_W_PX - wpx) // 2 + wpx] = g
    out["rift"] = rows(pad)

    # Sun -> 24x24.
    a = rgb("sun")
    L = lum(a)
    cls = np.zeros(L.shape, int)
    nonblack = L > 40
    cls[nonblack] = 1
    cls[nonblack & (a[..., 1] < 120)] = 2
    cls[nonblack & (L > 200)] = 3
    y0, y1, x0, x1 = bbox(nonblack)
    s = max(y1 - y0, x1 - x0)
    out["sun"] = rows(down(cls[y0:y0 + s, x0:x0 + s], 24, 24, empty=0.5))

    # Hills -> 160x24 strip (three tile rows). GPT drew a soft glow above
    # the ridge; the flat body colour (almost no red) is the real hill.
    a = rgb("hills")
    L = lum(a)
    body = (a[..., 0] < 40) & (a[..., 1] > 70)
    under = np.maximum.accumulate(body, axis=0)        # at or below the ridge
    cls = np.where(under, 2, 0)
    # Inner ridges where one hill overlaps another: bright lines in the body.
    cls[under & (L > 140)] = 1
    top = np.argmax(under.any(1))
    hg = down(cls[top:, :], 160, 24, empty=0.5, prio=(1, 2))
    # The silhouette's top pixel is the lit ridge, with a dark rim below it.
    for x in range(160):
        col = hg[:, x]
        ys = np.where(col > 0)[0]
        if ys.size:
            y = ys[0]
            hg[y, x] = 1
            if y + 1 < 24 and hg[y + 1, x] == 2:
                hg[y + 1, x] = 3
    out["hills"] = rows(hg)

    # Spark -> two 8x8 poses (full twinkle, and a tighter glint).
    a = rgb("spark")
    L = lum(a)
    cls = np.zeros(L.shape, int)
    nonblack = L > 40
    cls[nonblack] = 2
    cls[nonblack & (L > 90)] = 1
    cls[nonblack & (L > 215)] = 3
    y0, y1, x0, x1 = bbox(nonblack)
    s = max(y1 - y0, x1 - x0)
    sq = cls[y0:y0 + s, x0:x0 + s]
    out["spark_a"] = rows(down(sq, 8, 8, empty=0.6))
    small = down(sq, 6, 6, empty=0.6)
    b = np.zeros((8, 8), int)
    b[1:7, 1:7] = small
    out["spark_b"] = rows(b)
    GRIDS.write_text(json.dumps(out, indent=1) + "\n")
    print(f"[ending-art] wrote {GRIDS}")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--from-gpt"]:
        from_gpt(args[1])
        return
    if args[:1] == ["--png"]:
        preview(args[1])
        return
    h, c = emit()
    if args[:1] == ["--check"]:
        stale = [p for p, t in ((OUT_H, h), (OUT_C, c)) if not p.exists() or p.read_text() != t]
        if stale:
            raise SystemExit(f"[ending-art] stale: {', '.join(map(str, stale))}; "
                             "run python3 scripts/gen_ending_art.py")
        print("[ending-art] up to date")
        return
    OUT_H.write_text(h)
    OUT_C.write_text(c)
    print(f"[ending-art] wrote {OUT_H.name}, {OUT_C.name}")


if __name__ == "__main__":
    main()
