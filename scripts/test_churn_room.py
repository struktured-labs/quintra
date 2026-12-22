#!/usr/bin/env python3
"""ROM regression: Shadow Keep's Turret Churn (#997), an optional pocket.

A turret in the wing's north wall fires bolts; a bolt landing on the gold
switch flips the nook's side door, then a lockout holds the turret. This
proves headlessly that
  * the pocket is generated on every sampled seed, in the cell the Python
    mirror names, with an always-open entrance reachable from the field's
    doors, and no layout state strands the hero,
  * left alone, the turret keeps churning the door, a lockout of at least
    64 frames follows every flip, and the door tiles follow its state,
  * a shut never lands on a hero standing in the doorway,
  * a bolt that meets the hero first hurts and flips nothing,
  * a Pipes freeze from the pedestal holds the turret's cadence,
  * four player shots in the muzzle destroy the turret and open the door
    for good,
  * the prize plate pays one Pack tool charge and sets the per-dungeon
    solved bit (no new bit), once, and
  * the reset plate and Pack RESET ROOM restore the entry state without
    refunding HP.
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
STAGE = 5                                    # bosses_beaten: Shadow Keep
SEED = int(os.environ.get("CHURN_SEED", "0xCAFE1234"), 16)
EXTRA_SEEDS = (0x1818E811, 0x0BADF00D, 0x5EED5EED)
PUZZLE_RIME_ROOM = 7
X0, Y0, W, H = 16, 15, 14, 14
FLOOR, WALL, SWITCH, PRESSED, LOCKED, SLIT = 1, 2, 33, 122, 126, 125
SOLVED_BIT = 0x20
DOOR = (5, 3)
TOOL_PIPES, TOOL_RESET = 4, 5

A = tsa.addr
RS, PL, EN = tsa.RS, tsa.PL, tsa.EN
LIVE, CELL, CHARGE, FREEZE, RESETS = (A(n) for n in (
    "_rime_live", "_rime_cell", "_rime_charge", "_room_freeze_beats",
    "_rime_resets"))
CDOOR, CHP, CTT, CTELL, CHEAD, CLOCK, CPEND, CSHOT, CFLIPS = (A(n) for n in (
    "_churn_door", "_churn_hp", "_churn_tt", "_churn_tell", "_churn_head",
    "_churn_lock", "_churn_pend", "_churn_shot", "_churn_flips"))
KIND = A("_room_puzzle_kind")
SCREEN = A("_loop_current_screen")
FRAME = A("_loop_frame_counter")
SEL = A("_selected_tool")
TM, EXT, BOT = (A("_room_tilemap"), A("_room_world_extension"),
                A("_room_world_bottom"))
PUZZLES = RS + 27                            # run_state.dungeon_puzzles


def read_layout():
    src = (ROOT / "src/game/churn_room.c").read_text()
    body = src.split("CHURN-LAYOUT-BEGIN")[1].split("CHURN-LAYOUT-END")[0]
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


def no_softlock():
    """From every reachable (cell, door) the entrance stays reachable.

    The door may flip whenever the hero is not standing in it (the turret
    never stops while it lives, and its death leaves the door open)."""
    def solid(c, door):
        return c in "#X" or (c == "g" and not door)

    def steps(state):
        (x, y), door = state
        if LAYOUT[y][x] != "g":
            yield (x, y), door ^ 1            # a bolt flips it
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < W and 0 <= ny < H and not solid(LAYOUT[ny][nx], door):
                yield (nx, ny), door

    start = ((0, 10), 0)
    seen, q, back = {start}, deque([start]), {}
    while q:
        s = q.popleft()
        for n in steps(s):
            back.setdefault(n, set()).add(s)
            if n not in seen:
                seen.add(n)
                q.append(n)
    home = {s for s in seen if s[0] == (0, 10)}
    q = deque(home)
    while q:
        s = q.popleft()
        for p in back.get(s, ()):
            if p not in home:
                home.add(p)
                q.append(p)
    stuck = seen - home
    assert not stuck, f"states that cannot return: {sorted(stuck)[:6]}"
    reached = {c for c, _ in seen}
    for ch in "GSg":
        for c in cells(ch):
            assert c in reached, f"'{ch}' cell {c} can never be stood on"
    # With the door shut for good the nook is sealed: the prize needs it.
    nook = {(x, y) for x in range(1, 5) for y in range(1, 6)}
    shut = {(0, 10)}
    q = deque(shut)
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if (0 <= nx < W and 0 <= ny < H and (nx, ny) not in shut
                    and not solid(LAYOUT[ny][nx], 0)):
                shut.add((nx, ny))
                q.append((nx, ny))
    assert not (nook & shut), "the nook is reachable with the door shut"
    return len(seen)


class Run:
    def __init__(self, pb):
        self.pb = pb
        self.flip_frames = []
        self._door = None
        self._f = 0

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

    def shielded(self):
        self.pb.memory[PL + 15] = 250

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()
            self._f += 1
            d = self.m(CDOOR)
            if self._door is not None and d != self._door:
                self.flip_frames.append(self._f)
            self._door = d

    def walk(self, lx, ly, limit=500, axis_first="x"):
        """Hold the d-pad until the hero's feet are mid-cell or it stalls."""
        tx, ty = at(lx, ly)
        for axis in (axis_first, "y" if axis_first == "x" else "x"):
            stall, last, held = 0, None, None
            for _ in range(limit):
                x, y = self.pos()
                cur, tgt = (x, tx) if axis == "x" else (y, ty)
                if abs(cur - tgt) <= 1:
                    break
                btn = (("right" if tgt > cur else "left") if axis == "x"
                       else ("down" if tgt > cur else "up"))
                if btn != held:
                    if held:
                        self.pb.button_release(held)
                        self.tick()
                    self.pb.button_press(btn)
                    held = btn
                self.tick()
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


