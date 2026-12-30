"""Drive the selector, simulated defeat, and physical reset chord on the ROM."""
import re

from test_title_version import font_tiles
import quintra_rush_page as page
from test_boss_rush import (ROOT, Emu, sym, BOSS, ROOM, TITLE, IS_BOSS, HEXA_ON, RS,
                            RS_ROOM, BOSS_ROOMS, PL, PL_HP, RS_BB, RUSH_STATE)


FOES = re.findall(r'"([^"]+)"', re.search(
    r"rush_boss_name\[RUSH_BOSSES\] = \{(.*?)\};",
    (ROOT / "src/game/boss_rush.c").read_text(), re.S).group(1))


def shows_foe(e, k):
    """The BOSS row names arena k; the page keeps its frame (#1708, #1727)."""
    foe = "DRAGMAR" if k == 9 else FOES[k]
    assert e.shows(14, 2, "BOSS") and e.row(14, 7, 11) == font_tiles(foe.ljust(11)), (k, e.row(14))
    line = f"{k} GIFT{'S' if k > 1 else ''} ADDED" if k else f"SEED {e.live_seed():08X}"
    assert e.row(16, 3, 13) == font_tiles(line.ljust(13)), (k, line, e.row(16))
    assert e.shows(17, 1, "A FIGHT  B RESET  " if k else "A FIGHT  B BACK   ")
    if k:
        # The slash is a mark, not a font tile.
        assert e.shows(0, 3, "PRACTICE") and e.row(0, 12, 2) == font_tiles(f"{k + 1:2d}")
        assert e.shows(0, 15, "10"), e.row(0)
    assert all(e.row(y, 0, 1) == [102] and e.row(y, 19, 1) == [103] for y in (13, 14, 15))


def practice(k):
    e = Emu()
    try:
        assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
        e.tick(20)
        e.tap("b")
        assert e.until(lambda: e.scr() == BOSS, 600) >= 0
        e.tick(25)
        rec = e.sram_bytes(3, 15, 0xA100)
        kit = bytes(e.m[PL:PL + 50])
        shows_foe(e, 0)
        page.to_row(e.pb, page.OPT_BOSS)
        e.tap("left")
        e.tick(18)
        shows_foe(e, 9)
        e.tap("b")
        e.tick(18)
        shows_foe(e, 0)
        assert e.shows(0, 5, "BOSS  RUSH") and bytes(e.m[PL:PL + 50]) == kit
        for _ in range(min(k, 10-k)):
            e.tap("right" if k <= 5 else "left")
            e.tick(18)
            shows_foe(e, e.sram_bytes(3, 40)[39])
        assert e.sram_bytes(3, 40)[39] == k
        e.tap("a")
        assert e.until(lambda: e.scr() == ROOM and e.m[HEXA_ON if k == 9 else IS_BOSS], 1200) >= 0
        e.tick(35)
        assert e.m[RS + RS_BB] == k
        assert e.m[sym("_boss_hearts_left")] == 2, f"practice {k}: heart allowance"
        if k < 9:
            assert e.m[RS + RS_ROOM] == BOSS_ROOMS[k] and e.giant()[0] == k
        assert e.m[PL + 16] == k * 10 and e.m[PL + 50] == k * 8, list(e.m[PL:PL+55])
        if k == 1:
            chord = ("start", "select", "a", "b")
            for key in chord:
                e.pb.button_press(key)
            e.tick(20)
            for key in chord:
                e.pb.button_release(key)
            assert e.until(lambda: e.scr() == TITLE, 300) >= 0
            e.tick(60)
            assert e.scr() == TITLE and not e.m[RUSH_STATE]
        else:
            e.m[PL + PL_HP] = 0
            assert e.until(lambda: e.scr() == BOSS, 800) >= 0
            e.tick(35)
            assert e.shows(2, 14, "SKIP")
        assert rec == e.sram_bytes(3, 15, 0xA100)
        print("practice", k + 1, "ok")
    finally:
        e.pb.stop(save=False)


if __name__ == "__main__":
    for index in range(1, 10):
        practice(index)
