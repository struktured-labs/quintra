"""#1300 step 2c: the ORIGINAL F (step 2 "before", r1_spiral_0) scaled up to a 2x2-screen
scrolling arena, about 40x36 tiles (320x288 px). Same sprite-eval ledger and gpt-image-2.6-sunburst
edit renders as steps 2/2b, conditioned on the original F. Run cap $5.

  uv run --project ~/projects/sprite-eval python tools/gen2c.py --out run1 [--n 2]
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "hexa-composition/tools"))
import compose_run as cr  # noqa: E402

cr.RUN_MAX_USD = 5.0
REFS = [cr.HERE / "refs/ref_limb_heads.png", cr.HERE / "refs/ref_heroes.png"]

ARENA = (
    "This image is now a MUCH BIGGER arena: four Game Boy screens in a 2x2 square (about 40 tiles wide "
    "and 36 tall, 320x288 pixels); the camera scrolls around it following a tiny hero who is only 1/20 of "
    "the image's width. The dragon fills it: the SAME thick, chunky, scaly purple spiral body with FULL, "
    "fat coils (do NOT thin or flatten the body), the glowing heart at the centre, and the five heads "
    "spread FAR apart near the edges and corners of the arena (wolf top-left, crow top-centre, wasp "
    "top-right, lizard lower-left, fish lower-right) so the hero must travel between them. The tail ends "
    "near the bottom. Between the coils there are winding dark floor lanes, each at least 3 hero-widths "
    "wide.\n"
    "Each head must read on its own, each a different colour family from the violet body: WOLF amber "
    "with a cream muzzle; LIZARD leaf green; CROW with a WHITE face mask and a GOLD beak (not violet); "
    "FISH sky blue with white fins; WASP lemon yellow with thick BLACK stripes."
)

JOBS = {
    "faithful": "The FIRST reference image is the chosen design. Keep its look exactly: the same "
                "chunky scales, spikes, colours and charm, just re-composed bigger.",
    "tiled": "The FIRST reference image is the chosen design. Keep its look, but draw the body's scales "
             "as ONE simple scale shape repeated on a regular grid (every scale the same size, about "
             "8 or 16 px, in neat rows along the coil), like Game Boy tile art that reuses tiles, with a "
             "solid dark outline along both edges of the body.",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=2)
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out)
    if a.round == 2:
        return round2(out, a.n)
    led = cr.ledger()
    for tag, ask in JOBS.items():
        prompt = f"{cr.STYLE}\n\n{ask}\n\n{ARENA}\n\n{cr.BUDGET}"
        cr.render(out, led, f"c_{tag}", prompt, [HERE / "refs/f_before.png"] + REFS, a.n)
    print(f"run spend ${cr.spent(out)['usd']:.2f}")



FIX = ("The FIRST reference image is the current draft of this arena. Redraw the SAME composition, the "
       "same thick scaly spiral and the same head places, fixing what the judges saw after the Game Boy cut:\n"
       "- The CROW: a solid bright WHITE face mask, a big GOLD beak, and a BLACK crest (no blue, no violet).\n"
       "- The FISH: clear cyan sky blue with white fins, clearly a different colour from the crow.\n"
       "- The WASP: lemon yellow with three thick BLACK stripes and big black eyes.\n"
       "- Keep the coils FULL and thick all the way out, including the upper necks and the top-right coil; "
       "do not let any stretch of body get thin.")


def round2(out, n):
    led = cr.ledger()
    prompt = f"{cr.STYLE}\n\n{FIX}\n\n{ARENA}\n\n{cr.BUDGET}"
    cr.render(out, led, "c_r2", prompt, [HERE / "run1/raw/c_faithful_0.png"] + REFS, n)
    print(f"run spend ${cr.spent(out)['usd']:.2f}")


if __name__ == "__main__":
    main()
