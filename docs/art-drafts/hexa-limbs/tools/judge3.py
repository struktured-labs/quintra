"""Judge each limb's quantized pose candidates (Claude Opus + GPT-5.5, the sprite-eval judges).
Writes judge_<round>.json: per limb and pose, every candidate's weighted score; the best wins."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheet3  # noqa: E402
from boxes import PERSONA  # noqa: E402
from sprite_eval.judges import ClaudeJudge, OpenAIJudge, extract_json  # noqa: E402
from sprite_eval.spend import Ledger  # noqa: E402

HERE = sheet3.HERE
W = {"cute_appeal": 3, "personality": 2, "reads_1x": 2, "same_head": 2, "clean": 1}
RUBRIC = """You judge pose art for a Game Boy Color boss, HEXA DRAGMAR: a huge cute five-headed dragon whose
violet scaly body coils around the arena, seen from above. This sheet shows {persona}.
The first panel is its IDLE pose (approved, fixed). The others are candidate poses: TELEGRAPH poses (a wind-up
that warns the player about half a second before the attack) and ATTACK poses. Each is shown at 3x with the
same art at 1x (the real screen size) below it. Candidates: {ids}.
Score every candidate 1-5 on:
- cute_appeal: cute and appealing at a glance, like Kirby's Dream Land 2 or Pokemon Crystal.
- personality: shows this head's own personality ({short}).
- reads_1x: at 1x the pose reads clearly as its kind (a wind-up warning / an attack) and clearly differs from idle.
- same_head: still the same head as idle (face, colours, silhouette idea).
- clean: clean pixels, no stray specks or broken shapes.
Return JSON only: {{"candidates": {{"<id>": {{"cute_appeal": n, "personality": n, "reads_1x": n, "same_head": n,
"clean": n, "critique": "<one sentence, with a concrete fix if it is weak>"}}, ...}}}}"""


def main():
    rnd = sys.argv[1] if len(sys.argv) > 1 else "1"
    cands = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else sheet3.discover()
    led = Ledger(Path("~/.local/share/argon_usage.jsonl").expanduser(), 300.0, 2.5, "quintra-lane3")
    cfg = SimpleNamespace(judges={"claude_model": "opus", "openai_model": "gpt-5.5"})
    judges = {"claude": ClaudeJudge(cfg, led, HERE), "openai": OpenAIJudge(cfg, led)}
    outd = HERE / f"sheets_j{rnd}"
    outd.mkdir(exist_ok=True)
    result = {}
    for limb, c in cands.items():
        sheet3.limb_sheet(limb, c, outd / f"{limb}.png")
        labels = {}
        for pose in ("telegraph", "attack"):
            for cid in c[pose]:
                tag = (f"{pose.upper()} {chr(65 + c[pose].index(cid))}" if len(c[pose]) > 1 else pose.upper())
                labels[tag] = cid
        res = {}
        for name, j in judges.items():
            try:
                res[name] = extract_json(j.ask(RUBRIC.format(persona=PERSONA[limb], short=PERSONA[limb].split(":")[1].strip(),
                                                             ids=", ".join(labels)),
                                               [outd / f"{limb}.png"], f"hexa limbs #1300 judge {limb}"))["candidates"]
            except Exception as ex:  # noqa: BLE001
                print(f"  judge {name} {limb}: {type(ex).__name__}: {str(ex)[:200]}")
                res[name] = {}
        board = {}
        for tag, cid in labels.items():
            per = {n: r[tag] for n, r in res.items() if tag in r}
            sc = [sum(W[k] * float(v.get(k, 0)) for k in W) / sum(W.values()) for v in per.values()]
            board[cid] = {"score": round(sum(sc) / len(sc), 3) if sc else 0.0,
                          "critique": " / ".join(v.get("critique", "") for v in per.values())}
        result[limb] = board
        for cid, r in sorted(board.items()):
            print(f"{cid} {r['score']} | {r['critique'][:230]}", flush=True)
    (HERE / f"judge_{rnd}.json").write_text(json.dumps(result, indent=1))
    print(f"judge spend ${led.run_total:.2f}")


if __name__ == "__main__":
    main()
