"""#1300 step 2b: the E/F contact sheet and the pre-budget sources sheet."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent.parent
ST = HERE / "run2/states"
OLD = HERE.parent / "hexa-composition/run1/quant"
BG = (24, 24, 40)


def font(n):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)


def main():
    top = [("E  ring", "five heads after the cut", ST / "e_r2_1.png"),
           ("F  spiral: SAFE", "every coil dim, behind the hero", ST / "f_r2_1_safe.png"),
           ("F  spiral: HAZARD", "2 coils bright, in front (BG 6 + priority)", ST / "f_r2_1_hazard.png")]
    low = [("E step 2 (before)", OLD / "r1_ring_1_hero.png"), ("E now", ST / "e_r2_1.png"),
           ("F SAFE", ST / "f_r2_1_safe.png"), ("F HAZARD", ST / "f_r2_1_hazard.png"),
           ("F alt: 1 coil, magenta", ST / "f_r2_0_hazard.png"), ("F step 2 (before)", OLD / "r1_spiral_0_hero.png")]
    W = 3 * (496 + 24) + 24
    sheet = Image.new("RGB", (W, 24 + 60 + 496 + 40 + 30 + 248 + 24), BG)
    d = ImageDraw.Draw(sheet)
    for k, (t, sub, p) in enumerate(top):
        x = 24 + k * 520
        d.text((x, 16), t, fill=(255, 230, 150), font=font(24))
        d.text((x, 48), sub, fill=(200, 200, 220), font=font(16))
        sheet.paste(Image.open(p).resize((496, 496), Image.NEAREST), (x, 76))
    y = 76 + 496 + 28
    d.text((24, y), "At 1x, the real screen size (the hero is 16x16):", fill=(255, 230, 150), font=font(18))
    for k, (t, p) in enumerate(low):
        x = 24 + k * 256
        d.text((x, y + 30), t, fill=(200, 200, 220), font=font(14))
        sheet.paste(Image.open(p), (x, y + 50))
    sheet.save(HERE / "contact_sheet.png")
    raws = [("E (e_r2_1)", HERE / "run1/raw/e_r2_1.png"), ("F (f_r2_1)", HERE / "run1/raw/f_r2_1.png"),
            ("F alt (f_r2_0)", HERE / "run1/raw/f_r2_0.png")]
    src = Image.new("RGB", (3 * 520 + 24, 24 + 30 + 496 + 24), BG)
    d = ImageDraw.Draw(src)
    for k, (t, p) in enumerate(raws):
        d.text((24 + k * 520, 16), t, fill=(255, 230, 150), font=font(20))
        src.paste(Image.open(p).convert("RGB").resize((496, 496)), (24 + k * 520, 50))
    src.save(HERE / "contact_sources.png")


if __name__ == "__main__":
    main()
