#!/usr/bin/env python3
"""Render the raw GPT Image art for the animated ending (issue #326).

The raw renders are NOT committed (same rule as the Rime art): they land in
tmp/ending_raw/ and scripts/gen_ending_art.py --from-gpt quantizes them into
scripts/ending_art_grids.json, which is the committed source of truth.

  set -a; . <setenv with OPENAI_API_KEY>; set +a
  uv run --with openai --with pillow python3 scripts/gen_ending_gpt.py [name ...]

Model: gpt-image-2.6-sunburst (falls back to gpt-image-2.6, gpt-image-2).
"""
import base64
import sys
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "tmp" / "ending_raw"
MODELS = ("gpt-image-2.6-sunburst", "gpt-image-2.6", "gpt-image-2")

STYLE = ("Game Boy Color era pixel art, bold readable silhouette, flat colours, "
         "no text, no border, no frame, no shadow on the background. ")

PROMPTS = {
    # Tall, narrow tear in the night sky; quantized to a 16x72 BG strip.
    "rift": ("1024x1536", STYLE +
             "A single tall, narrow, jagged glowing tear in the night sky, like "
             "a lightning-shaped crack of light: a bright white core inside a "
             "violet-magenta glow, wider in the middle and tapering to sharp "
             "points at the top and bottom. Perfectly centred, vertical, filling "
             "most of the image height but only a small part of its width. "
             "Pure solid black background, nothing else in the image."),
    # Rising sun; quantized to a 24x24 OBJ disc.
    "sun": ("1024x1024", STYLE +
            "A round dawn sun, a perfect circle centred in the image, warm amber "
            "orange body with a pale cream-yellow highlight crescent on the upper "
            "left and a slightly darker orange rim. Pure solid black background, "
            "nothing else in the image, no rays."),
    # Horizon hills; quantized to a 160x16 BG strip (two tile rows).
    "hills": ("1536x1024", STYLE +
              "A wide side-view strip of soft rolling hills on a horizon, three "
              "overlapping hill shapes of different heights, dark green with a "
              "lighter green top edge highlight, a few tiny round bushes on the "
              "ridges. The hills occupy only the bottom third of the image and "
              "span its full width; everything above them is pure solid black."),
    # Spirit spark; quantized to an 8x8 OBJ (two poses).
    "spark": ("1024x1024", STYLE +
              "A single small magical spirit spark: a four-pointed twinkling star "
              "with a bright white centre and a soft coloured glow ring, centred. "
              "Pure solid black background, nothing else in the image."),
}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or list(PROMPTS)
    client = OpenAI()
    for name in names:
        size, prompt = PROMPTS[name]
        last = None
        for model in MODELS:
            try:
                resp = client.images.generate(model=model, prompt=prompt,
                                              size=size, quality="high", n=1)
            except Exception as exc:  # noqa: BLE001 - report and try the next model
                last = exc
                print(f"[gpt] {name}: {model} failed: {str(exc)[:160]}")
                continue
            out = RAW / f"{name}.png"
            out.write_bytes(base64.b64decode(resp.data[0].b64_json))
            (RAW / f"{name}.model.txt").write_text(model + "\n")
            print(f"[gpt] {name}: {model} -> {out}")
            break
        else:
            raise SystemExit(f"[gpt] {name}: every model failed ({last})")


if __name__ == "__main__":
    main()
