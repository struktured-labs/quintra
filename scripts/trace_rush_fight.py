#!/usr/bin/env python3
"""Trace one Boss Rush fight from a saved entry state (#861).

balance_rush.py --save-states DIR writes <hero>-<skill>-<seed>-f<fight>.state
at a fight's entry. This replays it with the bot pilot (controller_action, no
human filter) and logs, every --every frames: hero pose and HP, the target
the pilot aims at, the action, the boss HP, Hexa's phase and each limb's
state/stagger, and how many player shots are live. Ends on a kill, a death or
--frames.

  uv run --with pyboy python scripts/trace_rush_fight.py STATE --rom ROM \
      [--frames 10800] [--every 30] [--out tmp/trace.csv]
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import controller_action  # noqa: E402

ROOM = 5


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("state", type=Path)
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--frames", type=int, default=10800)
    ap.add_argument("--every", type=int, default=30)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    env = QuintraPyBoyEnv(args.rom)
    try:
        pb, mem, a = env.pb, env.pb.memory, env.addrs
        with open(args.state, "rb") as fh:
            pb.load_state(fh)
        env._held = 0
        pl = a["_player"]
        hexa = "_hexa_boss_active" in a
        rows = []
        hp0 = None
        stats = {"frames_in_aim": 0, "frames_a": 0}
        end = "frames"
        for frame in range(args.frames):
            if mem[a["_loop_current_screen"]] != ROOM:
                end = "left-room"
                break
            obs = env.observe()
            action = controller_action(obs, frame)
            env._set_action(action)
            pb.tick()
            giants = [h for h in obs["hostiles"] if h.get("giant")]
            core = next((h for h in obs["hostiles"] if "hexa_target" in h), None)
            boss_hp = giants[0]["hp"] if giants else (core["hp"] if core else -1)
            if hp0 is None and frame >= 60:
                hp0 = boss_hp
            stats["frames_a"] += bool(action & 1)
            if frame % args.every == 0:
                row = dict(frame=frame, x=obs["x"], y=obs["y"], hp=obs["hp"], mp=obs["mp"],
                           action=action, boss_hp=boss_hp,
                           target=core.get("hexa_target") if core else "",
                           shots=len(obs.get("player_shots", [])) if "player_shots" in obs else "")
                if hexa and mem[a["_hexa_boss_active"]]:
                    row["phase"] = mem[a["_hexa_phase"]]
                    row["spot"] = mem[a["_hexa_spotlight_limb"]]
                    row["limbs"] = " ".join(str(mem[a["_hexa_limb_state"] + i]) for i in range(5))
                rows.append(row)
            if mem[pl + 2] == 0:
                end = "died"
                break
            if not giants and not core and frame > 60:
                end = "no-boss"
                break
        last = rows[-1] if rows else {}
        print(f"[trace] {args.state.name}: end={end} frame={frame} boss_hp {hp0} -> "
              f"{last.get('boss_hp')} hero_hp {last.get('hp')} A-frames {stats['frames_a']}")
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with open(args.out, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=sorted({k for r in rows for k in r}))
                w.writeheader()
                w.writerows(rows)
    finally:
        env.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
