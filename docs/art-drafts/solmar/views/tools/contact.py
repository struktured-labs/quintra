"""Contact sheet: Solmar's side and back walk views and his gear tiers, beside the five heroes."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers as T  # noqa: E402

HERE = T.HERE
V = json.loads(Path(sys.argv[1]).read_text())
OUTP = Path(sys.argv[2])
PAL = {"1": T.SOLMAR[0], "2": T.SOLMAR[1], "3": T.SOLMAR[2]}
GOLD, WHITE = (255, 230, 150), (220, 220, 235)


def grid(rows, pal=PAL):
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c in pal:
                im.putpixel((x, y), tuple(pal[c]) + (255,))
    return im


def floor(im, scale):
    fl = Image.open(T.REFS / "floor.png").convert("RGB")
    bg = Image.new("RGB", (20, 20))
    for y in range(0, 20, fl.height):
        for x in range(0, 20, fl.width):
            bg.paste(fl, (x, y))
    bg.paste(im, (2, 2), im)
    return bg.resize((20 * scale, 20 * scale), Image.NEAREST)


s = Image.new("RGB", (1500, 1010), (24, 24, 40))
d = ImageDraw.Draw(s)
d.text((20, 10), "Solmar: side and back walk views, and gear tiers (#1302)", fill=GOLD, font=T.font(26))
d.text((20, 44), "sprite-eval 0.5.0 + gpt-image-2.6-sunburst from the Spark A set. 4x and 1x on the dungeon floor. "
       "West is the side view mirrored, as on cart.", fill=WHITE, font=T.font(15))
y = 80
front = Image.open(T.REFS / "solmar_idle.png").convert("RGBA")
for view, label, heroes in (("side", "SIDE (east; west = mirrored)", ["wolfkin_side", "sauran_native", "corvin_native", "picsean_side", "vespine_side"]),
                            ("up", "BACK (north)", [f"{h}_up" for h in T.HEROES])):
    d.text((20, y), label, fill=GOLD, font=T.font(20))
    x = 20
    frames = [grid(V["views"][view][p]) for p in ("idle", "walk_a", "walk_b")]
    if view == "side":
        frames.append(frames[0].transpose(Image.FLIP_LEFT_RIGHT))
    for k, im in enumerate(frames):
        s.paste(floor(im, 4), (x, y + 30))
        s.paste(floor(im, 1), (x + 30, y + 120))
        d.text((x, y + 145), ("idle", "walk A", "walk B", "west")[k], fill=WHITE, font=T.font(14))
        x += 92
    x += 30
    d.text((x, y + 4), "the five heroes, same view", fill=WHITE, font=T.font(14))
    for h in heroes:
        im = Image.open(T.REFS / f"{h}.png").convert("RGBA")
        s.paste(floor(im, 4), (x, y + 30))
        s.paste(floor(im, 1), (x + 30, y + 120))
        x += 92
    x += 30
    d.text((x, y + 4), "his front (Spark A)", fill=WHITE, font=T.font(14))
    s.paste(floor(front, 4), (x, y + 30))
    s.paste(floor(front, 1), (x + 30, y + 120))
    y += 180
d.text((20, y), "GEAR TIERS: base, I (blue), II (red), III (pearl-gold), front / side / back; right: the five heroes' same tier",
       fill=GOLD, font=T.font(20))
y += 34
tiers = [None] + V["tiers"]
for t, tp in enumerate(tiers):
    pal = PAL if tp is None else {"1": T.c8(tp["body"]), "2": T.c8(tp["outline"]), "3": T.c8(tp["accent"])}
    x = 20
    d.text((x, y + 30), ("base", "I", "II", "III")[t], fill=GOLD, font=T.font(20))
    x += 50
    imgs = [T.recolour(front, T.SOLMAR, [pal["1"], pal["2"], pal["3"]]),
            grid(V["views"]["side"]["idle"], pal), grid(V["views"]["up"]["idle"], pal)]
    for im in imgs:
        s.paste(floor(im, 3), (x, y))
        s.paste(floor(im, 1), (x + 20, y + 64))
        x += 66
    x += 40
    for h in T.HEROES:
        im = T.hero_tier(h, t).convert("RGBA")
        s.paste(floor(im, 3), (x, y))
        s.paste(floor(im, 1), (x + 20, y + 64))
        x += 66
    if tp is not None:
        d.text((x + 20, y + 20), f"{tp['source']}  body {tuple(tp['body'])} outline {tuple(tp['outline'])} accent {tuple(tp['accent'])}",
               fill=WHITE, font=T.font(14))
    y += 92
s.crop((0, 0, 1500, y + 10)).save(OUTP)
print(OUTP)
