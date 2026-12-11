#!/usr/bin/env python3
"""Live-ROM: a six-letter HUD notice never butts against the MP digits (#740).

The notice field is window cols 10-15 and MP sits in cols 8-9, so a word that
fills the field ("HPFULL") read as "8HPFULL". While a notice shows, MP moves
one cell left so col 9 stays blank; two digits borrow col 7 (the eighth
heart's cell) when the class has no eighth heart. When the notice expires the
digits return to cols 8-9 and col 7 gets the HUD palette back.
"""

import sys

from test_performance import PL, boot_room
from test_pickup_notices import (G, HP, MP, PICKUP_HEART_HALF,
                                 TICKS, WIN, hud_text, prep, spawn_on_player,
                                 wait_quiet)

BLANK = G[" "]


HUD_DIGIT_0 = 9    # render/tiles.h: the HUD's own digits, not the notice font


def digit(d):
    return HUD_DIGIT_0 + d


def cells(pb, a, b):
    return [pb.memory[0, WIN + x] for x in range(a, b)]


def attrs(pb, a, b):
    return [pb.memory[1, WIN + x] & 0x07 for x in range(a, b)]


def show_hpfull(pb):
    spawn_on_player(pb, PICKUP_HEART_HALF)
    for _ in range(120):
        pb.tick()
        if pb.memory[TICKS] and hud_text(pb) == "HPFULL":
            for _ in range(4):
                pb.tick()
            return
    raise AssertionError(f"HPFULL notice never showed ({hud_text(pb)!r})")


def layout(mp, hpmax, notice):
    """Expected cols 7-9: MP digits, shifted left a cell under a notice."""
    tens = digit(mp // 10) if mp >= 10 else BLANK
    ones = digit(mp % 10)
    if not notice:
        return [None, tens, ones]
    if mp < 10:
        return [BLANK, ones, BLANK]
    return [tens, ones, BLANK] if hpmax <= 14 else [None, tens, ones]


def case(pb, label, hpmax, mp):
    prep(pb, hpmax=hpmax, hp=hpmax, mpmax=20, mp=mp)
    show_hpfull(pb)
    # MP regenerates while the HUD settles: expect the value the HUD drew.
    mp = pb.memory[PL + MP]
    during = layout(mp, hpmax, True)
    got = cells(pb, 7, 10)
    assert got == during, f"{label}: cols 7-9 during the notice {got}, want {during}"
    a = attrs(pb, 7, 10)
    if during[0] != BLANK:
        assert a[0] == 6, f"{label}: borrowed col 7 not on the MP palette ({a})"
    assert a[1] == 6, f"{label}: col 8 left the MP palette ({a})"
    wait_quiet(pb)
    for _ in range(3):
        pb.tick()
    rest = layout(pb.memory[PL + MP], hpmax, False)[1:]
    got = cells(pb, 7, 10)
    assert got[1:] == rest, f"{label}: cols 8-9 at rest {got[1:]}, want {rest}"
    a = attrs(pb, 7, 10)
    assert a[0] == 7 and a[1] == 6 and a[2] == 6, f"{label}: rest attrs {a}"
    if hpmax <= 14:
        assert got[0] == BLANK, f"{label}: col 7 kept a digit ({got[0]})"
    print(f"[notice-gap] PASS {label}: during {during}, rest {rest}")


def main():
    pb = boot_room()
    try:
        # One digit: it moves to col 8, col 9 is the gap.
        case(pb, "one digit", 10, 5)
        # Two digits, no eighth heart: they borrow col 7.
        case(pb, "two digits, 5 hearts", 10, 12)
        # Two digits with an eighth heart: col 7 is the heart's, so MP stays
        # put (the one case the gap cannot be made without a smaller field).
        # prep only writes RAM; a real heal redraws all eight hearts first.
        prep(pb, hpmax=16, hp=15, mpmax=20, mp=12)
        spawn_on_player(pb, PICKUP_HEART_HALF)
        for _ in range(30):
            pb.tick()
        assert pb.memory[PL + HP] == 16, "8 hearts: the half heart did not heal"
        wait_quiet(pb)
        assert pb.memory[0, WIN + 7] != BLANK, "8 hearts: eighth heart not drawn"
        show_hpfull(pb)
        got = cells(pb, 8, 10)
        want = layout(pb.memory[PL + MP], 16, True)[1:]
        assert got == want, f"8 hearts: MP moved {got}, want {want}"
        assert pb.memory[0, WIN + 7] != BLANK, "8 hearts: the eighth heart was erased"
        assert pb.memory[1, WIN + 7] & 7 == 7, "8 hearts: heart cell took the MP palette"
        wait_quiet(pb)
        print("[notice-gap] PASS MP 12, 8 hearts: heart kept, MP unmoved")
        print("[notice-gap] PASS all contracts")
    finally:
        pb.stop(save=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
