#!/usr/bin/env python3
"""#1234: a Fold Star knocked off its cell mid-laser leaves no lane behind.

fold_laser.c drew and cleared every lane from the star's current core. A hit
that knocked a lasing star onto the next cell moved that core, so the lanes
drawn from the old cell were never cleared: a ghost band (tile 55) for the
rest of the room (room 55, Vespine, seed 0x9E3779B9, under #1228). Now the
laser keeps the cell it drew from (ai_data[4] / ai_data[6]), redraws the
lanes from the new cell on the next tick, and clears from the drawn cell.

Live ROM, an N=3 star planted 40 px above the hero (the opening room). The
hero fires up into the lasing star, so the hit knocks it north across a
cell edge (a snapped core sits on its cell's top-left corner):

  1. Death arm: the knocked star dies while lasing; 60 frames later no fold
     art is left on the BG. FIXTURE: the hit changed the core cell while
     the star was lasing, and the star died lasing.
  2. Follow arm: one knock, then the laser runs its course. From the
     star's second tick after the knock (the first redraws the lanes; the
     AI ticks every few frames), every art cell lies on a lane through the
     new core cell, until the laser ends; then none is left. FIXTURE: the
     cell changed and the laser ended.

On main (lanes from the current core) both arms fail: 20 ghost cells stay
after the death.

    uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_fold_laser_knockback.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loop_sync import LoopSync  # noqa: E402
from quintra_maxwill import pin_full_art  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_A, ACTION_UP, DEFAULT_ROM, QuintraPyBoyEnv)
import test_fold_star_depth as D  # noqa: E402
import test_fold_star_hazards as H  # noqa: E402

LASING = 0x20
ENT_ENEMY = 2
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def star(env):
    m, a = env.pb.memory, env.addrs["_entities"]
    x = m[a + 3] | (m[a + 4] << 8)
    y = m[a + 7] | (m[a + 8] << 8)
    x -= 0x10000 if x >= 0x8000 else 0
    y -= 0x10000 if y >= 0x8000 else 0
    return {"type": m[a], "cell": (x >> 3, y >> 3), "hp": m[a + 14],
            "lasing": bool(m[a + D.AI + 5] & LASING),
            "clock": m[a + D.AI + 1]}


def art(env):
    """Cells (tx, ty) on screen showing fold art."""
    return {(x0 >> 3, y0 >> 3) for x0, y0, _ in H.screen_cells(env)}


def on_lane(cell, core):
    dx, dy = cell[0] - core[0], cell[1] - core[1]
    return (dx == 0) != (dy == 0) or (dx and abs(dx) == abs(dy))


def setup(env, hp_after_tell):
    obs = env.reset(0)
    pin_full_art(env.pb, DEFAULT_ROM)
    pb, en, rs = env.pb, env.addrs["_entities"], env.addrs["_run_state"]
    hx, hy = obs["x"], obs["y"]
    sync = LoopSync(pb, DEFAULT_ROM.with_suffix(".noi").read_text())

    def plant(p):
        for i in range(32 * 28):
            p.memory[en + i] = 0
        p.memory[rs + D.RS_BOSSES] = 5          # stage 6: N = 3
        p.memory[rs + D.RS_DIFFICULTY] = 0
        D.plant_star(p, 0, hx, hy - 40, clock=1, state=0)
        p.memory[en + 14] = 255                  # survives until it lases

    sync.read(plant)
    for _ in range(600):
        env.step(0, 1)
        if star(env)["lasing"]:
            break
    sync.read(lambda p: p.memory.__setitem__(en + 14, hp_after_tell))
    return star(env)


def fire(f):
    return ACTION_UP | (ACTION_A if f % 6 < 3 else 0)


def death_arm():
    print("[death] the knocked star dies while lasing")
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        s0 = setup(env, 12)
        check(s0["lasing"], f"fixture: the star lases at {s0['cell']}")
        moved_lasing = died_lasing = False
        prev = s0
        for f in range(400):
            env.step(fire(f), 1)
            s = star(env)
            if s["type"] != ENT_ENEMY:
                died_lasing = prev["lasing"]
                break
            moved_lasing |= s["lasing"] and s["cell"] != s0["cell"]
            prev = s
        check(moved_lasing, "fixture: a hit knocked the lasing star off its cell")
        check(died_lasing, "fixture: the star died while lasing")
        for _ in range(60):
            env.step(0, 1)
        left = sorted(art(env))
        check(not left, f"no fold art is left 60 frames after the death ({len(left)}: {left[:4]})")
    finally:
        env.close()


def follow_arm():
    print("[follow] one knock, then the laser runs its course")
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        s0 = setup(env, 200)
        check(s0["lasing"], f"fixture: the star lases at {s0['cell']}")
        core = knock_clock = None
        for f in range(200):
            env.step(fire(f), 1)
            s = star(env)
            if s["lasing"] and s["cell"] != s0["cell"]:
                core, knock_clock = s["cell"], s["clock"]
                break
        check(core is not None, f"fixture: a hit knocked it {s0['cell']} -> {core}")
        stray, frames, ended = set(), 0, False
        for _ in range(200):
            env.step(0, 1)
            s = star(env)
            if not s["lasing"]:
                ended = True
                break
            if s["cell"] != core or s["clock"] > (knock_clock - 2) % 256:
                continue        # the redraw tick, or a later push
            frames += 1
            stray |= {c for c in art(env) if not on_lane(c, core)}
        check(ended, "fixture: the laser ends")
        check(frames > 10 and not stray,
              f"while it is out, every art cell is on a lane from {core} "
              f"({frames} frames; stray {sorted(stray)[:4]})")
        for _ in range(10):
            env.step(0, 1)
        left = sorted(art(env))
        check(not left, f"no fold art is left once the laser is done ({len(left)}: {left[:4]})")
    finally:
        env.close()


def main() -> int:
    death_arm()
    follow_arm()
    if FAIL:
        print(f"[fold-laser-knockback] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[fold-laser-knockback] PASS a knocked lasing star leaves no lane behind")
    return 0


if __name__ == "__main__":
    sys.exit(main())
