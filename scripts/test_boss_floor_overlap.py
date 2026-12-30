#!/usr/bin/env python3
"""A warning flash or an expiring patch cannot hide a live hazard (#1577)."""
from test_boss_floor_wall import ADD, PAINTED, OPEN, VOID, Arena, addr

COMET = 4
HOLE, CRACK, RUBBLE = 0, 19, 23
CELL = 0x9800 + 8 * 32 + 10


def main():
    a = Arena(8, False)
    m = a.m
    m[addr("_ub_force")] = 255  # isolate the floor in the Unnamer fight
    warn = addr("_bf_warn")

    def add(slot, kind, x, delay, duration):
        args = (kind, x, 8, 2, 2, delay, duration)
        got = a.call.call(ADD, *((v, 1) for v in args)) & 0xFF
        assert got == slot, (got, slot)

    def tiles(left, right):
        got = m[0, CELL], m[0, CELL + 1]
        assert got == (left, right), (got, (left, right))

    try:
        add(0, VOID, 9, 44, 120)
        a.tick(75)
        add(1, COMET, 10, 44, 90)
        tiles(HOLE, CRACK)
        for _ in range(60):
            if 4 < m[warn + 1] < 8:
                break
            a.tick()
        assert 4 < m[warn + 1] < 8 and m[PAINTED] == OPEN
        tiles(HOLE, RUBBLE)  # only the uncovered warning flashes
        a.tick(12)
        tiles(RUBBLE, RUBBLE)  # impact takes priority

        # Reuse slot 0 after the void closes. When slot 1 expires, the
        # warning in slot 0 must not obscure the live void in slot 2.
        add(2, VOID, 9, 40, 120)
        a.tick(50)
        assert not m[PAINTED] and m[PAINTED + 2] == OPEN
        add(0, COMET, 9, 56, 90)
        a.tick(35)
        assert not m[PAINTED + 1] and m[warn] > 8
        assert m[0, CELL] == HOLE
    finally:
        a.pb.stop(save=False)
    print("[boss-floor-overlap] PASS live hazards stay visible through flashes and expiry")


if __name__ == "__main__":
    main()
