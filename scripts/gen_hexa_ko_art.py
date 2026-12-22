#!/usr/bin/env python3
"""Hexa Dragmar's broken heads (#1306 / #1300 death beat) -> src/render/hexa_ko_art.{c,h}.

Input: assets/hexa/ko/<head>.png, 48x48 indexed PNGs (index 0 = the sanctum
floor's dark, 1..3 = the head's BG palette colours 1..3). The art came from the
sprite-eval pipeline (gpt-image-2.6-sunburst, Claude judges only):
tools/sprite_eval/quintra-hexa-ko-heads.yaml.

At the kill a head breaks: its live cells are floored, then its broken art is
stamped over the head's centre. The art has no VRAM of its own. It goes into
the ids the fight no longer shows:
  * the head's own idle tiles (ids no other cell of the sanctum uses), and
  * the pose-only tiles (the TELEGRAPH / ATTACK cells), shared out in head order,
so a head's art may use at most len(own) + its pose share distinct tiles. A
blank 8x8 of the art is the floor and costs nothing. If the art needs more,
the closest tiles are merged until it fits (the merge error is printed).

  --import HEAD:RUN:ID ...  write assets/hexa/ko/<head>.png (HEAD debris:
                            debris.png, 8x8) from a sprite-eval run's candidate grid
  --check                   regenerate in memory and fail if the C differs
  --sheet PNG               a contact sheet: each head live, then broken, on the
                            floor, at 1x and 4x
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gen_hexa_sanctum as gs  # noqa: E402

SRC = ROOT / "assets" / "hexa" / "sanctum31.json"
ASSETS = ROOT / "assets" / "hexa" / "ko"
OUT_C = ROOT / "src" / "render" / "hexa_ko_art.c"
OUT_H = ROOT / "src" / "render" / "hexa_ko_art.h"
BANK = 54   # with hexa_fall.c; bank 50 filled with the boss bars (#1577-#1580)
SIZE = 48
CELLS = SIZE // 8
# Cart limb order (enemy_hexa.c), the five heads; the tail never breaks.
HEADS = ("wolf", "lizard", "crow", "fish", "wasp")
# The beat's order (hexa_fall.c reads HEXA_KO_ORDER): clockwise from the
# top-left, Wolfkin, Corvin, Vespine, Picsean, Sauran.
ORDER = (0, 2, 4, 3, 1)
# Each head's BG palette (1 orange, 2 cool, 3 yellow): its live face's.
HEAD_PAL = {"wolf": 1, "lizard": 2, "crow": 3, "fish": 2, "wasp": 3}
BODY_PAL = 5
PAL_KEY = {1: "bg1_orange", 2: "bg2_cool", 3: "bg3_yellow", 5: "bg5_body", 6: "bg6_heart"}


def rgb(c) -> tuple[int, int, int]:
    return tuple(c)


def sanctum():
    d = json.loads(SRC.read_text())
    tiles = d["tiles"]
    n1 = min(len(tiles), len(gs.B1_IDS))
    vram = [(1, gs.B1_IDS[i]) if i < n1 else (0, gs.B0_IDS[i - n1]) for i in range(len(tiles))]
    return d, vram


def in_box(name, d, x, y) -> bool:
    x0, y0, x1, y1 = d["boxes31"][name]
    return x0 <= x < x1 and y0 <= y < y1


def budgets(d):
    """Per head: the box cells to floor, and the tile indices its art may reuse."""
    where: dict[int, set] = {}
    for y, row in enumerate(d["cells"]):
        for x, (t, _a) in enumerate(row):
            owner = next((n for n in d["boxes31"] if in_box(n, d, x, y)), "body")
            where.setdefault(t, set()).add(owner)
    posed = {limb: {c[2][0] for pose in poses for c in pose} for limb, poses in d["poses"].items()}
    # A head's own tiles: drawn only in its box, and in no other limb's pose.
    own = {h: sorted(t for t, s in where.items() if s == {h}
                     and not any(t in p for limb, p in posed.items() if limb != h)) for h in HEADS}
    pose_only = sorted({c[2][0] for limb in d["poses"].values() for pose in limb for c in pose}
                       - set(where))
    # A head's own tile must not show in another limb's pose: the beat
    # returns every head to idle, but only its own box is floored.
    for h in HEADS:
        for limb, poses in d["poses"].items():
            if limb == h:
                continue
            for pose in poses:
                for x, y, (t, _a) in pose:
                    assert t not in own[h], f"{h}'s tile {t} is in {limb}'s pose at {x},{y}"
    # The beat breaks the heads in ORDER and each pops (its art floored)
    # before the head after next breaks, so at most two show at once: they
    # alternate between two halves of the pose-only tiles, the first half
    # with the free bank-0 ids the sanctum leaves.
    n1 = min(len(d["tiles"]), len(gs.B1_IDS))
    spare = [("b0", i) for i in gs.B0_IDS[len(d["tiles"]) - n1:]]
    half = (len(pose_only) + 1) // 2
    pools = [list(pose_only[:half]) + spare, list(pose_only[half:])]
    share = {HEADS[ORDER[k]]: pools[k & 1] for k in range(len(ORDER))}
    # The face: every cell of the head's box drawn in a head palette (not the
    # body's 5), and every cell on one of its own tiles (those ids get the
    # broken art). The beat floors these; the rest of the box is the coil.
    floor_cells = {h: [(x, y) for y, row in enumerate(d["cells"]) for x, (t, a) in enumerate(row)
                       if in_box(h, d, x, y) and t != d["floor_tile"]
                       and ((a & 7) != BODY_PAL or t in own[h])] for h in HEADS}
    return own, share, floor_cells


def import_grid(spec: str) -> None:
    head, run, cid = spec.split(":")
    assert head in HEADS + ("debris",), spec
    size = 8 if head == "debris" else SIZE
    data = json.loads((Path(run) / "candidates" / f"{cid}.json").read_text())
    rows = data["frames"][0]
    assert len(rows) == size and all(len(r) == size for r in rows), f"{spec}: not {size}x{size}"
    im = Image.new("P", (size, size), 0)
    put_palette(im, "wolf" if head == "debris" else head)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            im.putpixel((x, y), 0 if ch == "." else int(ch))
    ASSETS.mkdir(parents=True, exist_ok=True)
    out = ASSETS / f"{head}.png"
    im.save(out)
    print(f"[ko-art] {spec} -> {out.relative_to(ROOT)}")


def put_palette(im: Image.Image, head: str) -> None:
    d = json.loads(SRC.read_text())
    cols = [rgb(c) for c in d["palettes"][PAL_KEY[HEAD_PAL[head]]]]
    im.putpalette([v for c in cols for v in c])


def cut(im: Image.Image) -> list[tuple]:
    """The art as CELLS x CELLS tiles, each a 64-tuple of indices."""
    px = im.load()
    out = []
    for cy in range(CELLS):
        for cx in range(CELLS):
            out.append(tuple(px[cx * 8 + x, cy * 8 + y] for y in range(8) for x in range(8)))
    return out


def cut8(im: Image.Image) -> tuple:
    px = im.load()
    return tuple(px[x, y] for y in range(8) for x in range(8))


def dist(a, b) -> int:
    return sum(1 for p, q in zip(a, b) if p != q)


def fit(cells: list[tuple], budget: int):
    """Unique non-blank tiles, merged greedily to <= budget. Returns (tiles, cell -> tile or -1, err)."""
    blank = tuple([0] * 64)
    uniq: list[tuple] = []
    for c in cells:
        if c != blank and c not in uniq:
            uniq.append(c)
    weight = {u: sum(1 for c in cells if c == u) for u in uniq}
    alias = {u: u for u in uniq}
    err = 0
    live = list(uniq)
    while len(live) > budget:
        best = None
        for i, a in enumerate(live):
            for b in live[i + 1:]:
                cost = dist(a, b) * min(weight[a], weight[b])
                if best is None or cost < best[0]:
                    best = (cost, a, b)
        cost, a, b = best
        lo, hi = (a, b) if weight[a] <= weight[b] else (b, a)
        live.remove(lo)
        weight[hi] += weight[lo]
        for k, v in alias.items():
            if v == lo:
                alias[k] = hi
        err += cost
    index = {u: i for i, u in enumerate(live)}
    cmap = [-1 if c == blank else index[alias[c]] for c in cells]
    return live, cmap, err


def tile_2bpp(t: tuple) -> list[int]:
    out = []
    for y in range(8):
        lo = hi = 0
        for x in range(8):
            v = t[y * 8 + x]
            assert 0 <= v <= 3, v
            lo |= (v & 1) << (7 - x)
            hi |= ((v >> 1) & 1) << (7 - x)
        out += [lo, hi]
    return out


def load(head: str) -> Image.Image:
    im = Image.open(ASSETS / f"{head}.png")
    assert im.mode == "P" and im.size == (SIZE, SIZE), f"{head}: want a {SIZE}x{SIZE} indexed PNG"
    return im


def render() -> tuple[str, str, list[str]]:
    d, vram = sanctum()
    own, share, floor_cells = budgets(d)
    report = []
    data, ids, maps, pops, origin, floors, fofs, counts = [], [], [], [], [], [], [0], []
    def slot(x):
        return (0, x[1]) if isinstance(x, tuple) else vram[x]

    for h in HEADS:
        pool = own[h] + share[h]
        tiles, cmap, err = fit(cut(load(h)), len(pool))
        report.append(f"{h}: {len(tiles)} tiles of {len(pool)} ({len(own[h])} own + {len(share[h])} pose), "
                      f"merge error {err}, {len(floor_cells[h])} cells floored")
        counts.append(len(tiles))
        for t, ti in zip(tiles, pool):
            data += tile_2bpp(t)
            bank, vid = slot(ti)
            ids += [vid, bank]
        pal = HEAD_PAL[h]
        for c in cmap:
            if c < 0:
                maps += [0xFF, 0]
            else:
                bank, vid = slot(pool[c])
                maps += [vid, pal | (0x08 if bank else 0)]
        cx, cy = d["centres"][h]
        ox, oy = max(0, round(cx / 8 - CELLS / 2)), max(0, round(cy / 8 - CELLS / 2))
        ox, oy = min(ox, gs.N - CELLS), min(oy, gs.N - CELLS)
        origin += [ox, oy]
        # After the pop the box is the idle sanctum again, with the face gone.
        face = set(floor_cells[h])
        for yy in range(oy, oy + CELLS):
            for xx in range(ox, ox + CELLS):
                t, a = d["cells"][yy][xx]
                if (xx, yy) in face or t == d["floor_tile"]:
                    pops += [0xFF, 0]
                else:
                    # A restored cell must not show an id some head's art reuses.
                    assert not any(t in own[g] for g in HEADS), f"{h} pop restores {t} at {xx},{yy}"
                    bank, vid = vram[t]
                    pops += [vid, (a & 0x67) | (0x08 if bank else 0)]
        for x, y in floor_cells[h]:
            floors += [x, y]
        fofs.append(len(floors) // 2)
    fbank, fvid = vram[d["floor_tile"]]
    fattr = d["cells"][0][0][1]
    for y, row in enumerate(d["cells"]):
        for x, (t, a) in enumerate(row):
            if t == d["floor_tile"]:
                fattr = a
                break
    floor_attr = (fattr & 0x67) | (0x08 if fbank else 0)
    tofs = [0]
    for n in counts:
        tofs.append(tofs[-1] + n)
    c = [f"#pragma bank {BANK}\n// Generated by scripts/gen_hexa_ko_art.py from assets/hexa/ko/."
         " Do not edit.\n", '#include "render/hexa_ko_art.h"\n\n']
    c.append(gs.arr("hexa_ko_tiles", "unsigned char", data))
    c.append(gs.arr("hexa_ko_ids", "unsigned char", ids, 16, "{}"))
    c.append(gs.arr("hexa_ko_tile_ofs", "unsigned char", tofs, 16, "{}"))
    c.append(gs.arr("hexa_ko_map", "unsigned char", maps, 12))
    c.append(gs.arr("hexa_ko_pop", "unsigned char", pops, 12))
    c.append(gs.arr("hexa_ko_origin", "unsigned char", origin, 10, "{}"))
    c.append(gs.arr("hexa_ko_floor", "unsigned char", floors, 16, "{}"))
    c.append(gs.arr("hexa_ko_floor_ofs", "unsigned char", fofs, 16, "{}"))
    pal_words = []
    for h in HEADS:
        pal_words += [gs.bgr555(col) for col in d["palettes"][PAL_KEY[HEAD_PAL[h]]]]
    c.append(gs.arr("hexa_ko_pal", "unsigned int", pal_words, 8, "0x{:04X}"))
    deb = Image.open(ASSETS / "debris.png")
    assert deb.mode == "P" and deb.size == (8, 8), "debris: want an 8x8 indexed PNG"
    c.append(gs.arr("hexa_ko_debris", "unsigned char", tile_2bpp(cut8(deb))))
    h = f"""// Generated by scripts/gen_hexa_ko_art.py. Do not edit.
