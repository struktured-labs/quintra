#!/usr/bin/env python3
"""Which cartridge code hurts the PyBoy pilot in a Colossus fight (#202).

Runs ``controller_action`` against progression-matched boss states and hooks
``sfx_play``: every SFX_HURT prints the frame, the calling function (return
address mapped through the ROM's .noi with the live ROM bank; a ``?addr`` is
a static function, look it up in that bank's modules) and what the pilot
could see at that moment: the nearest shot, the giant, and the hazards.

    uv run --with pyboy python scripts/diag_pilot_hurt.py 2 corvin 3 sauran
"""
from __future__ import annotations

import argparse
import re
from bisect import bisect_right
from collections import Counter
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv
import run_pyboy_checkpoints as pilot

ROOT = Path(__file__).resolve().parent.parent
SFX_HURT = 7          # src/audio/sfx.h enum order
CURRENT_BANK = 0xFF90  # __current_bank


def symbols(rom: Path) -> tuple[list[int], list[str]]:
    noi = rom.with_suffix(".noi").read_text()
    pairs = sorted((int(a, 16), n) for n, a in
                   re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", noi)
                   if not n.startswith(("l_", "s_", "b_", ".")))
    return [a for a, _ in pairs], [n for _, n in pairs]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pairs", nargs="+",
                        help="stage champion [stage champion ...]")
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--state-dir", type=Path, default=ROOT / "tmp/stage-states")
    parser.add_argument("--frames", type=int, default=3600)
    args = parser.parse_args()
    if len(args.pairs) % 2:
        parser.error("give stage/champion pairs")
    keys, names = symbols(args.rom)

    def where(addr: int) -> str:
        i = bisect_right(keys, addr) - 1
        if i < 0 or keys[i] >> 16 != addr >> 16 or addr - keys[i] > 0x1000:
            return f"?{addr:#x}"
        return f"{names[i]}+{addr - keys[i]:#x}"

    env = QuintraPyBoyEnv(args.rom)
    tally: Counter[str] = Counter()
    now = {"t": 0}

    def on_sfx(_ctx) -> None:
        pb = env.pb
        if pb.register_file.A != SFX_HURT:
            return
        sp = pb.register_file.SP
        ret = pb.memory[sp] | (pb.memory[sp + 1] << 8)
        full = ret if ret < 0x4000 else (pb.memory[CURRENT_BANK] << 16) | ret
        caller = where(full)
        obs = env.observe()
        px, py = obs["x"], obs["y"]
        shot = min((max(abs(q["x"] - px - 5), abs(q["y"] - py - 9))
                    for q in obs["projectiles"]), default=None)
        giant = next((g for g in obs["hostiles"] if g["giant"]), None)
        body = (max(abs(giant["x"] + 12 - px - 8), abs(giant["y"] + 12 - py - 12))
                if giant else None)
        tally[caller.split("+")[0]] += 1
        print(f"  t={now['t']} hurt by {caller} shot_d={shot} giant_d={body} "
              f"hazard={pilot.hazard_score(obs, px, py)}")

    sfx = keys[names.index("_sfx_play")]
    env.pb.hook_register(0, sfx, on_sfx, None)
    try:
        for i in range(0, len(args.pairs), 2):
            stage, champ = int(args.pairs[i]), args.pairs[i + 1]
            obs = env.load_state(args.state_dir
                                 / f"quintra-stage-{stage:02d}-boss-{champ}.pyboy")
            print(f"== stage {stage} {champ}")
            for t in range(args.frames):
                now["t"] = t
                obs, _, terminal, _ = env.step(pilot.controller_action(obs, t), 1)
                if terminal:
                    break
    finally:
        env.close()
    print("hurt sources:", tally.most_common())


if __name__ == "__main__":
    main()
