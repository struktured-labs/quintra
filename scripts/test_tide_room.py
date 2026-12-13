#!/usr/bin/env python3
"""The Tidewell (Bloodmoon water floor): its layout is solvable, and only
the long way.

Parses the cell layout and the rule tables out of src/game/tide_room.c and
runs a breadth-first search over (hero region, tide, crate cells) with the
room's own rules:

- dais never floods, terrace floods at tide 2, basin at tide >= 1;
- a crate on dry floor is solid and can be shoved one cell into any open
  cell its rules allow (dry or flooded); a crate on water is a raft: the
  hero walks on it, nobody shoves it, and the basin current under it moves
  it one cell at a time until something stops it (never under the hero);
- the Raise wheel answers a step or a player shot in line with it (walls,
  the Jagger's roost and a shut moon gate stop shots), the Lower wheel only
  a step; the water never rises on a dry hero;
- below high tide the Stone Jagger stands on its ground cell, so the hero
  can cross that cell only at high tide;
- the moon gate is open only at low tide with a crate on the weight plate.

No emulator needed. Run: python3 scripts/test_tide_room.py
"""
from collections import deque
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/tide_room.c").read_text()

layout = re.search(r"TIDE-LAYOUT-BEGIN(.*?)TIDE-LAYOUT-END", SRC, re.S).group(1)
ROWS = re.findall(r'^\s*"([^"]+)",', layout, re.M)

HDR = (ROOT / "src/game/tide_room.h").read_text()
TIER = {}
_tier_src = re.search(r"static u8 tier\(char c\) \{(.*?)\n\}", SRC, re.S).group(1)
for body, tide in re.findall(r"if \((.*?)\)\s*return (\d);", _tier_src, re.S):
    for ch in re.findall(r"'(.)'", body):
        TIER[ch] = int(tide)
_nocrate_src = re.search(r"static u8 no_crate\(char c\) \{(.*?)\n\}", SRC, re.S).group(1)
NOPUSH = set(re.findall(r"'(.)'", _nocrate_src))
DIRS = {'v': (0, 1), '^': (0, -1), '<': (-1, 0), '>': (1, 0)}
for ch in DIRS:
    assert ch in _tier_src, f"tier() lost current {ch!r}"


def define(name):
    return int(re.search(rf"#define {name} (\d+)", SRC + HDR).group(1))


class Room:
    def __init__(self, rows):
        self.g = [list(r) for r in rows]
        self.h, self.w = len(self.g), len(self.g[0])
        self.crates0 = tuple(sorted((x, y) for y, r in enumerate(self.g)
                                    for x, c in enumerate(r) if c == 'c'))

    def at(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.g[y][x]
        return '#'

    def flooded(self, x, y, tide):
        return TIER.get(self.at(x, y), 9) <= tide

    def gate_open(self, tide, crates):
        return tide == 0 and any(self.at(*p) == 'P' for p in crates)

    def walk(self, x, y, tide, crates):
        c = self.at(x, y)
        if c in '#JRL':           # walls, the roost; wheels are acted on
            return False
        if c == 'g':
            return self.gate_open(tide, crates)
        if c == 'k':
            return tide == 2
        if (x, y) in crates:
            return self.flooded(x, y, tide)     # a raft, not a resting crate
        return not self.flooded(x, y, tide)

    def drift(self, tide, crates, hero):
        crates = set(crates)
        moved = True
        while moved:
            moved = False
            for p in sorted(crates):
                c = self.at(*p)
                if c not in DIRS or not self.flooded(*p, tide) or p == hero:
                    continue
                q = (p[0] + DIRS[c][0], p[1] + DIRS[c][1])
                if (q in crates or q == hero or not self.flooded(*q, tide)
                        or self.at(*q) in NOPUSH):
                    continue
                crates.remove(p)
                crates.add(q)
                moved = True
        return tuple(sorted(crates))

    def shot_hits_raise(self, cell, tide, crates):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            x, y = cell
            while True:
                x += dx
                y += dy
                c = self.at(x, y)
                if c == 'R':
                    return True
                if c in '#J' or (c == 'g' and not self.gate_open(tide, crates)):
                    break
        return False

    def region(self, hero, tide, crates):
        seen = {hero}
        dq = deque([hero])
        while dq:
            x, y = dq.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + dx, y + dy)
                if q not in seen and self.walk(*q, tide, crates):
                    seen.add(q)
                    dq.append(q)
        return seen

    def moves(self, state):
        hero, tide, crates = state
        reg = self.region(hero, tide, crates)
        out = []
        for cell in reg:
            if self.at(*cell) == 'G':
                out.append((('goal', cell), None))
            # Step onto a wheel from beside it, or stand on it: a held wheel
            # turns again every second.
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0, 0)):
                w = (cell[0] + dx, cell[1] + dy)
                if (dx, dy) == (0, 0) and w != hero:
                    continue
                if self.at(*w) == 'R' and tide < 2:
                    out.append((('raise', w), (w, tide + 1, self.drift(tide + 1, crates, w))))
                if self.at(*w) == 'L' and tide > 0:
                    out.append((('lower', w), (w, tide - 1, self.drift(tide - 1, crates, w))))
            if (tide < 2 and self.shot_hits_raise(cell, tide, crates)
                    and self.walk(*cell, tide + 1, crates)):
                out.append((('shoot', cell),
                            (cell, tide + 1, self.drift(tide + 1, crates, cell))))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                p = (cell[0] + dx, cell[1] + dy)
                if p not in crates or self.flooded(*p, tide):
                    continue
                q = (p[0] + dx, p[1] + dy)
                if self.at(*q) in NOPUSH or q in crates:
                    continue
                nc = tuple(sorted([c for c in crates if c != p] + [q]))
                out.append((('push', p, (dx, dy)), (p, tide, self.drift(tide, nc, p))))
        return out

    def key(self, s):
        hero, tide, crates = s
        return (min(self.region(hero, tide, crates)), tide, crates)

    def solve(self):
        start = ((0, 0), 0, self.drift(0, self.crates0, None))
        prev = {self.key(start): None}
        dq = deque([start])
        while dq:
            s = dq.popleft()
            for act, ns in self.moves(s):
                if act[0] == 'goal':
                    path, k = [act], self.key(s)
                    while prev[k]:
                        k, a = prev[k]
                        path.append(a)
                    return list(reversed(path))
                k = self.key(ns)
                if k not in prev:
                    prev[k] = (self.key(s), act)
                    dq.append(ns)
        return None


