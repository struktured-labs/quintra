#!/usr/bin/env python3
"""#1185: a Basilisk's drift never carries its coil onto a wall tile.

basilisk_clear sampled its box (x-8..x+16, y-16..y+8) at the four corners
and one centre point, 24 px apart, so a one-tile pillar between two samples
was missed. lane3's stage 5-9 QA sweep caught a Nox Basilisk in a stage-9
court drifting from (168,152) to (187,148), onto a pillar at tile column 24,
while its bottom samples read columns 22 and 25.

qa_sweep's pilot replays that court (normal-wolfkin-s9-court). Every frame,
every tile under each live Basilisk's box, sampled 8 px apart, must be
walkable; a body that holds such a pose for HOLD frames fails.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_basilisk_pillar.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import qa_sweep  # noqa: E402
import quintra_pyboy_env as env_mod  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATE = ROOT / "tmp/stage-states/quintra-stage-09-court-wolfkin.pyboy"
FRAMES = 2100
HOLD = 30                         # qa_sweep's ENEMY_WALL_FRAMES
BASILISKS = (40, 42, 43)          # Ley, Sun, Nox (enemies.h)


def blocked(o: dict, x: int, y: int) -> list:
    from run_pyboy_checkpoints import WALKABLE
    ww, wh = o.get("world_width") or 160, o.get("world_height") or 136
    wide = ww > 160 or wh > 136
    tw, th = (ww // 8, wh // 8) if wide else (20, 17)
    tiles = [t & 0x7F for t in o.get("world_tiles") or []] if wide else list(o["tiles"])
    bad = []
    for sy in range(y - 16, y + 9, 8):
        for sx in range(x - 8, x + 17, 8):
            tx, ty = sx // 8, sy // 8
            if 0 <= tx < tw and 0 <= ty < th and tiles[ty * tw + tx] not in WALKABLE:
                bad.append((tx, ty, tiles[ty * tw + tx]))
    return bad


def run() -> dict:
    res = {"frames": 0, "seen": 0, "worst": 0, "where": None}
    held: dict[int, int] = {}
    n = {"f": 0}
    orig = env_mod.QuintraPyBoyEnv.observe

    def observe(self, *a, **k):
        o = orig(self, *a, **k)
        n["f"] += 1
        if o.get("world_mode"):
            return o
        live = set()
        for h in o.get("hostiles") or []:
            if h.get("kind") not in BASILISKS:
                continue
            slot = h.get("slot", -1)
            live.add(slot)
            res["seen"] += 1
            bad = blocked(o, h["x"], h["y"])
            held[slot] = held.get(slot, 0) + 1 if bad else 0
            if held[slot] > res["worst"]:
                res["worst"] = held[slot]
                res["where"] = (n["f"], h["x"], h["y"], bad)
        for slot in list(held):
            if slot not in live:
                del held[slot]
        return o

    env_mod.QuintraPyBoyEnv.observe = observe
    try:
        qa_sweep.run_task(dict(
            rom=str(ROM), state=str(STATE), kind="court", name="basilisk-pillar",
            run_seed=None, frames=FRAMES, shot_every=100000,
            out=str(tmp_path("basilisk-pillar"))))
    finally:
        env_mod.QuintraPyBoyEnv.observe = orig
    return res


def main() -> int:
    if not STATE.exists():
        print(f"[basilisk-pillar] FAIL missing {STATE.relative_to(ROOT)}: run make all")
        return 1
    r = run()
    print(f"  {r['seen']} Basilisk frames; longest run on a wall {r['worst']} "
          f"(frame, x, y, tiles: {r['where']})")
    fails = []
    if r["seen"] < 300:
        fails.append(f"only {r['seen']} Basilisk frames: the court no longer spawns one")
    if r["worst"] >= HOLD:
        fails.append(f"a Basilisk held a wall tile under its box for {r['worst']} frames")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[basilisk-pillar] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
