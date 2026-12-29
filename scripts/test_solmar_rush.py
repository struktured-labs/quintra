#!/usr/bin/env python3
"""Solmar after Hexa in Boss Rush, and its records (#1915), on the live cart.

From the build screen's BOSS row the rush goes to Hexa Dragmar (the last arena,
then marked as a ranked run), and she falls:

  * with Solmar locked, the results come at once, as always;
  * unlocked, a page says NEXT ? ? ?, and the rush is already stored as cleared:
    10 fights, one try and one clear more;
  * B there stops: the results, without his line, and the record as it was;
  * START or A: his arena with the rush's own hero, five hearts each, his acts short
    (DUEL_RUSH_HITS); the paused adventure is not touched;
      - he wins: the results show his line as FELL, the record keeps the ten
        and counts no second try;
      - he falls: 11 fights, which ranks above 10 even over a faster old ten;
        the time holds his fight; still one try and one clear; his line shows
        his time, and Records say SOLMAR TOO;
  * an old record (written before #1915) reads and ranks as before.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_solmar_rush.py
"""
import sys

import duel_harness as d
import quintra_rush_page as page
from test_boss_rush import (BOSS, HEXA_ON, PL, PL_HP, ROOM, TITLE, Emu, kill_boss, sym)
from test_solmar_duel import FALL, WALK, finish_act, num, until
from test_title_version import font_tiles

UNLOCK = sym("_solmar_session_unlock")
LIVE = 0xA000
R_PAGE, R_K, R_SPLIT, R_FIRST, R_SOLMAR = 0, 1, 11, 39, 46
HEXA_SPLIT, SOLMAR_SPLIT, R_FIGHT_START = 29, 47, 9
PAGE_RESULTS, PAGE_SOLMAR = 2, 3
fails, report = [], []


def ok(cond, what):
    if not cond:
        fails.append(what)


def live(e, at):
    return e.m[3, LIVE + at]


def plant_record(e, k, time, tries, clears):
    """An old record, as a cart before #1915 wrote it."""
    b = [ord("R"), ord("B"), k, 0, time & 255, time >> 8, 1, 2, 3, 4,
         tries & 255, tries >> 8, clears & 255, clears >> 8]
    for i, v in enumerate(b + [(0x5A + sum(b)) & 255]):
        e.m[3, 0xA100 + i] = v


def row_text(e, y, text):
    want, row = font_tiles(text), e.row(y)
    return any(row[i:i + len(want)] == want for i in range(21 - len(want)))


def to_hexa(unlocked, old=None):
    """The rush at Hexa, ranked, and her fall: the emulator on the next page."""
    e = Emu()
    assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
    e.m[UNLOCK] = 1 if unlocked else 0
    if old:
        plant_record(e, *old)
    e.tick(20)
    e.tap("b")
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(25)
    page.to_row(e.pb, page.OPT_BOSS)
    e.tap("left")                                    # the last arena: Hexa
    e.tick(18)
    e.tap("a")
    assert e.until(lambda: e.scr() == ROOM and e.m[HEXA_ON], 1200) >= 0
    e.m[3, LIVE + R_FIRST] = 0                       # a ranked run from here,
    for i in range(R_SPLIT, R_SPLIT + 18):           # with no time before Hexa
        e.m[3, LIVE + i] = 0
    e.tick(35)
    kill_boss(e)
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(40)
    return e


def locked():
    e = to_hexa(False)
    ok(live(e, R_PAGE) == PAGE_RESULTS, f"locked: page {live(e, R_PAGE)}, not the results")
    ok(not row_text(e, 7, "NEXT  ? ? ?"), "locked: NEXT ? ? ? shown")
    rec = e.rec()
    ok(rec and rec["k"] == 10 and rec["tries"] == 1 and rec["clears"] == 1, f"locked: record {rec}")
    e.pb.stop(save=False)


