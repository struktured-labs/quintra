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

With PyBoy and a built ROM it then enters the pocket in Bloodmoon and
drives the real cartridge: a shove, the Raise wheel by step and by shot,
the currents carrying both crates to the plate and the jetty, the Jagger
retreating to its roost, the Lower wheel held twice, the gate opening, the
goal paying once, and walking out restoring the entry state.

Run: python3 scripts/test_tide_room.py (layout only without PyBoy).
"""
from collections import deque
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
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
    # The current's foam (enemy_new_draw.c) rides the path tide_room.h
    # names: east, then south, then west, every cell an arrow that points on.
    x0, y0, x1, y1, x2 = (define(f"TIDE_CUR_{n}") for n in ("X0", "Y0", "X1", "Y1", "X2"))
    run = ([((x, y0), '>') for x in range(x0, x1)] + [((x1, y), 'v') for y in range(y0, y1)]
           + [((x, y1), '<') for x in range(x1, x2, -1)])
    for (x, y), arrow in run:
        assert room.at(x, y) == arrow, f"current cell {(x, y)} is {room.at(x, y)!r}, want {arrow!r}"
    assert room.at(x2, y1) == 'P', "the current does not end on the weight plate"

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
    rom_contract()


# ---- the cartridge ----

STAGE = 7                       # bosses_beaten: Bloodmoon
SEEDS = (0xCAFE1234, 0x1818E811, 0x0BADF00D, 0x5EED5EED, 0x13579BDF,
         0x2468ACE0, 0x7EEDBEEF, 0x55AA55AA)
FLOOR, WALL, FLOOR2, FLOOR3, PILLAR = 1, 2, 19, 20, 21
SWITCH, SWITCH_ON = 33, 122
GRASS, PATH, WATER = 35, 36, 97
BLOCK = 25
SOLVED_BIT = 0x20


class Cart:
    def __init__(self, pb, tsa):
        self.pb, self.tsa = pb, tsa
        A = tsa.addr
        self.LIVE, self.CELL = A("_rime_live"), A("_rime_cell")
        self.S = A("_reach_queue") + 608
        self.JX, self.JY = A("_rime_jx"), A("_rime_jy")
        self.TM, self.EXT, self.BOT = (A("_room_tilemap"),
                                       A("_room_world_extension"),
                                       A("_room_world_bottom"))
        self.X0, self.Y0 = define("TIDE_X0"), define("TIDE_Y0")

    def m(self, a):
        return self.pb.memory[a]

    def tide(self):
        return self.m(self.S)

    def crates(self):
        return sorted((self.m(self.S + 1 + i), self.m(self.S + 3 + i))
                      for i in range(2))

    def tile(self, x, y):
        if y < 17:
            return self.m(self.TM + y * 20 + x) if x < 20 else self.m(self.EXT + y * 11 + x - 20)
        return self.m(self.BOT + (y - 17) * 31 + x)

    def cell_tile(self, cx, cy):
        return self.tile(self.X0 + 1 + 2 * cx, self.Y0 + 1 + 2 * cy)

    def cell_px(self, cx, cy):
        return (self.X0 + 1 + 2 * cx) * 8, (self.Y0 + 1 + 2 * cy) * 8

    def put(self, cx, cy):
        """Hero's feet mid-cell."""
        x, y = self.cell_px(cx, cy)
        self.tsa.put16(self.pb, self.tsa.PL + 9, x)
        self.tsa.put16(self.pb, self.tsa.PL + 11, y - 4)

    def safe(self):
        self.pb.memory[self.tsa.PL + 15] = 250
        self.pb.memory[self.tsa.PL + 2] = max(self.pb.memory[self.tsa.PL + 2], 6)

    def tick(self, n=1):
        for _ in range(n):
            self.safe()
            self.pb.tick()

    def shot(self, x, y):
        EN = self.tsa.EN
        free = next(i for i in range(31, -1, -1) if not self.m(EN + i * 28 + 1) & 1)
        e = EN + free * 28
        for k in range(28):
            self.pb.memory[e + k] = 0
        self.pb.memory[e] = 1
        self.tsa.put16(self.pb, e + 3, x)
        self.tsa.put16(self.pb, e + 7, y)
        self.pb.memory[e + 14] = 1
        self.pb.memory[e + 16] = 60
        self.pb.memory[e + 25] = 0x44
        self.pb.memory[e + 26] = 4
        self.pb.memory[e + 1] = 0x11
        self.tick(4)


