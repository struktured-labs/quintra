#!/usr/bin/env python3
"""ROM regression: Golden Temple's Tone Path (#1013), an optional pocket.

A port of the hidden-path tone-block puzzle (#177) onto the shared pocket
hooks. A 2x2 crate is shoved along a six-note phrase from a ROM bank; each
direction is a pitch (W C5, S D5, N E5, E G5) and every phrase cadences West
onto a gold socket. This proves headlessly that
  * every bank phrase is legal (six notes, ends West, a jog, no revisited
    origin) and its whole route fits the court with room to push it,
  * the pocket is generated on every sampled seed, in the cell the Python
    mirror names, the phrase is the one the seed and cell pick, and the
    entrance is reachable from the field's doors,
  * a shove needs 10 frames of contact, a correct shove moves the crate one
    tile, and a wrong one is a miss: the crate snaps back, HP is untouched,
  * walking up to the socket starts the phrase teaser; Echo Chime plays it
    on demand; 3 misses flash the next cell, 6 shimmer the rest of the route,
    and a flash never touches the collision map,
  * seating the crate opens the vault gate, and the vault plate restores HP
    and MP once per room build,
  * walking out, the reset plate and Pack RESET ROOM restore the entry
    state (the payout stays spent), and there is no solved bit.
"""
import os
import re
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import crux_cell_candidates  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STAGE = 6                                    # bosses_beaten: Golden Temple
SEED = int(os.environ.get("TONE_SEED", "0xCAFE1234"), 16)
EXTRA_SEEDS = (0x1818E811, 0x0BADF00D, 0x5EED5EED, 0x00C0FFEE)
PUZZLE_RIME_ROOM = 7
LIVE_TONE = 7
X0, Y0, W, H = 16, 12, 14, 18
SOCKET = (4, 6)
GATE = (8, 13)
GOAL = (10, 14)
PLATE = (1, 15)
FLOOR, FLOOR2, WALL, SWITCH, PRESSED, LOCKED = 1, 19, 2, 33, 122, 126
BLOCK, BLOCK_TR, BLOCK_BL, BLOCK_BR = 25, 28, 29, 30
CRATE = (BLOCK, BLOCK_TR, BLOCK_BL, BLOCK_BR)
TOOL_CHIME, TOOL_RESET_ROW = 1, 4
ITEM_CHIME = 41
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
BUTTON = {"N": "up", "E": "right", "S": "down", "W": "left"}
PUSH_HOLD = 10
# Feet in local cell (2, 8): two tiles from the socket, clear of any crate.
NEAR_SOCKET = ((X0 + 1) * 8, (Y0 + 8) * 8 - 12)

A = tsa.addr
RS, PL, EN = tsa.RS, tsa.PL, tsa.EN
LIVE, CELL, RESETS = A("_rime_live"), A("_rime_cell"), A("_rime_resets")
KIND = A("_room_puzzle_kind")
SCREEN = A("_loop_current_screen")
FRAME = A("_loop_frame_counter")
SEL = A("_selected_tool")
TM, EXT, BOT = (A("_room_tilemap"), A("_room_world_extension"),
                A("_room_world_bottom"))
PUZZLES = RS + 27                            # run_state.dungeon_puzzles
SOLVED_BIT = 0x20

# tone_state_t (tone_room.h) borrows the spawn flood's tail at byte 620.
TS = A("_reach_queue") + 620
(PHRASE, PROGRESS, CX, CY, SX, SY, MISSES, PAID, TEASERS, FLASHES,
 PUSH_DIR, PUSH_T, ON_PLATE, NEAR, TEASER_CD, TEASER_STEP, TEASER_T,
 FLASH_T, FLASH_X, FLASH_Y, LECTURE, INSIDE) = (TS + i for i in range(22))


def block(name):
    src = (ROOT / "src/game/tone_room.c").read_text()
    body = src.split(f"{name}-BEGIN")[1].split(f"{name}-END")[0]
    return re.findall(r'^\s*"([^"]+)"', body, re.M)


LAYOUT = block("TONE-LAYOUT")
BANK = block("TONE-BANK")
assert len(LAYOUT) == H and all(len(r) == W for r in LAYOUT), (
    f"layout is {len(LAYOUT)} rows of {sorted({len(r) for r in LAYOUT})}")
