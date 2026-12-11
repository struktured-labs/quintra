#!/usr/bin/env python3
"""The PyBoy pilot's WALKABLE equals the cart's room_tile_walkable.

run_pyboy_checkpoints.WALKABLE is a hand copy of room_tile_walkable
(src/game/room_world.c). It drifted twice: Hexa's body art (#861: three kits
timed out at full Hexa HP) and the note plates, pressed switch and Riftwild
ground (lane 5 QA). This evaluates the C expression over every tile id, with
the #defines from src/render/tiles.h, and compares. No ROM needed.

  python3 scripts/test_pilot_walkable.py [path/to/run_pyboy_checkpoints.py]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def defines() -> dict[str, str]:
    out: dict[str, str] = {}
    for h in (ROOT / "src").rglob("*.h"):
        for m in re.finditer(r"^#define\s+([A-Z_][A-Z0-9_]*)\s+(\(?[A-Z0-9_x+\- ]+\)?)\s*(?://.*)?$",
                             h.read_text(errors="replace"), re.M):
            out.setdefault(m.group(1), m.group(2).strip())
    return out


def resolve(name: str, d: dict[str, str], depth: int = 0) -> int:
    v = d[name]
    if depth > 8:
        raise ValueError(name)
    expr = re.sub(r"[A-Z_][A-Z0-9_]*", lambda m: str(resolve(m.group(0), d, depth + 1)), v)
    return int(eval(expr))  # noqa: S307 (header constants only)


def cart_walkable() -> set[int]:
    src = (ROOT / "src/game/room_world.c").read_text()
    body = re.search(r"u8 room_tile_walkable\(u8 t\)[^{]*\{(.*?)\n\}", src, re.S).group(1)
    expr = re.search(r"return\s*\((.*)\);", body, re.S).group(1)
    expr = re.sub(r"//[^\n]*", "", expr)
    d = defines()
    expr = re.sub(r"\b[A-Z_][A-Z0-9_]*\b", lambda m: str(resolve(m.group(0), d)), expr)
    expr = " ".join(expr.replace("||", " or ").replace("&&", " and ").split())
    return {t for t in range(256) if eval(expr, {}, {"t": t})}  # noqa: S307


def pilot_walkable(path: Path = ROOT / "scripts/run_pyboy_checkpoints.py") -> set[int]:
    """The WALKABLE literal, read from source (no PyBoy import)."""
    m = re.search(r"^WALKABLE = (\{[^}]*\})", path.read_text(), re.M)
    return set(eval(re.sub(r"#[^\n]*", "", m.group(1))))  # noqa: S307 (a literal of ints and ranges)


def main() -> int:
    WALKABLE = pilot_walkable(Path(sys.argv[1]) if len(sys.argv) > 1 else
                              ROOT / "scripts/run_pyboy_checkpoints.py")
    cart = cart_walkable()
    missing, extra = sorted(cart - WALKABLE), sorted(WALKABLE - cart)
    ok = not missing and not extra
    print(f"{'PASS' if ok else 'FAIL'} pilot WALKABLE == room_tile_walkable "
          f"({len(cart)} tiles; pilot lacks {missing}, pilot adds {extra})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
