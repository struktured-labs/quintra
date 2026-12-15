"""#1300 step 2b: judge E (five heads after the cut) and F (safe/hazard cue at 1x).

Claude Opus (claude -p) and GPT-5.5 through sprite-eval's judges and ledger, as in step 2.
Each candidate is shown at 1x (the real screen) and 2x.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent / "hexa-composition/tools"))
import compose_run as cr  # noqa: E402
from sprite_eval.judges import ClaudeJudge, OpenAIJudge, extract_json  # noqa: E402

cr.RUN_MAX_USD = 5.0

RUBRIC_E = """You are judging layout E ("ring") for a Game Boy Color true final boss, Hexa Dragmar: one huge
dragon whose ring-shaped body walls the arena, with FIVE heads that are the game's five hero classes:
WOLF (amber), LIZARD (green), CROW (white mask, gold beak), FISH (sky blue), WASP (yellow, black stripes).
Each candidate is shown at 1x (true screen size, left) and 2x (right), AFTER quantization to the real
hardware budget (5 palettes of 4 colours, one per 8x8 tile, at most 128 unique tiles). A 16x16 hero is
pasted at true scale. The previous draft lost the crow and the fish to the violet body.

Score 1-5: heads_distinct (MOST IMPORTANT: can you name all five heads, each clearly a different creature,
at 1x?), cute_appeal, epic_scale, playable_floor, one_creature. Also list which heads you can identify.
Reply with JSON only:
{"candidates": {"ID": {"heads_distinct": n, "cute_appeal": n, "epic_scale": n, "playable_floor": n,
 "one_creature": n, "heads_read": ["wolf", "..."], "critique": "one sentence"}, ...}}
Use exactly these IDs: {ids}"""

RUBRIC_F = """You are judging layout F ("spiral") for a Game Boy Color true final boss, Hexa Dragmar: one huge
dragon coiled in a spiral around its heart, five heads (wolf, lizard, crow, fish, wasp). New mechanic: a
coil is either SAFE (dim, in the background, the hero walks over it) or a HAZARD (bright, drawn IN FRONT of
the hero, contact damage). Each candidate shows the SAME arena twice: SAFE state (all coils dim) and HAZARD
state (one coil bright and in front). Top row 1x (true screen size), bottom row 2x. A 16x16 hero is pasted
at true scale; in the HAZARD state the bright coil covers part of it.

Score 1-5: cue_reads_1x (MOST IMPORTANT: at 1x, is it instantly clear which coil is dangerous and that the
dim ones are safe floor?), lanes (the open floor between coils is wide enough to dodge bullets),
heads_distinct (five different readable heads), cute_appeal, one_creature.
Reply with JSON only:
{"candidates": {"ID": {"cue_reads_1x": n, "lanes": n, "heads_distinct": n, "cute_appeal": n,
 "one_creature": n, "critique": "one sentence"}, ...}}
Use exactly these IDs: {ids}"""

W_E = {"heads_distinct": 3, "cute_appeal": 2, "epic_scale": 1, "playable_floor": 1, "one_creature": 1}
W_F = {"cue_reads_1x": 3, "lanes": 2, "heads_distinct": 1, "cute_appeal": 2, "one_creature": 1}


def label(d, xy, s):
    d.text(xy, s, fill=(255, 230, 150))


def e_sheet(states, ids, path):
    cw = 248 + 496 + 24
    sheet = Image.new("RGB", (cw * 2 + 24, ((len(ids) + 1) // 2) * (496 + 30) + 24), (24, 24, 40))
    d = ImageDraw.Draw(sheet)
    for k, cid in enumerate(ids):
        im = Image.open(states / f"{cid}.png")
        x, y = 24 + (k % 2) * cw, 12 + (k // 2) * (496 + 30)
        label(d, (x, y), cid)
        sheet.paste(im, (x, y + 16))
        sheet.paste(im.resize((496, 496), Image.NEAREST), (x + 256, y + 16))
    sheet.save(path)


def f_sheet(states, ids, path):
    cw = 2 * 496 + 32
    sheet = Image.new("RGB", (cw * len(ids) + 24, 16 + 248 + 24 + 496 + 32), (24, 24, 40))
    d = ImageDraw.Draw(sheet)
    for k, cid in enumerate(ids):
        x = 24 + k * cw
        label(d, (x, 4), f"{cid}: SAFE (left)  HAZARD (right)")
        for j, st in enumerate(("safe", "hazard")):
            im = Image.open(states / f"{cid}_{st}.png")
            sheet.paste(im, (x + j * 264, 20))
            sheet.paste(im.resize((496, 496), Image.NEAREST), (x + j * 512, 20 + 248 + 16))
    sheet.save(path)


def judge(out, rubric, weights, ids, sheet, tag):
    led = cr.ledger()
    cfg = SimpleNamespace(judges={"claude_model": "opus", "openai_model": "gpt-5.5"})
    prompt = rubric.replace("{ids}", ", ".join(ids))
    res = {}
    for name, j in (("claude", ClaudeJudge(cfg, led, out)), ("openai", OpenAIJudge(cfg, led))):
        cr.check_run(out, led, 1.0)
        before = led.run_total
        try:
            res[name] = extract_json(j.ask(prompt, [sheet], f"hexa-composition-ef judge {tag}"))["candidates"]
        except Exception as ex:  # noqa: BLE001
            print(f"  judge {name} failed: {type(ex).__name__}: {str(ex)[:300]}")
            res[name] = {}
        cr.add_spend(out, led.run_total - before)
    board = []
    tot = sum(weights.values())
    for c in ids:
        per = {n: r[c] for n, r in res.items() if c in r}
        sc = [sum(weights[k] * float(v.get(k, 0)) for k in weights) / tot for v in per.values()]
        board.append({"id": c, "score": round(sum(sc) / len(sc), 3) if sc else 0.0, "judges": per})
    board.sort(key=lambda r: -r["score"])
    return board


def main():
    out = Path(sys.argv[1])
    cfg = json.loads((out / "states.json").read_text())
    states = HERE / cfg["out"]
    e_ids = [c["id"] for c in cfg["e"]]
    f_ids = [c["id"] for c in cfg["f"]]
    e_sheet(states, e_ids, out / "judge_e.png")
    f_sheet(states, f_ids, out / "judge_f.png")
    boards = {"e": judge(out, RUBRIC_E, W_E, e_ids, out / "judge_e.png", "E"),
              "f": judge(out, RUBRIC_F, W_F, f_ids, out / "judge_f.png", "F")}
    (out / "scores.json").write_text(json.dumps(boards, indent=1))
    for g, b in boards.items():
        for r in b:
            extra = {n: v.get("heads_read", "") for n, v in r["judges"].items()} if g == "e" else ""
            print(g, r["id"], r["score"], extra, "|", "; ".join(v.get("critique", "") for v in r["judges"].values())[:300])
    print(f"run spend ${cr.spent(out)['usd']:.2f}")


if __name__ == "__main__":
    main()
