#!/usr/bin/env python3
"""ROM regression: the Frost Ford (#994), an optional Frost Vault pocket.

Headless proof that
  * the pocket is generated in the mirrored cell (ford_cell_candidates) of
    every sampled seed whose cell is a large field, with an always-open
    entrance reachable from the field's doors, and nowhere else,
  * no reachable (cell, A, B) state can strand the hero, and the goal is
    reachable only by turning both chasms into fords (layout search),
  * Switch B is a dud before A has raised rock, and rock never rises on
    the hero (a player shot presses a plate, and is refused there),
  * the intended solve works: through the sill, the twin A plate in the
    alcove, B, across both fords to the vault goal; it pays one Pack tool
    and sets the per-dungeon solved bit,
  * a rewrite that lands off camera plays one cue and blinks when the
    region scrolls into view,
  * a ford is drawn in the crystal ramp,
  * the entrance plate and Pack RESET ROOM restore the entry state without
    refunding HP, and
  * no ordinary enemy stands inside the pocket.
"""
import os
import re
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import ford_cell_candidates  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STAGE = 3
SEEDS = (0xCAFE1234, 0x1818E811, 0x0BADF00D, 0x5EED5EED, 0x13579BDF,
         0x2468ACE0, 0x7EEDBEEF, 0x55AA55AA)
SEED = SEEDS[0]             # has the pocket; test_bank1_obj_owners uses it
PUZZLE_RIME_ROOM = 7
X0, Y0, W, H = 18, 11, 12, 20
VOID, FLOOR, WALL, FLOOR2, FLOOR3, PILLAR = 0, 1, 2, 19, 20, 21
SWITCH, SWITCH_ON = 33, 122
PLATE = 188                 # the old OBJ plate; bomb-blast tiles (#1003)
BGPAL_CRYSTAL, BGPAL_DOOR = 2, 3
SOLVED_BIT = 0x20
A_PLATE, A2_PLATE, B_PLATE, RESET_PLATE = (1, 4), (9, 6), (9, 1), (3, 1)
REGIONS = ((6, 4), (9, 10), (5, 14))
ENTRY = (0, 6)
GOAL = (4, 17)
TOOL_RESET_ROW = 4          # the Ford's only extra Pack row

A = tsa.addr
RS, PL, EN = tsa.RS, tsa.PL, tsa.EN
LIVE, CELL = A("_rime_live"), A("_rime_cell")
FA, FB, RESETS, BLINK, CUES, REFUSALS = (A(n) for n in (
    "_ford_a", "_ford_b", "_ford_resets", "_ford_blink",
    "_ford_offcam_cues", "_ford_refusals"))
LARGE = A("_procgen_current_room_is_large")
KIND = A("_room_puzzle_kind")
SCREEN = A("_loop_current_screen")
FRAME = A("_loop_frame_counter")
SEL = A("_selected_tool")
OX, OY = A("_room_bg_origin_x"), A("_room_bg_origin_y")
CAMX, CAMY = A("_room_camera_x"), A("_room_camera_y")
TM, EXT, BOT = (A("_room_tilemap"), A("_room_world_extension"),
                A("_room_world_bottom"))


def read_layout():
    src = (ROOT / "src/game/ford_room.c").read_text()
    body = src.split("FORD-LAYOUT-BEGIN")[1].split("FORD-LAYOUT-END")[0]
    rows = re.findall(r'^\s*"([^"]+)"', body, re.M)
    assert len(rows) == H and all(len(r) == W for r in rows), (
        f"layout is {len(rows)} rows of {sorted({len(r) for r in rows})}")
    return rows


LAYOUT = read_layout()


def PX(lx):
    return (X0 + lx) * 8


def PY(ly):
    return (Y0 + ly) * 8


def at(lx, ly):
    """Hero position whose feet stand in the middle of a local cell."""
    return PX(lx) - 4, PY(ly) - 8


def in_block(c, origin):
    return 0 <= c[0] - origin[0] < 2 and 0 <= c[1] - origin[1] < 2


