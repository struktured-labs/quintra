"""#1300 step 2: whole-beast Hexa Dragmar composition candidates.

Generation, spend ledger and judges come from sprite-eval (the sprite-eval-pipeline):
gpt-image-2.6-sunburst renders conditioned on references, every paid call in the shared
ledger under a per-run cap, and the Claude (opus, `claude -p`) and OpenAI (gpt-5.5) judges.
Each candidate is quantized to the step-0 GBC budget (gbc_compose.py) BEFORE it is judged.

  compose_run.py gen    --out DIR            # round 1: 6 layouts x N renders
  compose_run.py judge  --out DIR --round 1  # quantize + score (both judges)
  compose_run.py refine --out DIR --top 3    # round 2: the top 3 with the judges' fixes
  compose_run.py judge  --out DIR --round 2
  compose_run.py sheet  --out DIR --top 6    # the contact sheet

OPENAI_API_KEY comes from the environment and is never printed.
"""
import argparse
import base64
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gbc_compose import H, W, quantize, with_hero  # noqa: E402

from sprite_eval.judges import ClaudeJudge, OpenAIJudge, extract_json  # noqa: E402
from sprite_eval.spend import Ledger, usage_cost  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
REFS = [HERE / "refs/ref_today.png", HERE / "refs/ref_limb_heads.png", HERE / "refs/ref_heroes.png"]
HERO = Path("/home/struktured/projects/sprite-eval/examples/refs/quintra/wolfkin_native.png")
MODEL = "gpt-image-2.6-sunburst"
LEDGER = "~/.local/share/argon_usage.jsonl"
RUN_MAX_USD = 20.0
CAP_USD = 300.0
IMAGE_FALLBACK_USD = 0.30

STYLE = (
    "Retro Game Boy Color background art: true low-resolution pixel art shown enlarged with big crisp "
    "square pixels, no anti-aliasing, no gradients, no glow, no dithering noise, flat colours, a dark "
    "navy sanctum floor. Seen straight from ABOVE, like a Zelda: Link's Awakening DX room."
)

BEAST = (
    "HEXA DRAGMAR, the true final boss: ONE gigantic, multi-limbed dragon whose body IS the arena. The "
    "image is the whole 248x248-pixel sanctum (about 31x31 tiles of 8x8 pixels), filled by the beast. "
    "Its body and its FIVE long necks or limbs all belong to one creature. Each limb ends in a head "
    "with its own personality, and the heads are the five class aspects shown in the SECOND reference: "
    "a WOLF head (amber, cheeky and fierce), a LIZARD head (green, toothy and grinning), a CROW head "
    "(violet beak, sly), a FISH head (sky blue, whiskered and goofy), a WASP head (yellow-green, "
    "antennae, buzzing). There is a long TAIL that curls along part of the arena, and a glowing HEART or "
    "core somewhere on the body. Between the coils there must be plenty of OPEN, FLAT, EMPTY dark "
    "floor where a tiny hero fights (the hero is only 16x16 pixels: the THIRD reference shows the "
    "game's heroes; one is about 1/15 of the image's width). The FIRST reference is today's much "
    "smaller, plainer boss: replace it with something far more EPIC, colourful and characterful, but "
    "still cute and appealing like Kirby's Dream Land 2 and Pokemon Crystal, not grim."
)

BUDGET = (
    "It must survive a Game Boy Color budget: use only about 15-20 distinct colours, in 5 colour "
    "families (one per body region: e.g. the scaly body, the belly plates, the heads, the heart, "
    "the tail tip), each family 4 shades. Big, simple, readable shapes; repeat scale and plate "
    "patterns so the art reuses tiles; no texture noise, no tiny scattered details. No text, no "
    "labels, no UI, no border, no hero sprite in the image."
)

LAYOUTS = {
    "ring": "The body coils right around the arena's EDGE like a ring or a moat wall; the five necks reach "
            "inward from around the ring; the open floor is the big middle; the heart sits at the top of the ring.",
    "crown": "The massive body lies across the NORTH third of the arena like a crown, the heart in its chest; "
             "the five necks hang down into the arena, fanned out; the tail sweeps around the south-east rim.",
    "serpent": "A long serpentine body snakes through the arena in a big S, making floor pockets between its "
               "coils; the five limbs sprout along the coils; the heart is at the centre bend.",
    "spiral": "The body coils in a SPIRAL around the heart at the centre; the five heads rise from the spiral's "
              "outer coils; the floor is the spiral's lanes between coils.",
    "star": "FIVE necks radiate from a round central body like a five-pointed star, each neck ending in its "
            "head near the rim; the tail circles the arena's edge; the heart glows in the central body.",
    "curled": "The dragon is curled up around the arena like a sleeping cat around a cushion: the body forms a "
              "big C around the open floor, the heads rest along the inside of the curl, the tail wraps the bottom.",
}

