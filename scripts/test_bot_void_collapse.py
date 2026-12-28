#!/usr/bin/env python3
"""The balance bot walks to The Unnamer's safe corner for a World Collapse, and
for nothing else.

Its rule read any attack state but 0 as the Collapse's long warning. Since the
curtains came between two Collapses (finale_acts.c, #1766) states 2 and up are
theirs, and the bot stood still in a corner through most of the fight: 28 of 72
fights won from the boss's door, 72 of 72 with the rule below.

The bot's own void_safe_pocket_step under lupa, over every state the cart can
write (read from its source, so that a new one is noticed here):
  * the Collapse: it walks toward the named corner, and stands once there;
  * no attack, and each curtain with each set of marked rifts: no say at all;
  * another boss with the same byte set: none either.

usage: uv run --with lupa python scripts/test_bot_void_collapse.py
"""
import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
ACTS = (ROOT / "src/game/finale_acts.c").read_text()
VOLLEY = (ROOT / "src/game/enemy_boss_volley.c").read_text()


def cart_states():
    """(the Collapse's state, the curtains') as the C writes ai_data[4]."""
    case = VOLLEY[VOLLEY.index("case 8:"):]
    case = case[:case.index("break;")]
    warn = [int(n) for n in re.findall(r"ai_data\[4\] = (\d+);", case)]
    assert sorted(warn) == [0, 1], f"World Collapse's states changed: {warn}"
    assert "e->ai_data[4] = (u8)(state + 2u) | marked;" in ACTS, "the curtains' state changed"
    rows = re.search(r"cycle\[4\]\[5\]\[2\] = \{(.*?)\n\};", ACTS, re.S)[1]
    beats = max(len(re.findall(r"\{ [A-Z]+,", row)) for row in rows.splitlines())
    return 1, [low | high << 4 for low in range(2, 2 + beats) for high in range(16)]


def main():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
        VOID_SAFE_X, VOID_SAFE_Y = {20, 188, 20, 188}, {20, 20, 100, 100}
        function target_step(px, py, x, y, direct) return direct end""")
    a = BOT.index("function void_safe_pocket_step")
    lua.execute(BOT[a:BOT.index("\nend\n", a) + 5])
    g = lua.globals()

    def step(state, x=100, y=60, slot=1, pattern=8):
        t = lua.table_from(dict(kind=1, giant=1, pattern=pattern, collapse=state, safe_slot=slot, clock=100))
        return g.void_safe_pocket_step(x, y, t)

    warn, curtains = cart_states()
    fails = []
    if step(warn) != 0x10 or step(warn, slot=0) != 0x20:
        fails.append(f"a Collapse: {step(warn)} and {step(warn, slot=0)}, want right and left")
    if step(warn, x=188, y=20) != 0:
        fails.append("it does not stand in the corner it was sent to")
    held = [s for s in [0] + curtains if step(s) is not None]
    if held:
        fails.append(f"it goes to a corner in states {held}, with no Collapse coming")
    if step(warn, pattern=6) is not None:
        fails.append("another boss's byte sends it to a corner")
    for f in fails:
        print("  FAIL", f)
    print(f"[bot-void-collapse] {'FAIL' if fails else f'PASS a Collapse sends it to its corner, {len(curtains)} curtain states do not'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