EXPECT = {"#": WALL, ".": FLOOR, "X": SLIT, "S": PRESSED, "g": LOCKED,
          "G": SWITCH, "R": SWITCH}


def check_entry_state(r, solved=False):
    grid = world_tiles(r.pb)
    for ly, row in enumerate(LAYOUT):
        for lx, c in enumerate(row):
            want = PRESSED if (c == "G" and solved) else EXPECT[c]
            got = grid[Y0 + ly][X0 + lx]
            assert got == want, f"cell {lx},{ly} '{c}' is tile {got}, not {want}"
    assert (r.m(CDOOR), r.m(CHP), r.m(CPEND)) == (0, 4, 0), (
        f"door {r.m(CDOOR)} hp {r.m(CHP)} pend {r.m(CPEND)}")
    assert not r.m(CHARGE) and not r.m(FREEZE)
    return grid


def check_doors(grid):
    """The entrance is reachable from every open edge of the field."""
    walk = lambda t: t not in tsa.HARD_SCENERY and t not in (WALL, SLIT, LOCKED)  # noqa: E731
    start = (X0, Y0 + 10)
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


def free_slot(r):
    return next(i for i in range(31, -1, -1) if not r.m(EN + i * 28 + 1) & 1)


def place_shot(r, x, y, vy=-2):
    """Write one live player shot on a world pixel, flying up; no tick."""
    e = EN + free_slot(r) * 28
    for k in range(28):
        r.pb.memory[e + k] = 0
    r.pb.memory[e] = 1                       # ENT_PROJECTILE
    tsa.put16(r.pb, e + 3, x)
    tsa.put16(r.pb, e + 7, y)
    r.pb.memory[e + 11] = vy & 0xFF
    r.pb.memory[e + 14] = 1
    r.pb.memory[e + 16] = 60
    r.pb.memory[e + 25] = 0x44
    r.pb.memory[e + 26] = 4
    r.pb.memory[e + 1] = 0x11                # ACTIVE | PLAYER_PROJ
    return e


def shot_at(r, x, y, vy=-2):
    """One live player shot in the muzzle, stopped there."""
    e = place_shot(r, x, y, vy)
    r.tick(3)
    assert not r.m(e + 1) & 1, "the shot was not stopped"


def open_room(seed):
    cands = crux_cell_candidates(seed, STAGE)
    assert cands, "no Turret Churn candidate cell"
    pb = tsa.generated_room(STAGE, seed, local_room=cands[0],
                            keep_running=True)
    real = pb.memory[CELL]
    assert real == cands[0], (
        f"_rime_cell {real} is not the mirrored cell {cands[0]}")
    assert pb.memory[KIND] == PUZZLE_RIME_ROOM, (
        f"room_puzzle_kind={pb.memory[KIND]} (cell {real})")
    assert pb.memory[LIVE] == 4, f"rime_live={pb.memory[LIVE]}"
    return Run(pb), real


