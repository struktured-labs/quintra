#!/usr/bin/env python3
"""Solmar's crown and his name on the Pack and Boss Rush pages (#1302 follow-ups).

Crown (SRAM bank 1, its own block after the five heroes':
[23] 'S' | [24] ver 1 | [25] wins | [26] tier | [27] sum([23..26])):
- an Easy win as Solmar records wins 1 / tier 1, and a later Normal win
  raises it to wins 2 / tier 2. The heroes' block (bytes 0..22) is
  byte-identical before and after both wins: his crown is not his attack
  hero's;
- a hero's win leaves his block alone;
- a cart from before this change (no block), or one with a bad block sum,
  reads as no Solmar crown and keeps every hero's crown. His next win writes
  a fresh block;
- class select shows his count on row 2 (gold for Easy, royal for Normal,
  as the heroes' rows), and his preview wears the matching head crown.

Names, in a run as Solmar (Wolfkin's attack, Picsean's magic):
- the Pack header and the Waygear page read SOLMAR, not WOLFKIN;
- CONTINUE from his 53-byte suspend record resumes him, Pack still SOLMAR.
  (A 52-byte pre-Solmar record still resumes as its hero:
  test_sram_compat.py.)

Boss Rush, Solmar taken through the reveal page's PICK:
- the reveal and the results read SOLMAR;
- the best-rush record keeps him as hero 5, and Records > RUSH reads
  HERO, SOLMAR.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with "pyboy==2.7.0" \\
        python scripts/test_solmar_crown.py
"""
from __future__ import annotations

import io
import sys

import quintra_rush_page as page
import test_hero_win_crowns as hw
import test_solmar as ts
from quintra_sram import META_BANK, SUSPEND_BANK, sram_battery, sram_read
from test_enemy_shot_shapes import Caller

addr, press, tile_row, attr_row = hw.addr, hw.press, hw.tile_row, hw.attr_row
check, letters, FAILS = ts.check, ts.letters, ts.FAILS
SCREEN, PL, RS = hw.SCREEN, hw.PL, hw.RS
SCREEN_TITLE, SCREEN_CLASS_SELECT, SCREEN_ROOM, SCREEN_BOSS = 1, 2, 5, 7
CURSOR = addr("_class_select_cursor")
RUSH_STATE = addr("_rush_state")
IS_BOSS = addr("_procgen_current_room_is_boss")
WAYGEAR_ENTER = addr("_inventory_waygear_enter")
RS_COMPANION = 51            # run_state.companion_cooldown; bit 7: the Road Echo is found
PL_SOLMAR = ts.PL_SOLMAR
SOL = 23                       # the block's first byte in bank 1
SOLMAR_ROW = 2


def meta(pb) -> bytes:
    return sram_read(pb, META_BANK, 0xA000, 28)


def block(pb):
    """(wins, tier) from Solmar's block, or None when it is absent/bad."""
    b = meta(pb)[SOL:SOL + 5]
    if b[0] != ord("S") or b[1] != 1 or b[4] != sum(b[:4]) & 0xFF:
        return None
    return b[2], b[3]


def with_block(image: bytearray, wins: int, tier: int, good: bool = True) -> bytearray:
    b = 0x2000 + SOL
    image[b:b + 4] = bytes((ord("S"), 1, wins, tier))
    image[b + 4] = (sum(image[b:b + 4]) + (0 if good else 1)) & 0xFF
    return image


def code_to_solmar(pb) -> None:
    """At class select: the code, then A (attack: Wolfkin), A (magic: RIGHT x3
    = Picsean). Leaves the third A (start) to the caller."""
    ts.hold_select_code(pb, ts.CODE)
    pb.tick(30)
    press(pb, "a"); pb.tick(8)
    press(pb, "a"); pb.tick(8)
    for _ in range(3):
        press(pb, "right"); pb.tick(6)


def solmar_run(image: bytes | bytearray):
    pb = hw.boot(image)
    hw.to_class_select(pb)
    code_to_solmar(pb)
    press(pb, "a")
    for _ in range(1200):
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
        pb.tick()
    check(pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[PL + PL_SOLMAR] == 0x83,
          f"his run starts (screen {pb.memory[SCREEN]}, byte {pb.memory[PL + PL_SOLMAR]:#x})")
    pb.tick(60)
    return pb


def win_as_solmar(image, difficulty) -> bytearray:
    pb = solmar_run(image)
    try:
        before = meta(pb)[:SOL]
        hw.trigger_victory(pb, difficulty)
        pb.tick(30)
        check(meta(pb)[13:SOL] == before[13:SOL],
              "the five heroes' crown block is untouched by his win")
        return bytearray(sram_battery(pb))
    finally:
        pb.stop(save=False)


