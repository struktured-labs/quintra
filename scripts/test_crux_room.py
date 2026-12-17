#!/usr/bin/env python3
"""ROM regression: the Ember Crucible (#325), a combat-and-puzzle chamber.

Headless proof for the authored Ember Depths chamber that
  * it is generated on every sampled seed, in an early side cell, with an
    always-open entrance reachable from the room's doors,
  * no reachable tile state can strand the hero (state-space search over
    the layout: from every reachable cell and switch phase the entrance is
    still reachable),
  * stepping on the switch without leading the Stone Jagger away pens it on
    the lane crossing, and leading it away first pens it clear,
  * the hall plate seals the arena and spawns a pack, the gates open when
    the pack is gone, and the plate is spent,
  * the pad pair skips the plate, and is dark while a pack is alive,
  * taking the key springs the vault trap, and the key opens its door,
  * Pack RESET ROOM (mid-fight) and the entrance plate (key in hand) both
    restore the entry state without refunding HP, and
  * the room is solved again after a reset.

Packs are removed by clearing their entity slots: this test is about the
room's rules, not about winning the fights.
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
STAGE = 2
SEED = int(os.environ.get("CRUX_SEED", "0xCAFE1234"), 16)
EXTRA_SEEDS = (0x1818E811, 0x0BADF00D, 0x5EED5EED)
CAPTURE = os.environ.get("CRUX_CAPTURE")  # directory for 4x PNG/GIF
PUZZLE_RIME_ROOM = 7
X0, Y0, W, H = 12, 10, 18, 20
FLOOR, WALL, FLOOR2, PILLAR, CRYSTAL = 1, 2, 19, 21, 22
SWITCH, PAD, LOCKED, SLIT = 33, 122, 126, 125
SOLVED_BIT = 0x20

A = tsa.addr
RS, PL, EN = tsa.RS, tsa.PL, tsa.EN
LIVE, CELL, CHARGE, FREEZE = (A(n) for n in (
    "_rime_live", "_rime_cell", "_rime_charge", "_room_freeze_beats"))
JX, JY, RESETS = (A(n) for n in ("_rime_jx", "_rime_jy", "_rime_resets"))
PHASE, GATES, FIGHT, DONE, KEY = (A(n) for n in (
    "_crux_phase", "_crux_gates", "_crux_fight", "_crux_done", "_crux_key"))
COUNT = A("_entity_enemy_count")
KIND = A("_room_puzzle_kind")
SCREEN = A("_loop_current_screen")
FRAME = A("_loop_frame_counter")
SEL = A("_selected_tool")
TM, EXT, BOT = (A("_room_tilemap"), A("_room_world_extension"),
                A("_room_world_bottom"))
TOOL_PIPES, TOOL_RESET = 4, 5


def read_layout():
    src = (ROOT / "src/game/crux_cells.c").read_text()
    body = src.split("CRUX-LAYOUT-BEGIN")[1].split("CRUX-LAYOUT-END")[0]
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


def cells(ch):
    return [(x, y) for y, row in enumerate(LAYOUT)
            for x, c in enumerate(row) if c == ch]


# -- the layout as a state machine ---------------------------------------
def solid(c, phase):
    return (c in "#XD" or (c == "a" and phase == 0)
            or (c == "b" and phase == 1))


def no_softlock():
    """From every reachable (cell, phase) the entrance stays reachable.

    Gates only close while a pack is alive, and a pack ends by being
    beaten or by RESET ROOM, so they are open here. The Jagger hurts and
    shoves but never blocks. Stepping onto S flips the phase; stepping
    onto a pad arrives on its partner.
    """
    nook, vault = cells("T")[:2], cells("T")[2:]
    assert all(y == 3 for _, y in nook) and all(y == 6 for _, y in vault)

    flips = set()

    def steps(state):
        (x, y), phase = state
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if not (0 <= nx < W and 0 <= ny < H):
                continue
            c = LAYOUT[ny][nx]
            if solid(c, phase):
                continue
            if c == "S":
                flips.add((nx, ny))
                yield (nx, ny), phase ^ 1
            elif c == "T":
                yield (vault[1] if (nx, ny) in nook else nook[1]), phase
            else:
                yield (nx, ny), phase

    start = ((0, 17), 0)
    seen, q = {start}, deque([start])
    back = {}
    while q:
        s = q.popleft()
        for n in steps(s):
            back.setdefault(n, set()).add(s)
            if n not in seen:
                seen.add(n)
                q.append(n)
    # Reverse search from the entrance in either phase.
    home = {s for s in seen if s[0] == (0, 17)}
    q = deque(home)
    while q:
        s = q.popleft()
        for p in back.get(s, ()):
            if p not in home:
                home.add(p)
                q.append(p)
    stuck = seen - home
    assert not stuck, f"states that cannot return to the entrance: {sorted(stuck)[:6]}"
    reached = {c for c, _ in seen}
    # A pad sends the hero on at once, so pads count by arrival.
    assert vault[1] in reached and nook[1] in reached, "a pad is never reached"
    for ch in "Pgv":
        for c in cells(ch):
            assert c in reached, f"'{ch}' cell {c} can never be stood on"
    assert flips == set(cells("S")) and len(flips) == 2, (
        f"switches stepped on: {flips}")
    assert (1, 1) in reached and (13, 17) in reached
    return len(seen)


class Run:
    def __init__(self, pb):
        self.pb = pb
        self.frames = []
        self.lane_violations = 0
        self.pen_violations = 0
        self.escapes = 0
        self.escaped = []
        self.hurts = 0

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

    def enemies(self):
        out = []
        for i in range(32):
            e = EN + i * 28
            # Skip a record entity_spawn has just zeroed: the frame can end
            # before its caller writes the position, and the body would
            # read as standing at world (0, 0), outside the arena (#512).
            if (self.m(e) == 2 and self.m(e + 1) & 1
                    and any(self.m(e + k) for k in range(2, 27))):
                out.append((self.m(e + 3) | self.m(e + 4) << 8,
                            self.m(e + 7) | self.m(e + 8) << 8))
        return out

    def clear_pack(self):
        for i in range(32):
            e = EN + i * 28
            if self.m(e) == 2:
                self.pb.memory[e] = self.pb.memory[e + 1] = 0
        self.pb.memory[COUNT] = 0
        self.tick(3)

    def hp(self):
        return self.m(PL + 2)

    def shielded(self):
        """Long i-frames: a pack must not stun or kill the walker, because
        the fights themselves are not what this test measures."""
        self.pb.memory[PL + 15] = 250

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()
            if self.m(SCREEN) == 5 and self.m(LIVE) == 2:
                jx, jy = self.m(JX), self.m(JY)
                if not (PX(1) <= jx <= PX(15) and jy == PY(12)):
                    self.lane_violations += 1
                if self.m(PHASE) and PX(4) < jx < PX(8):
                    self.pen_violations += 1
                # A live pack never leaves the sealed arena and vault (a
                # body may lean a few pixels into the wall it is against).
                out = [(ex - PX(0), ey - PY(0)) for ex, ey in self.enemies()
                       if not (PX(1) - 4 <= ex < PX(12)
                               and PY(1) - 4 <= ey < PY(8))]
                if out:
                    self.escapes += 1
                    self.escaped = out
            if CAPTURE and self.m(FRAME) % 4 == 0 and len(self.frames) < 2400:
                self.frames.append(self.pb.screen.image.copy())

    def walk(self, lx, ly, limit=500, axis_first="x", until=None):
        """Hold the d-pad until the hero's feet are mid-cell or it stalls.

        The button stays held: releasing and re-pressing it every frame is
        a double-tap, which fires the dodge-dash (room.c) in uneven bursts
        whose phase follows lag frames, so where the hero stopped used to
        depend on the cartridge's CPU load rather than on the room."""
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
                hp0 = self.hp()
                self.tick()
                if self.hp() < hp0:
                    self.hurts += 1
                stall = stall + 1 if (x, y) == last else 0
                last = (x, y)
                if stall > 40:
                    break
            if held:
                self.pb.button_release(held)
                self.tick()
        return self.pos()

    def press(self, btn, held=5, rel=6):
        self.pb.button_press(btn)
        self.tick(held)
        self.pb.button_release(btn)
        self.tick(rel)

    def pack(self, tool):
        self.pb.button_press("start")
        self.tick(5)
        self.pb.button_release("start")
        self.tick(6)
        assert self.m(SCREEN) == 9, "START did not open the Pack"
        f0 = self.m(FRAME)
        for _ in range(240):
            if self.m(FRAME) != f0:
                break
            self.tick()
        # LEFT wraps through tools and then every distinct relic, so the
        # walk grows with the Pack (#579 added the Iron Heart): allow a full
        # lap of the 16-slot inventory plus the tools.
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


