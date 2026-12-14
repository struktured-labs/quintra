#!/usr/bin/env python3
"""Generate src/render/odd_art.{c,h}: the lane-13 "odd monster" bodies and
their large projectiles (OBJ, VRAM bank 1).

The art is GPT Image (gpt-image-2.6-sunburst) output quantized to the 4-colour
GBC sprite format. Quantized grids are committed in scripts/odd_art_grids.json
(colour index 0 transparent, 1 body, 2 outline/dark, 3 highlight); the raw
renders stay out of the repo.

  python3 scripts/gen_odd_art.py                  # JSON -> C
  python3 scripts/gen_odd_art.py --png OUT.png    # 8x preview sheet
  python3 scripts/gen_odd_art.py --from-gpt RAW   # re-quantize RAW/*.png -> JSON

Bank-1 OBJ layout (docs/superpowers/specs/2026-12-07-odd-monsters.md):
  slot A 112..119 and slot B 120..127 (the Hue Mimic): two 16x16 frames
  each (TL,TR,BL,BR of frame A, then frame B). Each stage loads at most one
  slot-A body. Slot B loads only in a room that holds a Hue Mimic
  (odd_slot_b_wanted), since late mini-bosses and the Hexa sanctum own
  120..127 in their own rooms.
  217..220 homing orb (2x2), 221/222 glaive quadrant (two spin frames),
  223 landing shadow / dirt mound half, 245 boulder quadrant, 246 mine
  quadrant, 247/248 lance pointing right (top-left, top-right; the bottom
  half is the top flipped), 249/250 lance pointing down (top-left,
  bottom-left; the right half is flipped), 251 aim-line dot. Quadrant
  shots draw as four flipped copies of one tile.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRIDS = ROOT / "scripts" / "odd_art_grids.json"

# name -> (enemy id, slot base). Must match content/src/ids.rs SPRITE_*.
BODIES = {
    "cinder_hopper": (45, 112),
    "rim_glaive": (46, 112),
    "hollow_censer": (47, 112),
    "grave_mole": (48, 112),
    "glass_knight": (49, 112),
    "rune_weaver": (50, 112),
    # Hand-drawn placeholder (no GPT render yet): frame A closed shell,
    # frame B open with the eye showing. quintra-art owns the redraw.
    "hue_mimic": (51, 120),
}
# Body -> raw render basename (v2 compact-silhouette prompts where better).
SOURCES = {"rim_glaive": "rim_glaive2", "hollow_censer": "hollow_censer2",
           "grave_mole": "grave_mole2", "glass_knight": "glass_knight2",
           "rune_weaver": "rune_weaver2"}
# Bodies whose busy texture reads better with the per-cell class vote.
VOTE = {"cinder_hopper"}
# Stage -> bodies loaded there (at most one per slot).
STAGE_BODIES = {
    2: ["cinder_hopper"],
    3: ["rim_glaive"],
    5: ["hollow_censer"],
    6: ["glass_knight"],
    7: ["grave_mole"],
    8: ["rune_weaver"],
}
# Slot B: loaded per room by odd_art_load_slot_b(), never per stage.
SLOT_B_BODY = "hue_mimic"
PREVIEW_PALS = {
    "cinder_hopper": [(0, 0, 0), (248, 96, 96), (128, 32, 32), (248, 208, 48)],
    "rim_glaive": [(0, 0, 0), (64, 96, 224), (32, 48, 160), (160, 192, 248)],
    "hollow_censer": [(0, 0, 0), (104, 88, 160), (24, 24, 48), (224, 176, 248)],
    "orb": [(0, 0, 0), (104, 88, 160), (24, 24, 48), (224, 176, 248)],
    "glaive": [(0, 0, 0), (64, 96, 224), (32, 48, 160), (160, 192, 248)],
    "grave_mole": [(0, 0, 0), (112, 168, 72), (32, 40, 32), (216, 224, 200)],
    "glass_knight": [(0, 0, 0), (64, 96, 224), (32, 48, 160), (160, 192, 248)],
    "rune_weaver": [(0, 0, 0), (232, 64, 88), (88, 16, 32), (255, 200, 200)],
    "hue_mimic": [(0, 0, 0), (224, 176, 112), (112, 64, 32), (240, 224, 160)],
    "boulder": [(0, 0, 0), (200, 104, 40), (88, 32, 16), (248, 208, 64)],
    "lance": [(0, 0, 0), (64, 96, 224), (32, 48, 160), (160, 192, 248)],
    "mine": [(0, 0, 0), (232, 64, 88), (88, 16, 32), (255, 200, 200)],
}


# Landing shadow, left half of a 16x6 ellipse (flipped for the right half).
# A flat dark oval is a UI marker, not character art.
SHADOW = [
    "00000000",
    "00000000",
    "00022222",
    "02222222",
    "22222222",
    "02222222",
    "00022222",
    "00000000",
]


# Aim-line dot for the Lance telegraph: a small diamond (UI marker).
BEAM_DOT = [
    "00000000",
    "00000000",
    "00022000",
    "00233200",
    "00233200",
    "00022000",
    "00000000",
    "00000000",
]

# Second shot block, loaded at ODD_TILE_BOULDER.
SHOTS2_BASE = 245


def tile_bytes(rows):
    out = []
    for row in rows:
        lo = hi = 0
        for x, ch in enumerate(row):
            v = int(ch)
            if v & 1:
                lo |= 0x80 >> x
            if v & 2:
                hi |= 0x80 >> x
        out += [lo, hi]
    return out


def cut(grid, w_tiles, h_tiles):
    tiles = []
    for ty in range(h_tiles):
        for tx in range(w_tiles):
            tiles.append([grid[ty * 8 + y][tx * 8:tx * 8 + 8] for y in range(8)])
    return tiles


def c_array(name, data):
    lines = [f"static const u8 {name}[{len(data)}] = {{"]
    for i in range(0, len(data), 16):
        lines.append("    " + ", ".join(f"0x{b:02X}" for b in data[i:i + 16]) + ",")
    lines.append("};")
    return "\n".join(lines)


def quadrant(grid16):
    return [row[:8] for row in grid16[:8]]


def lance_tiles(right):
    """`right` is the 16x16 lance pointing right, symmetric about row 8.
    Returns (H top-left, H top-right, V top-left, V bottom-left)."""
    down = ["".join(right[x][y] for x in range(16)) for y in range(16)]
    return ([r[:8] for r in right[:8]], [r[8:] for r in right[:8]],
            [r[:8] for r in down[:8]], [r[:8] for r in down[8:]])


def emit(g):
    parts = []
    for name in BODIES:
        data = []
        for f in g["bodies"][name]:
            for t in cut(f, 2, 2):
                data += tile_bytes(t)
        parts.append(c_array(f"odd_{name}", data))
    shots = []
    for t in cut(g["shots"]["orb"], 2, 2):
        shots += tile_bytes(t)
    for f in g["shots"]["glaive"]:
        shots += tile_bytes(quadrant(f))
    shots += tile_bytes(SHADOW)
    parts.append(c_array("odd_shots", shots))
    shots2 = tile_bytes(g["shots"]["boulder"]) + tile_bytes(g["shots"]["mine"])
    for t in lance_tiles(g["shots"]["lance"]):
        shots2 += tile_bytes(t)
    shots2 += tile_bytes(BEAM_DOT)
    parts.append(c_array("odd_shots2", shots2))

    loads = []
    for stage, names in sorted(STAGE_BODIES.items()):
        body = " ".join(
            f"set_sprite_data({BODIES[n][1]}, 8, odd_{n});" for n in names)
        loads.append(f"        case {stage}: {body} break;")
    c = f"""#pragma bank 33
