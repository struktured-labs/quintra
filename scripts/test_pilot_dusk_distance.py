#!/usr/bin/env python3
"""The arena pilot keeps its distance from Duskharrow, as a player would.

#1793 taught Wolfkin's pilot to leave the reaper while the Soul Link holds.
The other four held fire where they stood, 11-15 px from his robe, for a
quarter of the fight, and Corvin and Picsean fought the rest of it from there
too, though their shots cross the room. Corvin won 0 of 32 fights.

Live ROM, closed loop, a minute of Act II per hero, both healths held:

  * the link can be read: the HUD says NO ATK, in its own colour, on nearly
    every frame it holds. The pilot may only act on what a player can see;
  * in the second half of each link every hero stands well off the robe;
  * in the hunt Corvin and Picsean fire from range, and still land hits;
  * control: Sauran and Vespine, whose reach is short, still go in close.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_dusk_distance.py
"""
import os
import re
import statistics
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
EN, PL = SYM["_entities"], SYM["_player"]
FRAMES = 3600
ACT_TWO_HP = 160           # of 255: under 75%, over 50%
LINK_LATE = 48             # frames into the link: half of its 96 ticks
LINK_GAP, HUNT_GAP = 32, 20
STARTS = (0, 8, 16, 24, 32)    # one fight is luck: Corvin lands 12 to 46 by the start frame


def tile_ids():
    ids = {}
    for f in sorted((ROOT / "src").rglob("*.h")):
        for m in re.finditer(r"#define (BGT_AREA_[A-Z])\s+\(?(\d+)", f.read_text()):
            ids.setdefault(m[1][-1], int(m[2]))
    return ids


def fight(hero, word, start=0):
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / f"quintra-stage-06-boss-{hero}.pyboy")
    mem = env.pb.memory
    for _ in range(start):
        mem[PL + 15] = 60                          # i-frames: he waits unhurt
        env.pb.tick()
    if start:
        obs = env.observe()
    body = next(EN + i * 28 for i in range(32) if mem[EN + i * 28] == 2
                and mem[EN + i * 28 + 1] & 1 and mem[EN + i * 28 + 20] & 1)
    rpc.reset_pilot()
    late, fired, hits, links, read, run = [], [], 0, 0, 0, 0
    for f in range(FRAMES):
        mem[PL + 2] = mem[PL + 1]
        mem[body + 14] = ACT_TWO_HP
        pad = rpc.controller_action(obs, f)
        obs, *_ = env.step(pad, 1)
        dusk = obs.get("dusk") or {}
        if not any(h.get("giant") for h in obs["hostiles"]) or dusk.get("mode"):
            run = 0
            continue
        gap = rpc.reaper_gap(obs, obs["x"], obs["y"])
        if dusk.get("link"):
            run += 1
            links += 1
            base = 0x9C00 if mem[0xFF40] & 0x40 else 0x9800
            text = [mem[0, base + 10 + i] for i in (0, 1, 3, 4, 5)]
            shown = mem[0xFF40] & 0x20 and mem[0xFF4A] < 144
            read += bool(shown and text == word and mem[1, base + 10] & 7 == 5)
            if run > LINK_LATE:
                late.append(gap)
        else:
            run = 0
            if mem[SYM["_boss_act"]] == 1:
                hits += mem[body + 14] < ACT_TWO_HP
                if pad & rpc.ACTION_A:
                    fired.append(gap)
    env.pb.stop(save=False)
    assert links and late and fired, f"{hero}: no link or no shot in {FRAMES} frames"
    return statistics.median(late), statistics.median(fired), hits, 100 * read / links


def main():
    ids = tile_ids()
    word = [ids[c] for c in "NOATK"]
    bad = 0
    for hero in ("corvin", "picsean", "vespine", "sauran", "wolfkin"):
        late, fired, hits, seen = fight(hero, word)
        if hero in ("corvin", "picsean", "wolfkin"):
            # Both by the median: from 2 starts in 12, on main too, the late gap
            # of one fight is under LINK_GAP. Wolfkin's too (#2096): on main
            # 8dee55aa0 start 0 clears LINK_GAP by one pixel (33), and a code
            # change with no effect on Duskharrow shifted start 0 to 26 while
            # the other 11 of 12 starts stayed at 39-43 px (median 40 both).
            more = [fight(hero, word, s) for s in STARTS[1:]]
            hits = statistics.median([hits] + [m[2] for m in more])
            late = statistics.median([late] + [m[0] for m in more])
        tests = [(seen >= 80, f"the HUD says NO ATK on {seen:.0f}% of the link"),
                 (late >= LINK_GAP, f"late in the link the gap to the robe is {late:.0f} px")]
        if hero in ("corvin", "picsean"):
            tests.append((fired >= HUNT_GAP and hits >= 15,
                          f"hunts from {fired:.0f} px and lands {hits} hits"))
        elif hero != "wolfkin":
            tests.append((fired < HUNT_GAP, f"short reach: hunts from {fired:.0f} px"))
        for ok, what in tests:
            bad += not ok
            print(f"[pilot-dusk] {'PASS' if ok else 'FAIL'} {hero}: {what}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
