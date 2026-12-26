#!/usr/bin/env python3
"""Harkstone's look for the hero's shots at his pylons (#1851).

From Act II on, every pass asks whether a hero shot stands on a pylon. The walk
over the 32 entity slots is SM83 (harkstone.c next_shot):

  * a hero shot in any slot, the first and the last too, tunes the pylon it
    stands on and is spent; a second one shatters it; a hostile shot, a dead
    slot and a shot beside the pylon do nothing;
  * the tick stays cheap with the pylons up: the C walk alone took 7,700 of the
    140,448 clocks of a frame.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_harkstone_pylon_walk.py
"""
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from profile_calls import Profiler  # noqa: E402
from test_boss_identity import EN, addr, enter_boss  # noqa: E402
from test_harkstone import hold_safe  # noqa: E402

HDR = (Path(__file__).resolve().parent.parent / "src/game/harkstone.h").read_text()
TX, TY = ([int(v) for v in re.search(rf"HK_PYLON_T{k} {{(.*?)}}", HDR).group(1).split(",")] for k in "XY")
UP, TUNED = 1, 2
PYLON, TICK = addr("_hk_pylon"), addr("_harkstone_tick")
HERO, HOSTILE = 0x13, 0x03                # flags: active, alive (and the hero's)
# Whole ticks with nothing on the pylons. The quietest of them shows the walk's
# cost: 16,576 clocks with the C walk, 10,504 with this one.
LIMIT = 12500


def settle(pb):
    for _ in range(400):
        hold_safe(pb)
        pb.tick()
        if all(pb.memory[PYLON + p] == UP for p in range(3)):
            return
    raise AssertionError(f"the pylons did not rise: {[pb.memory[PYLON + p] for p in range(3)]}")


def main():
    pb, boss = enter_boss(0, keep_open=True)
    m = pb.memory
    m[boss + 14] = m[boss + 23] * 3 // 4 - 1          # Act II
    settle(pb)
    core = (boss - EN) // 28
    state = io.BytesIO()
    pb.save_state(state)
    todo, seen = [], []

    def tick(_ctx):
        """Harkstone's tick begins: the table holds the core and one shot."""
        if not todo:
            return
        slot, flags, x, y, start = todo.pop()
        for i in range(32):
            if i != core:
                m[EN + i * 28] = m[EN + i * 28 + 1] = 0
        e = EN + slot * 28
        for k in range(28):
            m[e + k] = 0
        m[e + 3], m[e + 7], m[e + 25] = x, y, 0x44
        m[e + 14] = m[e + 16] = 60
        m[e], m[e + 1] = 1, flags
        for p in range(3):
            m[PYLON + p] = start
        seen.append((e, x, y))

    pb.hook_register(TICK >> 16, TICK & 0xFFFF, tick, None)

    def ask(slot, flags, x, y, start=UP):
        state.seek(0)
        pb.load_state(state)
        seen.clear()
        todo[:] = [(slot, flags, x, y, start)]
        for _ in range(12):
            hold_safe(pb)
            pb.tick()
            if seen:
                break
        assert seen, "Harkstone never ticked"
        pb.tick(2)
        return [m[PYLON + p] for p in range(3)], m[EN + slot * 28 + 1] & 1

    for slot in range(32):
        if slot == core:
            continue
        p = slot % 3
        got, live = ask(slot, HERO, TX[p] * 8 + 6, TY[p] * 8 + 6)
        assert got[p] == TUNED and not live, f"a hero shot in slot {slot} on pylon {p}: {got}, shot alive {live}"
        assert all(v == UP for k, v in enumerate(got) if k != p), f"slot {slot}: other pylons changed: {got}"
    last = 31 if core != 31 else 30
    got, _ = ask(last, HERO, TX[0] * 8 + 6, TY[0] * 8 + 6, TUNED)
    assert got[0] > TUNED, f"a second shot did not shatter the tuned pylon: {got}"
    for what, flags, x in (("a hostile shot", HOSTILE, 6), ("a dead slot", 0x12, 6), ("a shot beside it", HERO, 17)):
        got, _ = ask(last, flags, TX[0] * 8 + x, TY[0] * 8 + 6)
        assert got == [UP] * 3, f"{what} changed the pylons: {got}"

    # The cost, on a run of quiet passes.
    state.seek(0)
    pb.load_state(state)
    pb.hook_deregister(TICK >> 16, TICK & 0xFFFF)
    prof = Profiler(pb)
    prof.install({"harkstone_tick": (TICK >> 16, TICK & 0xFFFF)})
    prof.active = True
    costs = []
    for _ in range(120):
        hold_safe(pb)
        before = prof.incl["harkstone_tick"], prof.calls["harkstone_tick"]
        pb.tick()
        if prof.calls["harkstone_tick"] == before[1] + 1:
            costs.append(prof.incl["harkstone_tick"] - before[0])
    pb.stop(save=False)
    assert len(costs) > 60, f"only {len(costs)} ticks timed"
    cost = min(costs)
    assert cost <= LIMIT, f"Harkstone's quietest tick takes {cost} clocks with his pylons up, limit {LIMIT}"
    print(f"[harkstone-pylon-walk] PASS 31 slots tune, the last shatters, nothing else counts; "
          f"a quiet tick takes {cost} clocks (limit {LIMIT})")


if __name__ == "__main__":
    main()