def wait_for(r, cond, limit):
    for _ in range(limit):
        if cond():
            return True
        r.tick()
    return cond()


def main():
    states = no_softlock()
    print(f"  layout search OK ({states} reachable states, none stranded)")

    seen = {}
    for seed in EXTRA_SEEDS:
        r, cell = open_room(seed)
        seen[seed] = (cell, check_doors(check_entry_state(r)))
        r.pb.stop(save=False)
    print("  pocket present on every seed: " + ", ".join(
        f"{s:08X} cell {c} ({d} doors)" for s, (c, d) in seen.items()))

    r, cell = open_room(SEED)
    check_doors(check_entry_state(r))
    puz = PUZZLES
    assert not r.m(puz) & SOLVED_BIT, "solved bit set on entry"

    # --- left alone in the hall, the turret churns the door.
    r.set_pos(*at(7, 9))
    r.shielded()
    r.tick(2400)
    flips = r.flip_frames
    assert len(flips) >= 3, f"only {len(flips)} door flips in 2400 frames"
    gaps = [b - a for a, b in zip(flips, flips[1:])]
    assert min(gaps) >= 64, f"a flip came {min(gaps)} frames after the last"
    # The lockout: a flip arms 64 frames that hold the turret's clock.
    f0 = r.m(CFLIPS)
    assert wait_for(r, lambda: r.m(CFLIPS) != f0, 400), "no flip to time"
    assert r.m(CLOCK) in (63, 64), f"lockout {r.m(CLOCK)} after a flip"
    tt, tell = r.m(CTT), r.m(CTELL)
    r.tick(40)
    assert (r.m(CTT), r.m(CTELL)) == (tt, tell) and r.m(CSHOT) == 0xFF, \
        "the turret's clock ran during the lockout"
    assert wait_for(r, lambda: r.m(CLOCK) == 0, 40), "the lockout never ended"
    want = FLOOR if r.m(CDOOR) else LOCKED
    assert tile(r, *DOOR) == want and tile(r, DOOR[0], DOOR[1] + 1) == want
    print(f"  churn: {len(flips)} flips in 2400 frames, gaps >= {min(gaps)},"
          " a 64-frame lockout after each")

    # --- a shut never lands on the hero in the doorway.
    r.pb.memory[CDOOR] = 1
    r.tick(1)
    r.set_pos(*at(*DOOR))
    r.pb.memory[CPEND] = 1
    r.tick(30)
    assert r.m(CDOOR) == 1 and r.m(CPEND) == 1, "the door shut on the hero"
    r.set_pos(*at(7, 4))
    r.tick(3)
    assert r.m(CDOOR) == 0 and r.m(CPEND) == 0, "the held shut never landed"
    assert tile(r, *DOOR) == LOCKED
    print("  a shut waits until the doorway is clear")

    # --- a bolt that meets the hero first flips nothing.
    r.pb.memory[PL + 15] = 0
    r.set_pos(*at(9, 2))                   # in the south lane, above the switch
    r.pb.memory[CLOCK] = 0
    r.pb.memory[CTELL] = 0
    r.pb.memory[CHEAD] = 1
    r.pb.memory[CTT] = 1
    flips0, hp0 = r.m(CFLIPS), r.hp()
    ok = wait_for(r, lambda: r.hp() < hp0, 120)
    # The aim rule sends it west when the hero is level with the muzzle;
    # force the south lane if so.
    if not ok:
        r.pb.memory[CHEAD] = 1
        r.pb.memory[CTELL] = 2
        ok = wait_for(r, lambda: r.hp() < hp0, 60)
    assert ok, "the bolt did not hit the hero in its lane"
    r.tick(30)
    assert r.m(CFLIPS) == flips0, "a bolt the hero blocked still flipped"
    print(f"  the hero blocks a bolt (hp {hp0}->{r.hp()}), no flip")

    # --- freeze: the pedestal charge and Pack PIPES hold the cadence.
    r.shielded()
    r.set_pos(*at(6, 9))
    r.walk(11, 9)
    assert wait_for(r, lambda: r.m(CHARGE) == 1, 30), "no Pipes charge"
    r.pack(TOOL_PIPES)
    assert r.m(FREEZE) > 0 and not r.m(CHARGE), "PIPES did not freeze"
    f0, tt0, tell0, lock0 = r.m(CFLIPS), r.m(CTT), r.m(CTELL), r.m(CLOCK)
    r.tick(100)
    assert r.m(FREEZE) > 0
    assert (r.m(CTT), r.m(CTELL), r.m(CLOCK)) == (tt0, tell0, lock0), \
        "the turret's clock ran during a freeze"
    assert r.m(CFLIPS) == f0
    wait_for(r, lambda: r.m(FREEZE) == 0, 400)
    print("  a Pipes freeze holds the turret's cadence")

    # --- one attack is one hit (#1009): a three-shot volley in the muzzle
    # at once (a claw combo, a bubble burst) spends every shot but takes
    # 1 HP; the next attack 12+ frames later lands.
    r.set_pos(*at(10, 7))
    volley = [place_shot(r, PX(9) + dx, PY(2)) for dx in (0, 4, 8)]
    r.tick(3)
    assert not any(r.m(e + 1) & 1 for e in volley), "a volley shot survived"
    assert r.m(CHP) == 3, f"a 3-shot volley took {4 - r.m(CHP)} HP, not 1"
    r.tick(12)
    # --- four muzzle hits destroy it; the door opens for good.
    for _ in range(3):
        shot_at(r, PX(9) + 4, PY(2))
        r.tick(12)
    assert r.m(CHP) == 0, f"turret hp {r.m(CHP)} after four hits"
    assert r.m(CDOOR) == 1 and tile(r, *DOOR) == FLOOR
    f0 = r.m(CFLIPS)
    r.tick(600)
    assert r.m(CDOOR) == 1 and r.m(CFLIPS) == f0, "the dead turret churned"
    print("  one volley is one hit; four hits destroy the turret; the door"
          " stays open")

    # --- the prize plate pays once.
    pickups0 = sum(1 for i in range(32)
                   if r.m(EN + i * 28) == 3 and r.m(EN + i * 28 + 1) & 1)
    r.set_pos(*at(7, 4))
    r.walk(3, 4)
    r.walk(3, 2, axis_first="y")
    assert r.m(puz) & SOLVED_BIT, f"not solved at {r.cell()}"
    assert tile(r, 2, 2) == PRESSED and tile(r, 3, 2) == PRESSED
    pickups1 = sum(1 for i in range(32)
                   if r.m(EN + i * 28) == 3 and r.m(EN + i * 28 + 1) & 1)
    assert pickups1 == pickups0 + 1, f"pickups {pickups0}->{pickups1}"
    r.walk(2, 4)
    r.walk(2, 2, axis_first="y")
    pickups2 = sum(1 for i in range(32)
                   if r.m(EN + i * 28) == 3 and r.m(EN + i * 28 + 1) & 1)
    assert pickups2 <= pickups1, "the prize paid twice"
    print("  the prize plate pays one tool charge, once")

    # --- Pack RESET ROOM restores the entry state; HP is not refunded.
    r.pb.memory[PL + 2] = max(2, r.hp() - 2)
    hp = r.hp()
    resets = r.m(RESETS)
    r.pack(TOOL_RESET)
    assert r.m(RESETS) == resets + 1, "RESET ROOM did not reset"
    check_entry_state(r, solved=True)
    assert r.hp() == hp, "reset refunded HP"
    assert r.cell()[0] <= 2 and r.cell()[1] in (9, 10, 11), \
        f"reset left the hero at {r.cell()}"

    # --- and the entrance-side reset plate does the same.
    r.tick(60)
    r.pb.memory[CDOOR] = 1
    r.pb.memory[CHP] = 1
    r.set_pos(*at(5, 8))
    r.tick(2)
    r.pb.button_press("left")    # step west onto the plate, once
    wait_for(r, lambda: r.m(RESETS) != resets + 1, 120)
    r.pb.button_release("left")
    r.tick(60)
    assert r.m(RESETS) == resets + 2, (
        f"the reset plate reset {r.m(RESETS) - resets - 1} times")
    check_entry_state(r, solved=True)
    print("  RESET ROOM and the reset plate restore the entry state")
    print("[churn-room] PASS")


if __name__ == "__main__":
    main()
