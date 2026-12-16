"""#1300 step 6: Hexa Dragmar's pre-fight scenes and farewell picture, candidates for Carmelo.

Adapted from lane 3's step-2 compose_run.py. Generation, spend ledger and judges come from
sprite-eval (the sprite-eval-pipeline): gpt-image-2.6-sunburst renders conditioned on the
approved beast, its heads and the heroes; every paid call in the shared ledger under a per-run
cap; Claude (opus) and OpenAI (gpt-5.5) judges. Each candidate is quantized to the vignette
budget (scene_quant.py: 112x96, 6 palettes, <= 128 tiles) BEFORE it is judged.

  scene_run.py gen    --out DIR --n 3
  scene_run.py judge  --out DIR --round 1
  scene_run.py refine --out DIR
  scene_run.py judge  --out DIR --round 2
  scene_run.py sheet  --out DIR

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
from scene_quant import H, W, quantize  # noqa: E402

from sprite_eval.judges import ClaudeJudge, OpenAIJudge, extract_json  # noqa: E402
from sprite_eval.spend import Ledger, usage_cost  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
REFS = [HERE / "refs/ref_beast_3x.png", HERE / "refs/ref_heads_small.png", HERE / "refs/ref_heroes.png"]
MODEL = "gpt-image-2.6-sunburst"
LEDGER = "~/.local/share/argon_usage.jsonl"
RUN_MAX_USD = 12.0
CAP_USD = 300.0
IMAGE_FALLBACK_USD = 0.30

STYLE = (
    "A Game Boy Color CUTSCENE picture: true low-resolution pixel art shown enlarged with big crisp "
    "square pixels, no anti-aliasing, no gradients, no glow blur, no dithering noise, flat colours, "
    "big simple readable shapes, a dark violet-black backdrop. Cute and appealing like the cutscenes "
    "of Kirby's Dream Land 2, Pokemon Crystal and Link's Awakening DX: charming, never grim or gory. "
    "Landscape framing a little wider than tall (7:6)."
)

BEAST = (
    "The subject is HEXA DRAGMAR, the game's hidden true final boss, exactly as in the FIRST reference "
    "(a top-down view of it coiled around its arena): ONE gigantic dragon with a long purple scaly body "
    "in a SPIRAL coil, a glowing heart-shaped core (pink and gold) at the centre of the spiral, a "
    "flame-tipped tail (pink and pale yellow), and FIVE heads on long necks, the five class aspects: "
    "an orange WOLF head, a pink CROW head with a gold beak, a yellow WASP head, a green LIZARD head "
    "and a blue FISH head. The SECOND reference shows the heads close up. Keep these colours and "
    "these five heads so it is clearly the same creature."
)

BUDGET = (
    "It must survive a Game Boy Color budget: about 18-24 distinct colours in 6 colour families "
    "(the purple body, the heart, and the heads' colours), 4 shades each; repeat scale patterns; no "
    "texture noise or tiny scattered details. No text, no letters, no speech bubbles, no UI, no "
    "border or frame."
)

SCENES = {
    "stir": "SCENE 1, IT STIRS: the sleeping beast awakens in its dark sanctum. Its spiral coils fill the "
            "picture, the heart at the centre starts to glow brighter, and the five heads lift sleepily "
            "from the coils, eyes blinking open, a yawn on the wolf, dust motes rising. A three-quarter "
            "view from slightly above, so the coils and all five heads are visible.",
    "scale": "SCENE 2, A CLOSE-UP: an extreme close-up of one patch of the beast's big rounded purple scale "
             "plates, filling the picture, and between them one HUGE eye sliding open: a gold iris with a "
             "pink slit pupil and a single bright highlight. Awe, but cute: long lashes, a gleam.",
    "face": "SCENE 3, THE HERO FACES IT: a small cute chibi hero seen from BEHIND stands in the lower third, well inside the picture (never touching its bottom edge), "
            "on the dark floor (about one sixth of the picture's height; it looks like the heroes in the "
            "THIRD reference) facing the towering beast. The five heads loom over the hero in an arc across "
            "the top of the picture, each with its own expression, and the heart glows between them. "
            "Dramatic scale, but cute.",
    "farewell": "SCENE 4, FAREWELL: the defeated beast at peace, gentle and kind as it fades. Its five heads "
                "are bowed with soft closed eyes or small smiles, its heart dims to a warm ember, and little "
                "motes and sparkles of light drift up from its coils as it begins to fade away. Bittersweet "
                "and warm, the picture shown while it speaks its last wisdom to the hero.",
}

RUBRIC = """You are judging CUTSCENE picture candidates for a Game Boy Color game's hidden true final
boss, Hexa Dragmar. Each candidate (labelled with its ID) is shown AFTER quantization to the real hardware
budget: 112x96 px (14x12 BG tiles), 6 palettes of 4 colours (one palette per 8x8 tile), at most 128 unique
tiles, shown enlarged. The FIRST image in the attachments is the sheet; the beast's look is fixed by
the approved arena art: a purple spiral-coiled dragon, a pink-gold heart, five heads (orange wolf, pink
crow with gold beak, yellow wasp, green lizard, blue fish), a flame tail.