RUBRIC = """You are judging whole-boss COMPOSITION candidates for a Game Boy Color game's true final boss,
Hexa Dragmar. Each candidate (labelled with its ID) is shown AFTER quantization to the real hardware budget:
248x248 px (31x31 BG tiles), 5 palettes of 4 colours (one palette per 8x8 tile), at most 128 unique tiles.
A 16x16 hero sprite is pasted at true scale near the bottom-centre for size. This is the layout Carmelo
(the designer) will pick before any animation is drawn: judge the composition, not polish.

The brief: ONE gigantic multi-limbed dragon whose body is the arena; five limbs/heads that are the five
class aspects (wolf, lizard, crow, fish, wasp), each with its own personality; a tail; a heart/core; open
dark floor between the coils where the hero fights against foreground enemies and bullets.
"Cute and appealing beats accurate." Reference games: Kirby's Dream Land 2, Pokemon Crystal, Link's Awakening DX.

Score each candidate 1-5 on:
- cute_appeal (MOST IMPORTANT, counts 3x): charming, characterful, appealing at a glance; not grim or muddy
- epic_scale: reads as ONE gigantic beast that owns the arena; the hero looks tiny before it
- limb_personality: five distinct, readable heads/limbs with their own character
- one_creature: body, necks, tail and heart read as one connected creature, not scattered parts
- playable_floor: clear open floor for the fight; the beast frames it without choking it
- budget_survival: shapes and faces stay legible after the hardware quantization (no mush)

Reply with JSON only:
{"candidates": {"ID": {"cute_appeal": n, "epic_scale": n, "limb_personality": n, "one_creature": n,
 "playable_floor": n, "budget_survival": n, "critique": "one sentence", "fixes": ["concrete fix", "..."]}, ...}}
Use exactly these IDs: {ids}"""

WEIGHTS = {"cute_appeal": 3, "epic_scale": 1, "limb_personality": 1, "one_creature": 1,
           "playable_floor": 1, "budget_survival": 1}


def ledger():
    return Ledger(LEDGER, CAP_USD, RUN_MAX_USD, lane="quintra-lane3")


def spent(out):
    f = out / "spend.json"
    return json.loads(f.read_text()) if f.exists() else {"usd": 0.0}


def add_spend(out, usd):
    s = spent(out)
    s["usd"] = round(s["usd"] + usd, 4)
    (out / "spend.json").write_text(json.dumps(s))


def check_run(out, led, extra):
    if spent(out)["usd"] + extra > RUN_MAX_USD:
        raise SystemExit(f"run budget: ${spent(out)['usd']:.2f} + ${extra:.2f} > ${RUN_MAX_USD}")
    led.check(extra=0.0)


