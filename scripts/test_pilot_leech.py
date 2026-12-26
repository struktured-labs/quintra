#!/usr/bin/env python3
"""The PyBoy pilot dashes a latched Gloam Leech off (#1675).

A latched Leech rides the hero at (+4, +1), drains 1 HP every 45 passes
down to 1, and lets go only on a dodge-dash's i-frames (enemy_ai.c
leech_tick). The pilot had no answer: lane 2's soak of 3ffa4daa9 stood at a
wall edge under one for 900 frames.

On the cartridge, for each hero, in mid-floor, in a corner and at the top
wall (the soak's spot):
  * a planted, latched Leech is shaken off within SHED_FRAMES, and it has
    not cost more than one drain by then;
  * the hero is still in the same room.
CONTROL: with the "latched" mark hidden (the observation before #1675), the
Leech rides Sauran, Corvin and Vespine at the top wall for all of
CONTROL_FRAMES, so the checks above are not vacuous. (Elsewhere that pilot
often dashed for another reason and shook it off by luck.)

No ROM: leech_shed_pad keeps off a pit, a dark Rune plate and an entry
door, waits out the dash cooldown, and does nothing for a free Leech.
qa_sweep's enemy_in_wall detector skips the latched Leech beside a wall and
still flags a free one stuck there.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
import qa_sweep  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_new_monsters import PLAYER, poke_enemy, spawn_arena  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from test_will_max import ROM, put16  # noqa: E402

LEECH = 13
OFF_LATCH = 23              # ai_data[6]
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
SPOTS = {"mid-floor": (72, 64), "corner": (138, 112), "top wall": (72, 8)}
SHED_FRAMES = 60
CONTROL_FRAMES = 300
W, H, FLOOR, WALL, PIT = 20, 17, 1, 2, 5
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def ride(class_id: int, spot: tuple[int, int], frames: int, hide: bool) -> tuple:
    """Plant a latched Leech on the hero, run the pilot; (frame it let go or
    None, HP lost by then, same room)."""
    env = QuintraPyBoyEnv(ROM)
    try:
        env.reset(class_id)
        spawn_arena(env.pb, class_id)
        mem = env.pb.memory
        put16(env.pb, PLAYER + 9, spot[0])
        put16(env.pb, PLAYER + 11, spot[1])
        mem[PLAYER + 15] = 0
        # 200 HP: a kill must not stand in for the dash.
        e = poke_enemy(env.pb, LEECH, spot[0] + 4, spot[1] + 1, hp=200)
        mem[e + OFF_LATCH] = 1
        pilot.reset_pilot()
        start = env.observe()
        for f in range(frames):
            obs = env.observe()
            if not mem[e + OFF_LATCH]:
                return f, start["hp"] - obs["hp"], obs["room"] == start["room"]
            if hide:
                for enemy in obs["hostiles"]:
                    enemy.pop("latched", None)
            env._set_action(pilot.controller_action(obs, f + 1))
            env.pb.tick()
        return None, start["hp"] - env.observe()["hp"], True
    finally:
        env.close()


def on_cart() -> None:
    for class_id, name in enumerate(HEROES):
        for where, spot in SPOTS.items():
            frame, lost, same = ride(class_id, spot, CONTROL_FRAMES, hide=False)
            check(frame is not None and frame <= SHED_FRAMES and lost <= 1 and same,
                  f"{name}, {where}: the Leech is off at frame {frame}, {lost} HP lost")
    for class_id in (1, 2, 4):
        frame, lost, _ = ride(class_id, SPOTS["top wall"], CONTROL_FRAMES, hide=True)
        check(frame is None, f"CONTROL {HEROES[class_id]}, top wall: unseen, it still rides "
                             f"after {CONTROL_FRAMES} frames ({lost} HP lost)")


def obs_at(x: int, y: int, *, latched=True, tiles=None, **more) -> dict:
    grid = tiles or [WALL if cx in (0, W - 1) or cy in (0, H - 1) else FLOOR
                     for cy in range(H) for cx in range(W)]
    return {"x": x, "y": y, "class_id": 0, "tiles": grid, "world_tiles": [],
            "world_width": 160, "world_height": 136, "room": 9, "world_screen": 0,
            "world_mode": 0, "projectiles": [], "pickups": [], "hazards": [],
            "iframes": 0, "loop_counter": 1000, "active_charge": 0, "shield_timer": 0,
            "mp": 0, "hp": 10, "hp_max": 10,
            "hostiles": [{"kind": LEECH, "x": x + 4, "y": y + 1, "hp": 10, "slot": 0,
                          "giant": False, "hitbox": 0x66, "vx": 0, "vy": 0,
                          "pattern": 0, "latched": latched}], **more}


def shed(obs: dict) -> int:
    pilot._move["walkable"] = pilot.move_walkable(obs, pilot.passable_gates(0, 0))
    return pilot.leech_shed_pad(obs)


def units() -> None:
    pilot.reset_pilot()
    check(shed(obs_at(72, 64)) != 0, "a latched Leech asks for a dash")
    check(shed(obs_at(72, 64, latched=False)) == 0, "a free Leech does not")
    pilot._dash["ready_at"] = 1010
    check(shed(obs_at(72, 64)) == 0, "the dash cooldown is waited out")
    pilot.reset_pilot()

    # A one-row corridor with a pit to the east: only the west is a dash.
    ring = [WALL] * (W * H)
    for cy in (8, 9):
        for cx in range(2, 18):
            ring[cy * W + cx] = PIT if cx in (12, 13) else FLOOR
    pad = shed(obs_at(80, 64, tiles=ring))
    check(pad and pad != pilot.ACTION_RIGHT, f"no dash into a pit (pad {pad:#x})")

    # Dark plates on three sides: the dash goes the fourth way.
    x, y = 72, 64
    cx, cy = pilot._rune_cell(x, y)
    runes = [(cx, cy - 2, 1), (cx + 2, cy, 1), (cx, cy + 2, 1), (3, 3, 0), (16, 3, 2)]
    runes = [(rx, ry, i + 1 if i < 3 else (0 if i == 3 else 4))
             for i, (rx, ry, _) in enumerate(runes)]
    pz = {"kind": pp.PUZZLE_RUNE, "locked": 1, "runes": runes, "rune_lit": 0}
    pad = shed(obs_at(x, y, puzzle=pz))
    check(pad == pilot.ACTION_LEFT, f"no dash across a dark Rune plate (pad {pad:#x})")

    # The soak's pose: Leech at (+4, +1) of a hero flush with the east wall.
    counts, poses = {}, {}
    obs = obs_at(138, 24)
    body = dict(obs["hostiles"][0], x=146)
    seen = [qa_sweep.enemy_wall_step(counts, poses, obs, body) for _ in range(400)]
    check(not any(t is not None for t in seen), "enemy_in_wall skips a latched Leech")
    free = dict(body, latched=False)
    seen = [qa_sweep.enemy_wall_step(counts, poses, obs, free) for _ in range(400)]
    check(any(t is not None for t in seen), "enemy_in_wall still flags a free one in the wall")


def main() -> int:
    print("[pilot-leech]")
    units()
    on_cart()
    print(f"[pilot-leech] {'FAIL ' + str(len(failures)) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
