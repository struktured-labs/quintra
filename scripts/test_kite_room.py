#!/usr/bin/env python3
"""ROM regression: the Kite Kennel (#995), Frost Vault's tool-beast pocket.

Headless proof that
  * the pocket is generated in the mirrored cell (kite_cell_candidates) of
    every sampled seed whose cell is a wide field, never in the Frost
    Ford's cell, with an always-open entrance reachable from the doors,
  * no reachable (cell, kennel, cairn A, Kite, lock) state strands the
    hero, the goal needs the lock broken, and the shortest release needs
    the linked lever twice (layout search),
  * the Kite rests in its kennel, waits above a raised cairn, and breathes
    the crystal lock open only at the channel's foot,
  * a press that would raise a cairn onto the Kite is refused, and shots
    neither hurt nor move the Kite nor break the lock,
  * the solve S, L, L lets the hero into the vault, whose goal reveals the
    dungeon map as a Chart does (no solved bit, no loot),
  * the entrance plate and Pack RESET ROOM restore the entry state without
    refunding HP, and
  * no ordinary enemy stands inside the pocket.
"""
import re
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import (ford_cell_candidates,  # noqa: E402
                              kite_cell_candidates)
import test_stage_archetypes as tsa  # noqa: E402
from quintra_pass_input import J_DOWN, J_LEFT, J_RIGHT, J_UP, PassInput  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STAGE = 3
SEED = 0xCAFE1234           # a seed whose Kennel cell is a wide field
SEEDS = (0xCAFE1234, 0x1818E811, 0x0BADF00D, 0x5EED5EED, 0x13579BDF,
         0x2468ACE0, 0x7EEDBEEF, 0x55AA55AA, 0x0F1E2D3C, 0x600DCAFE)
PUZZLE_RIME_ROOM = 7
KITE_LIVE = 6
KITE_TILE = 176             # RIME_TILE_JAGGER
X0, Y0, W, H = 18, 11, 12, 20
VOID, FLOOR, WALL, FLOOR3, PILLAR, CRYSTAL = 0, 1, 2, 20, 21, 22
SWITCH, SWITCH_ON, DOOR_LOCKED = 33, 122, 126
L_PLATE, S_PLATE, RESET_PLATE = (1, 2), (1, 9), (4, 1)
CH_X, BARS_Y, A_Y, B_Y, FOOT_Y = 8, 3, 6, 10, 14
LOCK = (6, 14)
ENTRY = (0, 6)
GOAL = (4, 17)
BREATH = 90
TOOL_RESET_ROW = 4          # the Kennel's only extra Pack row
RS_SEEN = (20, 29, 31, 33)
RS_CHART_FLAGS = 93
CHART_ACTIVE = 0x01

A = tsa.addr
RS, PL, EN = tsa.RS, tsa.PL, tsa.EN
LIVE, RIME_CELL, KITE_CELL = A("_rime_live"), A("_rime_cell"), A("_kite_cell")
# The Kennel's room state borrows the flood queue's tail (SCRATCH_KITE,
# reach_queue + 608): kite_room.h lists the byte order.
KITE_RAM = A("_reach_queue") + 608
OPEN, CAIRN_A, LOCKED, KY, BREATHS, RESETS, REFUSALS = (
    KITE_RAM + i for i in range(7))
LARGE = A("_procgen_current_room_is_large")
KIND = A("_room_puzzle_kind")
SCREEN = A("_loop_current_screen")
FRAME = A("_loop_frame_counter")
ROOM_TICK = A("_room_tick")      # banked: bank << 16 | address
ROM = tsa.ROM
SEL = A("_selected_tool")
TM, EXT, BOT = (A("_room_tilemap"), A("_room_world_extension"),
                A("_room_world_bottom"))


def read_layout():
    src = (ROOT / "src/game/kite_room.c").read_text()
    body = src.split("KITE-LAYOUT-BEGIN")[1].split("KITE-LAYOUT-END")[0]
    rows = re.findall(r'^\s*"([^"]+)"', body, re.M)
    assert len(rows) == H and all(len(r) == W for r in rows), (
        f"layout is {len(rows)} rows of {sorted({len(r) for r in rows})}")
    return rows


LAYOUT = read_layout()


def PX(lx):
    return (X0 + lx) * 8