// Generated by scripts/gen_odd_art.py from GPT Image art. Do not edit.
#include <gb/gb.h>
#include "render/odd_art.h"

BANKREF(odd_art_load)

/* Set by the Hue Mimic's placement for the room it is in; cleared on
   every room entry. */
u8 odd_slot_b_wanted;

{chr(10).join(parts)}

/* The Hue Mimic's frames into slot B, for a room that holds one. */
void odd_art_load_slot_b(void) BANKED {{
    VBK_REG = 1;
    set_sprite_data(ODD_SLOT_B, 8, odd_{SLOT_B_BODY});
    VBK_REG = 0;
}}

/* Loads this stage's odd bodies and the shared big-shot tiles into VRAM
   bank 1. Runs on every dungeon room entry and Pack resume. */
void odd_art_load(u8 stage) BANKED {{
    VBK_REG = 1;
    switch (stage) {{
{chr(10).join(loads)}
        default: break;
    }}
    if (odd_slot_b_wanted) set_sprite_data(ODD_SLOT_B, 8, odd_{SLOT_B_BODY});
    set_sprite_data(ODD_TILE_ORB, {len(shots) // 16}, odd_shots);
    set_sprite_data(ODD_TILE_BOULDER, {len(shots2) // 16}, odd_shots2);
    VBK_REG = 0;
}}
"""
    h = """// Generated by scripts/gen_odd_art.py. Do not edit.
#ifndef QUINTRA_ODD_ART_H
#define QUINTRA_ODD_ART_H
#include <gb/gb.h>
#include "core/types.h"

/* VRAM bank-1 OBJ tiles (draw with prop | 0x08). */
#define ODD_SLOT_A      112
#define ODD_SLOT_B      120
#define ODD_TILE_ORB    217   /* 2x2: 217..220 */
#define ODD_TILE_GLAIVE 221   /* quadrant, spin frames 221, 222 */
#define ODD_TILE_SHADOW 223   /* left half of a landing shadow (flip X) */
#define ODD_TILE_BOULDER 245  /* quadrant */
#define ODD_TILE_MINE   246   /* quadrant */
#define ODD_TILE_LANCE_H 247  /* 247 top-left, 248 top-right (flip Y below) */
#define ODD_TILE_LANCE_V 249  /* 249 top-left, 250 bottom-left (flip X right) */
#define ODD_TILE_DOT    251   /* aim-line dot */

extern u8 odd_slot_b_wanted;

BANKREF_EXTERN(odd_art_load)
void odd_art_load(u8 stage) BANKED;
void odd_art_load_slot_b(void) BANKED;

#endif
"""
    (ROOT / "src/render/odd_art.c").write_text(c)
    (ROOT / "src/render/odd_art.h").write_text(h)


def quad_full(q8):
    top = [r + r[::-1] for r in q8]
    return top + top[::-1]


def preview(g, out):
    from PIL import Image
    rows = []
    for name in BODIES:
        rows.append([(f, PREVIEW_PALS[name]) for f in g["bodies"][name]])
    rows.append([(g["shots"]["orb"], PREVIEW_PALS["orb"])]
                + [(quad_full(quadrant(f)), PREVIEW_PALS["glaive"])
                   for f in g["shots"]["glaive"]]
                + [(quad_full(g["shots"]["boulder"]), PREVIEW_PALS["boulder"]),
                   (quad_full(g["shots"]["mine"]), PREVIEW_PALS["mine"]),
                   (g["shots"]["lance"], PREVIEW_PALS["lance"]),
                   (["".join(g["shots"]["lance"][x][y] for x in range(16))
                     for y in range(16)], PREVIEW_PALS["lance"])])
    cols = max(len(r) for r in rows)
    im = Image.new("RGB", (cols * 20 + 4, len(rows) * 20 + 4), (140, 150, 140))
    for r, row in enumerate(rows):
        for c, (grid, pal) in enumerate(row):
            for y, line in enumerate(grid):
                for x, ch in enumerate(line):
                    if ch != "0":
                        im.putpixel((4 + c * 20 + x, 4 + r * 20 + y), pal[int(ch)])
    im.resize((im.width * 8, im.height * 8), Image.NEAREST).save(out)


# ---------------------------------------------------------------- quantizer

def _components(mask):
    import numpy as np
    from scipy import ndimage
    lab, n = ndimage.label(mask)
    return lab, n


def _sprite_mask(a):
    import numpy as np
    from scipy import ndimage
    a = a.astype(int)
    lum = (a[..., 0] * 3 + a[..., 1] * 6 + a[..., 2]) / 10
    spread = a.max(-1) - a.min(-1)
    # Dark backdrop + soft glow halo are background; keep saturated or
    # bright art, plus the black outline enclosed by it.
    # Background = the sheet's border colour (GPT gives white or near-black
    # backdrops despite the prompt); everything far from it is art.
    border = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3),
                             a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    dist = np.abs(a - bg).sum(-1)
    if bg.sum() > 600:          # white backdrop: crisp art, no glow halo
        fg = dist > 60
        fg = ndimage.binary_closing(fg, iterations=3)
    else:
        fg = (lum > 70) | ((spread > 60) & (lum > 45))
        fg = ndimage.binary_closing(fg, iterations=22)
    fg = ndimage.binary_fill_holes(fg)
    lab, n = ndimage.label(fg)
    sizes = ndimage.sum(fg, lab, range(1, n + 1))
    keep = np.zeros_like(fg)
    for i, s in enumerate(sizes):
        if s > 0.01 * sizes.max():
            keep |= lab == (i + 1)
    # the outline ring around the art
    return keep, lum


def _classes(a, mask, lum):
    """Per-pixel class inside the mask: 2 dark/outline, 1 body, 3 highlight.
    Thresholds come from the sprite's own luminance spread."""
    import numpy as np
    vals = lum[mask]
    lo = np.quantile(vals, 0.18)
    hi = np.quantile(vals, 0.88)
    cls = np.zeros(lum.shape, int)
    cls[mask] = 1
    cls[mask & (lum <= lo)] = 2
    cls[mask & (lum >= hi)] = 3
    return cls


def _reduce(cls, box, n=16):
    import numpy as np
    y0, y1, x0, x1 = box
    side = max(y1 - y0, x1 - x0)
    out = np.zeros((n, n), int)
    for y in range(n):
        for x in range(n):
            ys = slice(max(0, y0 + y * side // n), max(0, y0 + (y + 1) * side // n))
            xs = slice(max(0, x0 + x * side // n), max(0, x0 + (x + 1) * side // n))
            blk = cls[ys, xs].ravel()
            if blk.size == 0:
                continue
            cnt = np.bincount(blk, minlength=4).astype(float) / blk.size
            if cnt[0] > 0.6:
                continue
            cnt[0] = 0
            cnt[2] *= 1.4      # keep thin outlines and eyes
            cnt[3] *= 1.6      # keep small highlights
            out[y, x] = int(np.argmax(cnt))
    # a 1-px dark rim wherever the silhouette meets transparency
    o = out.copy()
    for y in range(n):
        for x in range(n):
            if out[y, x] == 1 and any(
                    not (0 <= y + dy < n and 0 <= x + dx < n) or not out[y + dy, x + dx]
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                o[y, x] = 2
    return ["".join(str(int(v)) for v in r) for r in o]


def _down(a, mask, box, n=16):
    """Box-filter the art (RGB + coverage) to n x n, then give it a GBC
    four-colour reading: transparent, dark, body, highlight by luminance
    rank inside the shrunk silhouette, plus a 1-px dark rim."""
    import numpy as np
    from PIL import Image
    y0, y1, x0, x1 = box
    pad = max(0, -y0, -x0, y1 - a.shape[0], x1 - a.shape[1])
    if pad:
        a = np.pad(a, ((pad, pad), (pad, pad), (0, 0)))
        mask = np.pad(mask, pad)
        y0, y1, x0, x1 = y0 + pad, y1 + pad, x0 + pad, x1 + pad
    rgb = Image.fromarray(a[y0:y1, x0:x1].astype("uint8"))
    cov = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype("uint8"))
    m = np.array(cov.resize((n, n), Image.BOX)) > 110
    c = np.array(rgb.resize((n, n), Image.BOX)).astype(int)
    lum = (c[..., 0] * 3 + c[..., 1] * 6 + c[..., 2]) / 10
    vals = lum[m]
    lo, hi = np.quantile(vals, 0.22), np.quantile(vals, 0.82)
    out = np.zeros((n, n), int)
    out[m] = 1
    out[m & (lum <= lo)] = 2
    out[m & (lum >= hi)] = 3
    o = out.copy()
    for y in range(n):
        for x in range(n):
            if out[y, x] and any(
                    not (0 <= y + dy < n and 0 <= x + dx < n) or not out[y + dy, x + dx]
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                o[y, x] = 2
    return ["".join(str(int(v)) for v in r) for r in o]


def _frames(path, k, vote=False):
    """Split a sheet into k left-to-right objects; return 16x16 grids with a
    shared scale so frames of one body stay the same size."""
    import numpy as np
    from PIL import Image
    a = np.array(Image.open(path).convert("RGB"))
    mask, lum = _sprite_mask(a)
    w = a.shape[1]
    boxes = []
    for i in range(k):
        sub = np.zeros_like(mask)
        sub[:, i * w // k:(i + 1) * w // k] = mask[:, i * w // k:(i + 1) * w // k]
        ys, xs = np.nonzero(sub)
        boxes.append([ys.min(), ys.max() + 1, xs.min(), xs.max() + 1])
    side = max(max(b[1] - b[0], b[3] - b[2]) for b in boxes) + 4
    grids = []
    for b in boxes:
        # bottom-anchor bodies: shared side, feet on the last row
        y1 = b[1] + 2
        cx = (b[2] + b[3]) // 2
        sub = np.zeros_like(mask)
        sub[:, b[2]:b[3]] = mask[:, b[2]:b[3]]
        if vote:
            cls = _classes(a, sub, lum)
            grids.append(_reduce(cls, (y1 - side, y1,
                                       cx - side // 2, cx - side // 2 + side)))
            continue
        grids.append(_down(a, sub, (y1 - side, y1,
                                    cx - side // 2, cx - side // 2 + side)))
    return grids


def _bbox(grid):
    ys = [y for y, r in enumerate(grid) if r.strip("0")]
    xs = [x for x in range(len(grid[0])) if any(r[x] != "0" for r in grid)]
    return ys[0], ys[-1], xs[0], xs[-1]


def _window(grid, top, left, h, w):
    n = len(grid)
    return ["".join(grid[y][x] if 0 <= y < n and 0 <= x < n else "0"
                    for x in range(left, left + w))
            for y in range(top, top + h)]


def centred_quadrant(grid):
    """Top-left 8x8 quadrant about the art's own centre (drawn 4x mirrored)."""
    y0, y1, x0, x1 = _bbox(grid)
    cy, cx = (y0 + y1 + 1) // 2, (x0 + x1 + 1) // 2
    return _window(grid, cy - 8, cx - 8, 8, 8)


def symmetric_lance(grid):
    """16x16 lance pointing right, top half mirrored into the bottom."""
    y0, y1, x0, x1 = _bbox(grid)
    cy = (y0 + y1 + 1) // 2
    cx = (x0 + x1 + 1) // 2
    top = _window(grid, cy - 8, cx - 8, 8, 16)
    return top + top[::-1]


def from_gpt(raw):
    raw = Path(raw)
    g = {"note": "Colour indices (0 transparent, 1 body, 2 outline/dark, "
                 "3 highlight); quantized from gpt-image-2.6-sunburst renders "
                 "by scripts/gen_odd_art.py --from-gpt.",
         "bodies": {}, "shots": {}}
    if GRIDS.exists():
        g = json.loads(GRIDS.read_text())
    for name in BODIES:
        sheet = raw / f"{SOURCES.get(name, name)}_0.png"
        if sheet.exists():
            g["bodies"][name] = _frames(sheet, 2, vote=name in VOTE)
    proj = raw / "projectiles_0.png"
    if proj.exists():
        icons = _frames(proj, 6)
        g["shots"]["orb"] = icons[0]
        g["shots"]["glaive"] = [icons[1], [r[::-1] for r in icons[1]]]
        g["shots"]["boulder"] = centred_quadrant(icons[2])
        g["shots"]["mine"] = centred_quadrant(icons[4])
        g["shots"]["lance"] = symmetric_lance(icons[3])
    GRIDS.write_text(json.dumps(g, indent=1) + "\n")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--from-gpt"]:
        from_gpt(args[1])
        return
    g = json.loads(GRIDS.read_text())
    if args[:1] == ["--png"]:
        preview(g, args[1])
        return
    emit(g)


if __name__ == "__main__":
    main()