EXPECT0 = {"#": WALL, ".": FLOOR, "X": SLIT, "a": PILLAR, "b": FLOOR2,
           "S": SWITCH, "R": SWITCH, "T": PAD, "P": 20, "g": FLOOR, "v": FLOOR,
           "D": LOCKED}


def check_entry_state(r, solved=False):
    grid = world_tiles(r.pb)
    for ly, row in enumerate(LAYOUT):
        for lx, c in enumerate(row):
            want = FLOOR if (c == "D" and solved) else EXPECT0[c]
            got = grid[Y0 + ly][X0 + lx]
            assert got == want, f"cell {lx},{ly} '{c}' is tile {got}, not {want}"
    assert (r.m(PHASE), r.m(GATES), r.m(FIGHT), r.m(DONE)) == (0, 0, 0, 0)
    assert r.m(KEY) == (2 if solved else 0)
    assert (r.m(JX), r.m(JY)) == (PX(3), PY(12))
    assert not r.enemies(), f"hostiles in the entry state: {r.enemies()}"
    return grid


def check_doors(grid):
    """The entrance is reachable from every open edge of the field."""
    walk = lambda t: t not in tsa.HARD_SCENERY and t != WALL  # noqa: E731
    start = (X0, Y0 + 17)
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
    assert not missing, f"doors cut off from the chamber entrance: {missing}"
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
    r.pb.memory[e + 14] = 1                  # pierce
    r.pb.memory[e + 16] = 60                 # lifetime
    r.pb.memory[e + 25] = 0x44
    r.pb.memory[e + 26] = 4
    r.pb.memory[e + 1] = 0x11                # ACTIVE | PLAYER_PROJ
    r.tick(4)
    assert not r.m(e + 1) & 1, "the shot was not stopped"