def class_select_row(image, wins: int, tier: int, label: str) -> None:
    """His count on row 2 and his head crown, revealed by the code."""
    pb = hw.boot(image)
    try:
        hw.to_class_select(pb)
        ts.hold_select_code(pb, ts.CODE)
        pb.tick(90)
        check(pb.memory[CURSOR] == 5, f"{label}: cursor on him")
        row, attrs = tile_row(pb, SOLMAR_ROW), attr_row(pb, SOLMAR_ROW)
        if wins:
            col = hw.count_col(wins)
            base = row[col] - int(str(wins)[0])
            got = "".join(str(row[col + i] - base) for i in range(len(str(wins))))
            pal = hw.CS_PAL_ROYAL if tier >= 2 else hw.CS_PAL_GOLD
            check(got == str(wins) and all((attrs[col + i] & 7) == pal
                                           for i in range(len(str(wins)))),
                  f"{label}: his row counts {got!r} in palette "
                  f"{[a & 7 for a in attrs[col:12]]} (want {wins}, {pal})")
            y, x, tile, prop = hw.oam(pb, hw.SPR_CROWN_OBJ)
            py, px, _, _ = hw.oam(pb, 0)
            want = hw.SPR_CROWN_NORMAL if tier >= 2 else hw.SPR_CROWN_EASY
            opal = hw.CS_PAL_OBJ_ROYAL if tier >= 2 else hw.CS_PAL_OBJ_GOLD
            check(tile == want and (prop & 7) == opal and x == px + 4 and y == py - 4,
                  f"{label}: his preview wears the tier-{tier} crown "
                  f"(tile {tile}, pal {prop & 7}, at {x},{y} for preview {px},{py})")
        else:
            check(row[9:12] == [0] * 3 and not any((a & 7) in (hw.CS_PAL_ROYAL, hw.CS_PAL_GOLD)
                                                     for a in attrs[9:12]),
                  f"{label}: no count on his row ({row[9:12]}, {attrs})")
            y, x, _, _ = hw.oam(pb, hw.SPR_CROWN_OBJ)
            check(y == 0 or x == 0, f"{label}: no head crown ({x},{y})")
    finally:
        pb.stop(save=False)


def crown() -> None:
    print("[solmar-crown] his crown slot")
    heroes = hw.write_modern_meta(runs=4, wins=3, hero_wins=[2, 0, 1, 0, 0],
                                  hero_tiers=[2, 0, 1, 0, 0])
    heroes_bytes = bytes(heroes[0x2000:0x2000 + SOL])
    # A cart from before this change: no block. He reads as uncrowned.
    class_select_row(heroes, 0, 0, "no block")
    img = win_as_solmar(heroes, hw.DIFFICULTY_EASY)
    pb = hw.boot(img)
    check(block(pb) == (1, 1), f"an Easy win as Solmar: wins 1, tier 1 ({block(pb)})")
    pb.stop(save=False)
    class_select_row(img, 1, 1, "after an Easy win")
    img = win_as_solmar(img, hw.DIFFICULTY_NORMAL)
    pb = hw.boot(img)
    check(block(pb) == (2, 2), f"then a Normal win: wins 2, tier 2 ({block(pb)})")
    hero_part = meta(pb)[13:SOL]
    pb.stop(save=False)
    check(hero_part == heroes_bytes[13:SOL],
          "the heroes' crowns are as they were (his wins are not Wolfkin's)")
    class_select_row(img, 2, 2, "after a Normal win")
    # A hero's win leaves his block alone.
    pb = hw.boot(img)
    try:
        hw.to_room(pb, hero=1)
        hw.trigger_victory(pb, hw.DIFFICULTY_NORMAL)
        pb.tick(30)
        check(block(pb) == (2, 2), f"Sauran's win leaves his block ({block(pb)})")
        check(meta(pb)[15 + 1] == 1, f"and is Sauran's ({meta(pb)[16]})")
    finally:
        pb.stop(save=False)
    # A bad block sum is no crown, not corruption: the heroes keep theirs,
    # and his next win writes a fresh block.
    bad = with_block(bytearray(heroes), 9, 2, good=False)
    class_select_row(bad, 0, 0, "bad block sum")
    img = win_as_solmar(bad, hw.DIFFICULTY_NORMAL)
    pb = hw.boot(img)
    check(block(pb) == (1, 2), f"a win over a bad block starts fresh ({block(pb)})")
    check(meta(pb)[13:SOL] == heroes_bytes[13:SOL], "the heroes' block survives it")
    pb.stop(save=False)


def names_and_continue() -> None:
    print("[solmar-crown] his name in the Pack, and CONTINUE")
    pb = solmar_run(hw.write_modern_meta())
    try:
        press(pb, "start")
        pb.tick(60)
        check(tile_row(pb, 1)[4:10] == letters("SOLMAR"),
              f"the Pack header reads SOLMAR ({tile_row(pb, 1)[4:11]})")
        caller = Caller(pb)
        caller.call(WAYGEAR_ENTER)
        pb.tick(10)
        check(tile_row(pb, 1)[1:7] == letters("SOLMAR"),
              f"the Waygear page reads SOLMAR ({tile_row(pb, 1)[1:8]})")
        check(sram_read(pb, SUSPEND_BANK, 0xA004)[0] == 53,
              "his suspend record is 53 bytes")
        battery = sram_battery(pb)
    finally:
        pb.stop(save=False)
    pb = hw.boot(battery)
    try:
        hw.skip_to_title(pb)
        press(pb, "a")
        for _ in range(600):
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
            pb.tick()
        check(pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[PL + PL_SOLMAR] == 0x83,
              f"CONTINUE resumes him (screen {pb.memory[SCREEN]}, "
              f"byte {pb.memory[PL + PL_SOLMAR]:#x})")
        pb.tick(60)
        press(pb, "start")
        pb.tick(60)
        check(tile_row(pb, 1)[4:10] == letters("SOLMAR"),
              "after CONTINUE the Pack still reads SOLMAR")
    finally:
        pb.stop(save=False)


