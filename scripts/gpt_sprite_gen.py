#!/usr/bin/env python3
"""Thin GPT Image client for sprite passes (gpt-image-2.6-sunburst by default).

Reads OPENAI_API_KEY from the environment (never printed). Writes raw renders
to the output directory; those stay out of the repo (tmp/ is gitignored), and
each art script quantizes them into committed grids.

  uv run --with openai python scripts/gpt_sprite_gen.py \
      --prompt-file P.txt --out tmp/gpt/basilisk --n 2 [--ref ref.png ...]
"""
import argparse
import base64
import os
import sys
import time
from pathlib import Path

DEFAULT_MODEL = os.environ.get("QUINTRA_GPT_IMAGE_MODEL", "gpt-image-2.6-sunburst")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="")
    ap.add_argument("--prompt-file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="render")
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--size", default="1536x1024")
    ap.add_argument("--quality", default="high")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--ref", action="append", default=[])
    a = ap.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY not set")
    prompt = Path(a.prompt_file).read_text() if a.prompt_file else a.prompt
    from openai import OpenAI
    client = OpenAI()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            if a.ref:
                files = [open(r, "rb") for r in a.ref]
                resp = client.images.edit(model=a.model, image=files, prompt=prompt,
                                          size=a.size, quality=a.quality, n=a.n)
            else:
                resp = client.images.generate(model=a.model, prompt=prompt,
                                              size=a.size, quality=a.quality, n=a.n)
            break
        except Exception as ex:  # noqa: BLE001 - report and retry
            print(f"attempt {attempt + 1} failed: {type(ex).__name__}: {str(ex)[:300]}")
            time.sleep(5)
    else:
        sys.exit(1)
    for k, d in enumerate(resp.data):
        p = out / f"{a.name}_{k}.png"
        p.write_bytes(base64.b64decode(d.b64_json))
        print("wrote", p)


if __name__ == "__main__":
    main()
