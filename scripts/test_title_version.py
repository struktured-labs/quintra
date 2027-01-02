#!/usr/bin/env python3
"""The rendered cartridge title shows the release the ROM was built from.

#2082: the footer is the git tag (git describe), with version.h as the
fallback when no tag is reachable; README names the fallback version.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

from pyboy import PyBoy
from quintra_vram import vram, vram_write

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quintra_version  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
HEADER = ROOT / "src" / "game" / "version.h"
README = ROOT / "README.md"
CLASS_SELECT = (ROOT / "src" / "game" / "class_select.c").read_text()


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


def describe_parts():
    """(tag, commits past it) straight from git, or None without a tag."""
    def git(*args):
        out = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True,
                             text=True, check=False)
        return out.stdout.strip() if out.returncode == 0 else ""
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*")
    if not quintra_version.TAG_RE.match(tag):
        return None
    return tag, int(git("rev-list", "--count", f"{tag}..HEAD") or 0)


def expected_version():
    """#2082: the footer is the git tag the ROM was built from. Checked
    against git itself, not only quintra_version.py's own answer."""
    version = quintra_version.version()
    override = os.environ.get("QUINTRA_VERSION_TAG") or os.environ.get("GITHUB_REF_TYPE") == "tag"
    parts = None if override else describe_parts()
    if parts:
        tag, past = parts
        want = tag + (f"+{past}" if past else "")
        if len(want) > quintra_version.TITLE_MAX:
            want = want.replace("-beta", "b")
        assert version == want, f"footer {version!r}, git describe says {want!r}"
    elif not override:
        assert version == quintra_version.header_version(), (
            f"no release tag reachable, yet the footer is {version!r}")
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        # release.yml: the cart being cut must name the tag it is cut from.
        tag = os.environ.get("GITHUB_REF_NAME", "")
        assert version == tag, f"release {tag}: the footer would read {version!r}"
    return version


def main():
    fallback = quintra_version.header_version()
    assert len(fallback) <= 8, f"version.h fallback exceeds title-footer space: {fallback}"
    assert fallback in README.read_text(), "README latest version drifted from cartridge"
    version = expected_version()
    assert len(version) <= quintra_version.TITLE_MAX, f"title version too long: {version}"
    col = (20 - len(version)) // 2

    pb = PyBoy(str(ROM), window="null", cgb=True)
    # Give the LCD several complete frames after title VRAM/font setup so the
    # captured evidence reflects the settled hardware image.
    for _ in range(240):
        pb.tick()

    # The compact font draws lowercase as capitals (v -> V, beta -> BETA);
    # text_glyph draws ".", "-" and "+".
    expected = font_tiles(version.upper())
    records_row = 0x9800 + 16 * 32
    title_row = 0x9800 + 17 * 32
    prompt = font_tiles("SELECT RECORDS+HELP")
    assert list(pb.memory[records_row + 1:records_row + 20]) == prompt, (
        "title SELECT prompt drifted"
    )
    assert pb.memory[records_row] == 0, "title records prompt lost its left gutter"
    row = list(pb.memory[title_row:title_row + 20])
    rendered = row[col:col + len(version)]
    assert rendered == expected, (
        f"title footer is not {version!r} (git describe): expected {expected} "
        f"at column {col}, row is {row}"
    )
    assert all(row[c] == 0 for c in (*range(col), *range(col + len(version), 20))), \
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
    # sprite may survive beneath those statistics, whose own portraits stand
    # still in the CROWNS panel (#1824); SELECT again must restore the same
    # five-spirit presentation before START reaches class select.
    pb.button("select")
    pb.tick(60)
    for sprite in range(20):
        oam = 0xFE00 + sprite * 4
        assert pb.memory[oam] == (48 if sprite & 2 else 40), (
            f"title spirit OAM {sprite} leaked into records"
        )
    pb.button("select")
    pb.tick(60)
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

    # The title owns OAM 0..19, whereas class select owns only 0..9. Leaving
    # the remaining procession sprites live would make ghost heroes appear on
    # the selection screen, so the real START transition must park them.
    pb.button("start")
    pb.tick(20)
    for sprite in range(10, 20):
        oam = 0xFE00 + sprite * 4
        assert pb.memory[oam] == 0 and pb.memory[oam + 1] == 0, (
            f"title spirit OAM {sprite} leaked into class select"
        )

    # The page itself is test_class_select_page.py's; here SELECT must
    # switch the mode on the list's edge (#1748).
    assert vram(pb, 0, 0x9800 + 9 * 32 + 2, 0x9800 + 9 * 32 + 12) == \
        font_tiles("SEL NORMAL"), "class select does not open on NORMAL"
    pb.button("select")
    pb.tick(8)
    assert vram(pb, 0, 0x9800 + 9 * 32 + 2, 0x9800 + 9 * 32 + 12) == \
        font_tiles("SEL EASY  "), "SELECT did not switch the mode to EASY"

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
