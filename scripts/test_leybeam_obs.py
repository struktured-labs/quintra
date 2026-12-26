#!/usr/bin/env python3
"""The observation's leybeam hazards are the cart's beam, exactly (#1672).

quintra_pyboy_env rebuilds a Basilisk's locked lanes from the caster (the
lane statics are not in the .noi). For each tier (Ley, Sun, Nox) and each
beam direction this test:
  * locks a beam, then checks that the hazards hold one "leybeam" box per
    lane, with delay > 0 through the tell and equal to the tier's tell
    length (40/44/48) on the first tell frame;
  * then knocks the caster KNOCK px on both axes, as a hit does (poise 1,
    3 px a hit): the cart's locked beam stays put, so the boxes must too;
  * during the burn, pins the hero at poses on and around every box edge
    with i-frames cleared, and checks that the cart hurts the hero exactly
    when the hero centre (x+8, y+12) is inside a box. leybeam_tick runs once
    a room pass, and a pass can take more than one video frame, so each
    probe settles one pass at its pose, then is judged over two more.
  * a caster asleep off camera in a wide room is no hazard (asleep()).
Red on main: main's observation has no leybeam hazard at all.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from quintra_new_monsters import (  # noqa: E402
    boot, spawn_arena, poke_enemy, addr, PLAYER, TILEMAP, OFF_AI1, OFF_AI2,
    ENEMY_LEYBEAM, ENEMY_SUN_BASILISK, ENEMY_NOX_BASILISK,
)
from test_will_max import put16, ROM  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv, _symbol_addresses  # noqa: E402

TIERS = ((ENEMY_LEYBEAM, "ley", 100, 2, 40), (ENEMY_SUN_BASILISK, "sun", 96, 3, 44),
         (ENEMY_NOX_BASILISK, "nox", 90, 4, 48))
CASTER = (64, 64)
KNOCK = 8          # a full cell, so the rebuilt lanes would move a lane
# Where the hero stands when the beam locks: nearest_cardinal picks the
# axis of the larger gap from the mouth to the hero centre.
LOCK = {"east": (128, 52), "west": (8, 52), "south": (60, 112), "north": (60, 4)}
failures: list[str] = []


def check(ok: bool, label: str) -> None:
    if not ok:
        failures.append(label)
        print(f"  FAIL  {label}")


def view(pb):
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.addrs = _symbol_addresses(ROM)
    tiles = lambda: [pb.memory[TILEMAP + i] for i in range(20 * 17)]
    return lambda: env._leybeam_hazards(pb.memory, tiles, 20, 17)


def pin(pb, x, y):
    put16(pb, PLAYER + 9, x)
    put16(pb, PLAYER + 11, y)
    pb.memory[PLAYER + 15] = 0


def touches_caster(cx, cy):
    """The hero hurtbox (centre -3..+2, -3..+2) meets the caster's drawn
    32x32 body (x-8..x+23, y-16..y+15), before or after the knock: an HP
    drop there may be contact."""
    x, y = CASTER
    return (x - 8 - 3 <= cx <= x + KNOCK + 23 + 3
            and y - 16 - 3 <= cy <= y + KNOCK + 15 + 3)


def probes(boxes):
    """Hero centres on, just inside and just outside every box edge, away
    from the caster's body."""
    pts = set()
    for b in boxes:
        xs = (b["x0"] - 1, b["x0"], (b["x0"] + b["x1"]) // 2, b["x1"] - 1, b["x1"])
        ys = (b["y0"] - 1, b["y0"], (b["y0"] + b["y1"]) // 2, b["y1"] - 1, b["y1"])
        pts.update((x, y) for x in xs for y in ys)
    return sorted((x, y) for x, y in pts
                  if 8 <= x < 152 and 12 <= y < 128 and not touches_caster(x, y))


def inside(boxes, cx, cy):
    return any(b["x0"] <= cx < b["x1"] and b["y0"] <= cy < b["y1"] for b in boxes)


def passes(pb, n, pose):
    """Hold the hero at pose (i-frames cleared) for n room passes."""
    ctr = addr("_loop_frame_counter")
    start = pb.memory[ctr] | pb.memory[ctr + 1] << 8
    for _ in range(12 * n):
        pin(pb, *pose)
        pb.tick()
        now = pb.memory[ctr] | pb.memory[ctr + 1] << 8
        if (now - start) & 0xFFFF >= n:
            return


def run(enemy_id, name, cool, lanes, tell, way):
    pb = boot(0)
    spawn_arena(pb)
    e = poke_enemy(pb, enemy_id, *CASTER, hp=60, timer=cool - 1)
    obs = view(pb)
    lock = LOCK[way]
    boxes, tell_delays, todo, tested, first_delay = None, [], None, 0, None
    for _ in range(4000):
        phase = pb.memory[e + OFF_AI2]
        if phase == 0:
            if todo is not None and not todo:
                break
            pb.memory[e + OFF_AI1] = cool - 1     # skip the cooldown
            pin(pb, *lock)
            pb.tick()
            continue
        if phase == 1:
            pin(pb, *lock)
            got = obs()
            if boxes is None:
                boxes = got
                todo = probes(boxes)
                first_delay = got[0]["delay"] if got else None
                # The knock: the cart's locked lanes do not follow the body.
                put16(pb, e + 3, CASTER[0] + KNOCK)
                put16(pb, e + 7, CASTER[1] + KNOCK)
            tell_delays.append((got[0]["delay"] if got else None, len(got)))
            pb.tick()
            continue
        # Burn: one probe pose a frame.
        if not todo:
            pin(pb, *lock)
            pb.tick()
            continue
        cx, cy = todo[-1]
        pose = (cx - 8, cy - 12)
        live = obs()
        passes(pb, 1, pose)
        pb.memory[PLAYER + 2] = 14
        passes(pb, 2, pose)
        if pb.memory[e + OFF_AI2] != 2:
            continue                 # the burn ended mid-probe: retry it
        todo.pop()
        hit = pb.memory[PLAYER + 2] < 14
        want = inside(live, cx, cy)
        tested += 1
        check(hit == want, f"{name} {way}: centre ({cx},{cy}) cart hit={hit} box={want}")
    pb.stop(save=False)
    check(boxes is not None and len(boxes) == lanes,
          f"{name} {way}: {len(boxes or [])} lane boxes, want {lanes}")
    bad = [t for t in tell_delays if t[0] is None or t[0] <= 0 or t[1] != lanes]
    check(bool(tell_delays) and not bad,
          f"{name} {way}: every tell frame shows the lanes with delay > 0 "
          f"({len(bad)} of {len(tell_delays)} not: {bad[:4]})")
    check(first_delay in (tell, tell - 1),
          f"{name} {way}: first tell delay {first_delay}, want the {tell}-pass tell")
    check(todo == [] and tested > 0,
          f"{name} {way}: {tested} probes checked, {len(todo or [])} left untested")
    print(f"  {name:3} {way:5}: {len(boxes or [])} lanes, tell {len(tell_delays)} frames, "
          f"{tested} burn poses checked")


def asleep() -> None:
    """In a wide room a caster off camera is asleep (entity.c): no hazard
    until it wakes, and then the same boxes. Compact rooms and puzzle-spawned
    bodies never sleep. Memory is a plain array: no ROM."""
    ent, live, rs = 0x100, 0x20, 0x40
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.addrs = {"_entities": ent, "_leybeam_beam_live": live, "_run_state": rs}
    tag = int(re.search(r"PUZZLE_SPAWN_TAG\s+(0x[0-9A-Fa-f]+|\d+)",
                        (ROOT / "src/game/puzzle_spawner.h").read_text()).group(1), 0)
    for what, side, flags, frac, seen in (
            ("wide, on camera", 31, 0x07, 0, True),
            ("wide, asleep", 31, 0x03, 0, False),
            ("wide, off camera, puzzle-spawned", 31, 0x03, tag, True),
            ("one screen, off camera", 20, 0x03, 0, True)):
        mem = bytearray(0x600)
        mem[live] = 1
        # Nox, 40 passes into its tell, facing east.
        for off, v in {0: 2, 1: flags, 2: frac, 3: 64, 7: 64, 14: 50, 17: ENEMY_NOX_BASILISK,
                       18: 40, 19: 1, 20: 1}.items():
            mem[ent + off] = v
        th = side if side > 20 else 17
        look = lambda: env._leybeam_hazards(mem, lambda: [1] * (side * th), side, th)
        env._ley_lock = None
        got = look()
        check(len(got) == (4 if seen else 0), f"{what}: {len(got)} lane boxes")
        mem[ent + 1] = 0x07
        woke = look()
        check(len(woke) == 4 and woke[0]["delay"] == 8, f"{what}: awake again, {woke[:1]}")
    print("  asleep off camera: 4 cases checked")


def main() -> int:
    asleep()
    for enemy_id, name, cool, lanes, tell in TIERS:
        for way in LOCK:
            run(enemy_id, name, cool, lanes, tell, way)
    ok = not failures
    print(f"[leybeam-obs] {'PASS' if ok else 'FAIL'} ({len(failures)} failures)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