def PY(ly):
    return (Y0 + ly) * 8


HOME_Y = PY(1) + 4
FOOT_PY = PY(FOOT_Y) + 4


def at(lx, ly):
    """Hero position whose feet stand in the middle of a local cell."""
    return PX(lx) - 4, PY(ly) - 8


def in_block(c, origin):
    return 0 <= c[0] - origin[0] < 2 and 0 <= c[1] - origin[1] < 2


# -- the layout as a state machine ---------------------------------------
# Kite stops: 0 home, 1 above cairn A, 2 above cairn B, 3 channel foot.
def kite_settle(k, opened, a):
    """Mirror of kite_stop(): the Kite only flies down, to the next stop."""
    if k == 0 and not opened:
        return 0                            # bars shut: home
    if k <= 1 and a:
        return 1                            # above cairn A
    if k <= 2 and opened:
        return 2                            # above cairn B (raised by L)
    return 3                                # the channel's foot


def walkable(c, lock):
    x, y = c
    if not (0 <= x < W and 0 <= y < H):
        return x < 0 and 0 <= y < H and LAYOUT[y][0] == "."
    if in_block(c, LOCK):
        return not lock
    return LAYOUT[y][x] in ".LSGR"


def press(plate, opened, a, k):
    """Mirror of press_l / press_s with refusals. Kite stops never sit in a
    cairn's or the bars' rows, so a settled Kite is never refused."""
    if plate == "L":
        return opened ^ 1, a
    if plate == "S":
        return opened, a ^ 1
    return opened, a


def no_softlock():
    """From every reachable state the entrance stays reachable, the goal
    needs the lock broken, and the Kite needs the lever twice."""
    plates = {"L": L_PLATE, "S": S_PLATE, "R": RESET_PLATE}

    def plate_at(c):
        for name, o in plates.items():
            if in_block(c, o):
                return name
        return None

    start = ((1, ENTRY[1]), 0, 1, 0, 1)    # cell, open, a, kite stop, lock
    seen, q = {start}, deque([start])
    edges = {}
    while q:
        s = q.popleft()
        cell, opened, a, k, lock = s
        nxt = []
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c = (cell[0] + dx, cell[1] + dy)
            if not walkable(c, lock) or c[0] < 0:
                continue
            p = plate_at(c)
            o2, a2, k2, l2 = opened, a, k, lock
            if p == "R":
                o2, a2, k2, l2 = 0, 1, 0, 1
            elif p:
                o2, a2 = press(p, opened, a, k)
                k2 = kite_settle(k, o2, a2)
                if k2 == 3:
                    l2 = 0
            nxt.append((c, o2, a2, k2, l2))
        for t in nxt:
            edges.setdefault(t, set()).add(s)
            if t not in seen:
                seen.add(t)
                q.append(t)
    home = {s for s in seen if s[0] == (1, ENTRY[1])}
    back = deque(home)
    while back:
        s = back.popleft()
        for p in edges.get(s, ()):
            if p not in home:
                home.add(p)
                back.append(p)
    stuck = seen - home
    assert not stuck, f"states that cannot return: {sorted(stuck)[:6]}"
    goal = [s for s in seen if in_block(s[0], GOAL)]
    assert goal and all(not s[4] for s in goal), "goal reached with the lock"

    # Shortest plate sequence that breaks the lock (state: open, a, k).
    frontier, dist = deque([(0, 1, 0)]), {(0, 1, 0): ()}
    while frontier:
        st = frontier.popleft()
        if st[2] == 3:
            break
        for p in "LS":
            o2, a2 = press(p, st[0], st[1], st[2])
            n = (o2, a2, kite_settle(st[2], o2, a2))
            if n not in dist:
                dist[n] = dist[st] + (p,)
                frontier.append(n)
    solves = sorted("".join(v) for s, v in dist.items() if s[2] == 3)
    best = min(solves, key=len)
    # The linked lever means no release reaches the foot in under three
    # presses, and every solve waits the Kite at a cairn first.
    assert len(best) == 3, f"shortest solve {best}"
    return len(seen), "".join(best)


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

    def safe(self):
        self.pb.memory[PL + 15] = 250       # i-frames: the room's rules only

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()
            assert self.pocket_clear(), "an enemy stands in the pocket"

    def pocket_clear(self):
        if self.m(SCREEN) != 5 or self.m(LIVE) != KITE_LIVE:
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

    def walk(self, lx, ly, limit=500, axis_first="x"):
        """Hold the d-pad until the feet are mid-cell or the hero stalls
        (held, never re-tapped: a double tap is a dodge-dash).

        Keys are chosen at each loop pass's entry from the hero's position
        there (quintra_pass_input), not between frames: a release made
        between frames can land a pass late, and at ~2.5 px a pass that
        carried the feet out of a 1 px tolerance into the next cell on one
        ROM's timing and not another's (#1226)."""
        tx, ty = at(lx, ly)
        axes = [axis_first, "y" if axis_first == "x" else "x"]
        st = {"axis": 0, "keys": 0, "stall": 0, "last": None, "passes": 0}

        def keys(_):
            st["passes"] += 1
            if st["axis"] >= len(axes):
                return 0
            x, y = self.pos()
            cur, tgt = (x, tx) if axes[st["axis"]] == "x" else (y, ty)
            st["stall"] = st["stall"] + 1 if (x, y) == st["last"] else 0
            st["last"] = (x, y)
            if abs(cur - tgt) <= 1 or st["stall"] > 40 \
                    or st["passes"] > limit * (st["axis"] + 1):
                # Release for a pass before the other axis.
                st["axis"] += 1
                st["stall"], st["last"] = 0, None
                return 0
            self.safe()
            if axes[st["axis"]] == "x":
                return J_RIGHT if tgt > cur else J_LEFT
            return J_DOWN if tgt > cur else J_UP

        drive = PassInput(self.pb, ROM, keys=keys)
        try:
            for _ in range(limit * 4):
                if st["axis"] >= len(axes):
                    break
                self.tick()
            # One released pass, so the hero stands still before returning.
            n = drive.n
            for _ in range(8):
                if drive.n > n:
                    break
                self.tick()
        finally:
            self.pb.hook_deregister(ROOM_TICK >> 16, ROOM_TICK & 0xFFFF)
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

    def step_plate(self, plate):
        """Walk onto a plate from the foyer's middle column, then off."""
        self.walk(3, plate[1])
        self.walk(plate[0], plate[1])
        self.settle(4)
        self.walk(3, plate[1])
        self.settle(4)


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


