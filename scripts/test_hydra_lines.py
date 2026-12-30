#!/usr/bin/env python3
"""#1880: the Blood Hydra's necks and heads never put 11 OBJs on a line.

Lane 1's QA pass (#1880) saw 11 OBJs on one line in the stage-8 Blood Hydra
fight; on main 4e3b92d26 the Normal Picsean fight still does (frame 4202 of
qa_sweep's run: the hero, five neck segments, a head's open-jaw row and the
stump glow). hydra_huge_draw sets no boss grid, so all its cells were drawn
before oam_cap_gen_lo, where the cap never hides one. large_boss.c now calls
boss_cells_first ahead of it (golem_cells.c, as the Sun Golem's fists, #1991):
the boss bar takes its cells first and the generic range starts after it, so
the necks, heads and stump glows share the round robin with enemies and shots.

The Normal Picsean fight from the stage-8 boss state, the pilot playing, is
run twice for FRAMES frames:

  capped    the ROM as built;
  uncapped  _oam_cap_lines_off = 1, the line pass off. The control: it must
            put more than 10 OBJs on a line, or the fight never crowded and
            the capped run proves nothing.

On the capped run, reading hardware OAM (0xFE00) every frame:
  * no line holds more than 10 OBJs;
  * the cap hid something (_oam_cap_hidden > 0 on some frame);
  * the cap never hides the hero (OAM 0..3) or the boss bar (the four
    cells before _oam_cap_gen_lo): _oam_cap_hid_y stays 0 for them.

Run:
  TMPDIR=$PWD/tmp PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
    uv run --with pyboy python scripts/test_hydra_lines.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from qa_sweep import scanline_max  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
STATE = STATES / "quintra-stage-08-boss-picsean.pyboy"
FRAMES = 6000


def sym(noi, name):
    return int(re.search(rf"^DEF {name} 0x([0-9A-Fa-f]+)", noi, re.M)[1], 16)


def play(lines_off):
    noi = ROM.with_suffix(".noi").read_text()
    off, hidden, gen_lo, bar_on, hid_y = (sym(noi, n) for n in (
        "_oam_cap_lines_off", "_oam_cap_hidden", "_oam_cap_gen_lo", "_boss_bar_on",
        "_oam_cap_hid_y"))
    env = QuintraPyBoyEnv(ROM)
    try:
        obs = env.load_state(STATE)
        m = env.pb.memory
        worst, crowded, hid, lost = 0, 0, 0, []
        for f in range(FRAMES):
            m[off] = lines_off
            env._set_action(rpc.controller_action(obs, f))
            env.pb.tick()
            obs = env.observe()
            n = scanline_max(m)
            worst = max(worst, n)
            crowded += n > 10
            hid = max(hid, m[hidden])
            if obs.get("screen") != 5:
                continue
            keep = [0, 1, 2, 3]
            if m[bar_on] and m[gen_lo] >= 8:
                keep += range(m[gen_lo] - 4, m[gen_lo])
            gone = [i for i in keep if m[hid_y + i]]
            if gone and len(lost) < 5:
                lost.append((f, gone))
        return worst, crowded, hid, lost
    finally:
        env.close()


def main():
    if not STATE.exists():
        sys.exit(f"[hydra-lines] FAIL missing {STATE}: run make (it writes the stage states)")
    worst, crowded, hid, lost = play(0)
    c_worst, c_crowded, _, _ = play(1)
    print(f"[hydra-lines] capped: worst line {worst}, {crowded} frames over 10, "
          f"most hidden in a build {hid}; uncapped: worst {c_worst}, {c_crowded} frames over 10")
    if c_worst <= 10:
        sys.exit("[hydra-lines] FAIL the control never crowded a line: move FRAMES or the state")
    if worst > 10:
        sys.exit(f"[hydra-lines] FAIL {crowded} frames put {worst} OBJs on a line")
    if not hid:
        sys.exit("[hydra-lines] FAIL the cap never hid a cell, so it was not what kept the lines")
    if lost:
        sys.exit(f"[hydra-lines] FAIL the cap hid the hero or the bar: {lost}")
    print("[hydra-lines] PASS the necks and heads share the crowded line's round robin")


if __name__ == "__main__":
    main()