assert len(BANK) == 8, f"bank has {len(BANK)} phrases"


def route(phrase):
    """Crate origins from the start to the socket, start first."""
    x, y = SOCKET
    for d in reversed(phrase):
        x, y = x - DIRS[d][0], y - DIRS[d][1]
    out = [(x, y)]
    for d in phrase:
        x, y = x + DIRS[d][0], y + DIRS[d][1]
        out.append((x, y))
    return out


def court(x, y):
    return 0 <= x < W and 0 <= y < H and LAYOUT[y][x] == "."


def check_bank():
    for p in BANK:
        assert len(p) == 6 and set(p) <= set("NESW"), p
        assert p[-1] == "W", f"{p} does not cadence West"
        assert any({"N": "S", "S": "N", "E": "W", "W": "E"}[d] in p
                   for d in p), f"{p} has no jog"
        pts = route(p)
        assert len(set(pts)) == len(pts), f"{p} revisits an origin"
        assert pts[-1] == SOCKET
        sx, sy = pts[0]
        assert abs(sx - SOCKET[0]) >= 2 or abs(sy - SOCKET[1]) >= 2, \
            f"{p} starts on the socket"
        for i, (x, y) in enumerate(pts):
            for cx in (x, x + 1):
                for cy in (y, y + 1):
                    assert court(cx, cy), f"{p} step {i} leaves the court"
            if i == len(p):
                break
            dx, dy = DIRS[p[i]]
            # The hero's 16x16 body must fit on the far side to push.
            for k in (0, 1):
                if dx:
                    for bx in ((x + 2, x + 3) if dx < 0 else (x - 2, x - 1)):
                        assert court(bx, y + k), \
                            f"{p} step {i}: no room east/west to push"
                else:
                    for by in ((y + 2, y + 3) if dy < 0 else (y - 2, y - 1)):
                        assert court(x + k, by), \
                            f"{p} step {i}: no room north/south to push"
    # No crate position may touch the court gap (row 12) or the hall.
    rows = {y for p in BANK for (_, y) in route(p)}
    assert max(rows) + 1 < 12, "a crate can block the court's gap"
    return {p: "".join({"W": "C", "S": "D", "N": "E", "E": "G"}[d] for d in p)
            for p in BANK}


def no_softlock():
    """Every floor cell, with the gate shut or open, reaches the entrance."""
    def walk(c, gate):
        return c in ".RG" or (c == "g" and gate)

    for gate in (0, 1):
        start = (0, 13)
        seen, q = {start}, deque([start])
        while q:
            x, y = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in seen \
                        and walk(LAYOUT[ny][nx], gate):
                    seen.add((nx, ny))
                    q.append((nx, ny))
        vault = {(x, y) for y in range(13, H) for x in range(9, 13)
                 if LAYOUT[y][x] in ".G"}
        floor = {(x, y) for y in range(H) for x in range(W)
                 if walk(LAYOUT[y][x], gate)} - (set() if gate else vault)
        assert floor <= seen, f"cells cut off (gate {gate}): {floor - seen}"
        if not gate:
            assert not (vault & seen), "the vault is open with the gate shut"


