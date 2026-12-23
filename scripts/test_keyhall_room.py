#!/usr/bin/env python3
"""Keywright Hall (Void Sanctum key floor): its layout is solvable for
every bell phrase, and only the long way.

Parses the cell layout out of src/game/keyhall_room.c and runs a
breadth-first search over (hero cell, raised colour, crate cell, keys in
hand, open doors, keys on stands, phrase progress) with the room's rules:

- the bell plate (step or shot) plays the phrase; the note plates then
  answer a step or a shot in that order, and a wrong note starts it again;
  the fourth note sets the Heart key on its stand;
- an orb (step or shot) swaps the raised colour: amber barriers stand
  while amber is up, azure ones while azure is up; shots fly over floor
  and lowered barriers and stop at anything solid;
- the mirror crate stays in the hub, is pushed one cell at a time, and
  turns the sun window's beam (west to south); a lit obelisk sets the Moon
  key on its stand;
- a door takes its key; the vault is behind the Moon door.

The search runs once per phrase order (all 24) and reports the longest
shortest solution. With PyBoy and a built ROM it then enters the pocket in
Void Sanctum and drives the real cartridge through the same machine.

Run: python3 scripts/test_keyhall_room.py (layout only without PyBoy).
"""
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


STAGE = 8                       # bosses_beaten: Void Sanctum
SEEDS = (0xCAFE1234, 0x1818E811, 0x0BADF00D, 0x5EED5EED, 0x13579BDF,
         0x2468ACE0, 0x7EEDBEEF, 0x55AA55AA, 0x51A6D00D, 0xC0FFEE01)
FLOOR, WALL, FLOOR2, FLOOR3, PILLAR, CRYSTAL, RUBBLE = 1, 2, 19, 20, 21, 22, 23
SWITCH, SWITCH_ON, PATH, BLOCK, LOCKED = 33, 122, 36, 25, 126
SOLVED_BIT = 0x20
# keyhall_state_t field offsets (src/game/keyhall_room.h)
F = {name: i for i, name in enumerate((
    "col", "want", "ccx", "ccy", "held", "opened", "peds", "order", "prog",
    "flags", "play_i", "play_t", "lit_t", "beam_end", "seal0", "seal1"))}
KF_HEARD, KF_SEALED, KF_LIT = 1, 2, 8


def define(name):
    hdr = (ROOT / "src/game/keyhall_room.h").read_text()
    return int(re.search(rf"#define {name} (\d+)", hdr).group(1))


