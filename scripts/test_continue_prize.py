#!/usr/bin/env python3
"""CONTINUE leaves a waiting prize where it lay (#1960).

After power-on the room had no size yet when the Riftwild field laid out its
prizes, so no spot counted as inside it and each prize fell back to the hero's
own feet: the Worldglass was picked up without a step.

  1. Large fields, walked into, saved by the game, power off, CONTINUE: the
     Worldglass beside its arch and the Glove on its pedestal lie where they
     lay, are not owned, and still can be picked up.
  2. Ordinary prizes: the regional vault's heart container in a large field,
     down the real stairs, and a den's reward in a small room.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_continue_prize.py
"""
import sys

import test_heart_sources as hs
from test_continue_same_room import EN, PL, RS, addr, record, resume, saved, watch
from test_overworld import exit_at, put16
from test_riftwild_landmarks import boot_world

SCREEN, FLAGS, OWNED = RS + 18, RS + 47, PL + 44
W, H = addr("_room_world_width"), addr("_room_world_height")
WAYGEAR, ITEM, COIN_5 = 22, 3, 2
GLOVE, WORLDGLASS, GUARD_1, DIR_E = 0, 3, 0x04, 1
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def word(m, a):
    return m[a] | m[a + 1] << 8


def prizes(pb):
    """{(kind, which): [(x, y), ...]} of the pickups in the room."""
    m, out = pb.memory, {}
    for i in range(32):
        e = EN + i * 28
        if m[e] == 3 and m[e + 1] & 1:
            kind = m[e + 17]
            which = m[e + 18] if kind in (ITEM, WAYGEAR) else 0
            out.setdefault((kind, which), []).append((word(m, e + 3), word(m, e + 7)))
    return out


def hero(pb):
    return word(pb.memory, PL + 9), word(pb.memory, PL + 11)


def settle(pb, frames):
    for _ in range(frames):
        pb.memory[PL + 2], pb.memory[PL + 15] = pb.memory[PL + 1], 60
        pb.tick()


def walked(name, screen, gear, came_from, door):
    """The game's own save as the hero walks into a large field."""
    pb = boot_world()
    m = pb.memory
    m[FLAGS] |= GUARD_1                      # its Warden has fallen
    m[SCREEN] = came_from
    seen = watch(pb)
    exit_at(pb, *door)
    assert m[SCREEN] == screen, (name, m[SCREEN])
    _, battery = saved(pb, seen)
    before = prizes(pb).get((WAYGEAR, gear))
    pb.stop(save=False)
    assert before and len(before) == 1, f"{name} was not there to begin with: {before}"

    pb, _, _ = resume(battery)
    m = pb.memory
    size = m[W], m[H]
    settle(pb, 12)
    after, where = prizes(pb).get((WAYGEAR, gear)), hero(pb)
    check(size == (248, 248) and after == before and not m[OWNED] & 1 << gear,
          f"{name}, field {screen} {size}: at {before[0]} before, {after} after CONTINUE; the hero at {where}, "
          f"{'owned' if m[OWNED] & 1 << gear else 'not owned'}")
    if after:                                # and it is still a real prize
        for _ in range(60):
            put16(pb, PL + 9, after[0][0])
            put16(pb, PL + 11, after[0][1])
            settle(pb, 1)
        check(bool(m[OWNED] & 1 << gear), f"{name}: walking onto it takes it")
    pb.stop(save=False)


def vault():
    """An ordinary prize in a large field: the vault's heart container, which
    waits there until it is taken. Down the real stairs, and back by CONTINUE."""
    pb = hs.rw.PyBoy(str(hs.rw.ROM), window="null", cgb=True)
    hs.rw.enter_riftwild(pb)
    hs.rw.calm(pb)
    seen = watch(pb)
    hs.take_vault_stairs(pb)
    _, battery = saved(pb, seen)
    before = prizes(pb).get((ITEM, hs.IRON_HEART))
    full = pb.memory[PL + 1]
    pb.stop(save=False)
    assert before and len(before) == 1, before
    pb, _, _ = resume(battery)
    settle(pb, 12)
    m = pb.memory
    after = prizes(pb).get((ITEM, hs.IRON_HEART))
    check(after == before and m[PL + 1] == full and (m[W], m[H]) == (248, 248),
          f"the vault's heart, a large field: at {before[0]} before, {after} after CONTINUE; the hero at {hero(pb)}")
    pb.stop(save=False)


def den():
    """Ordinary prizes in a small room: a den's reward, laid down as CONTINUE
    builds the room from a save that has not claimed it."""
    pb = boot_world()
    m = pb.memory
    m[SCREEN], m[RS + 6] = 42, DIR_E         # its last room, by the west door
    battery = record(pb)
    pb.stop(save=False)
    pb, _, _ = resume(battery)
    m = pb.memory
    got = [p for (k, _), ps in prizes(pb).items() if k in (ITEM, COIN_5) for p in ps]
    want = [(68, 56), (80, 72)]              # riftwild_den.c grant_reward
    near = [min(max(abs(x - a), abs(y - b)) for a, b in got) if got else 99 for x, y in want]
    check((m[W], m[H]) == (160, 136) and len(got) == len(want) and max(near) <= 8,
          f"a den's reward, a small room: {sorted(got)}, the hero at {hero(pb)}")
    pb.stop(save=False)


def main():
    # From the field to the west, out by its east door.
    walked("the Worldglass", 8, WORLDGLASS, 7, (232, 60))
    walked("the Glove", 3, GLOVE, 2, (232, 60))
    vault()
    den()
    print(f"[continue-prize] {'PASS' if not fails else f'FAIL ({fails})'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