def rom_contract():
    try:
        import test_stage_archetypes as tsa
        from quintra_topology import tide_cell_candidates
    except ImportError as exc:      # no PyBoy: layout checks only
        print(f"[tide] ROM checks skipped ({exc})")
        return
    if not tsa.ROM.exists():
        print("[tide] ROM checks skipped (no ROM)")
        return
    live = None
    for seed in SEEDS:
        cands = tide_cell_candidates(seed, STAGE)
        if not cands:
            continue
        pb = tsa.generated_room(STAGE, seed, local_room=cands[0], keep_running=True)
        c = Cart(pb, tsa)
        if c.m(c.LIVE) == 8:
            live = (seed, cands[0])
            break
        pb.stop(save=False)
    assert live, "the Tidewell never appeared on the test seeds"
    print(f"[tide] pocket in seed {live[0]:08X} cell {live[1]}")

    # Entry state.
    assert c.tide() == 0 and c.crates() == [(1, 1), (3, 1)], (c.tide(), c.crates())
    for (cx, cy), want in (((1, 1), BLOCK), ((3, 1), BLOCK), ((4, 0), SWITCH),
                           ((1, 7), SWITCH_ON), ((1, 4), PILLAR), ((1, 8), GRASS),
                           ((2, 5), FLOOR3), ((0, 2), FLOOR2), ((0, 0), FLOOR),
                           ((0, 3), WALL), ((1, 6), PILLAR)):
        assert c.cell_tile(cx, cy) == want, f"cell {(cx, cy)} tile {c.cell_tile(cx, cy)} != {want}"
    assert c.tile(c.X0, c.Y0 + 1) == FLOOR, "the doorway is shut"
    assert (c.m(c.JX), c.m(c.JY)) == c.cell_px(2, 7), "the Jagger is not on its ground"

    # A shove: from (0, 1) push east into the crate at (1, 1).
    c.put(0, 1)
    c.tick(2)
    c.pb.button_press("right")
    c.tick(40)
    c.pb.button_release("right")
    c.tick(4)
    assert (2, 1) in c.crates(), f"the shove did not move the crate: {c.crates()}"
    # Put both crates in the east current by hand (the solver covers the
    # shoving route), then raise the tide by stepping on the wheel.
    S = c.S
    c.pb.memory[S + 1], c.pb.memory[S + 3] = 1, 3
    c.pb.memory[S + 2], c.pb.memory[S + 4] = 3, 3
    c.put(3, 0)
    c.tick(2)
    c.put(4, 0)
    c.tick(4)
    assert c.tide() == 1, f"stepping on the Raise wheel left tide {c.tide()}"
    assert c.cell_tile(2, 5) == WATER and c.cell_tile(0, 2) == FLOOR2
    # A swimmer (a Picsean) is turned back at the water's edge.
    cls = c.m(tsa.PL)
    c.pb.memory[tsa.PL] = 3
    c.put(2, 4)
    c.tick(2)
    c.put(2, 5)
    c.tick(6)
    feet = ((c.m(tsa.PL + 9) | c.m(tsa.PL + 10) << 8) + 8) // 8, \
        ((c.m(tsa.PL + 11) | c.m(tsa.PL + 12) << 8) + 12) // 8
    assert c.tile(*feet) != WATER, f"a Picsean swam into the Tidewell at tile {feet}"
    c.pb.memory[tsa.PL] = cls
    c.put(0, 0)
    c.tick(20 * 14)
    assert c.crates() == [(3, 7), (4, 7)], f"the currents left crates at {c.crates()}"
    assert c.cell_tile(3, 7) == PATH and c.cell_tile(4, 7) == PATH
    # High tide by a shot at the wheel; the Jagger walks to its roost.
    x, y = c.cell_px(4, 0)
    c.shot(x + 4, y + 4)
    assert c.tide() == 2, f"a shot at the Raise wheel left tide {c.tide()}"
    assert c.cell_tile(0, 2) == WATER and c.cell_tile(4, 0) == SWITCH_ON
    c.tick(90)
    assert (c.m(c.JX), c.m(c.JY)) == c.cell_px(1, 6), "the Jagger did not retreat"
    # The Lower wheel, held: two turns.
    c.put(1, 7)
    c.tick(4)
    assert c.tide() == 1, f"stepping on the Lower wheel left tide {c.tide()}"
    # The wheel repeats every 60 game ticks; lag frames stretch that, so
    # wait for the turn instead of counting frames.
    for _ in range(160):
        c.tick(1)
        if c.tide() == 0:
            break
    # A frame can end mid-rewrite (the game lags under the spouts), so let
    # the turn finish before reading tiles.
    c.tick(4)
    assert c.tide() == 0, f"holding the Lower wheel left tide {c.tide()}"
    assert c.cell_tile(1, 4) == FLOOR, "the moon gate did not open"
    assert c.cell_tile(3, 7) == BLOCK, "the plate crate did not settle"
    # The goal pays once.
    c.put(0, 4)
    c.tick(10)
    assert c.m(tsa.RS + 27) & SOLVED_BIT, "the solved bit was not set"
    assert c.cell_tile(0, 4) == SWITCH_ON, "the goal did not light"
    # Walking out restores the entry state; the goal stays lit.
    c.put(-3, 0)
    c.tick(6)
    assert c.tide() == 0 and c.crates() == [(1, 1), (3, 1)], (c.tide(), c.crates())
    assert c.cell_tile(1, 4) == PILLAR and c.cell_tile(0, 4) == SWITCH_ON
    c.pb.stop(save=False)
    print("[tide] ROM PASS: shove, wheels by step, hold and shot, currents, a "
          "swimmer turned back, "
          "Jagger roost, gate, goal, walk-out restore")


if __name__ == "__main__":
    sys.exit(main())