#ifndef QUINTRA_RENDER_HEXA_KO_ART_H
#define QUINTRA_RENDER_HEXA_KO_ART_H

// Hexa Dragmar's five broken heads (#1306), in cart limb order (0 Wolfkin,
// 1 Sauran, 2 Corvin, 3 Picsean, 4 Vespine). Bank {BANK}, read only by
// hexa_fall.c, which shares the bank.
#define HEXA_KO_HEADS {len(HEADS)}
#define HEXA_KO_CELLS {CELLS}          // a head's art is CELLS x CELLS cells
// The beat breaks them in this order; heads k and k+2 share VRAM ids, so a
// head's art must be floored before the head two later loads its tiles.
#define HEXA_KO_ORDER {{ {", ".join(str(o) for o in ORDER)} }}
#define HEXA_KO_FLOOR_ID {fvid}        // the sanctum floor tile and its attr
#define HEXA_KO_FLOOR_ATTR {floor_attr}

// Head h's tiles are hexa_ko_tile_ofs[h] .. [h+1]-1: 16 bytes each in
// hexa_ko_tiles, and (VRAM id, VRAM bank) each in hexa_ko_ids.
extern const unsigned char hexa_ko_tiles[{len(data)}];
extern const unsigned char hexa_ko_ids[{len(ids)}];
extern const unsigned char hexa_ko_tile_ofs[{len(tofs)}];
// Per head CELLS*CELLS (tile id, attr) pairs; id 0xFF is floor.
extern const unsigned char hexa_ko_map[{len(maps)}];
// The same boxes once the head pops: the idle sanctum with the face floored.
extern const unsigned char hexa_ko_pop[{len(pops)}];
// Per head the art's top-left cell (x, y) in the 31x31 sanctum.
extern const unsigned char hexa_ko_origin[{len(origin)}];
// Head h floors cells hexa_ko_floor_ofs[h] .. [h+1]-1, each (x, y): its live
// face's cells, whose tiles the art then reuses.
extern const unsigned char hexa_ko_floor[{max(1, len(floors))}];
extern const unsigned char hexa_ko_floor_ofs[{len(fofs)}];
// Per head its BG palette's 4 colours (the debris flies in them).
extern const unsigned int hexa_ko_pal[{4 * len(HEADS)}];
// The debris chunk: one 8x8 OBJ tile (index 0 clear, 1 dark .. 3 light).
extern const unsigned char hexa_ko_debris[16];

