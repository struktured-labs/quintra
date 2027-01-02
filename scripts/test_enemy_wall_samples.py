#!/usr/bin/env python3
"""ROM regression (#1077, #1078): no large body or Shade rests inside a wall.

Two holes in enemy_ai.c let a body stand in solid tiles:

  * enemy_try_step probed only the four corners of a non-ground body. A
    13x13 Orc, Bomber, Warlock or Stone Sentinel has corners 13 px apart,
    so a one-tile (8 px) hedge row, column or pillar fit between them and
    the body slid into it (stage-4 QA sweep: an Orc held (192, 38) across a
    Golden Temple hedge for 600 frames). A wide axis now probes its
    midpoint as well.
  * teleport_tick materialized a Shade after probing one point, (+4, +4),
    so it could appear with a corner in a wall. Every later step then
    failed and it stood frozen until its next blink (140 frames at (92, 92)
    in a stage-5 sweep task). The whole body must now fit.

This replays both sweep tasks through qa_sweep's pilot. On every frame each
on-screen large body is tested at its nine samples (1/8/14 each way) and
each present Shade at its four corners, against the room's tiles. A body
that holds one pose with a sample on a solid tile for HOLD frames fails.
Both kinds must actually be seen, so the test cannot pass empty.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402
import quintra_pyboy_env as env_mod  # noqa: E402
from test_enemy_spawn_terrain import WALKABLE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
STATES = Path(os.environ.get("QUINTRA_STATE_DIR", ROOT / "tmp/stage-states"))
LARGE = {1, 4, 6, 8}        # Stone Sentinel, Orc, Bomber, Warlock (0xDD, flying envelope)
SHADE = 7
HOLD = 30
TASKS = (
    # (state, run seed, frames): the sweep tasks that showed each hole.
    ("quintra-stage-07-court-sauran-easy.pyboy", 0x5EEDBEEF, 2600),   # Orc in a hedge
    # The Shade fight starts ~5,000 frames in on main 8528e968 and ~6,000
    # once #1071 moved the Riftwild gate's timing; 8,000 covers both.
    ("quintra-stage-05-boss-sauran-easy.pyboy", 0x5EEDBEEF, 12000),   # frozen Shade, past Bogheart
)


def samples(kind: int, hitbox: int) -> list[tuple[int, int]]:
    if kind == SHADE:
        return [(1, 1), (6, 1), (1, 6), (6, 6)]
    ext_x = 14 if hitbox >> 4 >= 10 else 6
    ext_y = 14 if hitbox & 0x0F >= 10 else 6
    xs = (1, 8, ext_x) if ext_x == 14 else (1, ext_x)
    ys = (1, 8, ext_y) if ext_y == 14 else (1, ext_y)
    return [(x, y) for x in xs for y in ys]


def main() -> int:
    bad: list[str] = []
    seen = {"large": 0, "shade": 0}
    held: dict[int, tuple] = {}
    run = {"frame": 0, "task": ""}
    orig = env_mod.QuintraPyBoyEnv.observe

    def observe(self, *a, **k):
        o = orig(self, *a, **k)
        run["frame"] += 1
        if o.get("world_mode"):
            return o
        ww, wh = o.get("world_width") or 160, o.get("world_height") or 136
        wide = ww > 160 or wh > 136
        tw = ww // 8 if wide else 20
        tiles = [t & 0x7F for t in o.get("world_tiles") or []] if wide else list(o["tiles"])
        for h in o["hostiles"]:
            kind, slot = h.get("kind"), h.get("slot", -1)
            if not h.get("on_screen") or (kind not in LARGE and kind != SHADE):
                held.pop(slot, None)
                continue
            if kind in LARGE and h.get("hitbox") != 0xDD:
                continue
            seen["shade" if kind == SHADE else "large"] += 1
            x, y = h["x"], h["y"]
            solid = []
            for dx, dy in samples(kind, h.get("hitbox") or 0):
                tx, ty = (x + dx) // 8, (y + dy) // 8
                i = ty * tw + tx
                if 0 <= tx < tw and 0 <= i < len(tiles) and tiles[i] not in WALKABLE:
                    solid.append((dx, dy, tiles[i]))
            if not solid:
                held.pop(slot, None)
                continue
            pose, n = held.get(slot, ((None, None), 0))
            n = n + 1 if pose == (x, y) else 1
            held[slot] = ((x, y), n)
            if n == HOLD:
                bad.append(f"{run['task']} f{run['frame']}: kind {kind} slot {slot} held "
                           f"({x}, {y}) {HOLD} frames with samples on solid tiles {solid}")
        return o

    env_mod.QuintraPyBoyEnv.observe = observe
    tmp = Path(os.environ.get("TMPDIR") or ROOT / "tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as out:
        for state, seed, frames in TASKS:
            run["frame"], run["task"] = 0, state
            held.clear()
            qa_sweep.run_task(dict(rom=str(ROM), state=str(STATES / state), kind="court",
                                   name=f"wall-{seed:08X}", run_seed=seed, frames=frames,
                                   shot_every=100000, out=out))
    print(f"[enemy-wall-samples] checked {seen['large']} large-body frames, "
          f"{seen['shade']} Shade frames")
    if seen["large"] < 200 or seen["shade"] < 200:
        bad.append(f"too few bodies checked: {seen}")
    if bad:
        for b in bad:
            print(f"FAIL {b}")
        print("[enemy-wall-samples] FAIL")
        return 1
    print("[enemy-wall-samples] PASS no large body or Shade rests inside a wall")
    return 0


if __name__ == "__main__":
    sys.exit(main())
