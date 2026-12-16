#!/usr/bin/env python3
"""The rendered cartridge title and README expose the same release version."""

import re
from pathlib import Path

from pyboy import PyBoy
from quintra_vram import vram, vram_write

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
HEADER = ROOT / "src" / "game" / "version.h"
README = ROOT / "README.md"
CLASS_SELECT = (ROOT / "src" / "game" / "class_select.c").read_text()
# The ROLE/A/B/TRAIT tips moved to bank 43 with Solmar's rows (#1302).
CLASS_SELECT_ROWS = (ROOT / "src" / "game" / "class_select_rows.c").read_text()


def _text_marks():
    """Punctuation text_glyph draws itself (#294): mark -> BG tile."""
    source = (ROOT / "src" / "render" / "text.c").read_text()
    marks = re.search(r"marks\[TEXT_GLYPHS\] = \{([^}]*)\}", source)
    base = re.search(r"#define HUD_OFFER_HEAL\s+(\d+)",
                     (ROOT / "src" / "render" / "tiles.h").read_text())
    assert marks and base, "text.c / tiles.h glyph table moved"
    chars = re.findall(r"'(.)'", marks.group(1))
    return {char: int(base.group(1)) + i for i, char in enumerate(chars)}


TEXT_MARKS = _text_marks()


def font_tiles(text):
    """Encode text as the cartridge draws it: GBDK's compact font for
    uppercase and digits, text_glyph tiles for its punctuation marks, and
    the blank tile for anything else."""
    result = []
    for char in text:
        if "A" <= char <= "Z":
            result.append(11 + ord(char) - ord("A"))
        elif "0" <= char <= "9":
            result.append(1 + ord(char) - ord("0"))
        else:
            result.append(TEXT_MARKS.get(char, 0))
    return result