def region_of(c):
    for i, o in enumerate(REGIONS):
        if in_block(c, o):
            return i
    return None


def region_cells():
    return {(o[0] + dx, o[1] + dy) for o in REGIONS
            for dx in (0, 1) for dy in (0, 1)}


# -- the layout as a state machine ---------------------------------------
def walkable(c, a, b):
    """Mirror of ford_room.c: bed (sill walkable, chasm solid) at a=0;
    cairn (solid) at a=1, b=0; ford (walkable) at a=1, b=1."""
    x, y = c
    if not (0 <= x < W and 0 <= y < H):
        return False
    r = region_of(c)
    if r is not None:
        if a and not b:
            return False
        if a and b:
            return True
        return r == 0                       # sill bed walkable, chasms not
    return LAYOUT[y][x] != "#" and LAYOUT[y][x] not in "R"


def no_softlock():
    """From every reachable (cell, A, B) the entrance stays reachable, the
    goal needs both fords, and every plate and region is used."""
    def press(plate, a, b, cell):
        if plate in ("A", "A2"):
            if b or (not a and region_of(cell) is not None):
                return a, b                 # refused
            return a ^ 1, b
        if plate == "B":
            if not a or (b and region_of(cell) is not None):
                return a, b                 # refused
            return a, b ^ 1
        return a, b

    plates = {"A": A_PLATE, "A2": A2_PLATE, "B": B_PLATE, "R": RESET_PLATE}

    def plate_at(c):
        for k, o in plates.items():
            if in_block(c, o):
                return k
        return None

    used = set()

    def steps(state):
        (x, y), a, b = state
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, y + dy)
            if not walkable(n, a, b):
                continue
            k, k0 = plate_at(n), plate_at((x, y))
            if k == "R" and k0 != "R":
                yield (1, 5), 0, 0          # the reset warp
                continue
            if k and k != k0:
                used.add(k)
                na, nb = press(k, a, b, n)
                yield n, na, nb
            else:
                yield n, a, b

    start = (ENTRY, 0, 0)
    seen, q, back = {start}, deque([start]), {}
    while q:
        s = q.popleft()
        for n in steps(s):
            back.setdefault(n, set()).add(s)
            if n not in seen:
                seen.add(n)
                q.append(n)
    home = {s for s in seen if s[0] == ENTRY}
    q = deque(home)
    while q:
        s = q.popleft()
        for p in back.get(s, ()):
            if p not in home:
                home.add(p)
                q.append(p)
    stuck = seen - home
    assert not stuck, f"states that cannot return: {sorted(stuck)[:6]}"
    goal_states = [s for s in seen if in_block(s[0], GOAL)]
    assert goal_states, "the goal is never reached"
    assert all(s[1] and s[2] for s in goal_states), (
        "the goal is reachable without both fords")
    assert used == {"A", "A2", "B"}, f"plates stepped on: {used}"
    crossed = {c for c, a, b in seen if region_of(c) in (1, 2) and a and b}
    assert crossed, "no ford is ever crossed"
    return len(seen)


