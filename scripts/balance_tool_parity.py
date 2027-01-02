#!/usr/bin/env python3
"""#2052: magic vs the B tools, per hero, in the balance arena.

The frozen pilot never fires a B tool (ward_wanted refuses a tool on B, and
nothing else taps B in a fight), so the stock arena cannot weigh a tool
against the hero's magic. This wrapper leaves the pilot's code alone and runs
balance_arena once per arm with two measurement-only changes:

  * after each checkpoint loads, B holds the arm's item: the hero's own spell
    (the checkpoint's item, "magic") or one tool, owned for the slice;
  * the same B-tap overlay on every arm: about once a second (frames 0-1 of
    each TAP_PERIOD), when the pilot's own hostile_firing_action finds a
    hostile in a lane within the arm's reach and MP covers the cost, the
    beat becomes lane + B (A up, so it is never the A+B Oath);
  * no ward in any arm. The pilot holds B for a ward only when a spell is
    on B (ward_wanted refuses a tool), and a ward hold stalls its attacks,
    so with the ward left in, the magic arm alone paid for it: the
    Morningstar held on B and never swung beat magic by 7 s a room for
    Vespine. The cart cannot ward with a tool on B, so the arms are made
    equal by taking the ward out of all of them (--keep-ward restores it).

The frozen pilot also presses B on its own: a four-beat tap every 180
frames when MP allows, and dodge + B against a threatening shot. Only the
overlay's taps are left out of "held" (the Morningstar on B) and "none" (the
hero's spell on B); the pilot's own presses still swing or cast. "nob"
strips B from every room beat, the real no-B control (#2056): "magic"
against "nob" is what B is worth to a hero.

Each arm writes its own arena CSV; --report prints win/clear rate, time and
damage dealt per hero and arm from them.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with pyboy==2.7.0 \\
        --with numpy --with pillow python scripts/balance_tool_parity.py \\
        --arms magic star boom hook bombs --out-dir tmp/parity -- \\
        --skills average --kinds entry boss --stages 2,5,8 --seeds 4 --jobs 1
    python3 scripts/balance_tool_parity.py --report tmp/parity
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# arm -> (item id or None for the checkpoint's spell, reach px, MP per use)
ARMS = {
    "magic": (None, 96, 1),
    "boom": (45, 84, 0),
    "hook": (46, 72, 0),
    "star": (47, 36, 0),
    "bombs": (48, 28, 2),
    "held": (47, 0, 256),       # the Morningstar on B; MP never covers 256
    "none": (None, 0, 256),     # the hero's own spell on B, no overlay taps
    "nob": (None, 0, 256),      # the hero's own spell on B, B never pressed
}
# Arms whose every room beat has B stripped. The frozen pilot taps B on its
# own (a four-beat tap every 180 frames with MP, and dodge + B), so "none"
# and "held" still press B: with the Morningstar owned, held swings it.
NO_B = {"nob"}
TAP_PERIOD = 60
PL_ITEM, PL_CHARGE, PL_KEYS = 18, 19, 44


def install(arm: str, keep_ward: bool = False) -> None:
    """Patch the env and the pilot entry point in this process; the arena's
    fork workers inherit both."""
    import run_pyboy_checkpoints as rpc
    from quintra_pyboy_env import QuintraPyBoyEnv

    if not keep_ward:
        rpc.ward_wanted = lambda obs: False

    item, reach, cost = ARMS[arm]
    load = QuintraPyBoyEnv.load_state

    def load_state(self, *a, **k):
        obs = load(self, *a, **k)
        if item is not None:
            m, p = self.pb.memory, self.addrs["_player"]
            m[p + PL_KEYS] |= 0x10 << (item - 45)
            m[p + PL_ITEM] = item
            m[p + PL_CHARGE] = 0
            obs = self.observe()
        return obs

    QuintraPyBoyEnv.load_state = load_state
    pilot = rpc.controller_action

    def controller_action(obs: dict, elapsed: int) -> int:
        action = pilot(obs, elapsed)
        if arm in NO_B:
            if obs.get("screen", rpc.SCREEN_ROOM) == rpc.SCREEN_DIALOG:
                return action
            return action & ~rpc.ACTION_B
        if action & rpc.ACTION_B or elapsed % TAP_PERIOD >= 2:
            return action
        if obs.get("mp", 0) < cost or not obs.get("hostiles"):
            return action
        for enemy in obs["hostiles"]:
            lane = rpc.hostile_firing_action(obs, enemy, reach)
            if lane:
                return (lane & 0x0F) | rpc.ACTION_B
        return action

    rpc.controller_action = controller_action


def run(arms, out_dir: Path, arena_args, keep_ward: bool = False) -> int:
    import multiprocessing as mp
    out_dir.mkdir(parents=True, exist_ok=True)
    rc = 0
    for arm in arms:
        ctx = mp.get_context("fork")
        proc = ctx.Process(target=_arm_main, args=(arm, out_dir, arena_args, keep_ward))
        proc.start()
        proc.join()
        print(f"[tool-parity] arm {arm}: exit {proc.exitcode}", flush=True)
        rc = rc or proc.exitcode
    return rc


def _arm_main(arm, out_dir, arena_args, keep_ward=False):
    install(arm, keep_ward)
    import balance_arena
    sys.argv = ["balance_arena.py", *arena_args, "--out", str(out_dir / f"{arm}.csv")]
    sys.exit(balance_arena.main())


def report(out_dir: Path) -> int:
    rows = defaultdict(list)
    for path in sorted(out_dir.glob("*.csv")):
        with path.open() as f:
            for r in csv.DictReader(f):
                rows[(r["hero"], r["kind"], path.stem)].append(r)
    if not rows:
        print(f"[tool-parity] no CSVs in {out_dir}")
        return 1
    print(f"{'hero':8} {'kind':6} {'arm':6} {'n':>3} {'won':>5} {'died':>5} "
          f"{'sec':>6} {'dealt':>6} {'taken':>6}")
    for (hero, kind, arm), rs in sorted(rows.items()):
        n = len(rs)
        won = sum(r["outcome"] in ("won", "cleared") for r in rs)
        died = sum(r["outcome"] == "died" for r in rs)
        sec = sum(int(r["frames"]) for r in rs) / n / 60
        dealt = sum(int(r["dmg_dealt"]) for r in rs) / n
        taken = sum(int(r["dmg_taken"]) for r in rs) / n
        print(f"{hero:8} {kind:6} {arm:6} {n:3} {won / n:5.0%} {died / n:5.0%} "
              f"{sec:6.1f} {dealt:6.1f} {taken:6.1f}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    ap.add_argument("--out-dir", type=Path, default=ROOT / "tmp/tool-parity")
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--keep-ward", action="store_true",
                    help="leave the pilot's ward in (magic arm only can ward)")
    ap.add_argument("arena", nargs=argparse.REMAINDER,
                    help="after --, the balance_arena arguments")
    args = ap.parse_args()
    if args.report:
        return report(args.report)
    arena = [a for a in args.arena if a != "--"]
    return run(args.arms, args.out_dir, arena, args.keep_ward)


if __name__ == "__main__":
    sys.exit(main())