class Run:
    def __init__(self, pb):
        self.pb = pb

    def m(self, a):
        return self.pb.memory[a]

    def pos(self):
        mem = self.pb.memory
        return (mem[PL + 9] | mem[PL + 10] << 8,
                mem[PL + 11] | mem[PL + 12] << 8)

    def cell(self):
        x, y = self.pos()
        return ((x + 8) >> 3) - X0, ((y + 12) >> 3) - Y0

    def set_pos(self, x, y):
        tsa.put16(self.pb, PL + 9, x)
        tsa.put16(self.pb, PL + 11, y)

    def hp(self):
        return self.m(PL + 2)

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()

    def crate(self):
        return self.m(CX), self.m(CY)

    def press(self, btn, held=5, rel=6):
        self.pb.button_press(btn)
        self.tick(held)
        self.pb.button_release(btn)
        self.tick(rel)

    def pack(self, tool):
        self.press("start")
        assert self.m(SCREEN) == 9, "START did not open the Pack"
        f0 = self.m(FRAME)
        for _ in range(240):
            if self.m(FRAME) != f0:
                break
            self.tick()
        for _ in range(24):
            if self.m(SEL) == tool:
                break
            self.press("left")
        assert self.m(SEL) == tool, f"Pack focus {self.m(SEL)} != {tool}"
        self.pb.button_press("a")
        self.tick(5)
        self.pb.button_release("a")
        resume = None
        for _ in range(300):
            self.tick()
            if self.m(SCREEN) == 5 and resume is None:
                resume = self.m(FRAME)
            elif resume is not None and self.m(FRAME) != resume \
                    and self.pb.memory[0xFF40] & 0x80:
                break
        self.tick(2)
        assert self.m(SCREEN) == 5, "Pack did not resume the room"

    def stand_to_push(self, d):
        """Put the hero just off the crate's far side, square to it."""
        cx, cy = self.crate()
        px, py = (X0 + cx) * 8, (Y0 + cy) * 8
        if d == "W":
            self.set_pos(px + 16 + 2, py - 9 + 4)
        elif d == "E":
            self.set_pos(px - 16 - 2, py - 9 + 4)
        elif d == "N":
            # Flush: a crate on row 8 leaves exactly rows 10..11 below it,
            # and a 2 px gap would put the hero's feet in the row-12 wall.
            self.set_pos(px, py + 16)
        else:
            self.set_pos(px, py - 16 - 2)
        self.pb.memory[PL + 15] = 0
        self.tick(2)

    def shove(self, d, limit=90):
        """Hold toward the crate until it answers. Returns frames held."""
        self.stand_to_push(d)
        prog, miss = self.m(PROGRESS), self.m(MISSES)
        self.pb.button_press(BUTTON[d])
        n = 0
        for n in range(1, limit + 1):
            self.tick()
            if self.m(PROGRESS) != prog or self.m(MISSES) != miss:
                break
        self.pb.button_release(BUTTON[d])
        # The answer spans frames (sting, repaint, flash: vblank waits).
        self.tick(8)
        assert self.m(PROGRESS) != prog or self.m(MISSES) != miss, \
            f"the crate never answered a {d} shove from {self.crate()}"
        return n


def world_tiles(pb):
    mem = pb.memory
    grid = [[0] * 31 for _ in range(31)]
    for y in range(31):
        for x in range(31):
            if y < 17:
                grid[y][x] = (mem[TM + y * 20 + x] if x < 20
                              else mem[EXT + y * 11 + x - 20])
            else:
                grid[y][x] = mem[BOT + (y - 17) * 31 + x]
    return grid


def expect_grid(crate, gate_open, paid):
    want = {}
    for ly, row in enumerate(LAYOUT):
        for lx, c in enumerate(row):
            t = {"#": WALL, ".": FLOOR, "R": SWITCH,
                 "g": FLOOR if gate_open else LOCKED,
                 "G": PRESSED if paid else SWITCH}[c]
            dx, dy = lx - crate[0], ly - crate[1]
            if c == "." and 0 <= dx < 2 and 0 <= dy < 2:
                t = CRATE[dy * 2 + dx]
            want[(lx, ly)] = t
    return want


def check_tiles(r, crate, gate_open=False, paid=False):
    grid = world_tiles(r.pb)
    for (lx, ly), t in expect_grid(crate, gate_open, paid).items():
        got = grid[Y0 + ly][X0 + lx]
        assert got == t, f"cell {lx},{ly} is tile {got}, not {t}"
    return grid


def check_doors(grid):
    """The pocket entrance is reachable from every open edge of the field."""
    def walk(t):
        return t not in tsa.HARD_SCENERY and t not in (WALL, LOCKED) + CRATE
    start = (X0, Y0 + 13)
    seen, q = {start}, deque([start])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < 31 and 0 <= ny < 31 and (nx, ny) not in seen \
                    and walk(grid[ny][nx]):
                seen.add((nx, ny))
                q.append((nx, ny))
    doors = [(x, y) for y in range(31) for x in range(31)
             if grid[y][x] == 3 and (x in (0, 30) or y in (0, 30))]
    assert doors, "the field has no doors"
    missing = [d for d in doors if d not in seen]
    assert not missing, f"doors cut off from the pocket entrance: {missing}"
    return len(doors)


