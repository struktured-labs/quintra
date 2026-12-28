#!/usr/bin/env python3
"""The PyBoy pilot fights beside a Wayfarer without talking to it (#1853).

A fresh A press within 20 px of a Wayfarer opens its dialog (pickup.c
pickup_nearby_speaker). The pilot took a firing pose there, talked, closed
the dialog with A up, and its next shot talked again: 66 talks in 3,000
frames with the room's Hue Mimic untouched.

On the cartridge, for each hero: it stands beside a planted Wayfarer with A
up and a still enemy in its line of fire.
  * within PLAY_FRAMES the enemy is dead and no dialog opened;
CONTROL: with talk_guard and talk_mute off (the pilot before #1853) it talks
at least CONTROL_TALKS times, so the check above is not vacuous.

No ROM: a press in talking range steps out, the hero waits outside until the
cart has read A, and comes back in with A held; B's beats keep A up; a shop
ware, a cleared room and a locked puzzle are left as they were.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_new_monsters import PLAYER, addr, poke_enemy, slot, spawn_arena  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from test_will_max import ROM, put16  # noqa: E402

A, B = pilot.ACTION_A, pilot.ACTION_B
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
WAYFARER, TURRET = 21, 10
HERO = (72, 72)
SPEAKER = (72, 86)          # below the hero
# Px above the hero: where each kit holds its pose and fires, so the pilot
# before #1853 never left the Wayfarer's side.
ENEMY_UP = (24, 24, 50, 62, 24)
ENEMY_HP = 12
PLAY_FRAMES = 1200
CONTROL_FRAMES = 600
CONTROL_TALKS = 5
W, H, FLOOR, WALL = 20, 17, 1, 2
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def fight(class_id: int, frames: int) -> tuple:
    """(talks, frame the enemy died or None, its HP left)."""
    env = QuintraPyBoyEnv(ROM)
    try:
        env.reset(class_id)
        spawn_arena(env.pb, class_id)
        mem = env.pb.memory
        put16(env.pb, PLAYER + 9, HERO[0])
        put16(env.pb, PLAYER + 11, HERO[1])
        e = poke_enemy(env.pb, TURRET, HERO[0] + 4, HERO[1] - ENEMY_UP[class_id],
                       hp=ENEMY_HP)
        mem[e + 21] = 1        # ai_data[4]: it has blinked (#1923), its volley is due
        w = slot(1)
        for n in range(28):
            mem[w + n] = 0
        mem[w], mem[w + 1], mem[w + 17] = 3, 0x07, WAYFARER
        put16(env.pb, w + 3, SPEAKER[0])
        put16(env.pb, w + 7, SPEAKER[1])
        mem[addr("_room_has_speakers")] = 1
        pilot.reset_pilot()
        talks, before = 0, None
        for f in range(frames):
            obs = env.observe()
            talks += obs["screen"] == pilot.SCREEN_DIALOG != before
            before = obs["screen"]
            if mem[e] != 2 or not mem[e + 1] & 1:
                return talks, f, 0
            # A still, harmless target: only the talking is under test.
            put16(env.pb, e + 3, HERO[0] + 4)
            put16(env.pb, e + 7, HERO[1] - ENEMY_UP[class_id])
            mem[PLAYER + 15] = 60
            env._set_action(pilot.controller_action(obs, f + 1))
            env.pb.tick()
        return talks, None, mem[e + 14]
    finally:
        env.close()


def on_cart() -> None:
    for class_id, name in enumerate(HEROES):
        talks, dead, hp = fight(class_id, PLAY_FRAMES)
        check(talks == 0 and dead is not None,
              f"{name}: {talks} talks, enemy dead at {dead} ({hp} HP left)")
    guard, mute = pilot.talk_guard, pilot.talk_mute
    pilot.talk_guard = pilot.talk_mute = lambda obs, action: action
    try:
        for class_id, name in enumerate(HEROES):
            talks, dead, hp = fight(class_id, CONTROL_FRAMES)
            check(talks >= CONTROL_TALKS,
                  f"CONTROL {name}: without the guard {talks} talks, "
                  f"enemy dead at {dead} ({hp} HP left)")
    finally:
        pilot.talk_guard, pilot.talk_mute = guard, mute


def obs_at(x: int, y: int, *, kind=WAYFARER, keys=0, **more) -> dict:
    grid = [WALL if cx in (0, W - 1) or cy in (0, H - 1) else FLOOR
            for cy in range(H) for cx in range(W)]
    return {"x": x, "y": y, "class_id": 0, "tiles": grid, "world_tiles": [],
            "world_width": 160, "world_height": 136, "room": 9, "world_screen": 0,
            "world_mode": 0, "projectiles": [], "hazards": [], "input_keys": keys,
            "hostiles": [{"kind": TURRET, "x": 20, "y": 24, "hp": 9, "slot": 0}],
            "pickups": [{"kind": kind, "x": 80, "y": 64}], **more}


def guard(obs: dict, action: int, last_a: int = 0) -> int:
    pilot._move["walkable"] = pilot.move_walkable(obs, pilot.passable_gates(0, 0))
    pilot._talk["last_a"] = last_a
    return pilot.talk_guard(obs, action)


def units() -> None:
    left = pilot.ACTION_LEFT
    pilot.reset_pilot()
    check(guard(obs_at(70, 64), left) == left, "walking past with A up changes nothing")
    check(guard(obs_at(70, 64), A) == left, "a press in range steps out the short way")
    check(guard(obs_at(60, 64), pilot.ACTION_RIGHT) == left,
          "and keeps going until clear, whatever the fight wants")
    check(guard(obs_at(54, 64), 0) == A, "outside it presses A and stands")
    check(guard(obs_at(54, 64), 0, last_a=A) == A,
          "still standing while the cart has not read the press")
    check(guard(obs_at(54, 64, keys=A), pilot.ACTION_RIGHT, last_a=A)
          == pilot.ACTION_RIGHT | A, "then walks back in with A held")
    check(guard(obs_at(70, 64, keys=A), A, last_a=A) == A, "and fires in range")
    check(guard(obs_at(54, 64), B) == B, "a B beat keeps A up")
    pilot.reset_pilot()
    check(guard(obs_at(20, 64), 0) == 0, "far from the speaker nothing changes")
    check(guard(obs_at(70, 64, kind=1), A) == A, "a coin is no speaker")

    pilot.reset_pilot()
    check(pilot.talk_mute(obs_at(70, 64, hostiles=[]), left | A) == left,
          "a cleared room: no press in range, the route goes on")
    check(pilot.talk_mute(obs_at(70, 64, puzzle={"locked": 1}), A) == A,
          "a locked puzzle keeps its strike")
    ware = obs_at(70, 64)
    ware["pickups"].append({"kind": pilot.PICKUP_SHOP, "x": 74, "y": 60})
    check(pilot.talk_mute(ware, A) == A, "at a shop's ware A still buys")


def main() -> int:
    print("[pilot-wayfarer-talk]")
    units()
    on_cart()
    print(f"[pilot-wayfarer-talk] {'FAIL ' + str(len(failures)) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