#endif
"""
    return "".join(c), h, report


def sheet(path: Path) -> None:
    d, _ = sanctum()
    live = ROOT / "assets" / "hexa" / "refs"
    floor = Image.open(live / "floor.png").convert("RGB")
    sc, pad = 4, 8
    out = Image.new("RGB", (len(HEADS) * (2 * SIZE * sc + 3 * pad) + pad, SIZE * sc + 2 * pad + SIZE + pad),
                    (24, 24, 48))
    x = pad
    for h in HEADS:
        a = Image.open(live / f"{h}_live.png").convert("RGB")
        b = floor.crop((0, 0, SIZE, SIZE))
        ko = load(h).convert("RGB")
        px, kp = b.load(), load(h).load()
        kr = ko.load()
        for yy in range(SIZE):
            for xx in range(SIZE):
                if kp[xx, yy]:
                    px[xx, yy] = kr[xx, yy]
        for im in (a, b):
            out.paste(im.resize((SIZE * sc, SIZE * sc), Image.NEAREST), (x, pad))
            out.paste(im, (x, SIZE * sc + 2 * pad))
            x += SIZE * sc + pad
        x += pad
    out.save(path)
    print(f"[ko-art] sheet -> {path}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--import", dest="imports", nargs="*", default=[])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--sheet", type=Path)
    a = ap.parse_args()
    for spec in a.imports:
        import_grid(spec)
    if a.sheet:
        sheet(a.sheet)
    c, h, report = render()
    for line in report:
        print(f"[ko-art] {line}")
    if a.check:
        if OUT_C.read_text() != c or OUT_H.read_text() != h:
            print("[ko-art] src/render/hexa_ko_art.{c,h} are stale: run scripts/gen_hexa_ko_art.py",
                  file=sys.stderr)
            return 1
        print("[ko-art] up to date")
        return 0
    OUT_C.write_text(c)
    OUT_H.write_text(h)
    print(f"[ko-art] wrote {OUT_C.relative_to(ROOT)}, {OUT_H.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
