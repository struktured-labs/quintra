#!/usr/bin/env python3
"""Solmar, the sixth hero (#1302), on the real ROM.

Class select, fresh save (he is locked):
- His row (row 2) is empty, and UP from Wolfkin wraps to Vespine as before.
- Holding SELECT and pressing Up Up Down Down Left Right Left Right B A
  reveals him: the unlock sound plays, the cursor lands on him, his name
  is drawn, his Spark A idle is the preview, and the code's keys never
  move the cursor, start a run, leave the screen or leave Easy toggled.
- A wrong key resets the code.
- He takes any hero's attack and any hero's magic: A, LEFT/RIGHT, A,
  LEFT/RIGHT, A starts the run with the picks.

In the run (Wolfkin's attack, Picsean's magic):
- The player is class 0 with Solmar's byte 0x83 and his balanced stats.
- His seven poses sit in Wolfkin's slot of every hero band, his colours
  are on OBJ 1, and facing east he draws his own side view, unflipped.
- He is immune to Stun (STOP), not to Wolfkin's Blind, and a B tap casts
  Picsean's spell (Blizzard).
- The suspend save carries his byte and loads it back.

A save with a Normal win for each of the five heroes shows him without the
code; four Normal wins and one Easy win do not.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with "pyboy==2.7.0" \\
        python scripts/test_solmar.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import test_hero_win_crowns as hw
from quintra_vram import vram
from test_enemy_shot_shapes import Caller

ROOT = Path(__file__).resolve().parent.parent
ART = json.loads((ROOT / "assets/solmar/spark_a_frames.json").read_text())["frames"]
addr, press, wait_screen, tile_row = hw.addr, hw.press, hw.wait_screen, hw.tile_row
SCREEN, PL = hw.SCREEN, hw.PL
SCREEN_TITLE, SCREEN_CLASS_SELECT, SCREEN_ROOM = 1, 2, 5
CURSOR = addr("_class_select_cursor")
EASY = addr("_class_select_easy_mode")
UNLOCK = addr("_solmar_session_unlock")
FOCUS = addr("_solmar_focus")
LAST_SPELL = addr("_magic_last_spell")
OBJ_PAL = addr("_obj_pal_cache")
STATUS_RESIST = addr("_status_resist_adjust")
SFX_REWARD = addr("_sfx_play_reward")
PL_SOLMAR = 52            # player_state_t's last byte
QSTATUS_STOP, QSTATUS_BLIND = 4, 5
SFX_REWARD_UNLOCK = 5
SOLMAR_PREVIEW_TILE = 24
# With Wolfkin's attack: his SP 5 plus Wolfkin's +1 speed trait. HP follows
# run_init's rules.
SOLMAR_STATS = {"mp_max": 6, "atk": 2, "def": 1, "spd": 6}
# OBJ bands (tiles.h) and Solmar's pose in each, at Wolfkin's slot 0.
BANDS = {"idle": 0, "walk_a": 82, "walk_b": 160, "hurt": 180, "ascended": 102,
         "ascended_step": 232}
CODE = ["up", "up", "down", "down", "left", "right", "left", "right", "b", "a"]
FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        FAILS.append(what)


def letters(word: str) -> list[int]:
    return [11 + ord(c) - ord("A") for c in word]


def obj_tiles(pb, tile: int, n: int) -> bytes:
    return bytes(vram(pb, 0, 0x8000 + tile * 16, 0x8000 + (tile + n) * 16))


def art(pose: str) -> bytes:
    return bytes(int(b, 16) for b in ART[pose]["c_bytes"])


def solmar_colours() -> list[int]:
    h = (ROOT / "src/render/solmar_art.h").read_text()
    vals = re.findall(r"BGR555\(\s*(\d+),\s*(\d+),\s*(\d+)\)", h.split("SOLMAR_OBJ_PALETTE", 1)[1])
    return [int(r) | (int(g) << 5) | (int(b) << 10) for r, g, b in vals[:4]]


def hold_select_code(pb, keys) -> None:
    pb.button_press("select")
    pb.tick(6)
    for k in keys:
        press(pb, k, held=3, released=5)
    pb.button_release("select")
    pb.tick(6)


def locked_and_code() -> None:
    print("[solmar] class select: locked, then the code")
    pb = hw.boot()
    sounds: list[int] = []
    # A banked call's u8 argument sits above the trampoline's frame: SP+6.
    pb.hook_register((SFX_REWARD >> 16) & 0xFF, SFX_REWARD & 0xFFFF,
                     lambda _c: sounds.append(pb.memory[pb.register_file.SP + 6]), None)
    try:
        hw.to_class_select(pb)
        check(tile_row(pb, 2)[4:10] != letters("SOLMAR"), "locked: no SOLMAR row")
        press(pb, "up")
        pb.tick(8)
        check(pb.memory[CURSOR] == 4, f"locked: UP from Wolfkin wraps to Vespine ({pb.memory[CURSOR]})")
        press(pb, "down")
        pb.tick(8)
        # A wrong key resets the code: the last eight keys alone are not it.
        hold_select_code(pb, ["up", "up", "down", "right"] + CODE[2:])
        check(pb.memory[UNLOCK] == 0, "a wrong key resets the code")
        check(pb.memory[EASY] == 0, f"the code's keys put Easy back ({pb.memory[EASY]})")
        check(pb.memory[CURSOR] == 0 and pb.memory[SCREEN] == SCREEN_CLASS_SELECT,
              "the code's keys neither move the cursor nor leave the screen")
        sounds.clear()
        hold_select_code(pb, CODE)
        pb.tick(10)
        check(pb.memory[UNLOCK] == 1, "the code unlocks him")
        check(SFX_REWARD_UNLOCK in sounds, f"the unlock sound plays ({sounds})")
        check(pb.memory[SCREEN] == SCREEN_CLASS_SELECT, "still on class select (B, A swallowed)")
        check(pb.memory[EASY] == 0, "Easy is untouched by the code")
        check(pb.memory[CURSOR] == 5, f"the cursor is on him ({pb.memory[CURSOR]})")
        pb.tick(60)
        check(tile_row(pb, 2)[4:10] == letters("SOLMAR"), "his name on row 2")
        oam0 = pb.memory[0xFE02]
        check(oam0 == SOLMAR_PREVIEW_TILE and obj_tiles(pb, SOLMAR_PREVIEW_TILE, 4) == art("idle"),
              f"the preview is his Spark A idle (OAM tile {oam0})")
        check(tile_row(pb, 13)[:11] == letters("IMMUNE") + [0] + letters("STUN"),
              "his immunity row reads IMMUNE STUN")
        # His stat row is coloured from Wolfkin's (class_select_crowns.c), so
        # each stat must have as many digits as Wolfkin's.
        hdr = (ROOT / "src/game/solmar.h").read_text()
        mine = [int(re.search(rf"#define SOLMAR_{k}\s+(\d+)u", hdr).group(1))
                for k in ("HP", "MP", "ATK", "DEF", "SPD")]
        check([len(str(v)) for v in mine] == [1, 1, 1, 1, 1],
              f"his stats {mine} have Wolfkin's digit counts (8/4/2/1/5)")
        # Wrap: DOWN from him goes to Wolfkin, UP from Wolfkin back to him.
        press(pb, "down"); pb.tick(8)
        check(pb.memory[CURSOR] == 0, "DOWN from him goes to Wolfkin")
        press(pb, "up"); pb.tick(8)
        check(pb.memory[CURSOR] == 5, "UP from Wolfkin goes to him")
        # Kit: A, (attack) Wolfkin stays, A, (magic) RIGHT x3 = Picsean, A.
        press(pb, "a"); pb.tick(8)
        check(pb.memory[FOCUS] == 1, "A on him picks his attack")
        press(pb, "right"); pb.tick(6); press(pb, "left"); pb.tick(6)
        # SELECT on the kit rows toggles Easy as a choice; a SELECT hold for
        # the code still puts it back.
        press(pb, "select"); pb.tick(8)
        check(pb.memory[EASY] == 1 and pb.memory[FOCUS] == 1,
              f"SELECT on his kit rows toggles Easy ({pb.memory[EASY]})")
        hold_select_code(pb, ["left"])
        check(pb.memory[EASY] == 1, f"a SELECT+LEFT hold leaves that choice ({pb.memory[EASY]})")
        press(pb, "select"); pb.tick(8)
        check(pb.memory[EASY] == 0, "SELECT again turns Easy off")
        press(pb, "a"); pb.tick(8)
        check(pb.memory[FOCUS] == 2, "A again picks his magic")
        for _ in range(3):
            press(pb, "right"); pb.tick(6)
        press(pb, "a")
        for _ in range(1200):
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
            pb.tick()
        check(pb.memory[SCREEN] == SCREEN_ROOM, "A starts his run")
        pb.tick(90)
        in_run(pb)
    finally:
        pb.stop(save=False)


def in_run(pb) -> None:
    print("[solmar] in the run: Wolfkin's attack, Picsean's magic")
    m = pb.memory
    check(m[PL] == 0 and m[PL + PL_SOLMAR] == 0x83,
          f"class 0 with Solmar's byte 0x83 ({m[PL]}, {m[PL + PL_SOLMAR]:#x})")
    got = {"mp_max": m[PL + 3], "atk": m[PL + 5], "def": m[PL + 6], "spd": m[PL + 7]}
    check(got == SOLMAR_STATS, f"his stats {got}")
    check(m[PL + 1] >= 8, f"HP max {m[PL + 1]}")
    for pose, band in BANDS.items():
        n = 2 if pose == "ascended_step" else 4
        check(obj_tiles(pb, band, n) == art(pose), f"his {pose} in Wolfkin's slot (OBJ {band})")
    pal = [m[OBJ_PAL + 8 + 2 * i] | (m[OBJ_PAL + 9 + 2 * i] << 8) for i in range(4)]
    check(pal[1:] == solmar_colours()[1:], f"his colours on OBJ 1 ({[hex(v) for v in pal]})")
    pb.button_press("right")
    pb.tick(20)
    pb.button_release("right")
    pb.tick(4)
    tile, attr = m[0xFE02], m[0xFE03]
    # His side view sits in Wolfkin's rank-1 slot, 1 (test_solmar_views.py).
    check(tile in (4, 86, 164) and not (attr & 0x20),
          f"facing east he draws his side view, unflipped (tile {tile}, attr {attr:#x})")
    caller = Caller(pb)
    r_stop = caller.call(STATUS_RESIST, (QSTATUS_STOP, 1), (40, 1))
    r_blind = caller.call(STATUS_RESIST, (QSTATUS_BLIND, 1), (40, 1))
    check(r_stop == 0xFF, f"immune to Stun (STOP): {r_stop}")
    check(r_blind != 0xFF, f"not Wolfkin's Blind immunity: {r_blind}")
    m[PL + 4] = m[PL + 3]          # full MP
    m[LAST_SPELL] = 0xFF
    press(pb, "b", held=2, released=10)
    check(m[LAST_SPELL] == 6, f"a B tap casts Picsean's Blizzard (spell {m[LAST_SPELL]})")
    # The suspend save (room entry) carries his byte; loading restores it.
    sram = addr("_sram_load_run")
    m[PL + PL_SOLMAR] = 0
    ok = caller.call(sram)
    check(ok == 1 and m[PL + PL_SOLMAR] == 0x83,
          f"the suspend save loads his byte back ({ok}, {m[PL + PL_SOLMAR]:#x})")


def unlock_by_wins() -> None:
    print("[solmar] the Normal-clear unlock")
    for tiers, want, what in (([2] * 5, True, "a Normal win with all five shows him"),
                              ([2, 2, 2, 2, 1], False, "an Easy win for one hero does not")):
        pb = hw.boot(hw.write_modern_meta(runs=5, wins=5, hero_wins=[1] * 5, hero_tiers=tiers))
        try:
            hw.to_class_select(pb)
            shown = tile_row(pb, 2)[4:10] == letters("SOLMAR")
            press(pb, "up"); pb.tick(8)
            check(shown == want and (pb.memory[CURSOR] == 5) == want,
                  f"{what} (row {shown}, cursor {pb.memory[CURSOR]}, code {pb.memory[UNLOCK]})")
        finally:
            pb.stop(save=False)


def main() -> int:
    locked_and_code()
    unlock_by_wins()
    if FAILS:
        print(f"[solmar] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        return 1
    print("[solmar] PASS the code reveals him, his kit picks start his run, he looks, "
          "resists and casts as Solmar, saves, and a five-hero Normal clear unlocks him")
    return 0


if __name__ == "__main__":
    sys.exit(main())
