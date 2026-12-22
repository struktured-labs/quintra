#!/usr/bin/env python3
"""Menu pages keep their colours on a real CGB (#1713).

A CGB drops palette bytes written while the LCD draws a line; PyBoy keeps
them, so a page can look right here and wrong on hardware. The ending's night
sky had a black band, and the Pack's icons lost colours on about half its
opens. cgb_palette_model.py applies the hardware rule: after each page below,
every palette slot must hold the colours the code asked for.

Pages: the first room and its HUD, the Pack, its slots and gear pages (opened
at several timings, as the loss depends on the scanline), the Compass, GAME
OVER, and the victory ending, credits and results. The Boss Rush pages have
their own tests. The title and class select commit a cache of their own.

  uv run --with pyboy python scripts/test_menu_palettes.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
from test_boss_rush import (ENT, ENT_SIZE, N_ENT, NOI, PL, PL_HP, ROOM, RS,  # noqa: E402
                            TITLE, Emu, check, sym)

CLASS_SELECT, MAP, PACK, GAMEOVER, VICTORY = 2, 8, 9, 11, 12
VEIL, BEAT = sym("_palette_veil"), sym("_victory_ending_beat")
PACK_OPENS = 14


def colours(model, page):
    """Every slot the model saw written holds the asked colours."""
    bg = [s for s in range(8) if any(b is not None for b in model.ram[0x69][s * 8:s * 8 + 8])]
    obj = [s for s in range(8) if any(b is not None for b in model.ram[0x6B][s * 8:s * 8 + 8])]
    lost = model.lost(bg, obj)
    check(bool(bg or obj) and not lost, f"{page}: colours reach a real CGB (lost {lost})")
    return not lost


def to_room(e):
    e.until(lambda: e.scr() == TITLE, 3000)
    e.tick(20)
    e.tap("start")
    if e.until(lambda: e.scr() == CLASS_SELECT, 300) < 0:
        return False
    e.tick(90)
    # From here on: the title and class select fill caches, not the shadow.
    model = PaletteModel(e.pb, NOI)
    e.tap("a")
    if e.until(lambda: e.scr() == ROOM, 900) < 0:
        return False
    e.tick(120)
    return model


def clear_enemies(e):
    for i in range(N_ENT):
        if e.m[ENT + i * ENT_SIZE] == 2:
            e.m[ENT + i * ENT_SIZE] = e.m[ENT + i * ENT_SIZE + 1] = 0


def pack_run():
    e = Emu()
    model = to_room(e)
    if not check_model(model):
        return
    colours(model, "first room")
    opened = 0
    for n in range(PACK_OPENS):
        e.m[PL + PL_HP] = e.m[PL + 1]
        clear_enemies(e)
        e.tick(11 + (n * 13) % 37)
        e.tap("start")
        if e.until(lambda: e.scr() == PACK, 60) < 0:
            continue
        e.tick(30)
        opened += 1
        colours(model, f"Pack, open {n}")
        if n < 3:
            for page in ("slots", "gear"):
                e.tap("select")
                e.tick(40)
                colours(model, f"Pack {page}, open {n}")
        e.tap("b")
        e.until(lambda: e.scr() == ROOM, 120)
        e.tick(60)
    check(opened >= PACK_OPENS - 2, f"the Pack opened {opened} of {PACK_OPENS} times")
    e.tap("select")
    check(e.until(lambda: e.scr() == MAP, 120) >= 0, "SELECT opens the Compass")
    e.tick(40)
    colours(model, "Compass")
    e.tap("b")
    e.until(lambda: e.scr() == ROOM, 120)
    e.tick(60)
    e.m[PL + PL_HP] = 0
    check(e.until(lambda: e.scr() == GAMEOVER, 900) >= 0, "a fall reaches GAME OVER")
    e.tick(300)
    colours(model, "GAME OVER")
    e.pb.stop(save=False)


def check_model(model):
    check(bool(model) and model.sites >= 10, "a new run reaches a room, writers hooked")
    return bool(model)


def victory_run():
    e = Emu()
    model = to_room(e)
    if not check_model(model):
        return
    clear_enemies(e)
    # The post-kill state of the ninth Colossus, as test_victory.py sets it.
    for off, val in ((1, 220), (11, 9), (12, 1), (46, 2), (47, 0x90), (10, 1)):
        e.m[RS + off] = val
    check(e.until(lambda: e.scr() == VICTORY, 400) >= 0, "the win reaches VICTORY")
    e.until(lambda: e.m[VEIL], 5)
    check(e.until(lambda: not e.m[VEIL], 200) >= 0, "the ending's scene is shown")
    # Before the sky's first ramp step, which writes hardware, not the shadow.
    e.tick(5)
    colours(model, "ending, first scene")
    e.tick(60)
    e.tap("start")
    e.tick(40)
    check(e.m[BEAT] not in (0, 3), f"START skips to the credits (beat {e.m[BEAT]})")
    # Slots 1..5 keep the ending's last sky; the roll draws with slot 0.
    lost = model.lost([0])
    check(not lost, f"credits: colours reach a real CGB (lost {lost})")
    e.tap("start")
    check(e.until(lambda: e.m[BEAT] == 3, 200) >= 0, "START skips to the results")
    e.tick(40)
    lost = model.lost([0, 7])
    check(not lost, f"victory results: colours reach a real CGB (lost {lost})")
    e.pb.stop(save=False)


def main():
    pack_run()
    victory_run()
    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED")
        sys.exit(1)
    print("\nmenu palettes: all checks passed")


if __name__ == "__main__":
    main()
