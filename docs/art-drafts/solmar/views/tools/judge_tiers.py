"""Judge Solmar's gear-tier palette candidates (tiers/palettes.json) with the sprite-eval panel.

One sheet per tier: Solmar's front, side and back in each candidate's colours, at 1x and 4x on the
dungeon floor, beside the five heroes in the same tier. Both judges score every candidate; the best
weighted mean per tier wins. Writes tiers/judge_<tier>.png and tiers/scores.json.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers as T  # noqa: E402
from sprite_eval.judges import ClaudeJudge, OpenAIJudge, extract_json  # noqa: E402
from sprite_eval.spend import Ledger  # noqa: E402

HERE = T.HERE
OUT = T.OUT
VIEWS = [HERE / "refs/solmar_idle.png", HERE / "base/solmar_side.png", HERE / "base/solmar_up.png"]
NAMES = ["I (blue)", "II (red)", "III (pearl-gold)"]
W = {"tier_reads": 2, "same_solmar": 2, "cute_appeal": 3, "contrast_1x": 1}
RUBRIC = """You judge GEAR-TIER colours for SOLMAR, a cute 16x16 Game Boy Color dragon hero, for gear tier {tier}.
The image's top row shows the game's five other heroes in tier {tier}: every hero's whole sprite is recoloured in
the tier's scheme (tier I = blue armour keeping the hero's own accent colour, tier II = red armour keeping the
accent, tier III = the shared pearl-white body with a gold accent). The first sprite of the second row is Solmar in
his BASE colours (amber body, brown outline, magenta accent). Below are candidates {ids}: Solmar in that candidate's
tier-{tier} colours, front, side and back, at 1x (the real screen size) and at 4x, on the dungeon floor.
Score each candidate 1-5 on:
- tier_reads: at a glance it reads as the SAME tier as the five heroes above (the colour language matches).
- same_solmar: it is still clearly Solmar (his identity, his accent where the tier keeps it).
- cute_appeal: cute and appealing, the colours sit well together.
- contrast_1x: readable at 1x on the floor (body, outline and accent separate).
Return JSON only: {{"candidates": {{"<id>": {{"tier_reads": n, "same_solmar": n, "cute_appeal": n, "contrast_1x": n,
"critique": "<one sentence>"}}, ...}}}}"""


def recol(im, pal):
    return T.recolour(im, T.SOLMAR, [T.c8(pal["body"]), T.c8(pal["outline"]), T.c8(pal["accent"])])


def on_floor(im, scale):
    fl = Image.open(T.REFS / "floor.png").convert("RGB")
    w, h = im.size
    bg = Image.new("RGB", (w + 4, h + 4))
    for y in range(0, h + 4, fl.height):
        for x in range(0, w + 4, fl.width):
            bg.paste(fl, (x, y))
    bg.paste(im, (2, 2), im)
    return bg.resize(((w + 4) * scale, (h + 4) * scale), Image.NEAREST)


def sheet(tier, cands, path):
    s = Image.new("RGB", (1000, 120 + 150 * len(cands) + 120), (24, 24, 40))
    d = ImageDraw.Draw(s)
    d.text((12, 8), f"Five heroes, tier {NAMES[tier]}", fill=(255, 230, 150), font=T.font(18))
    for k, h in enumerate(T.HEROES):
        s.paste(on_floor(T.hero_tier(h, tier + 1).convert("RGBA"), 4), (12 + k * 90, 34))
    d.text((12, 120), "Solmar BASE", fill=(255, 230, 150), font=T.font(18))
    s.paste(on_floor(Image.open(VIEWS[0]).convert("RGBA"), 4), (12, 146))
    y = 240
    for cid, pal in cands:
        d.text((12, y), f"candidate {cid}", fill=(255, 230, 150), font=T.font(18))
        for j, v in enumerate(VIEWS):
            im = recol(Image.open(v).convert("RGBA"), pal)
            s.paste(on_floor(im, 1), (160 + j * 30, y + 30))
            s.paste(on_floor(im, 4), (290 + j * 90, y + 26))
        y += 120
    s.crop((0, 0, 1000, y + 10)).save(path)


def main():
    pals = json.loads((OUT / "palettes.json").read_text())
    led = Ledger(Path("~/.local/share/argon_usage.jsonl").expanduser(), 300.0, 2.0, "quintra-lane3")
    cfg = SimpleNamespace(judges={"claude_model": "opus", "openai_model": "gpt-5.5"})
    judges = {"claude": ClaudeJudge(cfg, led, OUT), "openai": OpenAIJudge(cfg, led)}
    result = {}
    for tier in range(3):
        cands = [(chr(65 + k), pals[r][tier]) for k, r in enumerate(sorted(pals))]
        src = {chr(65 + k): f"{r}:{('I', 'II', 'III')[tier]}" for k, r in enumerate(sorted(pals))}
        path = OUT / f"judge_{tier + 1}.png"
        sheet(tier, cands, path)
        ids = [c for c, _ in cands]
        res = {}
        for name, j in judges.items():
            try:
                res[name] = extract_json(j.ask(RUBRIC.format(tier=("I", "II", "III")[tier], ids=", ".join(ids)),
                                               [path], f"solmar tiers #1302 tier {tier + 1}"))["candidates"]
            except Exception as ex:  # noqa: BLE001
                print(f"  judge {name} tier {tier + 1}: {type(ex).__name__}: {str(ex)[:200]}")
                res[name] = {}
        board = []
        for c in ids:
            per = {n: r[c] for n, r in res.items() if c in r}
            sc = [sum(W[k] * float(v.get(k, 0)) for k in W) / sum(W.values()) for v in per.values()]
            board.append({"id": c, "source": src[c], "score": round(sum(sc) / len(sc), 3) if sc else 0.0,
                          "judges": per})
        board.sort(key=lambda r: -r["score"])
        result[f"tier_{tier + 1}"] = board
        for r in board:
            print(f"tier {tier + 1} {r['id']} {r['source']} {r['score']} |",
                  " / ".join(v.get("critique", "") for v in r["judges"].values())[:240])
    (OUT / "scores.json").write_text(json.dumps(result, indent=1))
    print(f"judge spend ${led.run_total:.2f}")


if __name__ == "__main__":
    main()
