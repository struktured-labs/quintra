#!/usr/bin/env python3
"""The PyBoy pilot sees a Fold Star's bloom and laser cells (#263 slice 8).

With report_fold_cells on (the default since #807), quintra_pyboy_env reports the star's
BG cells as obs["hazards"] of kind "fold" (hot veins delay 0, ghost cells
as a warning) while a live star has its bloom or laser out. Live ROM, an N=3 star planted in the opening room:

  * during a bloom and during a laser, the "fold" hazards are exactly the
    on-screen cells showing the star's art (tiles 55-59);
  * a hero parked on a hot cell is hurt by the cartridge, and
    run_pyboy_checkpoints.hazard_score counts that pose as dangerous;
  * no "fold" hazard is reported once the star is dead.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loop_sync import LoopSync  # noqa: E402
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import hazard_score  # noqa: E402
import test_fold_star_depth as D  # noqa: E402

GHOST, HOT = 55, (56, 57, 58, 59)
BLOOMING, LASING = 0x40, 0x20
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def screen_cells(env):
    """(x0, y0, hot) of every on-screen tile showing fold art."""
    mem, a = env.pb.memory, env.addrs
    ox, oy = mem[a["_room_bg_origin_x"]], mem[a["_room_bg_origin_y"]]
    cx, cy = mem[a["_room_camera_x"]] >> 3, mem[a["_room_camera_y"]] >> 3
    out = set()
    for ty in range(cy, cy + 18):
        for tx in range(cx, cx + 21):
            t = mem[0, 0x9800 + ((oy + ty) & 31) * 32 + ((ox + tx) & 31)]
            if t == GHOST or t in HOT:
                out.add((tx * 8, ty * 8, t in HOT))
    return out


def fold_hazards(obs):
    return {(h["x0"], h["y0"], h["delay"] == 0)
            for h in obs["hazards"] if h["kind"] == "fold"}


def star_flags(env):
    return env.pb.memory[env.addrs["_entities"] + 22]


def main() -> int:
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    want = os.environ.get("QUINTRA_FOLD_CELLS", "1") != "0"
    check(env.report_fold_cells == want,
          "fold cells are reported by default (#807); QUINTRA_FOLD_CELLS=0 hides them")
    env.report_fold_cells = True
    try:
        obs = env.reset(0)
        pb, en, rs = env.pb, env.addrs["_entities"], env.addrs["_run_state"]
        hx, hy = obs["x"], obs["y"]
        sx = hx + 40 if hx < 96 else hx - 40
        sync = LoopSync(pb, DEFAULT_ROM.with_suffix(".noi").read_text())

        def plant(p):
            for i in range(32 * 28):
                p.memory[en + i] = 0
            p.memory[rs + D.RS_BOSSES] = 5          # stage 6: N=3
            p.memory[rs + D.RS_DIFFICULTY] = 0
            D.plant_star(p, 0, sx, hy, clock=1, state=0)
            p.memory[en + 14] = 255                  # outlives the test

        sync.read(plant)
        check(fold_hazards(env.step(0, 1)[0]) == set(), "no fold hazard before a bloom")

        seen = {BLOOMING: 0, LASING: 0}
        mismatch = []
        for _ in range(1500):
            obs = env.step(0, 1)[0]
            flags = star_flags(env)
            for bit in seen:
                if flags & bit:
                    seen[bit] += 1
                    got, want = fold_hazards(obs), screen_cells(env)
                    if got != want:
                        mismatch.append((bit, len(got), len(want)))
            if seen[BLOOMING] > 60 and seen[LASING] > 20:
                break
        check(seen[BLOOMING] > 60 and seen[LASING] > 20,
              f"the star bloomed and lased (frames {seen})")
        check(not mismatch, f"fold hazards are exactly the on-screen cells ({mismatch[:3]})")

        # Park on a hot cell during the next bloom: the cart must hurt, and
        # the pilot's danger score must count the pose.
        for _ in range(900):
            obs = env.step(0, 1)[0]
            hot = [h for h in obs["hazards"] if h["kind"] == "fold" and h["delay"] == 0]
            if star_flags(env) & BLOOMING and hot:
                break
        check(bool(hot), "a hot bloom cell to stand on")
        if hot:
            h = hot[0]
            px, py = h["x0"] + 4 - 8, h["y0"] + 4 - 12      # hero centre on the cell
            check(hazard_score(obs, px, py) > 0, "hazard_score flags the hot cell")

            def park(p):
                pl = env.addrs["_player"]
                p.memory[pl + 9], p.memory[pl + 10] = px & 0xFF, (px >> 8) & 0xFF
                p.memory[pl + 11], p.memory[pl + 12] = py & 0xFF, (py >> 8) & 0xFF
                p.memory[pl + 15] = 0                         # no i-frames
                return obs["hp"]

            before = sync.read(park)
            hurt = False
            for _ in range(6):
                hurt |= env.step(0, 1)[0]["hp"] < before
            check(hurt, "the cartridge hurts a hero on that cell")

        sync.read(lambda p: p.memory.__setitem__(en + 1, 0))   # kill the star
        for _ in range(4):
            obs = env.step(0, 1)[0]
        check(fold_hazards(obs) == set(), "no fold hazard once the star is gone")
    finally:
        env.close()
    if FAIL:
        print(f"[fold-star-hazards] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[fold-star-hazards] PASS bloom and laser cells reach the pilot exactly; a hot cell hurts and scores")
    return 0


if __name__ == "__main__":
    sys.exit(main())
