#!/usr/bin/env python3
"""The PyBoy pilot only fires down lanes a real shot can travel (#977, #978).

* #977: hostile_firing_action ray-cast a straight line to the target, but
  the cart moves a shot along its d-pad heading (exactly 45 degrees on a
  diagonal) and kills it when its centre sample (x + 4, y + 4) lands on a
  solid tile (projectile.c). A diagonal lane tolerates |dx| and |dy| a few
  pixels apart, so the straight ray could pass beside a pillar corner that
  the real path clips: Picsean fired 600 bubbles into one corner of the
  stage-9 room 192 and never touched the Fold Star behind it.
  Property, over seeded rooms with scattered pillars: whenever the pilot
  reports a lane, a model of the cart's shot (spawn at +2, 7 px box, 2 px a
  frame on each moving axis, centre-sample wall test) reaches the target's
  hitbox before any solid tile.
* #978: only Corvin and Picsean took the lane beat while retreating. A
  chasing Orc held itself inside Sauran's 24 px retreat radius and Sauran
  backed along a wall for 587 frames with a clear lane and never fired
  (stage-6 room 141). Every kit now fires on that beat.

  uv run --with pyboy python scripts/test_pilot_lane_path.py
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_A, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP)

W, H = 20, 17
FLOOR, PILLAR = 1, 21
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def room(seed: int) -> list[int]:
    rng = random.Random(seed)
    tiles = [FLOOR] * (W * H)
    for x in range(W):
        tiles[x] = tiles[(H - 1) * W + x] = PILLAR
    for y in range(H):
        tiles[y * W] = tiles[y * W + W - 1] = PILLAR
    for _ in range(14):
        tiles[rng.randrange(2, H - 2) * W + rng.randrange(2, W - 2)] = PILLAR
    return tiles


def solid(tiles: list[int], px: int, py: int) -> bool:
    tx, ty = px >> 3, py >> 3
    return not (0 <= tx < W and 0 <= ty < H) or tiles[ty * W + tx] not in pilot.WALKABLE


def cart_shot_hits(tiles, hero, enemy, action) -> bool:
    """The cart's player shot (projectile.c) along the d-pad heading."""
    vx = 2 if action & ACTION_RIGHT else -2 if action & ACTION_LEFT else 0
    vy = 2 if action & ACTION_DOWN else -2 if action & ACTION_UP else 0
    x, y = hero[0] + 2, hero[1] + 2
    hb = enemy["hitbox"]
    w, h = hb >> 4, hb & 0x0F
    for _ in range(80):
        x, y = x + vx, y + vy
        if solid(tiles, x + 4, y + 4):
            return False
        if (x <= enemy["x"] + w - 1 and enemy["x"] <= x + 6
                and y <= enemy["y"] + h - 1 and enemy["y"] <= y + 6):
            return True
    return False


def lanes_are_real() -> None:
    lanes = diagonal = bad = 0
    example = None
    for seed in range(40):
        tiles = room(seed)
        rng = random.Random(1000 + seed)
        obs = {"tiles": tiles, "x": 0, "y": 0}
        for _ in range(400):
            hx, hy = rng.randrange(8, 144), rng.randrange(8, 120)
            ex, ey = rng.randrange(8, 148), rng.randrange(8, 124)
            if solid(tiles, hx + 6, hy + 6) or solid(tiles, ex + 3, ey + 3):
                continue
            enemy = {"x": ex, "y": ey, "hitbox": 0x66}
            obs["x"], obs["y"] = hx, hy
            action = pilot.hostile_firing_action(obs, enemy, 96)
            if not action:
                continue
            lanes += 1
            diagonal += bool(action & (ACTION_LEFT | ACTION_RIGHT)
                             and action & (ACTION_UP | ACTION_DOWN))
            if not cart_shot_hits(tiles, (hx, hy), enemy, action):
                bad += 1
                example = example or (seed, (hx, hy), (ex, ey), action)
    print(f"  {lanes} reported lanes ({diagonal} diagonal); {bad} a cart shot cannot travel")
    check(lanes > 500 and diagonal > 50, "the sample exercises cardinal and diagonal lanes")
    check(bad == 0, f"every reported lane reaches the target before a pillar (first bad: {example})")


def sauran_fires_while_retreating() -> None:
    # An Orc 16 px to the right on the hero's row, inside Sauran's 24 px
    # retreat radius, with open floor between them.
    tiles = [FLOOR] * (W * H)
    orc = {"kind": 4, "x": 76, "y": 60, "vx": -1, "vy": 0, "hp": 20, "state": 1,
           "hitbox": 0xDD, "on_screen": True, "giant": False, "slot": 4}
    obs = dict(x=60, y=56, class_id=1, active_charge=0, shield_timer=0, mp=0,
               hp=10, hp_max=10, hostiles=[orc], projectiles=[], pickups=[],
               tiles=tiles, world_mode=False, room=141, world_screen=0)
    pilot.reset_pilot()
    lane = pilot.hostile_firing_action(obs, orc, pilot.SAURAN_ROOM_FIRE)
    check(lane == ACTION_RIGHT, f"the Orc is on a clear lane to the right (got {lane:#x})")
    act = pilot._controller_action(obs, 0)
    check(act == ACTION_RIGHT | ACTION_A,
          f"Sauran inside its retreat radius fires down the lane on the beat (got {act:#x})")
    act = pilot._controller_action(obs, 1)
    check(not act & ACTION_A, f"and retreats off the beat (got {act:#x})")


def main() -> int:
    print("[pilot-lane-path] lanes follow the cart's shot path (#977)")
    lanes_are_real()
    print("[pilot-lane-path] every kit takes the lane beat while retreating (#978)")
    sauran_fires_while_retreating()
    if failures:
        print(f"[pilot-lane-path] FAIL {len(failures)}")
        return 1
    print("[pilot-lane-path] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