def open_room(seed):
    cands = crux_cell_candidates(seed, STAGE)
    assert cands, "no Crucible candidate cell"
    pb = tsa.generated_room(STAGE, seed, local_room=cands[0],
                            keep_running=True)
    real = pb.memory[CELL]
    assert real == cands[0], (
        f"_rime_cell {real} is not the mirrored cell {cands[0]}")
    assert pb.memory[KIND] == PUZZLE_RIME_ROOM, (
        f"room_puzzle_kind={pb.memory[KIND]} (cell {real})")
    assert pb.memory[LIVE] == 2, f"rime_live={pb.memory[LIVE]}"
    return Run(pb), real


def enter(r):
    r.set_pos(*at(-1, 17))
    r.tick(2)
    r.walk(2, 17)
    assert r.cell() == (2, 17), f"could not walk in: {r.cell()}"


def lure_and_pen(r):
    """Lead the Jagger east, outrun it back to the switch."""
    r.walk(13, 17)
    for _ in range(600):
        if r.m(JX) >= PX(12):
            break
        r.tick()
    assert r.m(JX) >= PX(12), f"Jagger did not follow east: {r.m(JX)}"
    r.walk(7, 17)
    r.walk(7, 16)
    assert r.m(PHASE) == 1, "switch did not raise the crystals"
    assert r.m(JX) >= PX(8), f"Jagger not penned east: {r.m(JX)}"


def cross_to_hall(r):
    r.walk(7, 17)
    r.walk(3, 17)
    hp = r.hp()
    r.walk(3, 10, axis_first="y")
    assert r.cell() == (3, 10), f"could not cross the lane: {r.cell()}"
    assert r.hp() == hp, "hurt crossing a clear lane"