Every ID belongs to one scene, named in the ID: stir (it awakens), scale (close-up of scales and one huge
eye opening), face (a tiny hero from behind faces the looming five heads), farewell (the defeated beast
fades gently while it speaks its last wisdom). "Cute and appealing beats accurate." Reference games:
Kirby's Dream Land 2, Pokemon Crystal, Link's Awakening DX.

Score each candidate 1-5 on:
- cute_appeal (MOST IMPORTANT, counts 3x): charming, characterful, appealing at a glance; not grim or muddy
- reads_as_scene: a viewer instantly gets the scene its ID names
- same_beast: clearly the same creature as the approved art (purple coils, the five coloured heads, heart)
- composition: a strong, simple, framed picture at 112x96; nothing important cut off
- budget_survival: shapes and faces stay legible after the hardware quantization (no mush)

Reply with JSON only:
{"candidates": {"ID": {"cute_appeal": n, "reads_as_scene": n, "same_beast": n, "composition": n,
 "budget_survival": n, "critique": "one sentence", "fixes": ["concrete fix", "..."]}, ...}}
Use exactly these IDs: {ids}"""

WEIGHTS = {"cute_appeal": 3, "reads_as_scene": 1, "same_beast": 1, "composition": 1, "budget_survival": 1}


def ledger():
    return Ledger(LEDGER, CAP_USD, RUN_MAX_USD, lane="quintra-lane5-1300")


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


def render(out, led, tag, prompt, refs, n, size="1024x1024"):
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
            resp = client.images.edit(model=MODEL, image=files, prompt=prompt, size=size,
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
    led.record("openai", MODEL, f"hexa-scenes #1300 step 6 {tag}", {"images": n}, est)
    add_spend(out, est)
    paths = []
    for k, d in enumerate(resp.data):
        p = raw / f"{tag}_{k}.png"
        p.write_bytes(base64.b64decode(d.b64_json))
        paths.append(p)
    print(f"  {tag}: {len(paths)} render(s), ${est:.2f}", flush=True)
    return paths


CLEAR = ("Keep it SIMPLE so it survives 128 tiles: the five heads BIG and bold with clear faces "
         "(each head at least a fifth of the picture's height), the coils as a few large smooth bands "
         "with big scale plates, plenty of plain dark backdrop, everything important well inside the "
         "frame with a margin on every side.")


def cmd_gen(a):
    out = Path(a.out)
    led = ledger()
    names = a.scenes.split(",") if a.scenes else list(SCENES)
    for name in names:
        prompt = f"{STYLE}\n\n{BEAST}\n\n{SCENES[name]}\n\n{CLEAR if a.round > 1 else ''}\n\n{BUDGET}"
        render(out, led, f"r{a.round}_{name}", prompt, REFS, a.n,
               size="1536x1024" if a.round > 1 else "1024x1024")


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
        r["image"].save(q / f"{cid}_hero.png")
        s = {k: v for k, v in r.items() if k != "image"}
        s["raw"] = str(raw)
        jf.write_text(json.dumps(s))
        stats[cid] = s
    return stats


def judge_sheet(out, ids, path, scale=3):
    cols = 4
    cell = W * scale
    cellh = H * scale
    rows = (len(ids) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cell + 16) + 16, rows * (cellh + 40) + 16), (240, 240, 240))
    d = ImageDraw.Draw(sheet)
    f = font(22)
    for k, cid in enumerate(ids):
        im = Image.open(out / "quant" / f"{cid}_hero.png").resize((cell, cellh), Image.NEAREST)
        x, y = 16 + (k % cols) * (cell + 16), 16 + (k // cols) * (cellh + 40)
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
    gated = [c for c in ids if stats[c]["merge_err"] <= a.max_merge_err]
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
            res = extract_json(judge.ask(prompt, [sheet], f"hexa-scenes judge r{a.round}"))["candidates"]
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
    for r in board:                      # the best of each scene
        scene = r["id"].split("_")[1]
        if scene in seen:
            continue
        seen.add(scene)
        fixes = []
        for v in r["judges"].values():
            fixes += v.get("fixes", [])[:3]
        prompt = (f"{STYLE}\n\nThe FIRST reference image is a draft of this cutscene picture. Redraw it as a "
                  f"better version of the SAME picture (keep its composition), fixing these judged issues:\n- "
                  + "\n- ".join(fixes[:6]) + f"\n\n{BEAST}\n\n{SCENES[scene]}\n\n{BUDGET}")
        render(out, led, f"r2_{scene}_from_{r['id'].split('_', 2)[2]}", prompt,
               [Path(r["stats"]["raw"])] + REFS[:2], a.n)


def cmd_sheet(a):
    out = Path(a.out)
    best = {}
    for f in sorted(out.glob("scores_r*.json")):
        for r in json.loads(f.read_text()):
            best[r["id"]] = r            # round order: the latest judging wins
    scale, per = 3, a.per_scene
    cell, cellh = W * scale, H * scale
    scenes = list(SCENES)
    sheet = Image.new("RGB", (per * (cell + 24) + 24 + 140, len(scenes) * (cellh + 64) + 24), (24, 24, 40))
    d = ImageDraw.Draw(sheet)
    f1, f2 = font(24), font(15)
    lines = []
    for row, scene in enumerate(scenes):
        ranked = sorted((r for r in best.values() if r["id"].split("_")[1] == scene), key=lambda r: -r["score"])
        y = 24 + row * (cellh + 64)
        d.text((24, y + cellh // 2), scene, fill=(255, 230, 150), font=f1)
        for k, r in enumerate(ranked[:per]):
            label = f"{scene}{k + 1}"
            x = 164 + k * (cell + 24)
            im = Image.open(out / "quant" / f"{r['id']}.png").resize((cell, cellh), Image.NEAREST)
            d.text((x, y), f"{label}  score {r['score']:.2f}  tiles {r['stats']['unique']}",
                   fill=(200, 200, 220), font=f2)
            sheet.paste(im, (x, y + 24))
            lines.append({"label": label, "id": r["id"], "scene": scene, "score": r["score"],
                          "unique": r["stats"]["unique"], "raw_unique": r["stats"]["raw_unique"],
                          "merge_err": r["stats"]["merge_err"],
                          "critiques": [v.get("critique", "") for v in r["judges"].values()],
                          "palettes": r["stats"]["palettes"]})
    sheet.save(out / "contact_sheet.png")
    srcs = Image.new("RGB", (per * (cell + 24) + 24, len(scenes) * (cellh + 40) + 24), (24, 24, 40))
    for row, scene in enumerate(scenes):
        for k, ln in enumerate([l for l in lines if l["scene"] == scene]):
            raw = Path(best[ln["id"]]["stats"]["raw"])
            im = Image.open(raw).convert("RGB")
            w, h = im.size
            ch = min(h, w * H // W)
            cw = ch * W // H
            im = im.crop(((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch)).resize((cell, cellh))
            srcs.paste(im, (24 + k * (cell + 24), 24 + row * (cellh + 40)))
    srcs.save(out / "contact_sources.png")
    (out / "contact_sheet.json").write_text(json.dumps(lines, indent=1))
    for ln in lines:
        print(ln["label"], ln["id"], ln["score"], ln["critiques"])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("--out", required=True)
    g.add_argument("--n", type=int, default=3)
    g.add_argument("--round", type=int, default=1)
    g.add_argument("--scenes", default="")
    j = sub.add_parser("judge")
    j.add_argument("--out", required=True)
    j.add_argument("--round", type=int, default=1)
    j.add_argument("--max-merge-err", type=float, default=45.0)
    j.add_argument("--with-ids", default="")
    r = sub.add_parser("refine")
    r.add_argument("--out", required=True)
    r.add_argument("--n", type=int, default=2)
    s = sub.add_parser("sheet")
    s.add_argument("--out", required=True)
    s.add_argument("--per-scene", type=int, default=3)
    a = ap.parse_args()
    {"gen": cmd_gen, "judge": cmd_judge, "refine": cmd_refine, "sheet": cmd_sheet}[a.cmd](a)


if __name__ == "__main__":
    main()