def rush() -> None:
    print("[solmar-crown] Boss Rush as Solmar")
    pb = hw.boot()
    try:
        # Locked, the build screen's HERO row offers five (#1727).
        hw.skip_to_title(pb)
        press(pb, "b")
        hw.wait_screen(pb, SCREEN_BOSS, 600)
        pb.tick(20)
        check(page.rush(pb.memory, page.R_HEROES) == 5, "locked: five heroes on the HERO row")
    finally:
        pb.stop(save=False)
    pb = hw.boot()
    try:
        # The code on class select unlocks him for the session.
        hw.to_class_select(pb)
        ts.hold_select_code(pb, ts.CODE)
        pb.tick(30)
        press(pb, "b")
        hw.wait_screen(pb, SCREEN_TITLE, 300)
        pb.tick(30)
        press(pb, "b")
        hw.wait_screen(pb, SCREEN_BOSS, 600)
        pb.tick(20)
        check(page.rush(pb.memory, page.R_HEROES) == 6, "unlocked: he joins the HERO row")
        page.tap(pb, "left")
        check(page.rush(pb.memory, page.R_HERO) == page.HERO_SOLMAR,
              "LEFT from RANDOM lands on him, the last hero on the row")
        page.tap(pb, "select")
        check(pb.memory[PL + PL_SOLMAR] & 0x80 and page.rush(pb.memory, page.R_PICKED),
              "a reroll keeps him: locked and PICKED")
        page.tap(pb, "right")
        check(not pb.memory[PL + PL_SOLMAR] and not page.rush(pb.memory, page.R_PICKED),
              "RIGHT is RANDOM again: one of the five, untagged")
        page.pick_hero(pb, page.HERO_SOLMAR)
        seed = int.from_bytes(sram_read(pb, 3, 0xA000 + page.R_SEED, 4), "little")
        atk, mag = (seed >> 24) % 5, (seed >> 16 & 0xFF) % 5
        check(pb.memory[RUSH_STATE] != 0 and pb.memory[PL + PL_SOLMAR] == 0x80 | mag
              and pb.memory[PL] == atk,
              f"he joins the rush with the seed's heroes, attack {atk} magic {mag}")
        check(tile_row(pb, 4)[2:8] == letters("SOLMAR"), "the build screen reads SOLMAR")
        press(pb, "a")
        for _ in range(900):
            if pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[IS_BOSS] == 1:
                break
            pb.tick()
        pb.tick(60)
        pb.memory[PL + 2] = 0
        for _ in range(900):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_BOSS:
                break
        pb.tick(30)
        check(pb.memory[SCREEN] == SCREEN_BOSS, "his death ends on the results page")
        check(tile_row(pb, 15)[1:7] == letters("SOLMAR"),
              f"the results read SOLMAR ({tile_row(pb, 15)[1:8]})")
        rec = sram_read(pb, 3, 0xA100, 4)
        check(rec[:2] == b"RB" and rec[3] & 7 == 5,
              f"the best-rush record keeps him as hero 5 ({rec})")
        # One seed in eight brings the Road Echo (#1925, seed_brings_echo): the
        # flag, the record's mark and the page must all say what the seed does.
        echo = (seed >> 13 & 63) < 8
        here = pb.memory[addr("_run_state") + RS_COMPANION] >> 7
        check(here == echo and bool(rec[3] & 0x10) == echo,
              f"seed {seed:08X}: Road Echo {echo}, in the rush {here}, marked {rec[3] >> 4 & 1}")
        press(pb, "start")
        hw.wait_screen(pb, SCREEN_TITLE, 300)
        pb.tick(20)
        press(pb, "select"); pb.tick(60)
        press(pb, "right"); pb.tick(20)
        who = letters("SOLMAR") + ([0] + letters("ECHO") if echo else [])
        check(tile_row(pb, 7)[1:19] == letters("HERO") + [0] * (14 - len(who)) + who,
              f"Records > RUSH reads HERO, SOLMAR{' ECHO' if echo else ''} flush right "
              f"({tile_row(pb, 7)[1:19]})")
    finally:
        pb.stop(save=False)


def main() -> int:
    crown()
    names_and_continue()
    rush()
    if FAILS:
        print(f"[solmar-crown] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        return 1
    print("[solmar-crown] PASS his own crown (Easy, Normal, old and bad blocks), "
          "his name on the Pack, Waygear, CONTINUE and Boss Rush pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