def stop_there():
    e = to_hexa(True)
    ok(live(e, R_PAGE) == PAGE_SOLMAR, f"after Hexa: page {live(e, R_PAGE)}")
    ok(row_text(e, 7, "NEXT  ? ? ?"), f"no NEXT ? ? ?: {e.row(7)}")
    shown = [i for i in range(40) if 0 < e.m[0xFE00 + i * 4] < 160 and 0 < e.m[0xFE01 + i * 4] < 168]
    ok(not shown, f"sprites over the NEXT page: {shown}")
    before = e.rec()
    ok(before and before["k"] == 10 and before["tries"] == 1 and before["clears"] == 1,
       f"not stored as cleared before he comes: {before}")
    e.tap("b")
    e.tick(40)
    ok(live(e, R_PAGE) == PAGE_RESULTS and e.scr() == BOSS, f"B: page {live(e, R_PAGE)}")
    ok(not row_text(e, 12, "SOLMAR"), "B: his line on the results")
    ok(e.rec() == before, f"B changed the record: {e.rec()}")
    e.tap("start")
    ok(e.until(lambda: e.scr() == TITLE, 400) >= 0, "results START: no title")
    e.pb.stop(save=False)


def against_him(wins, old=None):
    e = to_hexa(True, old)
    m = e.m
    save = e.sram_bytes(0, 64)
    stored = e.rec()
    e.tap("a" if wins else "start")            # either goes in
    ok(e.until(lambda: e.scr() == ROOM and m[d.D["on"]], 600) >= 0, "START: no arena")
    until(e.pb, WALK, 400)
    ok(m[PL + 1] == 10 and m[PL + PL_HP] == 10, f"his greeting: the hero has {m[PL + PL_HP]} of {m[PL + 1]}")
    ok(m[d.D["hits"]] == num("DUEL_RUSH_HITS"), f"his act has {m[d.D['hits']]} hits")
    if wins:
        m[PL + PL_HP] = 0
    else:
        for _ in range(3):
            finish_act(e.pb)
            until(e.pb, WALK, 300) if m[d.D["state"]] != FALL else None
        ok(m[d.D["state"]] == FALL, f"he does not fall: state {m[d.D['state']]}")
    ok(e.until(lambda: e.scr() == BOSS, 900) >= 0, "no results after him")
    e.tick(40)
    rec = e.rec()
    ok(live(e, R_PAGE) == PAGE_RESULTS, f"page {live(e, R_PAGE)}")
    ok(row_text(e, 12, "SOLMAR"), f"no SOLMAR line: {e.row(12)}")
    ok(not m[d.D["on"]], "the duel is still on")
    ok(e.sram_bytes(0, 64) == save, "the paused adventure changed")
    if wins:
        ok(row_text(e, 12, "FELL"), "his win: no FELL")
        ok(live(e, R_SOLMAR) == 1, f"his win: solmar {live(e, R_SOLMAR)}")
        ok(rec == stored, f"his win changed the record: {stored} -> {rec}")
        if old:                                   # a tie on ten keeps the old best
            ok(rec["seed"] == 0x04030201, f"the old best was replaced: {rec}")
    else:
        ok(live(e, R_SOLMAR) == 2 and live(e, R_K) == 11, f"his fall: {live(e, R_SOLMAR)}, k {live(e, R_K)}")
        ok(rec["k"] == 11, f"11 fights did not rank: {rec}")
        ok(rec["tries"] == stored["tries"] and rec["clears"] == stored["clears"], f"a second try counted: {stored} -> {rec}")
        fell = e.m[sym("_duel_fell_at")] | e.m[sym("_duel_fell_at") + 1] << 8
        start = live(e, R_FIGHT_START) | live(e, R_FIGHT_START + 1) << 8
        mine = live(e, SOLMAR_SPLIT) | live(e, SOLMAR_SPLIT + 1) << 8
        ok(mine == fell - start, f"his split {mine} does not stop at his fall ({fell} - {start})")
        two = (live(e, HEXA_SPLIT) | live(e, HEXA_SPLIT + 1) << 8) + (live(e, SOLMAR_SPLIT) | live(e, SOLMAR_SPLIT + 1) << 8)
        ok(rec["time"] == two and live(e, SOLMAR_SPLIT) > 0, f"the time is not Hexa's and his: {rec['time']} vs {two}")
        e.tap("start")
        e.until(lambda: e.scr() == TITLE, 400)
        e.tick(40)
        e.tap("select")
        e.tick(60)
        e.tap("right")
        e.tick(60)
        ok(any(row_text(e, y, "SOLMAR TOO") for y in range(2, 6)), "Records: no SOLMAR TOO")
    report.append(f"{'he wins' if wins else 'he falls'}{', over an old record' if old else ''}: {rec}")
    e.pb.stop(save=False)


def main():
    locked()
    stop_there()
    against_him(True, old=(10, 0, 5, 3))     # an old, very fast ten stays the best
    against_him(False, old=(10, 0, 5, 3))    # eleven ranks above it
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[solmar-rush] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