class Run:
    def __init__(self, pb):
        self.pb = pb
        self.blink_seen = 0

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

    def plate_objs(self):
        """Visible OAM entries using the old Rime plate tiles 188-191."""
        mem = self.pb.memory
        return [i for i in range(40) if mem[0xFE00 + 4 * i] not in (0, 160)
                and PLATE <= mem[0xFE00 + 4 * i + 2] < PLATE + 4
                and mem[0xFE00 + 4 * i + 3] & 0x08]

    def items(self):
        """Filled Pack slots: the reward spawns on the hero (as Rime's
        does) and magnetism takes it at once."""
        return sum(1 for k in range(16) if self.m(PL + 24 + k) != 0xFF)

    def hp(self):
        return self.m(PL + 2)

    def safe(self):
        self.pb.memory[PL + 15] = 250       # i-frames: the room's rules only

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()
            self.blink_seen |= self.m(BLINK)
            assert self.pocket_clear(), "an enemy stands in the pocket"

    def pocket_clear(self):
        if self.m(SCREEN) != 5 or self.m(LIVE) != 5:
            return True
        for i in range(32):
            e = EN + i * 28
            if self.m(e) == 2 and self.m(e + 1) & 1 \
                    and any(self.m(e + k) for k in range(2, 27)):
                ex = (self.m(e + 3) | self.m(e + 4) << 8) >> 8
                ey = (self.m(e + 7) | self.m(e + 8) << 8) >> 8
                if ex + 8 >= PX(-1) and ey + 8 >= PY(0) + 8:
                    return False
        return True

    def walk(self, lx, ly, limit=500, axis_first="x", until=None):
        """Hold the d-pad until the feet are mid-cell or the hero stalls
        (held, never re-tapped: a double tap is a dodge-dash)."""
        tx, ty = at(lx, ly)
        for axis in (axis_first, "y" if axis_first == "x" else "x"):
            stall, last, held = 0, None, None
            for _ in range(limit):
                x, y = self.pos()
                cur, tgt = (x, tx) if axis == "x" else (y, ty)
                if abs(cur - tgt) <= 1 or (until is not None and until()):
                    break
                btn = (("right" if tgt > cur else "left") if axis == "x"
                       else ("down" if tgt > cur else "up"))
                if btn != held:
                    if held:
                        self.pb.button_release(held)
                        self.tick()
                    self.pb.button_press(btn)
                    held = btn
                self.safe()
                self.tick()
                stall = stall + 1 if (x, y) == last else 0
                last = (x, y)
                if stall > 40:
                    break
            if held:
                self.pb.button_release(held)
                self.tick()
        return self.cell()

    def settle(self, n=30):
        self.tick(n)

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


def tile(r, lx, ly):
    return world_tiles(r.pb)[Y0 + ly][X0 + lx]


def region_tile(r, i):
    o = REGIONS[i]
    ts = {tile(r, o[0] + dx, o[1] + dy) for dx in (0, 1) for dy in (0, 1)}
    assert len(ts) == 1, f"region {i} is mixed: {ts}"
    return ts.pop()


def bg_attr(r, lx, ly):
    """The live BG attribute under a local cell (it must be on screen)."""
    x = (r.m(OX) + X0 + lx) & 31
    y = (r.m(OY) + Y0 + ly) & 31
    return r.pb.memory[1, 0x9800 + y * 32 + x] & 7


def on_screen(r, lx, ly):
    cx, cy = r.m(CAMX) >> 3, r.m(CAMY) >> 3
    return cx <= X0 + lx < cx + 20 and cy <= Y0 + ly < cy + 17


EXPECT0 = {"#": WALL, ".": FLOOR, "A": SWITCH, "G": SWITCH, "R": PILLAR,
           "S": SWITCH, "B": SWITCH,
           "W": FLOOR2, "C": VOID, "F": FLOOR3}


def check_entry_state(r, solved=False):
    grid = world_tiles(r.pb)
    for ly, row in enumerate(LAYOUT):
        for lx, c in enumerate(row):
            want = EXPECT0[c]
            if c == "G" and solved:
                want = SWITCH_ON
            got = grid[Y0 + ly][X0 + lx]
            assert got == want, f"cell ({lx},{ly}) '{c}' is {got}, want {want}"
    assert (r.m(FA), r.m(FB)) == (0, 0)
    # No stray cracked floor in the ford's column strip (FORD_ATTR_AT).
    strays = [(x, y) for y in range(31) for x in range(X0 - 1, 31)
              if grid[y][x] == FLOOR2
              and not (X0 <= x < X0 + W and Y0 <= y < Y0 + H)]
    assert not strays, f"cracked floor outside the pocket: {strays[:4]}"
    return grid


def check_doors(grid):
    """The entrance is reachable from every door of the field."""
    walk = lambda t: t not in tsa.HARD_SCENERY and t not in (WALL, VOID)  # noqa: E731
    start = (X0, Y0 + ENTRY[1])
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


