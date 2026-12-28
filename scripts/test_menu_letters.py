#!/usr/bin/env python3
"""Every menu's words, read off the glass (#1900).

The other menu tests compare tile numbers. This one reads the art in VRAM
against its own copy of both alphabets (the font the pages print with, and the
letters play and the Compass share their tiles with), so a letter swapped in a
table, loaded late or drawn over by something else is caught too.

It opens the title, Records, the Boss Rush records, both help pages, the Rift
Index, Choose Your Vessel and the rush build page; then, in mid-fight in
a Colossus's arena, the Pack's six pages and the Compass, twice over. On every
page printed with the font each letter tile shown must hold that letter, and
the lines named here must read as written.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_menu_letters.py
"""
import sys

from test_boss_identity import PL, RS, enter_boss
from test_records_page import CASES, VEIL, rush, save, title
from test_title_stage_warp import (BOSS, CLASS_SELECT, CODE, SCREEN, TITLE, press, ticks,
                                   until)

ROOM, MAP, PACK = 5, 8, 9
FONT_KEYS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"      # console tiles 1..36
FONT = bytes.fromhex(
    "003c464a52623c000018280808083e00003c42023c407e00003c420c02423c0000081828487e0800007e407c02423c00"
    "003c407c42423c00007e020408101000003c423c42423c00003c42423e023c00003c42427e424200007c427c42427c00"
    "003c424040423c000078444242447800007e407c40407e00007e407c40404000003c42404e423c000042427e42424200"
    "003e080808083e000002020242423c0000444870484442000040404040407e000042665a42424200004262524a464200"
    "003c424242423c00007c42427c404000003c4242524a3c00007c42427c444200003c403c02423c0000fe101010101000"
    "0042424242423c00004242424224180000424242425a240000422418182442000082442810101000007e040810207e00")
# Letters in play and on the Compass.
PLAY_KEYS = "ABCDEFGHIKLMNOPRSTUVWXY"
PLAY = bytes.fromhex(
    "1824427e424242007c42427c42427c003c42404040423c0078444242424478007e40407c40407e007e40407c40404000"
    "3c42404e42423c004242427e424242007e18181818187e0042444870484442004040404040407e0042665a5a42424200"
    "4262524a464242003c42424242423c007c42427c404040007c42427c484442003c42403c02423c007e18181818181800"
    "4242424242423c004242424224241800424242425a66420042422418244242004242241818181800")
LETTER = {FONT[i * 8:i * 8 + 8]: c for i, c in enumerate(FONT_KEYS)}
IN_PLAY = {PLAY[i * 8:i * 8 + 8]: c for i, c in enumerate(PLAY_KEYS)}
BLANK = bytes(8)
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def read(m, table):
    """The 18 rows as the art spells them ('~': not a letter), and the font
    tiles that do not hold their own letter."""
    base = 0x9C00 if m[0xFF40] & 8 else 0x9800
    rows, wrong = [], set()
    for y in range(18):
        row = ""
        for x in range(20):
            a = base + ((y + (m[0xFF42] >> 3)) & 31) * 32 + ((x + (m[0xFF43] >> 3)) & 31)
            t, at = m[0, a], m[1, a]
            v = 0x9000 + (t - 256 if t > 127 else t) * 16
            art = bytes(m[at >> 3 & 1, v:v + 16])
            shape = bytes(p | q for p, q in zip(art[::2], art[1::2]))
            row += " " if shape == BLANK else table.get(shape, "~")
            if table is LETTER and 0 < t <= 36 and not at & 8 and row[-1] != FONT_KEYS[t - 1]:
                wrong.add(FONT_KEYS[t - 1])
        rows.append(row)
    return rows, wrong


def page(pb, name, screen, lines, table=LETTER):
    m = pb.memory
    for _ in range(180):
        if m[SCREEN] == screen and not m[VEIL]:
            break
        pb.tick()
    ticks(pb, 40)
    check(m[SCREEN] == screen and not m[VEIL], f"{name}: it is up")
    rows, wrong = read(m, table)
    if table is LETTER:
        check(not wrong, f"{name}: every font tile shown holds its letter {sorted(wrong) or ''}")
    for y, want in lines.items():
        got = " ".join(rows[y].replace("~", " ").split())
        check(got == want, f"{name}, row {y}: {want!r}" + ("" if got == want else f", reads {got!r}"))


def alive(pb):
    pb.memory[PL + 2] = pb.memory[PL + 1]
    pb.memory[PL + 15] = 120


def tap(pb, key):
    alive(pb)
    press(pb, key, 4)
    ticks(pb, 40)


def go(pb, key, screen):
    """Press until that screen opens: an arena still arriving takes no key."""
    for _ in range(10):
        tap(pb, key)
        if pb.memory[SCREEN] == screen:
            return