def main():
    assert len(ROWS) == define("TIDE_CH") and all(len(r) == define("TIDE_CW") for r in ROWS)
    room = Room(ROWS)
    assert room.at(0, 0) == 'E', "the doorway cell is not the entry"
    assert len(room.crates0) == define("TIDE_CRATES")
    # dirty_state() hard-codes the crates' start cells.
    starts = re.search(r"static u8 dirty_state\(void\) \{(.*?)\n\}", SRC, re.S).group(1)
    nums = [int(n) for n in re.findall(r"!= (\d)", starts)]
    assert [(nums[0], nums[1]), (nums[2], nums[3])] == list(room.crates0), nums
    for name, ch in (("R", 'R'), ("L", 'L'), ("P", 'P'), ("GATE", 'g'),
                     ("GOAL", 'G'), ("ROOST", 'J'), ("BRIDGE", 'j'),
                     ("GROUND", 'k')):
        x, y = define(f"{name}_CX"), define(f"{name}_CY")
        assert room.at(x, y) == ch, f"{name}_CX/CY ({x},{y}) is not {ch!r}"
    # Every crate cell keeps its origin tile outside room.c's Push Seal shove.
    assert define("TIDE_X0") + 1 >= 20
    assert TIER['T'] == 2 and TIER['B'] == 1 and TIER['x'] == 1, TIER
    assert {'#', 'R', 'L', 'E', 'G', 'k', 'j', 'J', 'g', 'x'} <= NOPUSH, NOPUSH

    path = room.solve()
    assert path, "the Tidewell is not solvable"
    kinds = [a[0] for a in path]
    print(f"[tide] solved in {len(path) - 1} actions:")
    for a in path:
        print("   ", a)
    # Depth: the short cuts are closed. It takes both crates, a shot at the
    # Raise wheel from a raft or the jetty, high tide to pen the Jagger, two
    # turns of the Lower wheel, and a crate shoved back up the channel.
    assert len(path) - 1 >= 10, "the Tidewell has a short cut"
    assert 'shoot' in kinds and kinds.count('lower') >= 2 and kinds.count('push') >= 4
    # Without the Jagger on its ground (no high-tide insight) it would be
    # much shorter: that is the Jagger's job.
    relaxed = Room(ROWS)
    relaxed.walk = (lambda x, y, tide, crates, _w=relaxed.walk:
                    True if relaxed.at(x, y) == 'k' else _w(x, y, tide, crates))
    short = relaxed.solve()
    assert short and len(short) < len(path), "the Jagger guards nothing"
    print(f"[tide] PASS ({len(path) - 1} actions; {len(short) - 1} without the Jagger)")


if __name__ == "__main__":
    sys.exit(main())
