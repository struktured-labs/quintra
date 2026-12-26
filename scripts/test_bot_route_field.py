#!/usr/bin/env python3
"""The balance bot's shared route field gives the old pixel search's answers.

exact_body_goal_step caches only the pixels of the one path it found. A hero
who moves two pixels in a frame or is knocked aside leaves that path, and the
bot then flooded up to 27k pixels again on every frame: 25-90 ms each in room
192's Rune court, which ran #1857's determinism test out of its 840 s on a CI
runner. route_field_dirs keeps one distance field per goal instead.

A bot input that changes moves every balance contract, so the field must be
invisible. This runs the bot's own functions (can_step, tile_at_px,
body_on_spike and both searches) under lupa on random walled maps with
scenery, spikes and rune fixtures, and compares, for many starts per goal:

  answers   every step equals the old search's, "no route" included, also
            after the map or the fixtures change under a kept field;
  work      a hero nudged off the path at every step costs one flood of the
            map in all, not one a frame.

Run: uv run --with lupa python scripts/test_bot_route_field.py
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts" / "quintra_balance_bot.lua").read_text()
OLD_GATE = "        if (KILN_ON ~= 0"
FLOOR, WALL, PILLAR, SPIKE, FLOOR2 = 1, 2, 21, 31, 9

failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


def chunk(first: str, after: str) -> str:
    start = BOT.index(f"\nfunction {first}(")
    return BOT[start:BOT.index(f"\nfunction {after}(", start)]


def bot(w: int, h: int, old: bool):
    exact = chunk("exact_body_goal_step", "body_goal_step")
    assert exact.count(OLD_GATE) == 1, "the old search's gate moved"
    if old:
        exact = exact.replace(OLD_GATE, OLD_GATE.replace("if ", "if true or "))
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
        CARD_DX, CARD_DY = {{0, 1, 0, -1}}, {{-1, 0, 1, 0}}
        CARD_KEYS = {{KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}}
        QUINTRA_ARENA_W, QUINTRA_ARENA_H = {w}, {h}
        PL, RS, KILN_ON, FIXTURE_STEP_MARGIN = 0, 100, 0, 2
        emu = {{ read8 = function() return 0 end }}
        body_goal_pixel_routes, body_goal_pixel_route_count = {{}}, 0
        body_goal_quantum_misses = {{}}
        map, plates, steps = {{}}, {{}}, 0
        function tile_at_px(x, y)
            if x < 0 or x >= QUINTRA_ARENA_W or y < 0 or y >= QUINTRA_ARENA_H then return 0 end
            return map[math.floor(y / 8) * 64 + math.floor(x / 8)]
        end
        function puzzle_kind_now() return 2 end
        function puzzle_rune_layout()
            local xs, ys = {{}}, {{}}
            for i, p in ipairs(plates) do xs[i], ys[i] = p % 64, p // 64 end
            return #plates, xs, ys
        end
        function forget_paths()
            body_goal_pixel_routes, body_goal_pixel_route_count = {{}}, 0
        end
    """)
    lua.execute(chunk("walkable", "path_walkable"))
    lua.execute(chunk("pixel_walkable", "kiln_hot"))
    lua.execute("function kiln_hot() return false end")
    lua.execute(chunk("body_on_spike", "safe_edge_step"))
    lua.execute(exact)
    lua.execute("""
        local real = can_step
        function can_step(x, y, key) steps = steps + 1; return real(x, y, key) end
    """)
    return lua.globals()


def scenery(rng: random.Random, cols: int, rows: int) -> dict[int, int]:
    cells = {}
    for y in range(rows):
        for x in range(cols):
            edge = x in (0, cols - 1) or y in (0, rows - 1)
            cells[y * 64 + x] = WALL if edge else rng.choices(
                (FLOOR, FLOOR2, WALL, PILLAR, SPIKE), (86, 8, 2, 2, 2))[0]
    return cells


def load(g, cells: dict[int, int], plates: list[int]) -> None:
    for k, t in cells.items():
        g.map[k] = t
    n = len(g.plates)
    for i in range(1, max(n, len(plates)) + 1):
        g.plates[i] = plates[i - 1] if i <= len(plates) else None


def same_answers(w: int, h: int, seeds: range) -> tuple[int, int, list[str]]:
    asked = routed = 0
    wrong: list[str] = []
    cols, rows = w // 8, h // 8
    new, old = bot(w, h, False), bot(w, h, True)
    for seed in seeds:
        rng = random.Random(seed)
        cells = scenery(rng, cols, rows)
        inner = [k for k in cells if 0 < k % 64 < cols - 1 and 0 < k // 64 < rows - 1]
        goals = [(rng.randrange(8, w - 24), rng.randrange(8, h - 24)) for _ in range(2)]
        for change in ("fresh map", "tiles changed", "plates added",
                       "plates removed"):
            if change == "fresh map":
                plates = rng.sample(inner, len(inner) // 24)
            elif change == "tiles changed":
                for k in rng.sample(inner, 6):
                    cells[k] = rng.choice((FLOOR, WALL, SPIKE))
            elif change == "plates added":
                plates = plates + rng.sample(inner, len(inner) // 24)
            else:
                plates = plates[len(plates) // 2:]
            load(new, cells, plates)
            load(old, cells, plates)
            for gx, gy in goals:
                for _ in range(6):
                    x, y = rng.randrange(0, w - 15), rng.randrange(0, h - 15)
                    # Only the search is compared, not the path cache on top.
                    new.forget_paths()
                    old.forget_paths()
                    a = new.exact_body_goal_step(x, y, gx, gy)
                    b = old.exact_body_goal_step(x, y, gx, gy)
                    asked += 1
                    routed += b is not None
                    if a != b:
                        wrong.append(f"seed {seed} {change} {x},{y}->{gx},{gy}: "
                                     f"field {a}, old search {b}")
    return asked, routed, wrong


def nudged_walk(old: bool) -> int:
    """can_step calls while a hero crosses an open court, nudged every step."""
    g = bot(160, 136, old)
    cells = {y * 64 + x: WALL if x in (0, 19) or y in (0, 16) else FLOOR
             for y in range(17) for x in range(20)}
    load(g, cells, [])
    x, y = 12, 100
    for i in range(60):
        key = g.exact_body_goal_step(x, y, 130, 12)
        assert key, "no route on an open court"
        x += 1
        y += (1, -2, -1)[i % 3]
    return g.steps


def main() -> int:
    for w, h, seeds in ((160, 136, range(24)), (248, 248, range(100, 106))):
        asked, routed, wrong = same_answers(w, h, seeds)
        for line in wrong[:5]:
            print("  " + line)
        check(not wrong and asked > routed > asked // 4,
              f"{w}x{h}: the field gives the old search's step in {asked - len(wrong)}"
              f" of {asked} cases ({routed} with a route)")
    field, flood = nudged_walk(False), nudged_walk(True)
    check(field * 8 < flood,
          f"60 nudged steps cost {field} collision tests, the old search {flood}")
    print(f"[bot-route-field] {'FAIL' if failures else 'PASS'} {3 - len(failures)}/3")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
