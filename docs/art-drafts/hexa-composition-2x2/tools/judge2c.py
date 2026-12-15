"""#1300 step 2c: judge the 2x2 F candidates (Claude Opus + GPT-5.5 via sprite-eval)."""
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
RUBRIC = """You are judging candidates for a Game Boy Color true final boss arena, Hexa Dragmar: one huge
dragon whose thick, scaly purple body coils in a SPIRAL around a glowing heart, with five heads that are the
game's hero classes (wolf amber, lizard green, crow white mask + gold beak, fish sky blue, wasp yellow/black).
The designer picked this spiral look ("thick scaly body, full coils, no thinning") and wants it scaled to a
2x2-screen scrolling arena (320x288 px); the 160x144 camera follows a 16x16 hero. Coil mechanic: SAFE coils
are dim and the hero walks over them; HAZARD coils are bright, drawn in front of the hero and hurt.
Each candidate (labelled) shows the whole arena at 2x after the real hardware budget, and below it four
160x144 camera windows at 1x (true screen size).

Score 1-5: faithful_thick (keeps the chosen thick, full, scaly spiral), heads_distinct (five readable,
different heads), hazard_reads_1x (bright dangerous coils vs dim safe ones obvious at 1x), screens_play
(each camera window is readable and interesting; travelling between heads makes sense), cute_appeal.
Reply with JSON only:
{"candidates": {"ID": {"faithful_thick": n, "heads_distinct": n, "hazard_reads_1x": n, "screens_play": n,
 "cute_appeal": n, "critique": "one sentence", "fixes": ["...", "..."]}, ...}}
Use exactly these IDs: {ids}"""
WTS = {"faithful_thick": 2, "heads_distinct": 2, "hazard_reads_1x": 2, "screens_play": 1, "cute_appeal": 2}


def board_sheet(sheets, ids, path):
    cell_w, cell_h = 640, 576 + 20 + 144 + 30
    s = Image.new("RGB", (2 * (cell_w + 24) + 24, 2 * (cell_h + 24) + 24), (24, 24, 40))
    d = ImageDraw.Draw(s)
    for k, cid in enumerate(ids):
        x, y = 24 + (k % 2) * (cell_w + 24), 24 + (k // 2) * (cell_h + 24)
        d.text((x, y), cid, fill=(255, 230, 150))
        arena = Image.open(sheets / f"{cid}_arena.png")
        s.paste(arena.resize((640, 576), Image.NEAREST), (x, y + 16))
        cams = json.loads((sheets / f"{cid}_stats.json").read_text())["cams"]
        for j, (cx, cy) in enumerate(cams):
            s.paste(arena.crop((cx, cy, cx + 160, cy + 144)), (x + j * 160, y + 16 + 576 + 20))
    s.save(path)


def main():
    out = Path(sys.argv[1])
    sheets = out / "sheets"
    ids = sorted(p.name[:-11] for p in sheets.glob("*_stats.json"))
    path = out / "judge.png"
    board_sheet(sheets, ids, path)
    led = cr.ledger()
    cfg = SimpleNamespace(judges={"claude_model": "opus", "openai_model": "gpt-5.5"})
    prompt = RUBRIC.replace("{ids}", ", ".join(ids))
    res = {}
    for name, j in (("claude", ClaudeJudge(cfg, led, out)), ("openai", OpenAIJudge(cfg, led))):
        cr.check_run(out, led, 1.0)
        before = led.run_total
        try:
            res[name] = extract_json(j.ask(prompt, [path], "hexa-composition-2x2 judge"))["candidates"]
        except Exception as ex:  # noqa: BLE001
            print(f"  judge {name} failed: {type(ex).__name__}: {str(ex)[:300]}")
            res[name] = {}
        cr.add_spend(out, led.run_total - before)
    tot = sum(WTS.values())
    board = []
    for c in ids:
        per = {n: r[c] for n, r in res.items() if c in r}
        sc = [sum(WTS[k] * float(v.get(k, 0)) for k in WTS) / tot for v in per.values()]
        board.append({"id": c, "score": round(sum(sc) / len(sc), 3) if sc else 0.0, "judges": per})
    board.sort(key=lambda r: -r["score"])
    (out / "scores.json").write_text(json.dumps(board, indent=1))
    for r in board:
        print(r["id"], r["score"], "|", " ;; ".join(v.get("critique", "") for v in r["judges"].values())[:420])
        print("   fixes:", [f for v in r["judges"].values() for f in v.get("fixes", [])][:4])
    print(f"run spend ${cr.spent(out)['usd']:.2f}")


if __name__ == "__main__":
    main()
