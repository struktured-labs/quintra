#!/usr/bin/env python3
"""The run's rifts (#1926) live in its suspend, so Continue never waits for them.

- An Index run into each of stages 3 to 6 is saved, the power goes, and a second
  machine continues: the same rift, and the door no slower than with rifts off.
- The same save as the version before wrote it (98 bytes of run, no rifts) loads
  into the same room. The dungeon it stands in has no rift, and no wait.
- A save whose rift bytes are nonsense, its checksum right, loads without a rift.

    uv run --with pyboy python scripts/test_warp_save.py
"""
import io

from pyboy import PyBoy

from quintra_sram import SUSPEND_BANK, sram_bank, sram_battery, suspend_complete
from test_warp_parity import CLASS_SELECT, ON, ROOM, RS, SCREEN, ZONE, begin, boot, enter_index, press, symbol, ticks, until

OLD, NEW = 98, 121
VEIL, ROM = symbol("palette_veil"), "rom/working/quintra.gbc"
SEEDS = (1959, 4021, 77, 30211, 512, 9001)


def zone(pb):
    return tuple(pb.memory[ZONE + i] for i in range(10))


def resume(battery, on):
    pb = PyBoy(ROM, window="null", cgb=True, ram_file=io.BytesIO(battery))
    m = pb.memory
    for _ in range(900):
        m[ON] = on
        pb.tick()
        if m[SCREEN] == 1:
            break
    for _ in range(20):
        m[ON] = on
        pb.tick()
    pb.button("a", 4)
    black = seen = 0
    for _ in range(1500):
        m[ON] = on
        pb.tick()
        if m[SCREEN] == ROOM and seen and not m[VEIL]:
            break
        seen |= m[VEIL]
        black += m[VEIL] != 0
    else:
        raise AssertionError(f"CONTINUE reached no room (screen {m[SCREEN]})")
    ticks(pb, 2)
    out = black, zone(pb), (m[RS + 1], m[RS + 11], tuple(m[RS + i] for i in range(2, 6)))
    pb.stop(save=False)
    return out


def record(battery, run):
    """The battery with another run record in it, its checksum made right."""
    n, p = battery[3], battery[4]
    player = battery[5 + n:5 + n + p]
    body = bytes(run) + player
    new = battery[:3] + bytes((len(run), p)) + body + bytes((sum(body) & 255,))
    return new + battery[len(new):]


def main():
    held = 0
    for stage in (2, 3, 4, 5):
        pb = boot()
        enter_index(pb)
        for _ in range(stage):
            press(pb, "right", 8)
        press(pb, "a", 20)
        until(pb, CLASS_SELECT)
        ticks(pb, 40)
        start = io.BytesIO()
        pb.save_state(start)
        for seed in SEEDS:
            begin(pb, start.getvalue(), seed, 1)
            here = zone(pb)
            where = (pb.memory[RS + 1], pb.memory[RS + 11], tuple(pb.memory[RS + i] for i in range(2, 6)))
            for _ in range(400):
                if suspend_complete(sram_bank(pb, SUSPEND_BANK)):
                    break
                pb.tick()
            battery = sram_battery(pb)
            assert battery[3] == NEW, f"the run's record is {battery[3]} bytes"
            what = f"stage {stage + 1}, clock {seed}"
            plain, _, _ = resume(battery, 0)
            black, again, there = resume(battery, 1)
            assert again == here and there == where, f"{what}: {here} came back as {again}, {where} {there}"
            assert black <= plain + 3, f"{what}: CONTINUE {black} black frames, {plain} without rifts"
            held += here[0] != 255
            run = battery[5:5 + NEW]
            black, again, there = resume(record(battery, run[:OLD]), 1)
            assert there == where and again[:2] == (255, 255), f"{what}: an old save: {there}, rift {again}"
            assert black <= plain + 3, f"{what}: an old save waits {black} black frames, {plain} without rifts"
            for junk in (b"\xff" * 23, b"\x03" + b"\x00" * 22, b"\x03" + bytes((stage, stage)) + b"\xc8" * 20):
                _, again, there = resume(record(battery, run[:OLD] + junk), 1)
                assert there == where and again[0] == 255, f"{what}: nonsense {junk.hex()}: {there}, rift {again}"
        pb.stop(save=False)
    assert held
    print(f"[warp-save] PASS {len(SEEDS) * 4} runs continued ({held} with a rift): the same rift and no slower door; "
          "old saves load without one, nonsense too")


if __name__ == "__main__":
    main()
