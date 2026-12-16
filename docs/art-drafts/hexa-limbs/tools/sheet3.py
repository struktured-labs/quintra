"""Per-limb sheets of the quantized poses (3x crops in arena context + a 1x row), for the judges
and for review. Candidates are listed per limb in a JSON {limb: {pose: [ids]}} or found on disk."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boxes import BOXES  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
BG = (24, 24, 40)


def font(n):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)


def crop(path, limb, pad=1):
    x0, y0, x1, y1 = BOXES[limb]
    im = Image.open(path).convert("RGB")
    return im.crop((max(0, (x0 - pad) * 8), max(0, (y0 - pad) * 8), min(320, (x1 + pad) * 8), min(288, (y1 + pad) * 8)))


def limb_sheet(limb, cands, out, scale=3):
    items = [("IDLE (base)", HERE / "refs/base_clean.png")] + [
        (f"{pose.upper()} {chr(65 + cands[pose].index(cid)) if len(cands[pose]) > 1 else ''}".strip(), HERE / f"quant/{cid}.png")
        for pose in ("telegraph", "attack") for cid in cands[pose]]
    crops = [(t, crop(p, limb)) for t, p in items]
    w, h = crops[0][1].size
    cw = w * scale + 16
    s = Image.new("RGB", (cw * len(crops) + 16, h * scale + h + 70), BG)
    d = ImageDraw.Draw(s)
    for k, (t, im) in enumerate(crops):
        x = 16 + k * cw
        d.text((x, 4), t, fill=(255, 230, 150), font=font(15))
        s.paste(im.resize((w * scale, h * scale), Image.NEAREST), (x, 24))
        s.paste(im, (x, 24 + h * scale + 12))
    d.text((16, 24 + h * scale + h + 20), "bottom row: the same at 1x (real screen size)", fill=(200, 200, 210), font=font(13))
    s.save(out)


def discover():
    c = {}
    for p in sorted((HERE / "quant").glob("r*_*.png")):
        _, limb, pose, _ = p.stem.split("_")
        c.setdefault(limb, {"telegraph": [], "attack": []})[pose].append(p.stem)
    return c


if __name__ == "__main__":
    cands = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else discover()
    outd = HERE / (sys.argv[2] if len(sys.argv) > 2 else "sheets")
    outd.mkdir(exist_ok=True)
    for limb, c in cands.items():
        limb_sheet(limb, c, outd / f"{limb}.png")
        print(outd / f"{limb}.png")
