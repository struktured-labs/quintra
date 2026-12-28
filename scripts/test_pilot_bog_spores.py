#!/usr/bin/env python3
"""The arena pilot keeps off Bogheart's spore marks (#1766).

Live ROM, closed loop: run_pyboy_checkpoints.controller_action plays Sauran,
the slowest hero, in the stage-5 Colossus arena for a minute of Act III (its
flood pools beside the marks) and a minute of Act IV (three marks in a row).

The pilot used to know a mark only while it stood on one, and the evade layer
not at all. Among the pools that layer vetoed the step off the mark, and in
Act IV the pilot stepped clear and walked back under it. Spores were nine of
its ten hits, 1 to 2 a minute, and Sauran won 1 fight in 16.

  * each act: marks fall, and at most one in eight lands on the hero
    (bog_hurts[2], the cart's own count), over three starts a few frames
    apart. One start alone judged luck: main's Act IV took 0 to 2 hits of
    24 marks, 8 of 194 in eight starts, and 42 of 147 with a pilot whose
    evade layer cannot see the marks;
  * control: a hero that stands still is struck;
  * the marks reach the pilot as hazards, with the cart's own box.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_bog_spores.py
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
STATE = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states")) \
    / "quintra-stage-05-boss-sauran.pyboy"
SYM = {m[1]: int(m[2], 16) for m in re.finditer(
    r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
EN, PL, ACT = SYM["_entities"], SYM["_player"], SYM["_boss_act"]
SPORE_HITS, SPORE_T = SYM["_bog_hurts"] + 2, SYM["_bog_sp_t"]
FRAMES = 3600
STARTS = (0, 7, 23)       # frames waited before the pilot takes over


def fight(act, pilot, wait=0):
    """A minute of one act: (marks dropped, marks that hit the hero)."""
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATE)
    for _ in range(wait):
        obs, *_ = env.step(0, 1)
    mem = env.pb.memory
    core = EN + mem[SYM["_large_boss_index"]] * 28
    rpc.reset_pilot()
    drops = 0
    last = None
    begun = 0
    held = [0, 0, 0]
    for f in range(FRAMES + 1200):
        mem[core + 14] = max(1, mem[core + 23] * (100, 70, 45, 20)[act] // 100)
        mem[PL + 2] = mem[PL + 1]
        if mem[ACT] == act and last is None:
            last, begun = mem[SPORE_HITS], f
        obs, *_ = env.step(rpc.controller_action(obs, f) if pilot else 0, 1)
        now = [mem[SPORE_T + k] for k in range(3)]
        if not pilot and 1 in now:       # the control: no root's i-frames in the way
            mem[PL + 15] = 0
        if last is not None:
            drops += any(n > h for n, h in zip(now, held))
            if any(now):
                marks = [h for h in obs["hazards"] if h["kind"] == "spore"]
                x, y = mem[SYM["_bog_sp_x"]], mem[SYM["_bog_sp_y"]]
                assert len(marks) == sum(map(bool, now)), f"{now} seen as {marks}"
                if now[0]:
                    m = marks[0]
                    assert (m["x0"], m["y0"], m["x1"], m["y1"]) == (x - 9, y - 9, x + 10, y + 10)
            if f - begun >= FRAMES:
                break
        held = now
    assert last is not None, f"Act {act + 1} never began"
    hits = mem[SPORE_HITS] - last
    env.pb.stop(save=False)
    return drops, hits


def main():
    assert STATE.exists(), f"no stage state {STATE} (run make)"
    bad = 0
    for act, name in ((2, "Act III"), (3, "Act IV")):
        drops, stood = fight(act, False)
        assert drops >= 5 and stood >= 3, f"{name}: control, {stood} hits of {drops} drops"
        runs = [fight(act, True, wait) for wait in STARTS]
        drops, hits = (sum(r[k] for r in runs) for k in (0, 1))
        ok = min(r[0] for r in runs) >= 5 and hits * 8 <= drops
        bad += not ok
        print(f"[pilot-bog-spores] {'PASS' if ok else 'FAIL'} {name}: {hits} of {drops} spore "
              f"drops hit the pilot, {stood} a hero standing still")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