class Cart:
    def __init__(self, pb, tsa):
        self.pb, self.tsa = pb, tsa
        A = tsa.addr
        self.LIVE = A("_rime_live")
        self.S = A("_keyhall")
        self.TM, self.EXT, self.BOT = (A("_room_tilemap"),
                                       A("_room_world_extension"),
                                       A("_room_world_bottom"))
        self.X0, self.Y0 = define("KEYHALL_X0"), define("KEYHALL_Y0")

    def m(self, a):
        return self.pb.memory[a]

    def f(self, name):
        return self.m(self.S + F[name])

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

    def push(self, button, done, what):
        """Hold a direction until done(). PUSH_HOLD and DOOR_HOLD count game
        ticks, and a push can run at two frames a tick, so a fixed frame
        count is not enough on every build."""
        self.pb.button_press(button)
        for _ in range(60):
            self.tick()
            if done():
                break
        self.pb.button_release(button)
        self.tick(4)
        assert done(), what

    def open_door(self, button, bit, name):
        self.push(button, lambda: self.f("opened") & bit, f"the {name} door did not open")

    def shove(self, button, cell):
        self.push(button, lambda: (self.f("ccx"), self.f("ccy")) == cell,
                  f"the crate did not reach {cell}")

    def until(self, pred, frames, what):
        for _ in range(frames):
            if pred():
                self.tick(4)
                return
            self.tick()
        raise AssertionError(f"timed out: {what}")

    def enemies(self):
        EN = self.tsa.EN
        return [i for i in range(32) if self.m(EN + i * 28) == 2 and self.m(EN + i * 28 + 1) & 1]

    def clear_enemies(self):
        EN = self.tsa.EN
        for i in self.enemies():
            self.pb.memory[EN + i * 28 + 1] = 0

    def shot(self, x, y, vx=0, vy=0):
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
        from quintra_topology import keyhall_cell_candidates
    except ImportError as exc:      # no PyBoy: layout checks only
        print(f"[keyhall] ROM checks skipped ({exc})")
        return
    if not tsa.ROM.exists():
        print("[keyhall] ROM checks skipped (no ROM)")
        return
    live = None
    for seed in SEEDS:
        cands = keyhall_cell_candidates(seed, STAGE)
        if not cands:
            continue
        pb = tsa.generated_room(STAGE, seed, local_room=cands[0], keep_running=True)
        c = Cart(pb, tsa)
        if c.m(c.LIVE) == 9:
            live = (seed, cands[0])
            break
        pb.stop(save=False)
    assert live, "Keywright Hall never appeared on the test seeds"
    print(f"[keyhall] pocket in seed {live[0]:08X} cell {live[1]}")
    hall = Hall(ROWS)

    # Entry state.
    assert (c.f("ccx"), c.f("ccy")) == hall.crate0
    assert c.f("col") == 0 and c.f("held") == 0 and c.f("opened") == 0
    for (cx, cy), want in ((hall.crate0, BLOCK), ((5, 5), PILLAR), ((6, 6), PILLAR),
                           ((6, 7), FLOOR3), ((1, 4), FLOOR3), ((4, 4), LOCKED),
                           ((1, 5), LOCKED), ((6, 8), LOCKED), ((4, 2), CRYSTAL),
                           ((1, 7), CRYSTAL), ((0, 3), SWITCH), ((5, 0), SWITCH),
                           ((0, 0), FLOOR), ((4, 0), WALL)):
        assert c.cell_tile(cx, cy) == want, f"cell {(cx, cy)} tile {c.cell_tile(cx, cy)} != {want}"
    assert c.tile(c.X0, c.Y0 + 1) == FLOOR, "the doorway is shut"
    # Monsters stay in the room (they wait outside the pocket).
    print(f"[keyhall] {len(c.enemies())} monsters in the room at entry")
    c.clear_enemies()           # this contract checks the machine, not a fight
    c.tick(90)                  # the room-clear beat passes

    order = [(c.f("order") >> (2 * i)) & 3 for i in range(4)]
    assert sorted(order) == [0, 1, 2, 3], order
    notes = hall.notes
    # A note before the bell does nothing; then the bell plays the phrase.
    c.put(*notes[order[0]])
    c.tick(6)
    assert c.f("prog") == 0
    c.put(0, 3)
    c.until(lambda: c.f("play_i"), 60, "the bell playing the phrase")
    assert c.f("flags") & KF_HEARD
    c.put(0, 2)
    c.until(lambda: c.f("play_i") == 0, 400, "the phrase playback")
    # A wrong first note starts nothing; then the right order earns the
    # Heart. The gallery spout's bolt rings plates too, so hold it off here
    # (it is checked on its own below).
    hold_spout = lambda: c.pb.memory.__setitem__(c.S + 29, 250)
    hold_spout()
    c.put(*notes[order[1]])
    c.tick(30)
    assert c.f("prog") == 0
    c.put(6, 2) if notes[order[1]] != (6, 2) else c.put(6, 0)
    c.tick(20)
    for k, n in enumerate(order):
        hold_spout()
        if k == 3:
            # The last note rung by a shot from across the gallery.
            x, y = c.cell_px(*notes[n])
            c.shot(x + 4, y + 4)
            c.until(lambda: c.f("peds") & 1, 60, "the last note by a shot")
        else:
            c.put(*notes[n])
            c.until(lambda: c.f("prog") == k + 1, 60, f"note {k + 1} of the phrase")
            c.put(6, 2) if notes[n] != (6, 2) else c.put(6, 0)
            c.tick(10)
    assert c.f("peds") & 1, f"the phrase did not set the Heart key (prog {c.f('prog')})"
    c.put(*hall.find['p'][0])
    c.tick(4)
    assert c.f("held") & 1 and not c.f("peds") & 1, "the Heart key was not taken"

    # The mirror crate: two shoves into the window's row.
    c.put(3, 1)
    c.tick(2)
    c.shove("left", (1, 1))
    c.put(1, 0)
    c.tick(2)
    c.shove("down", (1, 2))
    c.tick(8)
    assert c.cell_tile(1, 3) == PATH, "the mirror did not turn the beam south"
    assert c.cell_tile(1, 4) == PATH and not c.f("flags") & KF_LIT

    # The Heart door, then the court's seal.
    c.put(3, 4)
    c.tick(2)
    c.open_door("right", 1, "Heart")
    assert not c.f("held") & 1, "the Heart door did not take its key"
    c.put(5, 4)
    c.tick(6)
    assert c.f("flags") & KF_SEALED, "the court did not seal"
    assert c.cell_tile(4, 4) == LOCKED
    c.clear_enemies()
    c.tick(6)
    assert not c.f("flags") & KF_SEALED and c.cell_tile(4, 4) == FLOOR, "the seal held"

    # An orb by step: azure up. The Star stand opens; the hub's azure
    # barrier stands in the beam.
    c.put(*hall.find['o'][0])
    c.tick(6)
    assert c.f("col") == 1, "the orb did not swap the colour"
    assert c.cell_tile(5, 5) == RUBBLE and c.cell_tile(1, 4) == CRYSTAL
    c.tick(8)
    assert c.cell_tile(1, 3) == PATH and c.cell_tile(1, 4) == CRYSTAL
    c.put(5, 6)
    c.tick(4)
    assert c.f("held") & 2, "the Star key was not taken"
    # Back in the hub: strike the orb through the open Heart door.
    c.put(3, 4)
    c.tick(4)
    x, y = c.cell_px(*hall.find['o'][0])
    c.shot(x + 4, y + 4)
    c.tick(4)
    assert c.f("col") == 0, "a shot at the orb did not swap the colour back"
    assert c.cell_tile(1, 4) == PATH
    # The Star door; the beam reaches the obelisk; a second of light.
    c.put(1, 4)
    c.tick(2)
    c.open_door("down", 2, "Star")
    c.put(0, 4)
    c.until(lambda: c.f("flags") & KF_LIT, 60, "the obelisk lighting")
    c.until(lambda: c.f("peds") & 4, 200, "the Moon key")
    c.put(*hall.find['k'][0])
    c.tick(4)
    assert c.f("held") & 4, "the Moon key was not taken"

    # The vault, back in the court.
    c.put(7, 8)
    c.tick(2)
    c.open_door("left", 16, "Moon")
    c.put(*hall.find['V'][0])
    c.tick(10)
    assert c.m(tsa.RS + 27) & SOLVED_BIT, "the solved bit was not set"
    assert c.cell_tile(5, 8) == SWITCH_ON

    # Monsters get in the way. A body in the beam blocks the light.
    EN = tsa.EN
    slot = next(i for i in range(32) if not c.m(EN + i * 28 + 1) & 1)
    c.put(2, 0)
    c.tick(20)
    assert c.f("flags") & KF_LIT
    bx, by = c.cell_px(1, 3)
    e = EN + slot * 28
    c.pb.memory[e] = 2
    for _ in range(12):         # hold it in the beam (its AI may walk)
        tsa.put16(c.pb, e + 3, bx)
        tsa.put16(c.pb, e + 7, by)
        c.pb.memory[e + 1] = 1
        c.tick(1)
    assert not c.f("flags") & KF_LIT, "a monster in the beam did not block it"
    c.pb.memory[e + 1] = 0
    c.until(lambda: c.f("flags") & KF_LIT, 40, "the beam after the monster left")
    # The gallery spout's bolt rings the plates in its row: with the
    # phrase 4-3-2-1 and its first note lit, the bolt's first plate ('2')
    # is the wrong note and the phrase starts again; with 2-1-... it rings
    # both in order and plays the first two notes for you.
    c.put(6, 1)
    c.tick(10)
    for order_byte, prog, want in ((3 | 2 << 2 | 1 << 4 | 0 << 6, 1, 0),
                                   (1 | 0 << 2 | 2 << 4 | 3 << 6, 0, 2)):
        c.pb.memory[c.S + F["order"]] = order_byte
        c.pb.memory[c.S + F["prog"]] = prog
        c.pb.memory[c.S + F["flags"]] |= KF_HEARD
        c.pb.memory[c.S + 30] = 1            # fire_n: next is the gallery's
        c.pb.memory[c.S + 29] = 2            # fire_t
        c.until(lambda: c.f("prog") != prog, 120, "the spout bolt ringing a plate")
        c.tick(40)
        assert c.f("prog") == want, f"spout bolt left the phrase at {c.f('prog')}, want {want}"
        c.pb.memory[c.S + 29] = 250
    # A hit while walking the phrase starts it again.
    c.pb.memory[c.S + F["prog"]] = 2
    c.pb.memory[tsa.PL + 2] = 4
    c.pb.memory[c.S + 31] = 6               # last_hp
    for _ in range(30):
        c.pb.tick()
        if c.f("prog") == 0:
            break
    assert c.f("prog") == 0, "a hit did not break the phrase"
    c.pb.stop(save=False)
    print("[keyhall] ROM PASS: bell phrase by step and shot, Heart key, mirror crate "
          "and beam, Heart door, court seal, orb by step and by shot, Star key "
          "and door, obelisk, Moon key, Moon door, vault; a monster in the beam, "
          "the spout's bolt on the plates and a hit all get in the way")


def main():
    hall = Hall(ROWS)
    worst = None
    for order in permutations(range(4)):
        path = solve(hall, order)
        assert path, f"order {order}: no solution"
        if worst is None or len(path) > len(worst[1]):
            worst = (order, path)
    order, path = worst
    print(f"[keyhall] all 24 phrase orders solvable; longest shortest solve "
          f"{len(path) - 1} moves (order {order})")
    rom_contract()
    return 0


if __name__ == "__main__":
    sys.exit(main())
