#!/usr/bin/env python3
"""Boss Rush gift select and results pages are dressed, not bare text.

After the first kill the intermission shows three framed gift cards (BG
tiles 96..107 from game/rush_gift.c), each with a 16x16 icon built from the
gift's 8x8 item art in OBJ tiles 0..11 (OAM 0..11). The lit card is the
cursor: its rows use BG palette 2 (effect line 5) and its icon OBJ palette
i; the others use 1/4 and the dim OBJ palette i + 3. DOWN only recolours.

A death in fight 2 then lands on the results page: a framed boss ladder
with a gem for the beaten boss, a skull where the hero died and rings for
the rest, red edges, and the hero's 16x16 portrait from the class sprites.

  uv run --with pyboy python scripts/test_rush_gift_screen.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
from test_boss_rush import (BOSS, IS_BOSS, NOI, PL, PL_HP, ROOM, ROOT,  # noqa: E402
                            Emu, check, kill_boss, start_rush, sym)

TL, TR, BL, BR, HT, HB, VL, VR, RULE, GEM, SKULL, RING = range(96, 108)
P_IDLE, P_SEL, P_GOLD, P_FX, P_FX_SEL, P_RED = 1, 2, 3, 4, 5, 6
VEIL = sym("_palette_veil")
SHOTS = os.environ.get("RUSH_SHOTS")
READY = []


def attr(e, x, y):
    return e.m[1, 0x9800 + y * 32 + x] & 7


def oam(e, i):
    b = 0xFE00 + i * 4
    return e.m[b], e.m[b + 1], e.m[b + 2], e.m[b + 3]


def card_top(i):
    return 3 + 4 * i


def check_card_colours(e, lit, tag):
    for i in range(3):
        t = card_top(i)
        want = P_SEL if i == lit else P_IDLE
        rows = [attr(e, x, t + dy) for dy in (0, 1, 3) for x in range(1, 19)]
        fx = [attr(e, x, t + 2) for x in range(1, 19)]
        check(all(a == want for a in rows) and
              all(a == (P_FX_SEL if i == lit else P_FX) for a in fx),
              f"{tag}: card {i} palettes {'lit' if i == lit else 'idle'} "
              f"(row {[attr(e, x, t) for x in range(1, 19)]}, fx {fx})")
        props = [oam(e, i * 4 + j)[3] & 7 for j in range(4)]
        check(props == [i if i == lit else i + 3] * 4,
              f"{tag}: card {i} icon palette {props}")


def intermission(e):
    check(e.shows(0, 4, "1 OF 10 DOWN") and e.row(0, 0, 3) == [RULE, RULE, GEM]
          and e.row(0, 17, 3) == [GEM, RULE, RULE],
          f"intermission title rule: row0={e.row(0)}")
    check(e.shows(2, 3, "CHOOSE A GIFT") and e.row(2, 1, 1) == [GEM],
          f"CHOOSE A GIFT row: {e.row(2)}")
    for i in range(3):
        t = card_top(i)
        ok = (e.row(t, 1, 18) == [TL] + [HT] * 16 + [TR]
              and e.row(t + 3, 1, 18) == [BL] + [HB] * 16 + [BR]
              and all(e.row(t + d, 1, 1) == [VL] and e.row(t + d, 18, 1) == [VR]
                      for d in (1, 2)))
        check(ok, f"card {i} frame (top row {e.row(t)})")
        check(e.row(t + 1, 6, 1)[0] != 0 and e.row(t + 2, 6, 1)[0] != 0,
              f"card {i} name and effect at column 6")
        for j in range(4):
            y, x, tile, _ = oam(e, i * 4 + j)
            want = ((t + 1) * 8 + 16 + (8 if j & 2 else 0), 32 + (8 if j & 1 else 0))
            check((y, x) == want and tile == i * 4 + j,
                  f"card {i} icon OBJ {j}: y,x {(y, x)} tile {tile} (want {want})")
        art = [e.m[0, 0x8000 + (i * 4) * 16 + k] for k in range(64)]
        check(any(art), f"card {i} icon tiles hold art")
    check(e.shows(17, 1, "NEXT"), f"NEXT row: {e.row(17)}")
    check_card_colours(e, 0, "intermission")


def results(e, cls):
    check(e.shows(0, 4, "RUSH  FALLEN"), f"results title: {e.row(0)}")
    check(e.row(1, 0, 1) == [TL] and e.row(1, 19, 1) == [TR]
          and e.row(12, 0, 1) == [BL] and e.row(12, 19, 1) == [BR],
          "results ladder frame corners")
    check(attr(e, 5, 1) == P_RED and attr(e, 0, 6) == P_RED and attr(e, 1, 0) == P_RED,
          "fallen frame and rule are red")
    check(e.row(2, 1, 1) == [GEM] and attr(e, 1, 2) == P_GOLD and attr(e, 14, 2) == P_GOLD,
          f"beaten boss: gem and gold time (row2={e.row(2)})")
    check(e.row(3, 1, 1) == [SKULL] and attr(e, 2, 3) == P_RED and e.shows(3, 14, "DIED"),
          f"fight 2: skull, red, DIED (row3={e.row(3)})")
    check(all(e.row(y, 1, 1) == [RING] and attr(e, 2, y) == P_IDLE for y in range(4, 12)),
          "unreached bosses: rings, dim")
    check(e.shows(13, 1, "TIME") and e.shows(14, 1, "SCORE") and e.shows(17, 1, "START")
          and attr(e, 1, 17) == P_GOLD, "totals labels gold")
    want = [(120, 136), (120, 144), (128, 136), (128, 144)]
    got = [oam(e, k) for k in range(4)]
    check([(y, x) for y, x, _, _ in got] == want
          and [t for _, _, t, _ in got] == [cls * 4 + k for k in range(4)]
          and all(p & 7 == 1 for _, _, _, p in got),
          f"hero portrait OAM {got}")


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    e = Emu()
    model = PaletteModel(e.pb, NOI)
    if start_rush(e) is False:
        check(False, "rush start")
    else:
        cls = e.m[PL]                       # player.class_id
        e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
        e.tick(30)
        kill_boss(e)
        check(e.until(lambda: e.scr() == BOSS, 400) >= 0, "first kill -> intermission")
        # The page is drawn behind the palette veil and shown when it lifts
        # (11 frames; it took 13 with DISPLAY_OFF).
        ready = e.until(lambda: not e.m[VEIL] and e.row(3, 1, 1) == [TL], 60)
        READY.append(ready)
        check(0 <= ready <= 12, f"intermission shown {ready} frames after the switch (<= 12)")
        e.tick(10)
        intermission(e)
        lost = model.lost(range(8), range(6))
        check(not lost, f"intermission: every colour reaches a real CGB (lost {lost})")
        if SHOTS:
            e.pb.screen.image.save(ROOT / "tmp/rush_gift_0.png")
        e.tap("down")
        e.tick(4)
        check_card_colours(e, 1, "after DOWN")
        check(e.shows(2, 3, "CHOOSE A GIFT"), "DOWN leaves the text alone")
        if SHOTS:
            e.pb.screen.image.save(ROOT / "tmp/rush_gift_1.png")
        e.tap("a")
        check(e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900) >= 0,
              "A takes the gift -> fight 2")
        e.tick(60)
        e.m[PL + PL_HP] = 0
        check(e.until(lambda: e.scr() == BOSS, 900) >= 0, "death in fight 2 -> results")
        ready = e.until(lambda: not e.m[VEIL] and e.row(1, 0, 1) == [TL], 60)
        READY.append(ready)
        check(0 <= ready <= 12, f"results page shown after {ready} frames (<= 12)")
        e.tick(30)
        results(e, cls)
        lost = model.lost(range(8), (1,))
        check(not lost, f"results: every colour reaches a real CGB (lost {lost})")
        if SHOTS:
            e.pb.screen.image.save(ROOT / "tmp/rush_fallen.png")
        e.pb.stop(save=False)
    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED (pages up after {READY} frames)")
        sys.exit(1)
    print("\nrush gift screens: all checks passed")


if __name__ == "__main__":
    main()
