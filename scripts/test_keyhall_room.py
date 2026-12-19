#!/usr/bin/env python3
"""Keywright Hall solver (draft)."""
from collections import deque
from itertools import permutations
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/keyhall_room.c").read_text()
layout = re.search(r"KEYHALL-LAYOUT-BEGIN(.*?)KEYHALL-LAYOUT-END", SRC, re.S).group(1)
ROWS = re.findall(r'^\s*"([^"]+)",', layout, re.M)

HEART, STAR, MOON = 1, 2, 4
DOOR_KEY = {'H': HEART, 'h': HEART, 'S': STAR, 'M': MOON, 'm': MOON}
DOORS = 'HhSMm'
DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))


class Hall:
    def __init__(self, rows):
        self.g = [list(r) for r in rows]
        self.h, self.w = len(self.g), len(self.g[0])
        self.find = {}
        for y, r in enumerate(self.g):
            for x, c in enumerate(r):
                self.find.setdefault(c, []).append((x, y))
        self.crate0 = self.find['c'][0]
        self.notes = [self.find[str(i + 1)][0] for i in range(4)]
        self.door_bit = {p: 1 << i for i, p in enumerate(
            sorted(p for d in DOORS for p in self.find.get(d, [])))}

    def at(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.g[y][x]
        return '#'

    def in_hub(self, x, y):
        return x <= 3 and y <= 4

    # Raised colour: 0 amber up (azure down), 1 azure up (amber down).
    def solid(self, x, y, col, crate, opened):
        c = self.at(x, y)
        if c in '#WO':
            return True
        if c == 'a':
            return col == 0
        if c == 'z':
            return col == 1
        if c in DOORS:
            return not (opened & self.door_bit[(x, y)])
        return (x, y) == crate

    def beam_lit(self, col, crate, opened):
        (x, y), (dx, dy) = self.find['W'][0], (-1, 0)
        for _ in range(64):
            x, y = x + dx, y + dy
            c = self.at(x, y)
            if c == 'O':
                return True
            if (x, y) == crate:
                # '/' mirror: west -> south, south -> west, east -> north,
                # north -> east.
                dx, dy = -dy, -dx
                continue
            if self.solid(x, y, col, crate, opened):
                return False
        return False


def solve(hall, order):
    """BFS. State: hero, colour, crate, held, opened, peds, prog, heard,
    taken (ped one-shots)."""
    start = (hall.find['E'][0], 0, hall.crate0, 0, 0, STAR, 0, 0)
    goal = hall.find['V'][0]
    prev = {start: None}
    q = deque([start])

    def note_ring(i, prog, heard, peds, held):
        if not heard:
            return prog, peds
        want = order[prog]
        lit = set(order[:prog])
        if i in lit:
            return prog, peds
        if i != want:
            return 0, peds
        prog += 1
        if prog == 4:
            prog = 0
            if not (held & HEART):
                peds |= HEART
        return prog, peds

    def arrive(s, x, y, how):
        (hx, hy), col, crate, held, opened, peds, prog, heard = s
        c = hall.at(x, y)
        if c == 'o':
            col ^= 1
        elif c == 'b':
            heard, prog = 1, 0
        elif c in '1234':
            prog, peds = note_ring(int(c) - 1, prog, heard, peds, held)
        elif c == 'p' and peds & HEART and not held & HEART:
            peds &= ~HEART; held |= HEART
        elif c == 's' and peds & STAR and not held & STAR:
            peds &= ~STAR; held |= STAR
        elif c == 'k' and peds & MOON and not held & MOON:
            peds &= ~MOON; held |= MOON
        # Moon pedestal fills while the beam is lit.
        if not held & MOON and not peds & MOON and hall.beam_lit(col, crate, opened):
            mb = [hall.door_bit[p] for p in hall.find['M'] + hall.find['m']]
            if not all(opened & b for b in mb):
                peds |= MOON
        return ((x, y), col, crate, held, opened, peds, prog, heard)

    while q:
        s = q.popleft()
        (hx, hy), col, crate, held, opened, peds, prog, heard = s
        if (hx, hy) == goal:
            path = []
            while s is not None:
                path.append(s)
                s = prev[s]
            return path[::-1]
        nxt = []
        for dx, dy in DIRS:
            nx, ny = hx + dx, hy + dy
            c = hall.at(nx, ny)
            if (nx, ny) == crate:
                bx, by = nx + dx, ny + dy
                if (hall.in_hub(bx, by) and hall.at(bx, by) in '.c'
                        and (bx, by) != (hx, hy)):
                    s2 = arrive(((hx, hy), col, (bx, by), held, opened, peds, prog, heard),
                                nx, ny, 'push')
                    nxt.append((s2, f'push {dx},{dy}'))
                continue
            if c in DOORS and not opened & hall.door_bit[(nx, ny)]:
                k = DOOR_KEY[c]
                if held & k:
                    nxt.append((((hx, hy), col, crate, held & ~k,
                                 opened | hall.door_bit[(nx, ny)], peds, prog, heard),
                                f'open {c}'))
                continue
            if hall.solid(nx, ny, col, crate, opened):
                continue
            nxt.append((arrive(s, nx, ny, 'walk'), 'walk'))
            # Shots: from a non-barrier cell, the first fixture in line.
        if hall.at(hx, hy) not in 'az':
            for dx, dy in DIRS:
                x, y = hx, hy
                for _ in range(16):
                    x, y = x + dx, y + dy
                    c = hall.at(x, y)
                    if hall.solid(x, y, col, crate, opened):
                        break
                    if c == 'o':
                        s2 = ((hx, hy), col ^ 1, crate, held, opened, peds, prog, heard)
                        nxt.append((s2, f'shoot orb {x},{y}'))
                        break
                    if c in '1234':
                        p2, pd2 = note_ring(int(c) - 1, prog, heard, peds, held)
                        nxt.append((((hx, hy), col, crate, held, opened, pd2, p2, heard),
                                    f'shoot note {c}'))
                        break
                    if c == 'b':
                        nxt.append((((hx, hy), col, crate, held, opened, peds, 0, 1),
                                    'shoot bell'))
                        break
        for s2, _ in nxt:
            if s2 not in prev:
                prev[s2] = s
                q.append(s2)
    return None


def main():
    hall = Hall(ROWS)
    worst = None
    for order in permutations(range(4)):
        path = solve(hall, order)
        assert path, f"order {order}: no solution"
        if worst is None or len(path) > len(worst[1]):
            worst = (order, path)
    order, path = worst
    print(f"all 24 phrase orders solvable; longest shortest: {len(path) - 1} moves (order {order})")
    for s in path:
        print(s)


if __name__ == "__main__":
    main()
