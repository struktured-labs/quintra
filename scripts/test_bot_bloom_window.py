#!/usr/bin/env python3
"""The balance bot keeps out of a Fold Star bloom for its whole window (#1115).

A Fold Star of depth 2-3 blooms tendrils in BG tiles (fold_bloom.c). A hot
cell costs a half-heart, never the last. In the Ember room 54 the bot stood
on the room midline next to an expanded Star: giant_orbit_step picks its side
with `py > 64`, so on y = 64 the stand-off flipped UP/DOWN every frame and
held the hero on a level-2 arm for the whole bloom, hit once per i-frame
cycle (lane6's probe, sauran hold 10, frames 6195-6221).

1. The bot's bloom model equals the cart's. The tables are read from
   fold_bloom.c and its sample_hot is ported here, so a change to the cart's
   arms, plan or vein band fails this test until the bot follows.
2. On the room-54 pose, the dithering input takes hits from a depth-2 bloom;
   through bloom_keys it takes none.
3. bloom_keys passes input through when no bloom can reach the hero, and
   when the input stays clear until the bloom ends.

Runs the bot's own functions under lupa with a stub cart.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
BLOOM_C = (ROOT / "src/game/fold_bloom.c").read_text()
KEY_A, KEY_B, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x01, 0x02, 0x10, 0x20, 0x40, 0x80
EN = 0xC100
FOLD_STAR = 11
HURT = ((8, 12), (5, 10), (11, 10), (5, 14), (11, 14))
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        failures.append(what)


def c_array(name: str) -> list[int]:
    m = re.search(rf"{name}\[[^\]]*\](?:\[[^\]]*\])?\s*=\s*\{{(.*?)\}};", BLOOM_C, re.S)
    assert m, name
    return [int(v, 0) for v in re.findall(r"-?(?:0x[0-9A-Fa-f]+|\d+)", m.group(1))]


ARM_LEVEL = c_array("arm_level")
ARM_STEP = c_array("arm_step")
ARM_KIND = c_array("arm_kind")
LEVEL_LEN = c_array("level_len")
LOOKUP = c_array("cell_lookup")

def parse_plans() -> list[dict]:
    body = BLOOM_C[BLOOM_C.index("bloom_plans[4] = {"):]
    body = body[:body.index("};")]
    out = []
    for row in re.findall(r"\{ (\{[^}]*\}),\s*(\{[^}]*\}),\s*(\{[^}]*\}),\s*(\d+),\s*(\d+) \}", body):
        g, w, r = ([int(v) for v in re.findall(r"\d+", part)] for part in row[:3])
        out.append(dict(ghost=g, grow=w, retract=r, hold=int(row[3]), total=int(row[4])))
    assert len(out) == 4, out
    return out


PLANS = parse_plans()


def c_cell_state(plan: dict, c: int, u: int) -> int:
    lv, s = ARM_LEVEL[c], ARM_STEP[c]
    if u < plan["ghost"][lv]:
        return 0
    if u < plan["grow"][lv]:
        return 1
    if u < plan["retract"][lv]:
        return 2 if (u - plan["grow"][lv]) & 0xFF >= ((s - 1) << 2) else 1
    if (u - plan["retract"][lv]) & 0xFF >= ((LEVEL_LEN[lv] - s + 1) << 2):
        return 0
    return 1


def c_sample_hot(cx: int, cy: int, depth: int, u: int, px: int, py: int) -> bool:
    """fold_bloom.c sample_hot, every cell on floor."""
    plan = PLANS[depth]
    if px < 0 or py < 0:
        return False
    dx, dy, arm = (px >> 3) - cx, (py >> 3) - cy, 0
    if dx < 0:
        arm |= 1
        dx = -dx
    if dy > 0:
        arm |= 2
    else:
        dy = -dy
    if dx > 6 or dy > 6:
        return False
    c = LOOKUP[dx * 7 + dy]
    if c == 0xFF or ARM_LEVEL[c] > depth:
        return False
    at = 0 if u < arm else ((u - arm) & 0xFC)
    if c_cell_state(plan, c, at) != 2:
        return False
    kind = ARM_KIND[c]
    if arm in (1, 2):
        kind = 7 - kind
    rx, ry = px & 7, py & 7
    d = rx - ry if kind == 3 else rx + ry - 7
    return abs(d) <= 1


def c_touches(cx, cy, depth, u, x, y) -> bool:
    plan = PLANS[depth]
    if not plan["grow"][1] <= u < plan["retract"][1]:
        return False
    return any(c_sample_hot(cx, cy, depth, u, x + ox, y + oy) for ox, oy in HURT)


def harness():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_A, KEY_B, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = {KEY_A}, {KEY_B}, {KEY_RIGHT}, {KEY_LEFT}, {KEY_UP}, {KEY_DOWN}
        DEBUG = false
        EN = {EN}
        MEM = {{}}
        emu = {{}}
        function emu:read8(a) return MEM[a] or 0 end
        function can_step() return true end
        function body_on_spike() return false end
    """)
    a = BOT.index("BLOOM_GUARD = os.getenv")
    lua.execute(BOT[a:BOT.index("-- Fold Stars are hazardous even while", a)])
    return lua


def put_star(lua, cx, cy, depth, u, slot=3):
    mem = lua.globals().MEM
    p = EN + slot * 28
    mem[p], mem[p + 1], mem[p + 17] = 2, 0x03, FOLD_STAR
    mem[p + 18] = PLANS[depth]["total"] - 1 - u
    mem[p + 19], mem[p + 20] = cx, cy
    mem[p + 22] = 0x80 | 0x40 | (depth << 1)


