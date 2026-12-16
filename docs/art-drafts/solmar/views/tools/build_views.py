"""Assemble assets/solmar/views.json from the sprite-eval winners and the tier picks.

  build_views.py OUT.json --side RUN --up RUN --tiers SRC:I,SRC:II,SRC:III

A run's winner_frames.json holds the view's idle and its two walk beats (sprite-eval derives the
beats: side = stride then pass, front/back = one foot lifted). No powered-up side or back passed the
dragon gate (three rounds), so his Convergence form keeps its front view in every direction.
Tier picks name a render in tiers/palettes.json and a column (I, II, III), e.g. tiers_1:I.
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def frames(run):
    f = json.loads((HERE / run / "winner_frames.json").read_text())
    return f["id"], f["frames"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    for k in ("side", "up"):
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--tiers", required=True)
    a = ap.parse_args()
    views, src = {}, {}
    for v in ("side", "up"):
        bid, base = frames(getattr(a, v))
        assert len(base) == 3, f"{v}: want idle + two beats"
        views[v] = {"idle": base[0], "walk_a": base[1], "walk_b": base[2]}
        src[v] = f"{getattr(a, v)} winner {bid}"
    pals = json.loads((HERE / "tiers/palettes.json").read_text())
    tiers = []
    for k, pick in enumerate(a.tiers.split(",")):
        render, col = pick.split(":")
        p = pals[render][{"I": 0, "II": 1, "III": 2}[col]]
        assert col == ("I", "II", "III")[k], f"tier {k + 1} must come from column {('I', 'II', 'III')[k]}"
        tiers.append({"body": list(p["body"]), "outline": list(p["outline"]), "accent": list(p["accent"]),
                      "source": pick})
    for v in views.values():
        for pose, rows in v.items():
            assert all(len(r) == 16 and set(r) <= set(".123") for r in rows), pose
    out = {"about": "Solmar's side (right-facing) and back views and gear tiers 1-3 (#1302). "
                    "sprite-eval 0.5.0 + gpt-image-2.6-sunburst from the Spark A set; his Convergence form keeps "
                    "its front view; "
                    "docs/art-drafts/solmar/views/ on art/solmar-drafts. Colours are BGR555 components (0-31).",
           "sources": src, "views": views, "tiers": tiers}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
