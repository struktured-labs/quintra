#!/usr/bin/env python3
"""Lint the lane 14 lore copy that ships in C string tables.

- Barks (src/game/bark.c) are drawn with the HUD's own letter tiles, which
  cover A-I, K-P, R-X: no J, Q, Y, Z and no punctuation, <= 19 chars (the
  strip starts at column 1).
- Colossus card lines (lore_text.c), death-card lore lines (death_screen.c) and
  vessel epithets/vows (lore_text.c) use font_min: A-Z, 0-9 and
  space only, <= 18 chars.

usage: python3 scripts/test_lore_copy.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BARK_OK = set("ABCDEFGHIKLMNOPRSTUVWX ")
FONT_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")


def table(path, name):
    src = (ROOT / path).read_text()
    m = re.search(rf"{name}\[[^\]]*\](?:\[[^\]]*\])?\s*=\s*\{{(.*?)\n\}};", src, re.S)
    if not m:
        raise SystemExit(f"FAIL: table {name} not found in {path}")
    return re.findall(r'"([^"]*)"', m.group(1))


def main():
    bad = []
    checked = 0
    bark_src = (ROOT / "src/game/bark.c").read_text()
    barks = table("src/game/bark.c", "bark_wayfarer")
    barks += re.findall(r'return "([^"]+)"', bark_src)
    for s in barks:
        checked += 1
        if len(s) > 19 or not set(s) <= BARK_OK:
            bad.append(f"bark {s!r}: len {len(s)} extra {sorted(set(s) - BARK_OK)}")
    font_tables = [
        ("src/game/lore_text.c", "boss_card_name"),
        ("src/game/lore_text.c", "boss_card_lines"),
        ("src/game/death_screen.c", "ds_lore_generic"),
        ("src/game/death_screen.c", "ds_lore_stage"),
        ("src/game/death_screen.c", "ds_lore_boss"),
        ("src/game/death_screen.c", "ds_lore_vow"),
        ("src/game/lore_text.c", "cs_epithets"),
        ("src/game/lore_text.c", "cs_vows"),
    ]
    for path, name in font_tables:
        for s in table(path, name):
            checked += 1
            if len(s) > 18 or not set(s) <= FONT_OK:
                bad.append(f"{name} {s!r}: len {len(s)}")
    for b in bad:
        print("FAIL", b)
    if bad:
        sys.exit(1)
    print(f"PASS lore copy: {checked} lines")


if __name__ == "__main__":
    main()
