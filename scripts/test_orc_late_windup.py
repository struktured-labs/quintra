#!/usr/bin/env python3
"""ROM contract (#1660): a late Orc winds its charge up longer.

From Shadow Keep on, Normal, the late hit floor makes an Orc charge cost two
hearts, and in the Golden Temple's first rooms most Orc hits on the hero
landed mid-charge. A charge keeps the heading it locked when the wind-up
began, so there the Orc winds up ORC_LATE_WINDUP ticks longer. An earlier
stage, and Easy, keep the authored telegraph_ticks. The first telegraph tick
still blinks and clicks, and only once:
a hit flash that clears the blink mid-wind-up must not restart it.

A real Orc in a generated room is lined up with the hero on an open board;
the wind-up counter is read on the update that starts the telegraph.
"""

import re
from pathlib import Path

from test_stage_archetypes import EN, PL, TM, generated_room

ROOT = Path(__file__).resolve().parent.parent
ENTITY_SIZE = 28
ENT_ENEMY = 2
EF_ACTIVE = 0x01
ENEMY_ORC = 4
CHG_WANDER, CHG_TELEGRAPH = 0, 1
MODE, LEFT, BLINK = 19, 20, 24          # ai_data[2], ai_data[3], ai_data[7]


def authored():
    table = (ROOT / "src/generated/enemies.c").read_text()
    m = re.search(r"\.id=4, \.name=\"Orc\".*?\.ai_kind=AI_CHARGER, \.ai_p0=(\d+),", table, re.S)
    assert m, "the Orc lost its Charger row"
    late = re.search(r"#define ORC_LATE_WINDUP\s+(\d+)",
                     (ROOT / "src/game/stat_curve.h").read_text())
    assert late, "ORC_LATE_WINDUP is gone from stat_curve.h"
    return int(m.group(1)), int(late.group(1))


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def put_u16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = value >> 8


def windup(stage, difficulty):
    """The wind-up a real Orc starts in this stage, or None (no Orc)."""
    got = {}

    def probe(pb, _tiles):
        orc = None
        for i in range(32):
            ep = EN + i * ENTITY_SIZE
            if (pb.memory[ep] == ENT_ENEMY and pb.memory[ep + 1] & EF_ACTIVE
                    and pb.memory[ep + 17] == ENEMY_ORC and orc is None):
                orc = ep
        if orc is None:
            return
        for i in range(32):
            ep = EN + i * ENTITY_SIZE
            if ep != orc:
                pb.memory[ep] = pb.memory[ep + 1] = 0
        for i in range(20 * 17):
            pb.memory[TM + i] = 1
        put_fix8(pb, orc + 2, 64)
        put_fix8(pb, orc + 6, 48)
        pb.memory[orc + MODE] = CHG_WANDER
        pb.memory[orc + BLINK] = 0
        for _ in range(240):
            # Same column, 64 px south: the next wander update winds up.
            put_u16(pb, PL + 9, 64)
            put_u16(pb, PL + 11, 112)
            pb.tick()
            if pb.memory[orc + MODE] == CHG_TELEGRAPH:
                # Bit 7 marks the first wind-up tick (blink + click).
                got["left"] = pb.memory[orc + LEFT] & 0x7F
                break
        assert "left" in got, "the Orc never wound up with the hero in its column"
        for _ in range(8):
            put_u16(pb, PL + 9, 64)
            put_u16(pb, PL + 11, 112)
            pb.tick()
            if pb.memory[orc + BLINK]:
                got["blink"] = True
                break
        # A hit flash ends the blink early (combat_shot_hit.c): the rest of
        # the wind-up must not click and blink again.
        got["reblink"] = 0
        for _ in range(60):
            if pb.memory[orc + MODE] != CHG_TELEGRAPH:
                break
            pb.memory[orc + BLINK] = 0
            put_u16(pb, PL + 9, 64)
            put_u16(pb, PL + 11, 112)
            pb.tick()
            got["reblink"] += pb.memory[orc + BLINK] != 0

    for seed in range(0x0C1660, 0x0C1660 + 24):
        generated_room(stage, seed, probe=probe, difficulty=difficulty)
        if got:
            return got
    return None


def main():
    base, extra = authored()
    cases = (
        ("Verdant Hollow, Normal", 1, "normal", base),
        ("Golden Temple, Normal", 6, "normal", base + extra),
        ("Golden Temple, Easy", 6, "easy", base),
    )
    failed = 0
    for label, stage, difficulty, want in cases:
        got = windup(stage, difficulty)
        assert got is not None, f"no Orc in 24 seeded {label} courts"
        ok = got["left"] == want and got.get("blink") and not got["reblink"]
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'} {label}: an Orc winds up {got['left']} ticks "
              f"(want {want}), blink {'on' if got.get('blink') else 'MISSING'}, "
              f"re-blinks after a flash {got['reblink']}")
    print(f"[orc-late-windup] {'PASS' if not failed else f'FAIL ({failed})'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
