#!/usr/bin/env python3
"""The balance harness's status names and room-clear rule match the cart.

No ROM: reads src/game/status.h.
- STATUS_NAMES must list QSTATUS_* in enum order. A missing kind (DISARM)
  raised IndexError in every balance_rooms fight where it landed.
- DISARM counts as harmful (the Bubble's A-lock).
- clear_blockers drops giants and immortal Bubbles (ai_data[2] 0xB7, which
  room.c never waits for, #893) and keeps an ordinary Bubble.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from balance_arena import HARMFUL, STATUS_NAMES
from balance_rooms import clear_blockers

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    text = (ROOT / "src/game/status.h").read_text()
    body = re.search(r"enum \{\s*(QSTATUS_NONE.*?)QSTATUS_COUNT", text, re.S).group(1)
    kinds = re.findall(r"QSTATUS_([A-Z]+)", body)
    want = ("",) + tuple(k.lower() for k in kinds[1:])
    assert STATUS_NAMES == want, f"STATUS_NAMES {STATUS_NAMES} != status.h {want}"
    assert STATUS_NAMES.index("disarm") in HARMFUL, "DISARM is not harmful"
    for good in ("regen", "haste"):
        assert STATUS_NAMES.index(good) not in HARMFUL, f"{good} counted harmful"

    bubble = dict(kind=44, pattern=0, giant=False)
    immortal = dict(kind=44, pattern=0xB7, giant=False)
    giant = dict(kind=60, pattern=0, giant=True)
    other = dict(kind=7, pattern=0xB7, giant=False)
    got = clear_blockers([bubble, immortal, giant, other])
    assert got == [bubble, other], f"clear_blockers kept {got}"
    print(f"[balance-status-names] PASS {len(STATUS_NAMES) - 1} kinds match "
          "status.h; DISARM harmful; immortal Bubbles and giants never block a clear")
    return 0


if __name__ == "__main__":
    sys.exit(main())