def main():
    states = no_softlock()
    print(f"  layout search OK ({states} reachable states, none stranded)")

    cellset = {}
    for seed in EXTRA_SEEDS:
        r, cell = open_room(seed)
        doors = check_doors(check_entry_state(r))
        cellset[seed] = (cell, doors)
        r.pb.stop(save=False)
    print("  chamber present on every seed: " + ", ".join(
        f"{s:08X} cell {c} ({d} doors)" for s, (c, d) in cellset.items()))

    r, cell = open_room(SEED)
    doors = check_doors(check_entry_state(r))
    hp0 = r.hp()
    enter(r)

    # --- the naive step: the Jagger is penned on the crossing.
    r.walk(7, 16)
    assert r.m(PHASE) == 1 and r.m(JX) <= PX(4), (
        f"naive switch: phase {r.m(PHASE)} jagger {r.m(JX)}")
    assert tile(r, 3, 11) == FLOOR2 and tile(r, 6, 12) == CRYSTAL
    r.walk(7, 17)
    r.walk(3, 17)
    r.pb.memory[PL + 15] = 0
    r.walk(3, 10, limit=150, axis_first="y")
    assert r.cell()[1] > 13, f"crossed a guarded lane: {r.cell()}"
    # Nor do i-frames carry the hero through its body.
    r.shielded()
    r.walk(3, 10, limit=150, axis_first="y")
    assert r.cell()[1] > 13, f"crossed a guarded lane on i-frames: {r.cell()}"
    assert r.hp() < hp0, "the penned Jagger did not guard the crossing"
    hp1 = r.hp()
    print(f"  naive switch pens the Jagger on the crossing (hp {hp0}->{hp1})")

    # --- flip back, lure, pen it clear, cross.
    r.pb.memory[PL + 15] = 0
    r.walk(7, 17)
    r.walk(7, 16)
    assert r.m(PHASE) == 0 and tile(r, 3, 11) == PILLAR
    r.walk(7, 17)
    lure_and_pen(r)
    cross_to_hall(r)
    shot_at(r, PX(6) + 2, PY(12) + 2)
    assert tile(r, 6, 12) == CRYSTAL, "a shot broke the pen wall"
    print("  lure, pen and cross OK; the pen wall cannot be shot out")

    # --- hall plate: sealed arena, three bodies.
    r.walk(8, 10)
    r.shielded()
    r.walk(8, 6, axis_first="y", until=lambda: r.m(FIGHT))
    r.tick(20)
    assert (r.m(FIGHT), r.m(GATES)) == (1, 3), "plate did not start the fight"
    assert len(r.enemies()) == 3, f"plate pack: {r.enemies()}"
    assert all(tile(r, x, y) == LOCKED for x, y in cells("g") + cells("v"))
    hp_fight = r.hp()

    # --- Pack RESET ROOM in the middle of the fight.
    r.pack(TOOL_RESET)
    assert r.pos() == (PX(1), PY(17)), f"reset did not warp hero: {r.pos()}"
    assert r.m(RESETS) == 1
    check_entry_state(r)
    assert r.hp() <= hp_fight, "reset refunded HP"
    print("  Pack RESET ROOM mid-fight restores the entry state")

    # --- plate route to the key.
    r.tick(35)
    r.pb.memory[PL + 15] = 0
    lure_and_pen(r)
    cross_to_hall(r)
    r.walk(8, 10)
    r.shielded()
    r.walk(8, 6, axis_first="y", until=lambda: r.m(FIGHT))
    r.tick(20)
    assert r.m(FIGHT) == 1
    r.clear_pack()
    r.tick(10)
    assert (r.m(FIGHT), r.m(GATES), r.m(DONE)) == (0, 0, 1)
    assert all(tile(r, x, y) == FLOOR for x, y in cells("g") + cells("v"))
    r.walk(8, 4, axis_first="y")
    assert r.cell() == (8, 4), f"arena walk stalled at {r.cell()}"
    r.walk(3, 4)
    assert r.cell() == (3, 4), f"vault doorway walk stalled at {r.cell()}"
    r.shielded()
    r.walk(2, 2, axis_first="y", until=lambda: r.m(KEY))
    r.tick(20)
    assert (r.m(KEY), r.m(FIGHT), r.m(GATES)) == (1, 2, 2), (
        f"key trap: key {r.m(KEY)} fight {r.m(FIGHT)} gates {r.m(GATES)} "
        f"at {r.cell()} {r.pos()}")
    assert len(r.enemies()) == 2, f"trap pack: {r.enemies()}"
    assert all(tile(r, x, y) == LOCKED for x, y in cells("v"))
    # Pads are dark while the trap pack lives.
    r.pb.memory[PL + 15] = 250
    r.walk(2, 5, axis_first="y")
    r.walk(2, 6, axis_first="y")
    assert r.cell()[0] < 5, f"pad worked during the trap: {r.cell()}"
    r.clear_pack()
    r.tick(10)
    assert (r.m(FIGHT), r.m(GATES), r.m(DONE)) == (0, 0, 3)
    r.pb.memory[PL + 15] = 0
    print("  plate fight, key trap and dark pads OK")

    # --- carry the key out over the spent plate, onto the entrance plate.
    r.walk(3, 4, axis_first="y")
    r.walk(8, 4)
    r.walk(8, 10, axis_first="y")
    assert r.m(FIGHT) == 0, "a spent plate fired again"
    r.walk(3, 10)
    r.walk(3, 15, axis_first="y")
    assert r.cell() == (3, 15) and r.m(KEY) == 1
    hp_key = r.hp()
    r.walk(2, 15, until=lambda: r.m(RESETS) == 2)
    r.tick(40)                  # the repaint takes a frame per changed tile
    assert r.m(RESETS) == 2, "entrance plate did not reset"
    check_entry_state(r)
    assert r.hp() <= hp_key, "plate reset refunded HP"
    print("  entrance plate reset returns the key to its stand")

    # --- pad route: no plate fight at all, then the full solve.
    r.tick(35)
    r.pb.memory[PL + 15] = 0
    lure_and_pen(r)
    cross_to_hall(r)
    r.walk(16, 10)
    assert r.m(PHASE) == 0, "hall switch did not flip"
    assert r.m(CHARGE) == 1, "hall pedestal gave no Pipes charge"
    assert tile(r, 14, 8) == FLOOR2 and tile(r, 3, 11) == PILLAR
    r.walk(14, 10)
    r.walk(14, 3, axis_first="y", until=lambda: r.cell()[0] < 5)
    r.tick(4)
    assert r.cell() in ((3, 6), (3, 5)), f"pad did not carry to the vault: {r.cell()}"
    assert (r.m(FIGHT), r.m(DONE)) == (0, 0), "pad route still met the plate"
    r.shielded()
    r.walk(2, 2, axis_first="y", until=lambda: r.m(KEY))
    r.tick(20)
    assert (r.m(KEY), r.m(FIGHT)) == (1, 2)
    r.clear_pack()
    r.tick(10)
    r.pb.memory[PL + 15] = 0
    r.walk(2, 5, axis_first="y")
    r.walk(2, 6, axis_first="y", until=lambda: r.cell()[0] > 5)
    r.tick(4)
    assert r.cell() in ((15, 3), (15, 4)), f"pad did not carry back: {r.cell()}"
    r.walk(14, 9, axis_first="y")
    r.walk(16, 9)
    r.walk(16, 10)
    assert r.m(PHASE) == 1 and r.m(JX) >= PX(8), (
        f"hall switch: phase {r.m(PHASE)} jagger {r.m(JX)}")
    # Rime Pipes freeze the room, the Jagger included.
    r.pack(TOOL_PIPES)
    assert r.m(CHARGE) == 0 and r.m(FREEZE) > 0, "Pipes did not freeze"
    jx = r.m(JX)
    r.tick(30)
    assert r.m(JX) == jx, "frozen Jagger moved"
    r.walk(16, 9)
    r.walk(3, 9)
    hp_x = r.hp()
    r.walk(3, 15, axis_first="y")
    assert r.cell() == (3, 15) and r.hp() == hp_x
    assert not r.m(RS + 27) & SOLVED_BIT
    r.walk(13, 15)
    r.walk(13, 17, axis_first="y")
    r.tick(30)
    assert r.m(KEY) == 2 and r.m(RS + 27) & SOLVED_BIT, "key did not open its door"
    assert all(tile(r, x, y) == FLOOR for x, y in cells("D"))
    loot = [i for i in range(32) if r.m(EN + i * 28) == 3
            and r.m(EN + i * 28 + 1) & 1
            and (r.m(EN + i * 28 + 3) | r.m(EN + i * 28 + 4) << 8) >= PX(14)]
    assert len(loot) == 2, f"reward nook holds {len(loot)} pickups"
    r.walk(15, 17)
    assert r.cell() == (15, 17), f"could not walk into the nook: {r.cell()}"
    print("  pad route, Pipes, key door and reward OK")

    # --- a solved room still resets, and stays solved.
    r.pack(TOOL_RESET)
    assert r.m(RESETS) == 3
    check_entry_state(r, solved=True)

    assert r.lane_violations == 0, f"Jagger left its lane {r.lane_violations}x"
    assert r.pen_violations == 0, f"Jagger inside the pen wall {r.pen_violations}x"
    assert r.escapes == 0, (
        f"a pack left the sealed rooms {r.escapes}x, last at local px {r.escaped}")
    assert r.hp() >= 1

    if CAPTURE:
        out = Path(CAPTURE)
        out.mkdir(parents=True, exist_ok=True)
        fr = [f.resize((640, 576), 0) for f in r.frames[::3]]
        if fr:
            fr[0].save(out / "crux_room_4x.gif", save_all=True,
                       append_images=fr[1:], duration=100, loop=0)
        print(f"  capture: {len(fr)} frames -> {out}")
    r.pb.stop(save=False)
    print(f"[crux-room] PASS cell {cell}, {doors} doors reach the entrance; "
          f"lure, plate pack, pad skip, key trap, key door, both resets; "
          f"hurts {r.hurts}, final hp {r.hp()}")


if __name__ == "__main__":
    main()
