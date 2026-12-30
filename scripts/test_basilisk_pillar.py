#!/usr/bin/env python3
"""#1185: a Basilisk's drift never carries its coil onto a wall tile.

basilisk_clear sampled its box (x-8..x+16, y-16..y+8) at the four corners
and one centre point, 24 px apart, so a one-tile pillar between two samples
was missed. lane3's stage 5-9 QA sweep caught a Nox Basilisk in a stage-9
court drifting from (168,152) to (187,148), onto a pillar at tile column 24,
while its bottom samples read columns 22 and 25.

qa_sweep's pilot replays that court (normal-wolfkin-s9-court). Every frame,
every tile under each live Basilisk's 32x32 body (x-8..x+23, y-16..y+15,
the box basilisk_body_clear tests, #1176), sampled 8 px apart, must be
walkable; a body that holds such a pose for HOLD frames fails.

#1197: one replay passed or failed by its lag phase. With 2 or 3 extra
ticks after the state load the pilot knocked the body back onto the pillar
(knockback stepped by the hero's coil rule, which ignores the wider body),
while the 0-tick replay never went there. The replay now runs at PHASES
extra ticks, and every phase must pass, so a timing-only change elsewhere
moves the pilot without flipping the verdict.

How long the pilot stays with the Basilisk turns on the phase too: 42 to 601
frames over 24 replays on two carts that differ only in time (#1954). Four of
them fell short of COVERAGE by luck, so it replays on until it has them.
On #1984 the +1 replay first reaches a Basilisk just after frame 2100.
Give an empty replay one longer run at the same phase. A missing spawn
still fails that phase regardless of how much the others saw.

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
LATE_FRAMES = 2700
HOLD = 30                         # qa_sweep's ENEMY_WALL_FRAMES
PHASES = 4                        # replays at 0, 1, 2.. extra ticks (#1197), at least
MOST_PHASES = 10                  # and on, until COVERAGE frames were seen
COVERAGE = 1200                   # Basilisk frames
BODY_COLS = (-8, 0, 8, 16, 23)    # basilisk_place.c bas_col / bas_row
BODY_ROWS = (-16, -8, 0, 8, 15)
BASILISKS = (40, 42, 43)          # Ley, Sun, Nox (enemies.h)


def blocked(o: dict, x: int, y: int) -> list:
    from run_pyboy_checkpoints import WALKABLE
    ww, wh = o.get("world_width") or 160, o.get("world_height") or 136
    wide = ww > 160 or wh > 136
    tw, th = (ww // 8, wh // 8) if wide else (20, 17)
    tiles = [t & 0x7F for t in o.get("world_tiles") or []] if wide else list(o["tiles"])
    bad = []
    for dy in BODY_ROWS:
        for dx in BODY_COLS:
            tx, ty = (x + dx) // 8, (y + dy) // 8
            if 0 <= tx < tw and 0 <= ty < th and tiles[ty * tw + tx] not in WALKABLE \
                    and (tx, ty, tiles[ty * tw + tx]) not in bad:
                bad.append((tx, ty, tiles[ty * tw + tx]))
    return bad


def run(phase: int, frames: int = FRAMES) -> dict:
    res = {"first": None, "seen": 0, "worst": 0, "where": None}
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
            if res["first"] is None:
                res["first"] = n["f"]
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

    orig_load = env_mod.QuintraPyBoyEnv.load_state

    def load_state(self, *a, **k):
        r = orig_load(self, *a, **k)
        for _ in range(phase):
            self.pb.tick()
        return r

    env_mod.QuintraPyBoyEnv.observe = observe
    env_mod.QuintraPyBoyEnv.load_state = load_state
    try:
        qa_sweep.run_task(dict(
            rom=str(ROM), state=str(STATE), kind="court", name="basilisk-pillar",
            run_seed=None, frames=frames, shot_every=100000,
            out=str(tmp_path("basilisk-pillar"))))
    finally:
        env_mod.QuintraPyBoyEnv.observe = orig
        env_mod.QuintraPyBoyEnv.load_state = orig_load
    return res


def main() -> int:
    if not STATE.exists():
        print(f"[basilisk-pillar] FAIL missing {STATE.relative_to(ROOT)}: run make all")
        return 1
    fails = []
    total = 0
    phases = 0
    for phase in range(MOST_PHASES):
        if phase >= PHASES and total >= COVERAGE:
            break
        phases += 1
        r = run(phase)
        if not r["seen"]:
            print(f"  phase +{phase}: empty at {FRAMES}, retrying through {LATE_FRAMES}")
            r = run(phase, LATE_FRAMES)
        total += r["seen"]
        print(f"  phase +{phase}: {r['seen']} Basilisk frames (first {r['first']}); longest run on a "
              f"wall {r['worst']} (frame, x, y, tiles: {r['where']})")
        # #1291: one phase's pilot can leave the court early (it walked out at
        # frame 937 with the Basilisk alive), so the per-phase check is only
        # that the court spawns one; coverage is floored on the total below.
        if r["seen"] == 0:
            fails.append(f"phase +{phase}: no Basilisk frames: "
                         "the court no longer spawns one")
        if r["worst"] >= HOLD:
            fails.append(f"phase +{phase}: a Basilisk held a wall tile under its "
                         f"body for {r['worst']} frames")
    if total < COVERAGE:
        fails.append(f"only {total} Basilisk frames over {phases} phases "
                     f"(floor {COVERAGE}): too little coverage")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[basilisk-pillar] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