def model_matches_cart() -> None:
    lua = harness()
    g = lua.globals()
    bad = checked = 0
    for depth in (2, 3):
        plan = PLANS[depth]
        star = lua.table_from({"cx": 12, "cy": 9, "depth": depth,
                               "plan": g.BLOOM_PLANS[depth], "u": 0})
        for u in range(0, plan["total"]):
            for py in range(9 * 8 - 56, 9 * 8 + 64):
                for px in range(12 * 8 - 56, 12 * 8 + 64):
                    want = c_sample_hot(12, 9, depth, u, px, py)
                    got = bool(g.bloom_point_hot(star, px, py, u, u))
                    checked += 1
                    if want != got:
                        bad += 1
    check(bad == 0, f"bloom_point_hot equals fold_bloom.c sample_hot "
                    f"({checked} pixel-frames, {bad} differ)")
    # A window answer is the OR of its frames.
    star = lua.table_from({"cx": 12, "cy": 9, "depth": 3,
                           "plan": g.BLOOM_PLANS[3], "u": 0})
    bad = 0
    for u0 in range(0, 140, 7):
        for u1 in (u0, u0 + 3, u0 + 20, 143):
            for py in range(20, 140, 3):
                for px in range(40, 160, 3):
                    want = any(c_sample_hot(12, 9, 3, t, px, py)
                               for t in range(u0, min(u1, 143) + 1))
                    if want != bool(g.bloom_point_hot(star, px, py, u0, u1)):
                        bad += 1
    check(bad == 0, f"a window [u0, u1] is hot exactly when one of its frames is ({bad} differ)")
    for depth in (2, 3):
        plan = g.BLOOM_PLANS[depth]
        same = (list(plan.grow.values()) == PLANS[depth]["grow"][1:depth + 1]
                and list(plan.retract.values()) == PLANS[depth]["retract"][1:depth + 1]
                and plan.total == PLANS[depth]["total"])
        check(same, f"BLOOM_PLANS[{depth}] matches bloom_plans[{depth}]")


def play(lua, guard: bool, x: int, y: int, depth: int, cx: int, cy: int,
         input_for) -> tuple[int, int, int]:
    """Drive one bloom with the cart's hit rule. Returns (hits, x, y)."""
    g = lua.globals()
    iframes = hits = 0
    plan = PLANS[depth]
    for u in range(plan["total"]):
        put_star(lua, cx, cy, depth, u)
        keys = input_for(u, x, y)
        if guard:
            keys = g.bloom_keys(x, y, keys)
        if keys & KEY_RIGHT:
            x += 1
        elif keys & KEY_LEFT:
            x -= 1
        if keys & KEY_DOWN:
            y += 1
        elif keys & KEY_UP:
            y -= 1
        if iframes:
            iframes -= 1
        elif c_touches(cx, cy, depth, u, x, y):
            hits += 1
            iframes = 20
    return hits, x, y


def room54_dither() -> None:
    lua = harness()
    # lane6's probe: the hero flips y = 64 / 65 at x = 70 beside a Star at
    # (104, 56); its hurt point (78, 76) sat in the level-2 cell (-4, +2).
    # A blooming Star snaps to its core cell (fold_bloom_begin): (13, 7).
    cx, cy = 104 // 8, 56 // 8

    def dither(u, x, y):
        return KEY_UP if y > 64 else KEY_DOWN
    base, _, _ = play(lua, False, 70, 64, 2, cx, cy, dither)
    check(base > 0, f"CONTROL: the midline dither is hit by the bloom ({base} hits)")
    guarded, gx, gy = play(lua, True, 70, 64, 2, cx, cy, dither)
    check(guarded == 0, f"through bloom_keys it is not hit ({guarded} hits; ends at {gx},{gy})")
    for depth in (2, 3):
        for sx in range(cx * 8 - 48, cx * 8 + 40, 6):
            for sy in range(cy * 8 - 48, cy * 8 + 40, 6):
                hits, _, _ = play(lua, True, sx, sy, depth, cx, cy, lambda u, x, y: 0)
                if hits:
                    check(False, f"depth {depth}: a hero idle at ({sx},{sy}) is hit {hits}x")
                    return
    check(True, "an idle hero anywhere around a depth-2/3 bloom walks clear of every hit")


def passes_input_through() -> None:
    lua = harness()
    g = lua.globals()
    check(g.bloom_keys(40, 40, KEY_RIGHT | KEY_A) == KEY_RIGHT | KEY_A,
          "no Star: input unchanged")
    put_star(lua, 3, 3, 2, 40)
    check(g.bloom_keys(150, 110, KEY_LEFT) == KEY_LEFT,
          "a bloom out of reach: input unchanged")
    # Far side of a depth-2 bloom, walking away: clear to the end.
    put_star(lua, 12, 8, 2, 40)
    check(g.bloom_keys(12 * 8 + 60, 8 * 8 - 8, KEY_RIGHT) == KEY_RIGHT,
          "input that stays clear until the bloom ends: unchanged")
    g.BLOOM_GUARD = False
    put_star(lua, 104 // 8, 56 // 8, 2, 40)
    check(g.bloom_keys(70, 64, KEY_DOWN) == KEY_DOWN,
          "QUINTRA_BOT_BLOOM_GUARD=0: input unchanged")


def main() -> int:
    print("[bot-bloom-window] the bot's bloom model is the cart's")
    model_matches_cart()
    print("[bot-bloom-window] the room-54 midline dither")
    room54_dither()
    print("[bot-bloom-window] input passes through when clear")
    passes_input_through()
    if failures:
        print(f"[bot-bloom-window] FAIL {len(failures)}")
        return 1
    print("[bot-bloom-window] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