def hostiles(r):
    return sum(1 for i in range(32)
               if r.m(EN + i * 28 + 1) & 1
               and (r.m(EN + i * 28) == 2
                    or (r.m(EN + i * 28) == 1
                        and not r.m(EN + i * 28 + 1) & 0x10)))


def expect_phrase(seed, cell):
    return ((seed & 0xFF) ^ ((seed >> 8) & 0xFF) ^ cell) & 7


def open_room(seed):
    cands = crux_cell_candidates(seed, STAGE)
    assert cands, "no Tone Path candidate cell"
    pb = tsa.generated_room(STAGE, seed, local_room=cands[0],
                            keep_running=True)
    real = pb.memory[CELL]
    assert real == cands[0], (
        f"_rime_cell {real} is not the mirrored cell {cands[0]}")
    assert pb.memory[KIND] == PUZZLE_RIME_ROOM, (
        f"room_puzzle_kind={pb.memory[KIND]} (cell {real})")
    assert pb.memory[LIVE] == LIVE_TONE, f"rime_live={pb.memory[LIVE]}"
    r = Run(pb)
    want = expect_phrase(seed, real)
    assert r.m(PHRASE) == want, f"phrase {r.m(PHRASE)} != {want}"
    pts = route(BANK[want])
    assert (r.m(SX), r.m(SY)) == pts[0] == r.crate(), (
        f"crate {r.crate()} start {(r.m(SX), r.m(SY))} route {pts[0]}")
    return r, real


def wait_for(r, cond, limit):
    for _ in range(limit):
        if cond():
            return True
        r.tick()
    return cond()


def wrong_dir(r, phrase):
    """A shove that is legal on the floor but not the phrase's next note."""
    want = phrase[r.m(PROGRESS)]
    cx, cy = r.crate()
    for d in "NESW":
        if d == want:
            continue
        dx, dy = DIRS[d]
        nx, ny = cx + dx, cy + dy
        if all(court(nx + i, ny + j) for i in (0, 1) for j in (0, 1)):
            return d
    raise AssertionError("no wrong shove available")