def block(r, lx, ly):
    ts = {tile(r, lx + dx, ly + dy) for dx in (0, 1) for dy in (0, 1)}
    assert len(ts) == 1, f"block ({lx},{ly}) is mixed: {ts}"
    return ts.pop()


EXPECT0 = {"#": WALL, ".": FLOOR, "L": SWITCH, "S": SWITCH, "G": SWITCH,
           "R": SWITCH,
           "k": FLOOR3, "g": DOOR_LOCKED, "a": PILLAR, "b": VOID, "C": VOID,
           "X": CRYSTAL}


def check_entry_state(r, charted=False):
    grid = world_tiles(r.pb)
    for ly, row in enumerate(LAYOUT):
        for lx, c in enumerate(row):
            want = EXPECT0[c]
            if c == "G" and charted:
                want = SWITCH_ON
            got = grid[Y0 + ly][X0 + lx]
            assert got == want, f"cell ({lx},{ly}) '{c}' is {got}, want {want}"
    assert (r.m(OPEN), r.m(CAIRN_A), r.m(LOCKED)) == (0, 1, 1)
    assert r.m(KY) == HOME_Y, f"Kite not home: y {r.m(KY)} != {HOME_Y}"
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


def shot_at(r, x, y, stopped=True):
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
    if not stopped:
        r.tick(4)
        return
    # Poll rather than read one fixed frame: the loop runs about once in
    # 1.5 frames, so a fixed tick count lands on either side of the frame
    # that stops the shot, and once stopped its slot can be reused by
    # another entity (#1028: tick(6) failed on main on a reused slot).
    for n in range(1, 13):
        r.tick(1)
        if r.m(e) != 1 or (r.m(e + 1) & 0x11) != 0x11:
            # Gone, or the slot holds something else. Keep the old 4-frame
            # settle for the checks that follow.
            if n < 4:
                r.tick(4 - n)
            return
    raise AssertionError(
            f"the shot was not stopped (slot {free}, x"
            f" {r.m(e + 3) | r.m(e + 4) << 8}, y {r.m(e + 7) | r.m(e + 8) << 8},"
            f" type {r.m(e)} flags {r.m(e + 1):#x} a={r.m(CAIRN_A)})")


