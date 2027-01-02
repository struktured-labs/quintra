#!/usr/bin/env python3
"""The pilot keeps a banked Will level while the boss's body is shut (#1823).

Six bosses turn a MAX away while they are shut (will_maxfx.c body_shut), and
the level stays banked. The pilot repeated the beat every other frame, over its
own dodge: at Rimeweaver it walked Vespine up under the jaws and held her there
until he bit, and she won 2 of 32 fights. Only Bogheart had a guard (#1575).

Harkstone, the fifth, is left out on purpose: keeping the level there cost wins
(skilled 65 -> 52 of 80 over the same fights).

Live ROM, closed loop, Vespine in each of the other four arenas for FRAMES
frames, with a level banked and the health held:

  * no MAX beat while the body is shut, by the cart's own bytes;
  * the body is shut long enough to tempt it: over 200 frames, The Unnamer over
    400 across three starts (how fast the pilot breaks his ring is chance: 151
    to 423 frames over six starts on one cart);
  * the body opens in that time, and the beat comes then (Briar Crown over the
    Unnamer's three starts: where she opens, against where the pilot stands,
    is chance too; #2061's minis moved one start to 394 frames open, all on
    the far wall, and the four others to 1,036-1,324 frames and 304-398
    beats). Not at Blood Hydra:
    the beat aims at the core in the coil, where no lane leads, so his level
    goes with an ordinary press;
  * control: the Kiln King turns no MAX away, and never reads as shut;
  * body_shut in the cart still asks these six bosses, and each of the five
    rules still reads the byte the pilot reads.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_shut_will.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
SYM = {m[1]: int(m[2], 16) for m in re.finditer(
    r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
PL = SYM["_player"]
HP, WILL_LEVEL = PL + 2, PL + 48
FRAMES = 3600
UNNAMER_STARTS = (0, 13, 29)     # idle frames before the pilot takes over
BOSSES = {2: "Briar Crown", 4: "Rimeweaver", 5: "Bogheart", 8: "Blood Hydra", 9: "The Unnamer"}
RULES = {  # each *_shut, and the byte its answer hangs on
    "wyrm": ("frost_wyrm.c", r"return !wy_open;"),
    "bog": ("bogheart.c", r"return !bog_open;"),
    "hydra": ("hydra_huge.c", r"return SCRATCH_DOOM\[0\] \? 0 : 1;"),
    "briar": ("briar_crown.c", r"return is_crown\(j\) && !br_bloom;"),
    "unnamer": ("unnamer_refuse.c", r"return rf_state >= RF_GATHER && rf_state != RF_DONE")}


def play(stage, idle=0):
    """(frames shut, frames open, beats while shut, beats while open)"""
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / f"quintra-stage-{stage:02d}-boss-vespine.pyboy")
    mem, asked, count = env.pb.memory, [], [0, 0, 0, 0]
    real = rpc.will_max_lane
    rpc.will_max_lane = lambda o: asked.append(real(o)) or asked[-1]
    for _ in range(idle):                  # another start: the pilot's phase moves
        obs, *_ = env.step(0, 1)
    rpc.reset_pilot()
    try:
        for frame in range(FRAMES):
            asked.clear()
            giant = next((h for h in obs["hostiles"] if h["giant"]), None)
            if stage == 9 and frame == 300:     # #1910: Act III, and its ring
                base = next(e for e in range(SYM["_entities"], SYM["_entities"] + 896, 28)
                            if mem[e] == 2 and mem[e + 1] & 1 and mem[e + 20] & 1)
                mem[base + 14] = mem[base + 23] // 2 - 2
            action = rpc.controller_action(obs, frame)
            if giant is not None:
                shut = giant["shut"]
                count[0 if shut else 1] += 1
                count[2 if shut else 3] += any(asked)
            mem[HP], mem[WILL_LEVEL] = max(mem[HP], 8), 1
            obs, *_ = env.step(action, 1)
    finally:
        rpc.will_max_lane = real
        env.pb.stop(save=False)
    return count


def main():
    src = (ROOT / "src/game/will_maxfx.c").read_text()
    body = src[src.index("static u8 body_shut("):]
    asked = set(re.findall(r"(\w+)_shut\(j\)", body[:body.index("\n}")]))
    known = set(RULES) | {"harkstone"}
    assert asked == known, f"body_shut asks {asked}, this test knows {known}"
    for name, (path, rule) in RULES.items():
        assert re.search(rule, (ROOT / "src/game" / path).read_text()), f"{name}_shut changed"

    report = []
    for stage, name in BOSSES.items():
        runs = [play(stage, idle) for idle in (UNNAMER_STARTS if stage in (2, 9) else (0,))]
        shut, opened, bad, good = (sum(r[k] for r in runs) for k in range(4))
        assert shut > (400 if stage == 9 else 200), f"{name} was shut for only {[r[0] for r in runs]} frames"
        assert not bad, f"{name}: the pilot tried a MAX on the shut body {bad} times in {shut} frames"
        assert opened and (good or stage == 8), f"{name}: open {opened} frames, and no MAX tried then"
        report.append(f"{name} {shut}/{opened} frames shut/open, {good} beats")
    shut, _opened, _bad, good = play(3)
    assert not shut and good, f"control: the Kiln King read as shut {shut} frames, {good} beats"
    print("[pilot-shut-will] PASS " + "; ".join(report))


if __name__ == "__main__":
    main()