def pack(pb, where, stage, law):
    """The Pack's pages in turn, A pressed twice on B ITEMS' mode."""
    go(pb, "start", PACK)
    page(pb, f"{where}, Pack", PACK, {
        1: "WOLFKIN NORMAL", 2: f"{stage} {law}", 5: "HP 8 8 MP 4 4", 16: "SHARD WAKE", 17: "A USE HOLD A DROP"})
    tap(pb, "select")
    page(pb, f"{where}, B items", PACK, {
        2: "PICK YOUR B ITEM", 8: "MOONFIRE", 12: "MODE HOLD AIM", 13: "A SWITCHES MODE",
        14: "LEFT RIGHT TO PICK", 16: "SEL SLOTS B PLAY"})
    for mode in ("MODE CLASSIC", "MODE HOLD AIM"):
        tap(pb, "a")
        page(pb, f"{where}, A on B items", PACK, {12: mode})
    tap(pb, "select")
    page(pb, f"{where}, Pack slots", PACK, {
        8: "EMPTY", 9: "PICK UP TO FILL", 12: "EQUIPPED", 16: "SEL GEAR B PLAY"})
    tap(pb, "select")
    page(pb, f"{where}, Waygear", PACK, {16: "SEL STATUS B BACK", 17: "EXPLORE REMEMBER"})
    tap(pb, "select")
    page(pb, f"{where}, Status", PACK, {
        1: "CONDITION NORMAL", 3: "TIME PAUSED IN PACK", 8: "TEMP FX", 16: "SEL HELP B RETURN"})
    tap(pb, "select")
    page(pb, f"{where}, Combat", PACK, {
        1: "A PRIMARY WEAPON", 6: "MOONFIRE", 9: "A B OATH 2 MP", 10: "FULL MP CONVERGE",
        12: "NEXT A SPENDS WILL", 13: "EQUIPMENT", 14: "WEAPONS ORB A", 16: "SEL PACK B RETURN"})
    go(pb, "b", ROOM)


def compass(pb, where, stage):
    go(pb, "select", MAP)
    # The stage's digit is the HUD's own art, not a letter.
    page(pb, f"{where}, Compass", MAP, {0: f"{stage[0]} MAP", 16: "SHOP"}, IN_PLAY)
    go(pb, "b", ROOM)


def title_side():
    pb, _ = title(save(CASES["rich"][0], rush(4, 0x82, 777, 0x41F61829, 9, 1)), model=True)
    page(pb, "title", TITLE, {12: "PRESS START", 15: "B BOSS RUSH", 16: "SELECT RECORDS HELP"})
    press(pb, "select", 4)
    page(pb, "Records", TITLE, {11: "CAMPAIGN", 15: "KNOWLEDGE PERSISTS"})
    press(pb, "a", 4)
    page(pb, "help 1", TITLE, {
        3: "D PAD MOVE AIM", 5: "A PRIMARY MAX", 7: "B TAP SPELL 1 MP", 8: "B HOLD WARD 2 MP",
        10: "A B OATH USES MP", 11: "FULL MP CONVERGENCE", 13: "2X D PAD DASH",
        15: "START PACK SEL MAP"})
    press(pb, "a", 4)
    page(pb, "help 2", TITLE, {11: "MAP A ASK YOUR ECHO", 13: "PACK GEAR STATUS"})
    press(pb, "b", 4)
    ticks(pb, 120)
    press(pb, "select", 4)
    ticks(pb, 60)
    press(pb, "right", 4)
    page(pb, "Boss Rush records", TITLE, {1: "BEST RUN", 9: "SEED 41F61829"})
    press(pb, "a", 4)
    until(pb, BOSS, 120)
    page(pb, "rush build", BOSS, {})
    rows, _ = read(pb.memory, LETTER)
    text = " ".join(" ".join(rows).replace("~", " ").split())
    for word in ("HP", "OPTIONS", "MODE NORMAL"):
        check(word in text, f"rush build: {word!r}")
    # A new deal runs the pickup code with the page up: its HUD digits and notices
    # wrote over 0, 1, P and Q (#1900). test_menu_letters_mgba.sh does it after
    # every fight, on an emulator as strict as a console.
    for n, key in enumerate(("select", "right", "select", "right", "select", "down", "right")):
        press(pb, key, 4)
        ticks(pb, 20)
        page(pb, f"rush build, {key} {n + 1}", BOSS, {})
        rows, _ = read(pb.memory, LETTER)
        check("OPTIONS" in " ".join(rows), f"rush build, {key} {n + 1}: 'OPTIONS'")
    press(pb, "b", 4)                       # undoes the options, then leaves
    ticks(pb, 40)
    press(pb, "b", 4)
    ticks(pb, 160)
    for key in CODE:
        press(pb, key)
    page(pb, "Rift Index", TITLE, {})
    column = "".join(row[18] for row in read(pb.memory, LETTER)[0])
    check("RIFT PATH" in column, f"Rift Index: RIFT PATH down the side ({column!r})")
    press(pb, "b", 4)
    ticks(pb, 120)
    press(pb, "start", 4)
    stats = {4: "HP", 5: "MP", 6: "AT", 7: "DF", 8: "SP"}
    for hero in ("WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE"):
        page(pb, f"Vessel, {hero}", CLASS_SELECT, {})
        rows, _ = read(pb.memory, LETTER)
        check(all(stats[y] in rows[y][13:] for y in stats), f"Vessel, {hero}: HP MP AT DF SP")
        check(any(hero in row for row in rows), f"Vessel, {hero}: named")
        press(pb, "down", 4)
    pb.stop(save=False)


def in_a_run():
    pb, _ = enter_boss(1, keep_open=True)
    law = pb.memory[RS + 36]                    # run_state.dungeon_law
    law = ("PRISM", "THORN", "STONE")[law & 3] + (" WANE" if law & 0x80 else " WAX")
    for where in ("mid-fight", "again after the Compass"):
        pack(pb, where, "S2", law)
        compass(pb, where, "S2")
    pb.stop(save=False)


def main():
    title_side()
    in_a_run()
    print(f"[menu-letters] FAIL {len(FAILS)}" if FAILS else
          "[menu-letters] PASS every menu's letters and lines read right off the glass")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