def main():
    notes = check_bank()
    no_softlock()
    print(f"  bank: {len(notes)} legal phrases ("
          + ", ".join(f"{p}={n}" for p, n in notes.items()) + ")")

    seen = {}
    for seed in EXTRA_SEEDS:
        r, cell = open_room(seed)
        grid = check_tiles(r, r.crate())
        seen[seed] = (cell, r.m(PHRASE), check_doors(grid))
        assert hostiles(r) == 0, "the pocket room kept hostiles"
        # Every seed's own route can be played: 0x0BADF00D starts its crate
        # on row 8, where only rows 10..11 are left to push north from (#1036).
        phrase_x = BANK[r.m(PHRASE)]
        for d in phrase_x:
            r.shove(d)
        assert r.m(PROGRESS) == 6 and r.crate() == SOCKET, \
            f"seed {seed:08X}: {phrase_x} stopped at {r.m(PROGRESS)}"
        r.pb.stop(save=False)
    print("  pocket present and its phrase solvable on every seed: " + ", ".join(
        f"{s:08X} cell {c} phrase {p} ({d} doors)"
        for s, (c, p, d) in seen.items()))

    r, cell = open_room(SEED)
    phrase = BANK[r.m(PHRASE)]
    pts = route(phrase)
    check_doors(check_tiles(r, pts[0]))
    assert not r.m(PUZZLES) & SOLVED_BIT, "solved bit set on entry"
    assert hostiles(r) == 0, "the pocket room kept hostiles"
    print(f"  seed {SEED:08X}: cell {cell}, phrase {phrase} ({notes[phrase]})"
          f", crate starts at {pts[0]}")

    # --- the approach teaser: the socket sings once the hero comes near.
    r.set_pos(*((X0 + 10) * 8, (Y0 + 2) * 8))
    r.tick(4)
    t0 = r.m(TEASERS)
    r.set_pos(*NEAR_SOCKET)
    assert wait_for(r, lambda: r.m(TEASERS) == t0 + 1, 10), "no teaser"
    assert wait_for(r, lambda: r.m(TEASER_STEP) == 6, 6 * 24 + 4), \
        f"the teaser stalled at note {r.m(TEASER_STEP)}"
    assert wait_for(r, lambda: r.m(TEASER_STEP) == 0xFF, 30)
    # Stepping away and back inside the cooldown stays quiet.
    r.set_pos((X0 + 11) * 8, (Y0 + 1) * 8)
    r.tick(2)
    r.set_pos(*NEAR_SOCKET)
    r.tick(4)
    assert r.m(TEASERS) == t0 + 1, "the teaser ignored its cooldown"
    print("  the socket sings the six-note phrase on approach, then rests")

    # --- a shove needs ten frames of contact; a correct one moves a tile.
    hp0 = r.hp()
    held = r.shove(phrase[0])
    assert r.m(PROGRESS) == 1 and r.crate() == pts[1], \
        f"after a correct shove: progress {r.m(PROGRESS)} crate {r.crate()}"
    assert held >= PUSH_HOLD - 2, f"the crate moved after {held} frames"
    check_tiles(r, pts[1])
    # --- a wrong shove: back to the start, HP untouched.
    d = wrong_dir(r, phrase)
    r.shove(d)
    assert r.m(MISSES) == 1 and r.m(PROGRESS) == 0, \
        f"misses {r.m(MISSES)} progress {r.m(PROGRESS)}"
    assert r.crate() == pts[0], f"the crate did not snap back: {r.crate()}"
    check_tiles(r, pts[0])
    assert r.hp() == hp0, "a miss cost HP"
    hx, hy = r.pos()
    bx, by = (X0 + pts[0][0]) * 8, (Y0 + pts[0][1]) * 8
    assert not (hx + 11 > bx and hx + 5 < bx + 16
                and hy + 15 > by and hy + 9 < by + 16), \
        "the snapped-back crate landed on the hero"
    print(f"  a shove takes {held} frames of contact; a wrong one snaps the"
          " crate back with no HP cost")

    # --- three misses: the next cell flashes, VRAM only.
    for _ in range(2):
        r.shove(wrong_dir(r, phrase))
    assert r.m(MISSES) == 3
    assert r.m(FLASH_T) > 0 and (r.m(FLASH_X), r.m(FLASH_Y)) == pts[1], (
        f"flash {r.m(FLASH_T)} at {(r.m(FLASH_X), r.m(FLASH_Y))},"
        f" want {pts[1]}")
    check_tiles(r, pts[0])                 # the collision map is untouched
    f0 = r.m(FLASHES)
    assert wait_for(r, lambda: r.m(FLASH_T) == 0, 30), "the flash stuck"
    # Past three misses each correct shove lights the next cell too.
    r.shove(phrase[0])
    assert r.m(FLASHES) == f0 + 1 and (r.m(FLASH_X), r.m(FLASH_Y)) == pts[2]
    r.shove(wrong_dir(r, phrase))
    print("  three misses flash the next cell (the map is untouched)")

    # --- six misses: the shimmer walks the rest of the route once.
    while r.m(MISSES) < 6:
        r.shove(wrong_dir(r, phrase))
    f0 = r.m(FLASHES)
    assert wait_for(r, lambda: r.m(LECTURE) == 0 and r.m(FLASH_T) == 0,
                    7 * 14 + 20), "the shimmer never ended"
    assert r.m(FLASHES) - f0 >= 5, f"shimmer showed {r.m(FLASHES) - f0} cells"
    check_tiles(r, pts[0])
    print(f"  six misses shimmer the route ({r.m(FLASHES) - f0} more cells)")

    # --- Echo Chime plays the phrase on demand.
    t0 = r.m(TEASERS)
    r.pb.memory[PL + 24] = ITEM_CHIME
    r.set_pos((X0 + 11) * 8, (Y0 + 10) * 8)
    r.tick(2)
    r.pack(TOOL_CHIME)
    assert r.m(PL + 24) == 0xFF, "the chime charge was not spent"
    assert r.m(TEASERS) == t0 + 1, "Echo Chime did not play the phrase"
    assert wait_for(r, lambda: r.m(TEASER_STEP) == 0xFF, 40 + 6 * 24 + 4)
    print("  Echo Chime plays the phrase")

    # --- the whole phrase seats the crate and opens the gate.
    for i, d in enumerate(phrase):
        r.shove(d)
        assert r.m(PROGRESS) == i + 1 and r.crate() == pts[i + 1], \
            f"step {i} ({d}): progress {r.m(PROGRESS)} crate {r.crate()}"
    check_tiles(r, SOCKET, gate_open=True)
    # A seated crate no longer moves.
    r.stand_to_push("S")
    r.pb.button_press("down")
    r.tick(40)
    r.pb.button_release("down")
    assert r.crate() == SOCKET and r.m(PROGRESS) == 6
    print(f"  the phrase {phrase} seats the crate; the vault gate opens")

    # --- the vault plate restores HP and MP, once.
    r.pb.memory[PL + 2] = 2
    r.pb.memory[PL + 4] = 0
    r.set_pos((X0 + 6) * 8, (Y0 + 13) * 8 - 8)
    r.pb.memory[PL + 15] = 200
    r.set_pos((X0 + GOAL[0]) * 8, (Y0 + GOAL[1]) * 8 - 6)
    assert wait_for(r, lambda: r.m(PAID) == 1, 10), "the vault did not pay"
    r.tick(8)                              # HUD and plate repaint
    assert r.hp() == r.m(PL + 1) and r.m(PL + 4) == r.m(PL + 3), (
        f"vault: hp {r.hp()}/{r.m(PL + 1)} mp {r.m(PL + 4)}/{r.m(PL + 3)}")
    check_tiles(r, SOCKET, gate_open=True, paid=True)
    r.pb.memory[PL + 2] = 2
    r.set_pos((X0 + 11) * 8, (Y0 + 12) * 8)
    r.tick(4)
    r.set_pos((X0 + GOAL[0]) * 8, (Y0 + GOAL[1]) * 8 - 6)
    r.tick(10)
    assert r.hp() == 2, "the vault paid twice"
    assert not r.m(PUZZLES) & SOLVED_BIT, "the pocket set a solved bit"
    print("  the vault plate restores HP and MP once per room build")

    # --- walking out restores the entry state; the payout stays spent.
    r.set_pos((X0 - 3) * 8, (Y0 + 13) * 8 - 4)
    r.tick(4)
    assert r.m(PROGRESS) == 0 and r.crate() == pts[0] and r.m(MISSES) == 0
    check_tiles(r, pts[0], paid=True)
    print("  walking out restores the court (the vault stays spent)")

    # --- the reset plate restores it from inside.
    resets = r.m(RESETS)
    r.shove(phrase[0])
    assert r.m(PROGRESS) == 1
    r.set_pos((X0 + PLATE[0] + 3) * 8, (Y0 + PLATE[1]) * 8 - 8)
    r.tick(2)
    r.pb.button_press("left")
    wait_for(r, lambda: r.m(RESETS) != resets, 120)
    r.pb.button_release("left")
    r.tick(30)
    assert r.m(RESETS) == resets + 1, f"plate resets {r.m(RESETS) - resets}"
    assert r.m(PROGRESS) == 0 and r.crate() == pts[0]
    check_tiles(r, pts[0], paid=True)

    # --- and Pack RESET ROOM does the same, without refunding HP.
    r.shove(phrase[0])
    r.pb.memory[PL + 2] = max(2, r.hp() - 2)
    hp = r.hp()
    r.pack(TOOL_RESET_ROW)
    assert r.m(RESETS) == resets + 2, "RESET ROOM did not reset"
    assert r.m(PROGRESS) == 0 and r.crate() == pts[0]
    check_tiles(r, pts[0], paid=True)
    assert r.hp() == hp, "reset refunded HP"
    print("  the reset plate and Pack RESET ROOM restore the entry state")
    shot = os.environ.get("TONE_SHOT")
    if shot:
        r.set_pos((X0 + 8) * 8, (Y0 + 9) * 8)
        r.tick(30)
        r.pb.screen.image.save(shot)
    print("[tone-room] PASS")


if __name__ == "__main__":
    main()