def shot_at(r, x, y):
    """Place one live player shot on a world pixel and let it resolve."""
    free = next(i for i in range(31, -1, -1) if not r.m(EN + i * 28 + 1) & 1)
    e = EN + free * 28
    for k in range(28):
        r.pb.memory[e + k] = 0
    r.pb.memory[e] = 1                       # ENT_PROJECTILE
    tsa.put16(r.pb, e + 3, x)
    tsa.put16(r.pb, e + 7, y)
    r.pb.memory[e + 14] = 1
    r.pb.memory[e + 16] = 60
    r.pb.memory[e + 25] = 0x44
    r.pb.memory[e + 26] = 4
    r.pb.memory[e + 1] = 0x11                # ACTIVE | PLAYER_PROJ
    r.tick(4)
    assert not r.m(e + 1) & 1, "the shot was not stopped by the plate"


def open_room(seed):
    cands = ford_cell_candidates(seed, STAGE)
    assert cands, "no Frost Ford candidate cell"
    pb = tsa.generated_room(STAGE, seed, local_room=cands[0],
                            keep_running=True)
    real = pb.memory[CELL]
    # 0xFF: an ambient Law altar owns the mirrored cell, and that floor
    # simply has no pocket (altars are not mirrored; see quintra_topology).
    assert real in (cands[0], 0xFF), f"_rime_cell {real} != mirrored {cands[0]}"
    return pb, real


def enter(r):
    r.set_pos(*at(-2, ENTRY[1]))
    r.tick(2)
    r.walk(1, 6)
    assert r.cell() == (1, 6), f"could not walk in: {r.cell()}"


