#!/usr/bin/env python3
"""#1991: the Sun Golem's fists and bear never put 11 OBJs on a line.

Lane 1's QA pass (#1991) saw 11 OBJs on one line in 7 Easy Sun Golem fights,
4 to 6 frames each. The fists, the bear and the idols were drawn before the
generic pass, where oam_cap never hides a cell: the hero, two resting fists,
a fist in its swing and the bear's row came to 11, and the hardware dropped
the last. golem_cells.c now draws the boss bar first and starts the generic
range after it, so they share the round robin with enemies and shots.

The Easy Picsean fight from the stage-7 boss state, the pilot playing, is run
twice for FRAMES frames:

  capped    the ROM as built;
  uncapped  _oam_cap_lines_off = 1, the line pass off. The control: it must
            put more than 10 OBJs on a line, or the fight never crowded and
            the capped run proves nothing.

On the capped run, reading hardware OAM (0xFE00) every frame:
  * no line holds more than 10 OBJs;
  * the cap hid something (_oam_cap_hidden > 0 on some frame);
  * the cap never hides the hero (OAM 0..3) or the boss bar (the four
    cells before _oam_cap_gen_lo): _oam_cap_hid_y stays 0 for them. (The
    hero's own blink after a hit takes its cells off too; that is not the
    cap's.)

Run:
  TMPDIR=$PWD/tmp PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
    uv run --with pyboy python scripts/test_golem_lines.py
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
STATE = STATES / "quintra-stage-07-boss-picsean-easy.pyboy"
FRAMES = 2600          # the crowding is at frames 2322-2330 on main 69532cd78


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
        sys.exit(f"[golem-lines] FAIL missing {STATE}: run make (it writes the stage states)")
    worst, crowded, hid, lost = play(0)
    c_worst, c_crowded, _, _ = play(1)
    print(f"[golem-lines] capped: worst line {worst}, {crowded} frames over 10, "
          f"most hidden in a build {hid}; uncapped: worst {c_worst}, {c_crowded} frames over 10")
    if c_worst <= 10:
        sys.exit("[golem-lines] FAIL the control never crowded a line: move FRAMES or the state")
    if worst > 10:
        sys.exit(f"[golem-lines] FAIL {crowded} frames put {worst} OBJs on a line")
    if not hid:
        sys.exit("[golem-lines] FAIL the cap never hid a cell, so it was not what kept the lines")
    if lost:
        sys.exit(f"[golem-lines] FAIL the cap hid the hero or the bar: {lost}")
    print("[golem-lines] PASS the fists and the bear share the crowded line's round robin")


if __name__ == "__main__":
    main()
