#!/usr/bin/env python3
"""qa_sweep's unknown_tile detector knows every solid tile the cart defines.

A BGT_* id the pilot's WALKABLE table and qa_sweep's KNOWN_SOLID both miss
is flagged unknown_tile on every task that draws it. The solid Riftwild
terrain (97-99, 108-110) did exactly that: 85 false events in one Normal
sweep. This reads render/tiles.h and requires each tile its comment calls
solid to be in one of the two tables. No emulator.

usage: python3 scripts/test_qa_sweep_tiles.py
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def table(path, name):
    src = (ROOT / path).read_text()
    m = re.search(rf"^{name} = (\{{.*?\}})", src, re.S | re.M)
    assert m, f"{name} not found in {path}"
    return eval(m.group(1), {"range": range})


def main():
    walkable = table("scripts/run_pyboy_checkpoints.py", "WALKABLE")
    known = table("scripts/qa_sweep.py", "KNOWN_SOLID")
    missing = []
    for line in (ROOT / "src/render/tiles.h").read_text().splitlines():
        m = re.match(r"#define (BGT_\w+)\s+(\d+)\s*//\s*(.*)", line)
        if m and "solid" in m.group(3).lower():
            tile = int(m.group(2))
            if tile not in walkable and tile not in known:
                missing.append(f"{tile} {m.group(1)}")
    assert not missing, "qa_sweep KNOWN_SOLID misses solid tiles: " + ", ".join(missing)
    print(f"[qa-sweep-tiles] PASS every solid BGT tile is known ({len(known)} solid ids)")


if __name__ == "__main__":
    main()
