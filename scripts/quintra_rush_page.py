"""Drive the Boss Rush build screen's option rows (#1727) in PyBoy.

UP / DOWN move the cursor, LEFT / RIGHT change the lit row, SELECT rerolls,
B puts back what the rush was dealt, or with nothing changed leaves for the
title (#1749). The live block is cart SRAM bank 3
(rush_sav_t in src/game/boss_rush.c).
"""
from __future__ import annotations

OPT_HERO, OPT_BOSS, OPT_MODE = 0, 1, 2
SRAM = 0xA000
R_CURSOR, R_PICKED, R_SEED = 2, 5, 35
R_FIRST, R_HERO, R_DEALT, R_HEROES, R_ROLLS = 39, 40, 41, 42, 43
HERO_SOLMAR = 5
SETTLE = 14          # a redeal parks the sprites and redraws in a few frames


def rush(mem, at: int) -> int:
    """One byte of the live rush, through PyBoy's banked view (#550)."""
    return mem[3, SRAM + at]


def tap(pb, button: str, settle: int = SETTLE) -> None:
    pb.button_press(button)
    pb.tick(3)
    pb.button_release(button)
    pb.tick(settle)


def to_row(pb, row: int) -> None:
    for _ in range(4):
        if rush(pb.memory, R_CURSOR) == row:
            return
        tap(pb, "down")
    raise AssertionError(f"option row {row} never lit")


def pick_hero(pb, hero: int) -> None:
    """The HERO row to `hero` (0..4, or HERO_SOLMAR once unlocked). Locks and
    tags it, the dealt hero too; the row starts on RANDOM (#1734)."""
    to_row(pb, OPT_HERO)
    for _ in range(8):
        if rush(pb.memory, R_PICKED) and rush(pb.memory, R_HERO) == hero:
            return
        tap(pb, "right")
    raise AssertionError(f"the HERO row never offered {hero}")


def random_hero(pb) -> None:
    """The HERO row back to RANDOM."""
    to_row(pb, OPT_HERO)
    for _ in range(8):
        if not rush(pb.memory, R_PICKED):
            return
        tap(pb, "left")
    raise AssertionError("the HERO row never came back to RANDOM")


def toggle_mode(pb) -> None:
    to_row(pb, OPT_MODE)
    tap(pb, "right")
