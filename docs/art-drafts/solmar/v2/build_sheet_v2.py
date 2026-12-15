#!/usr/bin/env python3
"""Solmar v2 (#1302) contact sheet: the reads-as-dragon picks and the nearest misses, against v1 Spark Q.

Every row shows the idle at 8x, then 2x and 1x (the size a player sees), the raw GPT render, and the
judges' verdicts: the reads_as score (a gate, min 3.5, judged from the 1x tile), what each judge
said it reads as, the panel mean and the interior-detail count (inner outline pixels).
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build_sheet import CELL, HEROES, SCALE, font, on_floor  # noqa: E402

PALETTES = {"solmar_dawn": ["#f7a531", "#7b2152", "#f7e6a5"],
            "solmar_spark": ["#f7ad31", "#5a2910", "#f752c5"]}
ROWS = [  # (dir relative to solmar-drafts, subject, id, label)
    ("v2/runs2", "solmar_spark", "A", "v2 spark A  (passes the dragon gate)"),
    ("v2/runs2", "solmar_spark", "C", "v2 spark C  (near miss)"),
    ("v2/runs2", "solmar_dawn", "E", "v2 dawn E   (near miss)"),
    ("v2/runs2", "solmar_spark", "D", "v2 spark D  (near miss)"),
    ("runs5", "solmar_spark", "Q", "v1 Spark Q  (the bear-like v1 pick)"),
]
BASE = HERE.parent


def load(run, sub, cid):
    d = json.loads((BASE / run / sub / "scores.json").read_text())
    pool = d["candidates"] + ([d["incumbent"]] if d.get("incumbent") else [])
    return next(c for c in pool if c["id"] == cid)


def idle(c, sub):
    pal = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in PALETTES[sub]]
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y, row in enumerate(c["frames"][0]):
        for x, ch in enumerate(row):
            if ch.isdigit() and ch != "0":
                im.putpixel((x, y), pal[int(ch) - 1] + (255,))
    return im


def raw_crop(c):
    src = Path(c["src"])
    src = src if src.is_absolute() else BASE / src
    im = Image.open(src).convert("RGB")
    w, h = im.size
    right = im.crop((w // 2, 0, w, h))
    bb = Image.eval(right.convert("L"), lambda v: 255 if v > 60 else 0).getbbox() or (0, 0, w // 2, h)
    crop = right.crop((max(bb[0] - 20, 0), max(bb[1] - 20, 0), min(bb[2] + 20, w // 2), min(bb[3] + 20, h)))
    crop.thumbnail((16 * SCALE, 16 * SCALE))
    return crop


def verdict(run, sub, cid, c):
    """v1 Q was judged by the v2 panel as the incumbent (CUR) of run 3; use that verdict."""
    if run == "runs5":
        cur = json.loads((HERE / "runs2" / "solmar_spark" / "scores.json").read_text())["incumbent"]
        return cur, "judged as the incumbent in v2 run 3"
    return c, ""


def main():
    ft, fx, fs = font(22), font(15), font(13)
    W = 24 + CELL * 4 + 600
    H = 70 + CELL + 50 + len(ROWS) * (CELL + 24) + 40
    sheet = Image.new("RGB", (W, H), (32, 32, 40))
    dr = ImageDraw.Draw(sheet)
    dr.text((24, 18), "Solmar v2 (#1302): must read as a cute DRAGON at 1x, not a bear. 16x16 front, GBC 3 colours.",
            fill=(250, 220, 120), font=ft)
    dr.text((24, 56), "the five heroes (shipped art):", fill=(200, 200, 210), font=fx)
    for k, h in enumerate(HEROES):
        sheet.paste(on_floor(Image.open(Path.home() / f"projects/sprite-eval/examples/refs/quintra/{h}.png")),
                    (24 + k * CELL, 78))
    y = 78 + CELL + 40
    for run, sub, cid, label in ROWS:
        c = load(run, sub, cid)
        v, note = verdict(run, sub, cid, c)
        im = idle(c, sub)
        x = 24
        sheet.paste(on_floor(im), (x, y))
        x += CELL
        sheet.paste(on_floor(im, 2), (x, y + 8))
        sheet.paste(on_floor(im, 1), (x + 44, y + 16))
        x += CELL
        sheet.paste(raw_crop(c), (x, y))
        x += CELL
        ra = v.get("reads_as")
        ok = v.get("reads_ok")
        seen = ", ".join(f"{j}: {r.get('seen_as', '?')}" for j, r in (v.get("judges") or {}).items())
        inner = (v.get("gates") or {}).get("busy", {}).get("inner_outline")
        lines = [label,
                 f"reads as dragon: {ra} / 5  ({'PASS' if ok else 'below the 3.5 gate'})",
                 f"judges saw: {seen}",
                 f"panel {v.get('panel')}  " + "  ".join(f"{k} {m}" for k, m in (v.get('judge_means') or {}).items()),
                 f"inner outline px: {inner} (heroes 8-18; gate 20)" + (f"   [{note}]" if note else ""),
                 f"{run}/{sub}/{cid}"]
        for i, t in enumerate(lines):
            col = (250, 220, 120) if i == 0 else ((140, 230, 140) if (i == 1 and ok) else
                                                 (240, 150, 150) if i == 1 else (225, 225, 232))
            dr.text((x + 8, y + 4 + i * 21), t, fill=col, font=fx if i < 2 else fs)
        y += CELL + 24
    dr.text((24, H - 30), "columns: idle 8x | 2x and 1x | raw GPT render (design intent) | judges. "
            "reads_as is scored from the 1x tile by Claude Opus and GPT-5.5.", fill=(170, 170, 180), font=fx)
    out = HERE / "solmar_v2_sheet.png"
    sheet.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