def render(out, led, tag, prompt, refs, n):
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    have = sorted(raw.glob(f"{tag}_*.png"))
    if len(have) >= n:
        return have[:n]
    check_run(out, led, n * IMAGE_FALLBACK_USD)
    (raw / f"{tag}.prompt.txt").write_text(prompt)
    from openai import OpenAI
    client = OpenAI()
    resp = None
    for attempt in range(3):
        files = [open(r, "rb") for r in refs]
        try:
            resp = client.images.edit(model=MODEL, image=files, prompt=prompt, size="1024x1024",
                                      quality="high", n=n)
            break
        except Exception as ex:  # noqa: BLE001 - report (never the key) and retry
            print(f"  generate {tag} attempt {attempt + 1}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
            time.sleep(5 * (attempt + 1))
        finally:
            for f in files:
                f.close()
    if resp is None:
        return []
    est = usage_cost("image", getattr(resp, "usage", None))
    if est is None:
        est = n * IMAGE_FALLBACK_USD
    led.record("openai", MODEL, f"hexa-composition #1300 {tag}", {"images": n}, est)
    add_spend(out, est)
    paths = []
    for k, d in enumerate(resp.data):
        p = raw / f"{tag}_{k}.png"
        p.write_bytes(base64.b64decode(d.b64_json))
        paths.append(p)
    print(f"  {tag}: {len(paths)} render(s), ${est:.2f}", flush=True)
    return paths


def cmd_gen(a):
    out = Path(a.out)
    led = ledger()
    for name, layout in LAYOUTS.items():
        prompt = f"{STYLE}\n\n{BEAST}\n\nLAYOUT: {layout}\n\n{BUDGET}"
        render(out, led, f"r1_{name}", prompt, REFS, a.n)


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/TTF/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def quantize_all(out, pattern):
    q = out / "quant"
    q.mkdir(exist_ok=True)
    stats = {}
    for raw in sorted((out / "raw").glob(pattern)):
        cid = raw.stem
        jf = q / f"{cid}.json"
        if jf.exists():
            stats[cid] = json.loads(jf.read_text())
            continue
        r = quantize(raw)
        r["image"].save(q / f"{cid}.png")
        with_hero(r["image"], HERO).save(q / f"{cid}_hero.png")
        s = {k: v for k, v in r.items() if k != "image"}
        s["raw"] = str(raw)
        jf.write_text(json.dumps(s))
        stats[cid] = s
    return stats


def judge_sheet(out, ids, path, scale=2):
    cols = 3
    cell = W * scale
    rows = (len(ids) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cell + 16) + 16, rows * (cell + 40) + 16), (240, 240, 240))
    d = ImageDraw.Draw(sheet)
    f = font(22)
    for k, cid in enumerate(ids):
        im = Image.open(out / "quant" / f"{cid}_hero.png").resize((cell, cell), Image.NEAREST)
        x, y = 16 + (k % cols) * (cell + 16), 16 + (k // cols) * (cell + 40)
        d.text((x, y), cid, fill=(0, 0, 0), font=f)
        sheet.paste(im, (x, y + 30))
    sheet.save(path)


def weighted(r):
    tot = sum(WEIGHTS.values())
    return round(sum(WEIGHTS[k] * float(r.get(k, 0)) for k in WEIGHTS) / tot, 3)


def cmd_judge(a):
    out = Path(a.out)
    led = ledger()
    pattern = f"r{a.round}_*.png"
    stats = quantize_all(out, pattern)
    ids = sorted(stats)
    if a.with_ids:
        ids = sorted(set(ids) | set(a.with_ids.split(",")))
        for cid in ids:
            if cid not in stats:
                stats[cid] = json.loads((out / "quant" / f"{cid}.json").read_text())
    # hard budget gate: too much loss to reach the tile budget
    gated = [c for c in ids if stats[c]["merge_err"] <= a.max_merge_err and stats[c]["art_tiles"] >= 150]
    for c in ids:
        if c not in gated:
            print(f"  reject {c}: merge_err {stats[c]['merge_err']}, art tiles {stats[c]['art_tiles']}")
    sheet = out / f"judge_r{a.round}.png"
    judge_sheet(out, gated, sheet)
    cfg = SimpleNamespace(judges={"claude_model": "opus", "openai_model": "gpt-5.5"})
    prompt = RUBRIC.replace("{ids}", ", ".join(gated))
    results = {}
    for name, judge in (("claude", ClaudeJudge(cfg, led, out)), ("openai", OpenAIJudge(cfg, led))):
        check_run(out, led, 1.0)
        before = led.run_total
        try:
            res = extract_json(judge.ask(prompt, [sheet], f"hexa-composition judge r{a.round}"))["candidates"]
        except Exception as ex:  # noqa: BLE001
            print(f"  judge {name} failed: {type(ex).__name__}: {str(ex)[:300]}")
            res = {}
        add_spend(out, led.run_total - before)
        results[name] = res
    board = []
    for c in gated:
        per = {j: results[j].get(c) for j in results if results[j].get(c)}
        scores = [weighted(r) for r in per.values()]
        board.append({"id": c, "score": round(sum(scores) / len(scores), 3) if scores else 0.0,
                      "judges": per, "stats": stats[c]})
    board.sort(key=lambda r: -r["score"])
    (out / f"scores_r{a.round}.json").write_text(json.dumps(board, indent=1))
    for r in board:
        crit = "; ".join(v.get("critique", "") for v in r["judges"].values())
        print(f"{r['id']:22s} {r['score']:.2f}  tiles {r['stats']['raw_unique']}->{r['stats']['unique']} "
              f"err {r['stats']['merge_err']}  | {crit[:180]}")
    print(f"run spend ${spent(out)['usd']:.2f}")


def cmd_refine(a):
    out = Path(a.out)
    led = ledger()
    board = json.loads((out / "scores_r1.json").read_text())
    seen = set()
    picks = []
    for r in board:                      # one per layout, best first
        layout = r["id"].split("_")[1]
        if layout in seen:
            continue
        seen.add(layout)
        picks.append(r)
        if len(picks) == a.top:
            break
    for r in picks:
        cid = r["id"]
        fixes = ["The CROW head must survive a 4-colour palette next to the body: give it a bright "
                 "white face mask and a gold beak, and keep it a clearly different hue from the body's "
                 "scales (or recolour the body so the crow stands out)."]
        for v in r["judges"].values():
            fixes += v.get("fixes", [])[:3]
        layout = cid.split("_")[1]
        prompt = (f"{STYLE}\n\nThe FIRST reference image is a draft of this boss arena. Redraw it as a "
                  f"better version of the SAME composition (keep its layout and its five heads' places), "
                  f"fixing these judged issues:\n- " + "\n- ".join(fixes[:6]) +
                  f"\n\n{BEAST}\n\nLAYOUT: {LAYOUTS[layout]}\n\n{BUDGET}")
        render(out, led, f"r2_{layout}_from_{cid.split('_', 2)[2]}", prompt,
               [Path(r["stats"]["raw"])] + REFS[1:], a.n)


def cmd_sheet(a):
    out = Path(a.out)
    boards = []
    for f in sorted(out.glob("scores_r*.json")):
        boards += json.loads(f.read_text())
    best = {}
    for r in boards:
        best[r["id"]] = r        # files are in round order: the latest (shared) judging wins
    ranked = sorted(best.values(), key=lambda r: -r["score"])
    # one per layout first, then fill
    picks, seen = [], set()
    for r in ranked:
        lay = r["id"].split("_")[1]
        if lay not in seen:
            picks.append(r)
            seen.add(lay)
    for r in ranked:
        if len(picks) >= a.top:
            break
        if r not in picks:
            picks.append(r)
    picks = picks[:a.top]
    picks.sort(key=lambda r: -r["score"])
    cols, scale = 3, 2
    cell = W * scale
    rows = (len(picks) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cell + 24) + 24, rows * (cell + 70) + 24), (24, 24, 40))
    d = ImageDraw.Draw(sheet)
    f1, f2 = font(24), font(16)
    lines = []
    for k, r in enumerate(picks):
        label = chr(ord("A") + k)
        im = Image.open(out / "quant" / f"{r['id']}_hero.png").resize((cell, cell), Image.NEAREST)
        x, y = 24 + (k % cols) * (cell + 24), 24 + (k // cols) * (cell + 70)
        lay = r["id"].split("_")[1]
        d.text((x, y), f"{label}  {lay}", fill=(255, 230, 150), font=f1)
        d.text((x, y + 30), f"score {r['score']:.2f}  tiles {r['stats']['unique']}  "
                            f"(raw {r['stats']['raw_unique']})", fill=(200, 200, 220), font=f2)
        sheet.paste(im, (x, y + 56))
        crit = [v.get("critique", "") for v in r["judges"].values()]
        lines.append({"label": label, "id": r["id"], "layout": lay, "score": r["score"],
                      "unique": r["stats"]["unique"], "raw_unique": r["stats"]["raw_unique"],
                      "merge_err": r["stats"]["merge_err"], "critiques": crit,
                      "palettes": r["stats"]["palettes"]})
    sheet.save(out / "contact_sheet.png")
    (out / "contact_sheet.json").write_text(json.dumps(lines, indent=1))
    for ln in lines:
        print(ln["label"], ln["id"], ln["score"], ln["critiques"])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("--out", required=True)
    g.add_argument("--n", type=int, default=2)
    j = sub.add_parser("judge")
    j.add_argument("--out", required=True)
    j.add_argument("--round", type=int, default=1)
    j.add_argument("--max-merge-err", type=float, default=45.0)
    j.add_argument("--with-ids", default="")
    r = sub.add_parser("refine")
    r.add_argument("--out", required=True)
    r.add_argument("--top", type=int, default=3)
    r.add_argument("--n", type=int, default=2)
    s = sub.add_parser("sheet")
    s.add_argument("--out", required=True)
    s.add_argument("--top", type=int, default=6)
    a = ap.parse_args()
    {"gen": cmd_gen, "judge": cmd_judge, "refine": cmd_refine, "sheet": cmd_sheet}[a.cmd](a)


if __name__ == "__main__":
    main()