def main():
    states = no_softlock()
    print(f"  layout search OK ({states} reachable states, none stranded)")

    live_seeds, altar = [], []
    for seed in SEEDS:
        pb, cell = open_room(seed)
        r = Run(pb)
        if cell == 0xFF:
            altar.append(seed)
        elif r.m(LIVE) == 5:
            assert r.m(KIND) == PUZZLE_RIME_ROOM, f"kind {r.m(KIND)}"
            doors = check_doors(check_entry_state(r))
            live_seeds.append((seed, cell, doors))
        else:
            # The pocket needs a wide field, exactly as the Rime chamber.
            assert not r.m(LARGE), (
                f"seed {seed:08X}: large cell {cell} has no pocket")
        pb.stop(save=False)
    assert len(live_seeds) >= 3, f"pocket on too few seeds: {live_seeds}"
    print("  pocket on " + ", ".join(
        f"{s:08X} cell {c} ({d} doors)" for s, c, d in live_seeds)
        + f"; {len(altar)} altar floor(s), the rest not wide")

    seed = live_seeds[0][0]
    pb, cell = open_room(seed)
    r = Run(pb)
    hp0 = r.hp()
    enter(r)

    # Every plate is a BG switch tile (#1003: no OBJ plate quad).
    r.settle(4)
    assert not r.plate_objs(), f"OBJ plate tiles in OAM: {r.plate_objs()}"
    assert bg_attr(r, *RESET_PLATE) == BGPAL_DOOR, "reset plate palette"

    # --- B is a dud before any rock, and nothing changes.
    r.walk(3, 4)
    r.walk(6, 4)                              # onto the sill bed
    r.walk(9, 4)
    r.walk(9, 2, axis_first="y")              # Switch B
    r.settle()
    assert (r.m(FA), r.m(FB)) == (0, 0) and r.m(REFUSALS) >= 1, (
        f"B before A: a={r.m(FA)} b={r.m(FB)} refusals={r.m(REFUSALS)}")
    assert bg_attr(r, *B_PLATE) == BGPAL_DOOR, "B plate palette"
    print("  reset and B plates are BG switch tiles, no OBJ plate quad")
    print("  Switch B is a dud before Switch A")

    # --- rock never rises on the hero: shoot foyer A from the sill.
    r.walk(9, 4)
    r.walk(6, 4)
    assert region_of(r.cell()) == 0, f"not on the sill: {r.cell()}"
    ref = r.m(REFUSALS)
    shot_at(r, PX(A_PLATE[0]) + 4, PY(A_PLATE[1]) + 4)
    r.settle()
    assert r.m(FA) == 0 and r.m(REFUSALS) == ref + 1, (
        "a cairn rose on the hero (or the shot did not press the plate)")
    print("  a shot presses Switch A, refused while the hero is on a bed")

    # --- the intended solve: twin A in the alcove, B, both fords.
    r.walk(9, 4)
    r.walk(9, 7, axis_first="y")              # twin A (9,6)
    r.settle()
    assert r.m(FA) == 1, "twin A did not raise rock"
    r.settle(10)
    assert all(region_tile(r, i) == PILLAR for i in range(3)), (
        [region_tile(r, i) for i in range(3)])
    cues = r.m(CUES)
    assert cues >= 1 and r.blink_seen, (
        f"an off-camera rewrite gave no cue: cues={cues} blink={r.blink_seen}")
    r.walk(9, 2, axis_first="y")              # B
    r.settle()
    assert r.m(FB) == 1, "B did not turn rock to fords"
    assert tile(r, *B_PLATE) == SWITCH_ON, "Switch B is not shown pressed"
    r.settle(10)
    assert all(region_tile(r, i) == FLOOR2 for i in range(3))
    r.walk(9, 9, axis_first="y")
    r.walk(9, 12, axis_first="y")             # across ford C1 into the hall
    assert r.cell()[1] >= 12, f"could not cross ford C1: {r.cell()}"
    if on_screen(r, 9, 10):
        assert bg_attr(r, 9, 10) == BGPAL_CRYSTAL, (
            f"ford C1 palette {bg_attr(r, 9, 10)}")
    r.walk(5, 12)
    r.walk(5, 16, axis_first="y")             # across ford C2 into the vault
    assert r.cell()[1] >= 16, f"could not cross ford C2: {r.cell()}"
    assert r.m(BLINK) == 0, f"an off-camera region never blinked: {r.m(BLINK)}"
    assert bg_attr(r, 5, 14) == BGPAL_CRYSTAL, (
        f"ford C2 palette {bg_attr(r, 5, 14)}")
    assert not r.m(RS + 27) & SOLVED_BIT, "solved before the goal"
    before = r.items()
    r.walk(5, 17, axis_first="y")             # the goal's right tile
    r.settle()
    assert r.m(RS + 27) & SOLVED_BIT, "the solved bit was not set"
    after = r.items()
    assert tile(r, 4, 17) == SWITCH_ON, "the goal did not light"
    assert after == before + 1, f"no reward in the Pack ({before} -> {after})"
    print(f"  solved via twin A, B and both fords; {cues} off-camera cue(s),"
          " each blinked on arrival; one reward")

    # --- Pack RESET ROOM from the vault.
    hp1 = r.hp()
    r.pack(TOOL_RESET_ROW)
    assert r.pos() == (PX(1), PY(5)), f"reset did not warp: {r.pos()}"
    r.settle()
    check_entry_state(r, solved=True)
    assert r.hp() == hp1 and r.m(RESETS) == 1
    # --- the entrance plate.
    # Foyer A raises rock while the hero stands in the foyer; the sill
    # cairn now walls off the alcove, so the plate is the way home.
    r.walk(2, 5, axis_first="y")              # foyer A
    r.settle()
    assert r.m(FA) == 1 and region_tile(r, 0) == PILLAR
    r.walk(3, 5)
    r.walk(3, 2, axis_first="y",               # onto the reset plate
           until=lambda: r.m(RESETS) == 2)
    r.settle()
    check_entry_state(r, solved=True)
    assert r.m(RESETS) == 2 and r.hp() <= hp0, (
        f"resets {r.m(RESETS)} hp {hp0} -> {r.hp()}")
    print("  Pack RESET ROOM and the entrance plate restore the entry state"
          f" (hp {hp0} -> {r.hp()}, never refunded)")
    pb.stop(save=False)
    print("[ford-room] PASS")


if __name__ == "__main__":
    main()
