"""GPT Image 2 prompts for the hero walk turnaround sheets (hero-walk C/D).

Writes p_<class>_<normal|ascended>.txt into OUT (default tmp/hero_views).
Render each with scripts/gpt_sprite_gen.py --ref <the native sprite at 16x>
and quantize with scripts/gen_hero_views.py --skip 1.
"""
from pathlib import Path
import sys
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "tmp/hero_views")
HEROES = {
    "wolfkin": ("a wolf-man beast warrior: pointed wolf ears, brows over lit eyes, pale muzzle with a dark nose, clawed hands",
                "tan brown", "pale cream"),
    "sauran": ("a lizard-man: a spiky dorsal crest running over the head and down the back, long snout, pale belly scales, a thick tail",
               "green", "pale yellow-green"),
    "corvin": ("a raven-man: raven head with a heavy brow and a long two-tone beak, feathered shoulders and folded wings",
               "dark purple", "pale lavender-white"),
    "picsean": ("a fish-man: fin crest on the head, round eyes, wide mouth, striped gill fins at the sides, webbed feet",
                "sky blue", "pale aqua-white"),
    "vespine": ("a wasp-man: two antennae, dark compound eyes, mandibles, translucent wings out to the sides, striped abdomen",
                "golden yellow", "orange"),
}
PROFILE = {"sauran", "corvin"}
FRONT = ("FRONT view, turned to face the viewer head-on: left-right SYMMETRIC, BOTH eyes visible side by side, the snout/beak "
         "pointing straight at the viewer (short, foreshortened), arms at both sides, as if walking down the screen")
BACK = ("BACK view: seen from directly behind, facing away from the camera, standing, as if walking up the screen; "
        "the face is not visible, show the back of the head and the back of the body")
SIDE = ("RIGHT-FACING SIDE PROFILE: the character turned 90 degrees to face the right edge of the image, standing, "
        "as if walking to the right; only one eye visible, nose/snout pointing right")
FORMS = {
    "normal": "",
    "ascended": ("This is the character's powered-up SPIRIT CONVERGENCE form: same species with a crown of spikes or "
                 "spread wings/fins drawn as SOLID flat shapes in the highlight colour with a black outline, exactly as in "
                 "the reference. Absolutely no glow, no aura, no light rays, no sparkles, no particles, no halo blur: "
                 "every pixel is one of the 4 flat colours, and the whole figure including its crown fits in 16x16 pixels. "),
}

def prompt(cls, form):
    desc, body, accent = HEROES[cls]
    native = "a right-facing side profile" if cls in PROFILE else "a front view facing the camera"
    views = (FRONT, BACK) if cls in PROFILE else (SIDE, BACK)
    native_frame = ("RIGHT-FACING SIDE PROFILE, exactly like the reference" if cls in PROFILE
                    else "FRONT view facing the viewer, exactly like the reference")
    return f"""Retro Game Boy Color hero sprite sheet, true low-resolution pixel art shown enlarged with big crisp square pixels, no anti-aliasing, no gradients, no glow, no shading beyond flat colours, flat solid black background.
The reference image is this exact character as a 16x16 pixel sprite in {native}: {desc}. {FORMS[form]}Keep the same design, proportions, colours and level of detail; it is the same 16x16 sprite redrawn from other angles.
A turnaround sheet: exactly THREE frames in one row, each in its own square of equal size, with wide black gaps between them; all three frames have the same height and the same feet line.
Frame 1 (left): {native_frame}.
Frame 2 (middle): {views[0]}.
Frame 3 (right): {views[1]}.
The three frames must look clearly different from each other: they are three different camera angles of the same character.
Only 4 colours: a 1-pixel near-black outline around everything, ONE flat body colour ({body}), ONE highlight colour ({accent}) for the light details, and the black background. Big simple readable shapes, both feet clearly visible and apart, strong silhouette, no texture noise, readable at 16x16 pixels.
Each frame is a 16x16 pixel sprite: exactly 16 art pixels tall from the top of the head to the soles of the feet, with the same chunky, stocky proportions as the reference (big head, broad body about 12 to 14 pixels wide in the front and back views, short legs). The back view is exactly as wide and tall as the front view. Do not make the new angles thinner or taller than the reference. No text, no labels, no frame borders.
"""

OUT.mkdir(parents=True, exist_ok=True)
for cls in HEROES:
    for form in FORMS:
        (OUT / f"p_{cls}_{form}.txt").write_text(prompt(cls, form))
print("ok")
