#!/usr/bin/env python3
"""The text screens draw punctuation (#280, #290).

GBDK's font_min maps only the space, digits and letters, so every other
character printed as a blank: "SEL+B" read "SEL B", "HP 14/14" read
"HP 14 14", and sentences lost their full stops. text_putc() now draws
nine marks from scratch BG tiles: + : = / - . ? ! >

  * Audit: every character in the strings the text screens print is either
    in the font or one of the nine marks. A new unmapped character fails.
  * Live: each mark the Pack, Waygear and Help pages use is drawn at its
    cell with the right glyph.
  * The scratch tiles are shop-offer HUD glyphs; back in the room they
    hold their HUD art again.
"""
import re
from pathlib import Path

from test_convergence_transform import addr, boot

ROOT = Path(__file__).resolve().parent.parent
SCREEN = addr("_loop_current_screen")
SCREEN_ROOM = 5
GLYPH_TILE = 40                   # TEXT_GLYPH_TILE = HUD_OFFER_HEAL
MARKS = "+:=/-.?!>"
ROWS = {
    "+": (0x00, 0x18, 0x18, 0x7E, 0x7E, 0x18, 0x18, 0x00),
    ":": (0x00, 0x18, 0x18, 0x00, 0x00, 0x18, 0x18, 0x00),
    "=": (0x00, 0x00, 0x7E, 0x00, 0x00, 0x7E, 0x00, 0x00),
    "/": (0x02, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x40, 0x00),
    "-": (0x00, 0x00, 0x00, 0x7E, 0x00, 0x00, 0x00, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x00),
    "?": (0x3C, 0x66, 0x06, 0x0C, 0x18, 0x00, 0x18, 0x00),
    "!": (0x18, 0x18, 0x18, 0x18, 0x18, 0x00, 0x18, 0x00),
    ">": (0x60, 0x30, 0x18, 0x0C, 0x18, 0x30, 0x60, 0x00),
}
# Files whose string literals reach the console font, and the characters
# in them that are not text: '^' starts a dialog colour code.
TEXT_FILES = ("class_select_rows.c", "class_select_page.c",
              "class_select_dress.c", "dialog.c", "gameover.c", "inventory.c",
              "inventory_aim.c", "inventory_waygear.c", "secret_merchant.c",
              "shop_copy.c", "title.c", "victory.c", "dungeon_law.c",
              "dungeon_tools.c", "inventory_slots.c")
NOT_TEXT = "^"
# SELECT presses from the first Pack page -> {mark: cells it must occupy}.
PAGES = {
    0: ("Pack", {":": [(6, 12)],
                 "/": [(12, 2), (5, 5), (15, 5), (16, 7), (16, 13)]}),
    2: ("Pack slots", {"/": [(8, 1)]}),
    3: ("Waygear", {"+": [(11, 7)], ":": [(6, 7)], "=": [(7, 5)],
                    ".": [(9, 17)]}),
    4: ("Status", {"=": [(12, 14), (12, 15)], "/": [(6, 14), (4, 15)],
                   # Row 17 "FARFOLD ------": no relics yet, one
                   # dash per stage relic (nine since #256 slice 3).
                   "-": [(9, 9), (9, 10), (9, 11), (15, 12)]
                        + [(c, 17) for c in range(9, 18)]}),
    5: ("Help", {"+": [(9, 3), (2, 9), (14, 14)], "=": [(13, 3)],
                 ":": [(7, 7), (9, 9), (8, 10), (5, 11), (8, 14)]}),
}


def glyph(mark):
    return bytes(b for row in ROWS[mark] for b in (row, row))


def tile_data(pb, tile):
    return bytes(pb.memory[0, 0x9000 + tile * 16 + i] for i in range(16))


def cells(pb, mark):
    tile = GLYPH_TILE + MARKS.index(mark)
    return [(x, y) for y in range(18) for x in range(20)
            if pb.memory[0, 0x9800 + y * 32 + x] == tile]


def audit():
    source = (ROOT / "src/render/text.c").read_text()
    table = source.split("static const char marks[TEXT_GLYPHS] = {", 1)[1]
    table = "".join(re.findall(r"'(.)'", table.split("};", 1)[0]))
    assert table == MARKS, f"text.c draws {table!r}, the test expects {MARKS!r}"
    unmapped = {}
    for name in TEXT_FILES:
        for line in (ROOT / "src/game" / name).read_text().splitlines():
            if line.lstrip().startswith("#include"):
                continue
            for text in re.findall(r'"((?:[^"\\]|\\.)*)"', line.split("//")[0]):
                for char in text:
                    if char.isalnum() or char in " " + MARKS + NOT_TEXT:
                        continue
                    unmapped.setdefault(char, f"{name}: {text!r}")
    assert not unmapped, (
        f"characters the text screens cannot draw (they print as blanks): "
        f"{unmapped}")


def main():
    audit()
    pb = boot(0)
    pb.tick(30)
    hud_art = [tile_data(pb, GLYPH_TILE + i) for i in range(len(MARKS))]

    pb.button("start")
    pb.tick(60)
    shown = 0
    for page in range(6):
        if page:
            pb.button("select")
            pb.tick(60)
        if page not in PAGES:
            continue
        name, want = PAGES[page]
        for mark, where in want.items():
            got = cells(pb, mark)
            assert got == where, (
                f"{name} page: '{mark}' at {got}, expected {where}")
            assert tile_data(pb, GLYPH_TILE + MARKS.index(mark)) == glyph(mark), (
                f"{name} page: the '{mark}' glyph is wrong")
            shown += len(where)

    pb.button("start")
    for _ in range(180):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
    assert pb.memory[SCREEN] == SCREEN_ROOM, "could not return to the room"
    pb.tick(60)
    now = [tile_data(pb, GLYPH_TILE + i) for i in range(len(MARKS))]
    assert now == hud_art, (
        "a punctuation scratch tile was not restored to its HUD glyph")
    pb.stop(save=False)
    print(f"[text-plus] PASS audit clean for {len(TEXT_FILES)} text files; "
          f"{shown} marks checked on the Pack, Waygear, Status and Help pages; "
          f"scratch tiles restored in play")


if __name__ == "__main__":
    main()
