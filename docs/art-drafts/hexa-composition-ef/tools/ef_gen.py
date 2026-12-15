"""#1300 step 2b: E (ring) and F (spiral) redraws for Carmelo's pick.

Built on the step-2 tool (../hexa-composition/tools/compose_run.py): the same sprite-eval
spend ledger, gpt-image-2.6-sunburst edit renders conditioned on the step-2 candidate, and
the same style/beast/budget text. Run cap $5 (grokbot: keep the spend around $5).

  uv run --project ~/projects/sprite-eval python tools/ef_gen.py --out run1 [--n 2]

OPENAI_API_KEY comes from the environment and is never printed.
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "hexa-composition/tools"))
import compose_run as cr  # noqa: E402

cr.RUN_MAX_USD = 5.0
REFS = [cr.HERE / "refs/ref_limb_heads.png", cr.HERE / "refs/ref_heroes.png"]

HEADS = (
    "The FIVE heads must each read on their own at Game Boy resolution, each a DIFFERENT colour "
    "family from the violet body and from each other, each about 4x4 tiles (32x32 px), big face, "
    "dark outline, two shiny eyes:\n"
    "- WOLF: amber orange fur with a cream muzzle, pointed ears, cheeky grin.\n"
    "- LIZARD: leaf green, wide toothy grin, yellow eyes.\n"
    "- CROW: NOT violet: a bright WHITE face mask, a big GOLD beak, black crest feathers, sly eyes.\n"
    "- FISH: sky blue with a WHITE belly and fins, whiskers, goofy open mouth.\n"
    "- WASP: lemon YELLOW with bold BLACK stripes and antennae, big eyes.\n"
    "Keep every head on its own patch of dark floor, apart from the other heads, so no two touch."
)

JOBS = {
    # F: the spiral, wider lanes. The hazard/safe states are palette swaps of ONE drawing
    # (ef_sheet.py), exactly as the game would do it, so only one layout is drawn.
    "f_wide": (
        "f_step2.png",
        "The FIRST reference image is a draft of this boss arena: a spiral dragon. Redraw the SAME "
        "spiral idea (heart at the centre, the body coiling out from it, a head in each corner and "
        "one at the top, the tail at the bottom) with MUCH WIDER GAPS between the coils: only about "
        "TWO turns of the spiral, a slimmer body (about 3 tiles = 24 px thick), and the empty dark "
        "floor lanes between coils at least 5 tiles (40 px) wide everywhere, so a tiny hero has "
        "room to dodge bullets. The body is a clean even scaly band with a clear dark outline, so "
        "it can be recoloured coil by coil.\n\n" + HEADS),
    "f_open": (
        "f_step2.png",
        "The FIRST reference image is a draft of this boss arena: a spiral dragon. Redraw it as a "
        "LOOSE, OPEN spiral: ONE and a half turns around the heart at the centre, the body a slim "
        "even band about 3 tiles (24 px) thick with a clear dark outline, and broad empty dark "
        "floor (5-6 tiles, 40-48 px wide) between every pair of coils. Five necks rise from the "
        "outer coil to the heads, spread over the whole arena; the tail tip ends near the bottom.\n\n"
        + HEADS),
    # E: the ring, five heads that survive the cut.
    "e_five": (
        "e_step2.png",
        "The FIRST reference image is a draft of this boss arena: a ring dragon. Redraw the SAME "
        "ring composition (body around the arena's edge like a moat wall, the heart at the top, "
        "five necks reaching inward, the big open floor in the middle) but fix the heads: in the "
        "draft only three heads stayed readable, the crow and the fish blurred into the violet "
        "body. Spread the five heads evenly around the inside of the ring (wolf upper left, crow "
        "top just under the heart, wasp upper right, lizard lower left, fish lower right).\n\n" + HEADS),
    "e_bold": (
        "e_step2.png",
        "The FIRST reference image is a draft of this boss arena: a ring dragon. Redraw it with the "
        "ring a little slimmer and the five heads BIGGER and BOLDER, on short necks reaching in from "
        "the ring, spaced like the points of a star around the open floor, the heart at the top of "
        "the ring. Each head is a simple cartoon face that would still read as a 32x32 sprite.\n\n"
        + HEADS),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=2)
    ap.add_argument("--only", default="")
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out)
    if a.round == 2:
        return round2(out, a.n)
    led = cr.ledger()
    for tag, (ref, ask) in JOBS.items():
        if a.only and tag not in a.only.split(","):
            continue
        prompt = f"{cr.STYLE}\n\n{ask}\n\n{cr.BEAST}\n\n{cr.BUDGET}"
        cr.render(out, led, tag, prompt, [HERE / "refs" / ref] + REFS, a.n)
    print(f"run spend ${cr.spent(out)['usd']:.2f}")



# Round 2: each round-1 winner redrawn from itself with the judges' fixes (logs/judge.log).
FIX = {
    "e_r2": ("run1/raw/e_bold_0.png",
             "The FIRST reference image is a draft of this boss arena: a ring dragon with five heads. "
             "Redraw the SAME composition and the same head places, fixing what the judges saw after "
             "the Game Boy cut:\n"
             "- Each head sits at the end of a short, thick violet NECK that joins the ring, so the five "
             "heads clearly belong to the one dragon (no floating heads).\n"
             "- The CROW's face is a big, solid WHITE mask (at least 3x3 tiles of white) with a big GOLD "
             "beak and only a small black crest; no violet on the crow's face at all.\n"
             "- The WASP has three THICK BLACK stripes across a lemon yellow face, two big black eyes and "
             "black antennae: it must read as an insect, not a cat.\n"
             "- The LIZARD's green is a solid, flat leaf green with a dark outline.\n" + HEADS),
    "f_r2": ("run1/raw/f_wide_0.png",
             "The FIRST reference image is a draft of this boss arena: a spiral dragon. Redraw the SAME "
             "spiral and the same head places, fixing what the judges saw after the Game Boy cut: the "
             "coils broke into patches. Draw the body as ONE clean, continuous band of even width "
             "(3 tiles = 24 px) with a solid dark outline on both edges and a SIMPLE repeating scale "
             "pattern (big plain scales, one shape repeated), no spikes or fins along it, so every "
             "stretch of coil looks the same and reads as one unbroken body. Keep the floor lanes "
             "between coils at least 5 tiles (40 px) wide.\n\n" + HEADS),
}


def round2(out, n):
    led = cr.ledger()
    for tag, (ref, ask) in FIX.items():
        prompt = f"{cr.STYLE}\n\n{ask}\n\n{cr.BEAST}\n\n{cr.BUDGET}"
        cr.render(out, led, tag, prompt, [HERE / ref] + REFS, n)
    print(f"run spend ${cr.spent(out)['usd']:.2f}")


if __name__ == "__main__":
    main()