def main():
    match = re.search(r'#define QUINTRA_VERSION "([^"]+)"', HEADER.read_text())
    assert match, "missing QUINTRA_VERSION"
    version = match.group(1)
    assert len(version) <= 8, f"title version exceeds title-footer space: {version}"
    assert version in README.read_text(), "README latest version drifted from cartridge"

    pb = PyBoy(str(ROM), window="null", cgb=True)
    # Give the LCD several complete frames after title VRAM/font setup so the
    # captured evidence reflects the settled hardware image.
    for _ in range(240):
        pb.tick()

    # font_min maps digits 0..9 to tiles 1..10, text_glyph draws ".",
    # and lowercase 'v' to its compact-font V glyph at tile 32.
    expected = [32 if char == "v" else TEXT_MARKS[char] if char == "." else int(char) + 1
                for char in version]
    records_row = 0x9800 + 16 * 32
    title_row = 0x9800 + 17 * 32
    prompt = font_tiles("SELECT RECORDS+HELP")
    assert list(pb.memory[records_row + 1:records_row + 20]) == prompt, (
        "title SELECT prompt drifted"
    )
    assert pb.memory[records_row] == 0, "title records prompt lost its left gutter"
    rendered = list(pb.memory[title_row + 6:title_row + 6 + len(version)])
    assert rendered == expected, (
        f"rendered title version drifted: expected {expected}, got {rendered}"
    )
    assert all(pb.memory[title_row + col] == 0
               for col in (*range(6), *range(6 + len(version), 20))), \
        "title footer left stale version glyphs in its gutter"
    assert pb.memory[title_row + 19] == 0, "title footer touched scrolling corner"

    # Best score belongs to the SELECT → Records screen. The title used to
    # leave a bare number (for example "831") on row 15, which read as a
    # broken glyph in the lore tableau. Prove the live cartridge has no number
    # there rather than merely trusting the C source. The Boss Rush test build
    # labels the row "B  BOSS RUSH" (cols 4..15); everything else stays blank.
    title_score_row = 0x9800 + 15 * 32
    row15 = [pb.memory[title_score_row + col] for col in range(20)]
    rush_label = font_tiles("B  BOSS RUSH")
    assert row15 in ([0] * 20, [0] * 4 + rush_label + [0] * 4), \
        f"title row 15 holds more than the Boss Rush label: {row15}"

    # The lore is now a real procession: five existing champion metasprites
    # line up above the logo, each in either its idle or walk pose. Checking
    # OAM rather than a screenshot makes this a cartridge contract even when
    # a host's palette conversion differs.
    class_base, walk_base, stride = 0, 82, 4
    for champion in range(5):
        oam = 0xFE00 + champion * 4 * 4
        top_left = pb.memory[oam + 2]
        expected_idle = class_base + champion * stride
        expected_walk = walk_base + champion * stride
        assert top_left in (expected_idle, expected_walk), (
            f"title champion {champion} missing from spirit procession: tile={top_left}"
        )
        assert pb.memory[oam] >= 31 and pb.memory[oam + 1] >= 24, (
            f"title champion {champion} was parked instead of displayed"
        )

    # SELECT replaces the lore tableau with a full records page. No title
    # sprite may survive beneath those statistics; SELECT again must restore
    # the same five-spirit presentation before START reaches class select.
    pb.button("select")
    pb.tick(20)
    for sprite in range(20):
        oam = 0xFE00 + sprite * 4
        assert pb.memory[oam] == 0 and pb.memory[oam + 1] == 0, (
            f"title spirit OAM {sprite} leaked into records"
        )
    pb.button("select")
    pb.tick(20)
    assert pb.memory[0xFE00 + 2] in (class_base, walk_base), \
        "records exit did not restore the spirit procession"

    # Observe the long beat "FIVE SEAL THE RIFT", whose final T occupies
    # column 19, then prove its successor clears that exact edge. This is
    # intentionally event-based: menu round trips should not make a fixed
    # frame-count assertion accidentally sample the long beat itself.
    lore_edge = 0x9800 + 9 * 32 + 19
    for _ in range(2000):
        pb.tick()
        if pb.memory[lore_edge] != 0:
            break
    else:
        raise AssertionError("intro lore never rendered FIVE SEAL THE RIFT")
    for _ in range(400):
        pb.tick()
        if pb.memory[lore_edge] == 0:
            break
    else:
        raise AssertionError("intro lore left the trailing T from FIVE SEAL THE RIFT")
    assert pb.memory[0x9800 + 8 * 32 + 19] == 0, \
        "intro lore left a glyph at the upper right edge"
    screenshot = ROOT / "tmp" / "title-current-version.png"
    screenshot.parent.mkdir(exist_ok=True)
    pb.screen.image.save(screenshot)

    # The title owns OAM 0..19, whereas class select owns only 0..4. Leaving
    # the remaining procession sprites live would make ghost heroes appear on
    # the selection screen, so the real START transition must park them.
    pb.button("start")
    pb.tick(20)
    for sprite in range(5, 20):
        oam = 0xFE00 + sprite * 4
        assert pb.memory[oam] == 0 and pb.memory[oam + 1] == 0, (
            f"title spirit OAM {sprite} leaked into class select"
        )

    # The selector uses gold labels, a compact stat row, a blank separator
    # at row 13 and the vessel's vow on row 15 (lore A1, CHOOSE YOUR VESSEL).
    # Pin Wolfkin's complete initial page, including the two-space ROLE
    # alignment and the 20-column stat line.
    class_rows = {
        15: " FANG GUARDS FLAME",
        9: "ROLE  BLADE FIGHTER",
        10: "A STAB SLASH DASH",
        11: "B HOMING FIRE + WARD",
        12: "TRAIT FAST MOVEMENT",
        13: "IMMUNE BLIND",   # #1294 (was a blank separator)
        14: "HP8 MP4 AT2 DF1 SP5",
        16: "NORMAL  SEL FOR EASY",
        17: " A CHOOSE   B BACK",
    }
    for row, label in class_rows.items():
        expected_row = font_tiles(label)
        rendered_row = list(pb.memory[
            0x9800 + row * 32:0x9800 + row * 32 + len(expected_row)
        ])
        assert rendered_row == expected_row, (
            f"class-select row {row} is ambiguous or clipped: {rendered_row}"
        )
        assert all(pb.memory[0x9800 + row * 32 + col] == 0
                   for col in range(len(expected_row), 20)), (
            f"class-select row {row} left stale edge glyphs"
        )

    # Class select must own its attribute map: title gold, selected name
    # accent, ROLE label gold, role value accent, A/B/TRAIT labels gold.
    def attrs(row, start, width):
        return vram(pb, 1, 0x9800 + row * 32 + start,
                    0x9800 + row * 32 + start + width)
    title_attrs = attrs(1, 2, 16)
    assert title_attrs == [1] * 16, f"title not gold: {title_attrs}"
    name_attrs = attrs(3, 4, 7)
    assert name_attrs == [2] * 7, f"Wolfkin name not accent: {name_attrs}"
    assert attrs(9, 0, 4) == [1] * 4, "ROLE label not gold"
    assert attrs(9, 6, 13) == [2] * 13, "role value not accent"
    assert attrs(10, 0, 1) == [1] and attrs(11, 0, 1) == [1]
    assert attrs(12, 0, 5) == [1] * 5, "TRAIT label not gold"
    assert attrs(13, 0, 6) == [1] * 6, "IMMUNE label not gold"
    # HP/MP/AT/DF/SP letters gold, digits and spaces body white.
    stat = attrs(14, 0, 20)
    expected_stat = []
    for ch in "HP8 MP4 AT2 DF1 SP5".ljust(20):
        expected_stat.append(1 if "A" <= ch <= "Z" else 0)
    assert stat == expected_stat, f"stat attributes drifted: {stat}"
    assert attrs(16, 8, 12) == [3] * 12, "SEL FOR EASY not lavender"
    assert attrs(17, 1, 1) == [1] and attrs(17, 3, 6) == [3] * 6
    assert attrs(17, 12, 1) == [1] and attrs(17, 14, 4) == [3] * 4

    # Every hero page must fit the 20-column LCD, including the two
    # former overflows (Picsean trait, Vespine trait) and Corvin's B line
    # which can no longer rely on a missing '+' glyph.
    # The four tip lines come from class_select_rows.c's tables, so a copy
    # change cannot strand this test; what it pins is that every line
    # renders exactly and fits. The stat lines stay pinned here.
    tips = {name: re.findall(r'"([^"]*)"', re.search(
        rf"{name}\[N_CLASSES\] = \{{([^}}]*)\}}", CLASS_SELECT_ROWS).group(1))
        for name in ("role_tips", "primary_tips", "signature_tips",
                     "trait_tips")}
    stat_rows = ['HP8 MP4 AT2 DF1 SP5', 'HP10 MP3 AT2 DF2 SP4', 'HP6 MP8 AT2 DF1 SP4', 'HP8 MP10 AT1 DF1 SP4', 'HP8 MP5 AT4 DF1 SP7']
    hero_pages = [
        {
            9: "ROLE  " + tips["role_tips"][hero],
            10: "A " + tips["primary_tips"][hero],
            11: "B " + tips["signature_tips"][hero],
            12: "TRAIT " + tips["trait_tips"][hero],
            14: stat_rows[hero],
        }
        for hero in range(5)
    ]
    for page in hero_pages:
        for label in page.values():
            assert len(label) <= 20, f"class-select line overflows: {label}"
    for hero, page in enumerate(hero_pages):
        if hero:
            pb.button("down")
            pb.tick(8)
        for row, label in page.items():
            expected_row = font_tiles(label)
            rendered_row = vram(
                pb, 0, 0x9800 + row * 32, 0x9800 + row * 32 + len(expected_row)
            )
            assert rendered_row == expected_row, (
                f"hero {hero} row {row} clipped or drifted: {rendered_row}"
            )
            assert all(vram(pb, 0, 0x9800 + row * 32 + col) == 0
                       for col in range(len(expected_row), 20)), (
                f"hero {hero} row {row} left stale edge glyphs"
            )
    # Return to Wolfkin so the Easy-toggle asserts stay on a known page.
    pb.button("down")
    pb.tick(8)

    row13_before = vram(pb, 0, 0x9800 + 13 * 32, 0x9800 + 13 * 32 + 20)
    pb.button("select")
    pb.tick(8)
    easy_hint = font_tiles("EASY MORE HP FEW HEX")
    assert vram(pb, 0, 0x9800 + 16 * 32,
                0x9800 + 16 * 32 + len(easy_hint)) == easy_hint, (
        "class-select SELECT did not switch the current-mode label to EASY"
    )
    # Row 13 is the highlighted hero's immunity line (#1294); the Easy
    # page must leave it exactly as it was.
    row13 = vram(pb, 0, 0x9800 + 13 * 32, 0x9800 + 13 * 32 + 20)
    assert row13[:7] == font_tiles("IMMUNE "), f"row 13 is not an immunity line: {row13}"
    assert row13 == row13_before, (
        f"class-select Easy page overwrote the immunity line at row 13: {row13}"
    )

    # A browser emulator may retain VRAM across cartridge reloads, and real
    # CGB power-on contents are not a title-screen contract. Poison the CGB
    # attribute map, return through the real screen transition, and require
    # title_enter to restore palette 0 / tile bank 0 / no flips explicitly.
    for row in range(18):
        vram_write(pb, 1, 0x9800 + row * 32, [0x6F] * 20)
    pb.memory[0xFF4F] = 1  # vbk-intent: models a warm Game Over restart arriving with VBK on the attribute bank; title_enter must reselect bank 0
    # Leave VBK on the attribute plane across the real B transition. Pocket
    # hardware can arrive here in that state after a warm Game Over restart;
    # title_enter must select tile-data bank 0 before loading or drawing.
    pb.button("b")
    pb.tick(20)
    stale_attrs = [vram(pb, 1, 0x9800 + row * 32 + col)
                   for row in range(18) for col in range(20)]
    assert not any(stale_attrs), (
        "title retained stale CGB attributes from the previous screen"
    )
    warm_title = font_tiles("QUINTRA")
    assert vram(pb, 0, 0x9800 + 4 * 32 + 6,
                0x9800 + 4 * 32 + 6 + len(warm_title)) == warm_title, (
        "title drew into CGB attribute memory after a warm restart"
    )
    pb.stop(save=False)
    print(
        f"[title-version] PASS rendered {version}, README, clean CGB attributes, "
        "and warm-VBK recovery"
    )


if __name__ == "__main__":
    main()
