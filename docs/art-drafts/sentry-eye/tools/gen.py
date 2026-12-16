"""#1377 Glare Sentry art: gpt-image-2.6-sunburst renders of the sentry seen from above.
The body is one 2x2 BG block made from ONE 8x8 quarter tile drawn with X/Y flips (the pit's
trick), so the design must be 4-fold symmetric: a round stone dome with one big eye in the
middle. The pupil and the sight-cone dots are OBJs.

  gen.py --n 4 [--round 1]
OPENAI_API_KEY comes from the environment and is never printed."""
import argparse
import base64
import json
import time
from pathlib import Path

from sprite_eval.spend import Ledger, usage_cost

HERE = Path(__file__).resolve().parent.parent
MODEL = "gpt-image-2.6-sunburst"
RUN_MAX_USD = 4.0
PROMPT = """Game Boy Color pixel art sprite sheet, true low resolution shown enlarged with big crisp square pixels, no anti-aliasing, no gradients, no glow, flat colours, plain flat dark background.
One cute dungeon trap called a GLARE SENTRY, seen STRAIGHT FROM ABOVE (top-down, like Zelda: Link's Awakening DX): a small round stone dome, perfectly round and SYMMETRIC left-right and top-bottom, with a thick dark outline and a light rim, and ONE BIG round eye in the exact centre of the dome: a large white eye with a dark round pupil looking straight up at the viewer and a tiny shine. It looks curious and a little grumpy-cute, like a Kirby's Dream Land 2 or Pokemon Crystal creature, not scary.
The whole sentry is 16 by 16 game pixels. Only 4 colours: darkest outline, stone mid tone, light stone rim, and white for the eye. Big simple shapes, no texture noise. Show ONE sentry, large and centred. No text, no labels, no borders.{v}"""
VARIANTS = ["", " The stone has four small rounded studs at its edge, evenly spaced.",
            " Give the eye a little heavy brow ring of stone all round it.",
            " Make the dome look like a cute round watch-tower cap, the eye peeking out of it."]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args()
    raw = HERE / "raw"
    raw.mkdir(exist_ok=True)
    led = Ledger(Path("~/.local/share/argon_usage.jsonl").expanduser(), 300.0, RUN_MAX_USD, "quintra-lane3")
    from openai import OpenAI
    client = OpenAI()
    spend_p = HERE / "spend.json"
    spent = json.loads(spend_p.read_text())["usd"] if spend_p.exists() else 0.0
    for k in range(a.n):
        p = raw / f"r{a.round}_{k}.png"
        if p.exists():
            continue
        if spent > RUN_MAX_USD:
            raise SystemExit("budget")
        led.check(extra=0.2)
        prompt = PROMPT.format(v=VARIANTS[k % len(VARIANTS)])
        resp = None
        for attempt in range(3):
            try:
                resp = client.images.generate(model=MODEL, prompt=prompt, size="1024x1024", quality="high", n=1)
                break
            except Exception as ex:  # noqa: BLE001
                print(f"  {k} attempt {attempt + 1}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
                time.sleep(5 * (attempt + 1))
        if resp is None:
            continue
        est = usage_cost("image", getattr(resp, "usage", None)) or 0.2
        led.record("openai", MODEL, f"sentry eye #1377 r{a.round}_{k}", {"images": 1}, est)
        spent += est
        spend_p.write_text(json.dumps({"usd": round(spent, 3)}))
        p.write_bytes(base64.b64decode(resp.data[0].b64_json))
        (raw / f"r{a.round}_{k}.prompt.txt").write_text(prompt)
        print(f"  r{a.round}_{k}: ${est:.2f}", flush=True)


if __name__ == "__main__":
    main()