def open_room(seed):
    cands = kite_cell_candidates(seed, STAGE)
    if not cands:
        return None, None
    pb = tsa.generated_room(STAGE, seed, local_room=cands[0],
                            keep_running=True)
    # Let the court's arrival settle before the Kennel is driven. The old
    # generated_room waited 150+ frames here (it never saw an LCD-off edge
    # once #1029 kept the LCD on); the plate shots below need that time.
    for _ in range(60):
        pb.tick()
    real = pb.memory[KITE_CELL]
    assert real in (cands[0], 0xFF), f"_kite_cell {real} != mirrored {cands[0]}"
    assert real == 0xFF or real != pb.memory[RIME_CELL], (
        "the Kennel took the Ford's cell")
    assert cands[0] != ford_cell_candidates(seed, STAGE)[0]
    return pb, real


def enter(r):
    r.set_pos(*at(-2, ENTRY[1]))
    r.tick(2)
    r.walk(1, 6)
    assert r.cell() == (1, 6), f"could not walk in: {r.cell()}"


def wait_kite(r, y, limit=400):
    for _ in range(limit):
        if r.m(KY) == y:
            break
        r.tick()
    assert r.m(KY) == y, f"Kite at y {r.m(KY)}, want {y}"


def main():
    states, best = no_softlock()
    print(f"  layout search OK ({states} reachable states, none stranded;"
          f" shortest release {best})")

    live = []
    for seed in SEEDS:
        pb, cell = open_room(seed)
        if pb is None:
            continue
        r = Run(pb)
        if r.m(LIVE) == KITE_LIVE:
            assert r.m(KIND) == PUZZLE_RIME_ROOM, f"kind {r.m(KIND)}"
            doors = check_doors(check_entry_state(r))
            live.append((seed, cell, doors))
        else:
            # A Law altar (kite_cell 0xFF) or a narrow field: no Kennel.
            assert cell == 0xFF or not r.m(LARGE), (
                f"seed {seed:08X}: wide cell {cell} has no Kennel")
        pb.stop(save=False)
    assert len(live) >= 3, f"Kennel on too few seeds: {live}"
    print("  Kennel on " + ", ".join(
        f"{s:08X} cell {c} ({d} doors)" for s, c, d in live)
        + f"; {len(SEEDS) - len(live)} other seeds have no wide second cell")

    seed = live[0][0]
    pb, cell = open_room(seed)
    r = Run(pb)
    hp0 = r.hp()
    enter(r)

    # --- the lock ignores shots; the Kite rests while the bars are shut.
    shot_at(r, PX(LOCK[0]) + 4, PY(LOCK[1]) - 8, stopped=False)
    r.settle(20)
    assert block(r, *LOCK) == CRYSTAL and r.m(LOCKED) == 1, "a shot broke it"
    assert r.m(KY) == HOME_Y
    # The Kite flies on the Jagger's bank-1 OBJ tile, as the Cinder Kite.
    from test_enemy_identity import generated_sprite
    want = generated_sprite("sprite_enemy_cinder_kite")
    got = bytes(r.pb.memory[1, 0x8000 + KITE_TILE * 16 + k] for k in range(16))
    assert got == want, f"bank-1 tile {KITE_TILE} is not the Cinder Kite: {got.hex()}"
    print("  the Kite (Cinder Kite art on bank-1 tile 176) rests in its kennel;"
          " a shot leaves the crystal lock")

    # --- one release: the Kite waits above cairn A (and B rose).
    r.step_plate(L_PLATE)
    assert r.m(OPEN) == 1 and block(r, CH_X, BARS_Y) == VOID
    assert block(r, CH_X, B_Y) == PILLAR, "the lever did not raise cairn B"
    wait_kite(r, PY(A_Y) - 8)
    r.settle(30)
    assert r.m(KY) == PY(A_Y) - 8 and r.m(LOCKED) == 1
    print("  the lever opens the bars and raises B; the Kite waits at A")

    # --- dropping A while the Kite flies: raising A onto it is refused.
    # Both presses are shots, so no walking time passes between them; the
    # second waits out the 20-frame press cooldown.
    shot_at(r, PX(S_PLATE[0]) + 4, PY(S_PLATE[1]) + 4)
    assert r.m(CAIRN_A) == 0 and block(r, CH_X, A_Y) == VOID
    r.tick(30)
    assert PY(A_Y) - 8 < r.m(KY) < PY(A_Y) + 16, (
        f"the Kite is not crossing A's rows: y {r.m(KY)}")
    ref = r.m(REFUSALS)
    shot_at(r, PX(S_PLATE[0]) + 4, PY(S_PLATE[1]) + 4)
    r.tick(2)
    assert r.m(CAIRN_A) == 0 and r.m(REFUSALS) == ref + 1, (
        f"a cairn rose onto the Kite (a={r.m(CAIRN_A)}, refusals"
        f" {ref}->{r.m(REFUSALS)})")
    wait_kite(r, PY(B_Y) - 8)
    r.settle(30)
    assert r.m(LOCKED) == 1, "the Kite passed the raised cairn B"
    print("  a press that would raise A onto the flying Kite is refused;"
          " it waits at B")

    # --- the lever again: bars shut behind it, B drops, the lock burns.
    r.step_plate(L_PLATE)
    assert r.m(OPEN) == 0 and block(r, CH_X, B_Y) == VOID
    wait_kite(r, FOOT_PY)
    frames = 0
    for frames in range(BREATH * 4):
        if not r.m(LOCKED):
            break
        r.tick()
    # The flag clears in kite_tick; the floor it puts may reach the map a
    # frame later, depending on where in the frame the room tick lands.
    for _ in range(2):
        if block(r, *LOCK) == FLOOR:
            break
        r.tick()
    assert r.m(LOCKED) == 0 and block(r, *LOCK) == FLOOR, (
        f"the lock held ({r.m(BREATHS)} breaths in {frames} frames)")
    assert frames >= BREATH - 2, f"the lock broke early ({frames} frames)"
    print(f"  S, L, L: the Kite reaches the foot and breathes the lock open"
          f" ({r.m(BREATHS)} breaths, {frames} frames)")

    # --- into the vault: the goal reveals the map, idempotently.
    assert not r.m(RS + RS_CHART_FLAGS) & CHART_ACTIVE, "charted too early"
    r.walk(3, 12)
    r.walk(6, 12)
    r.walk(6, 16, axis_first="y")
    assert r.cell()[1] >= 16, f"could not pass the broken lock: {r.cell()}"
    r.walk(4, 17)
    r.settle()
    assert tile(r, *GOAL) == SWITCH_ON, "the goal did not light"
    assert r.m(RS + RS_CHART_FLAGS) & CHART_ACTIVE, "no Chart reveal"
    seen = tuple(r.m(RS + o) for o in RS_SEEN)
    assert seen == (0xFF, 0xFF, 0xFF, 0x3F), f"map not revealed: {seen}"
    loot = sum(1 for i in range(32) if r.m(EN + i * 28) == 3
               and r.m(EN + i * 28 + 1) & 1)
    print(f"  the vault goal reveals the dungeon map ({loot} pickups live)")

    # --- Pack RESET ROOM from the vault.
    hp1 = r.hp()
    r.pack(TOOL_RESET_ROW)
    assert r.pos() == (PX(1), PY(5)), f"reset did not warp: {r.pos()}"
    r.settle()
    check_entry_state(r, charted=True)
    assert r.hp() == hp1 and r.m(RESETS) == 1
    # --- the entrance plate, mid-flight.
    r.step_plate(L_PLATE)
    r.tick(6)
    r.walk(3, 1)
    r.pb.button_press("right")              # onto the plate, released at
    for _ in range(120):                    # the warp so it fires once
        if r.m(RESETS) == 2:
            break
        r.safe()
        r.tick()
    r.pb.button_release("right")
    r.settle()
    check_entry_state(r, charted=True)
    assert r.m(RESETS) == 2 and r.hp() <= hp0, (
        f"resets {r.m(RESETS)} cell {r.cell()} hp {hp0}->{r.hp()}")
    print("  Pack RESET ROOM and the entrance plate (Kite mid-flight) restore"
          f" the entry state (hp {hp0} -> {r.hp()}, never refunded)")
    pb.stop(save=False)
    print("[kite-room] PASS")


if __name__ == "__main__":
    main()
