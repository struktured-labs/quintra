#!/usr/bin/env python3
"""ROM regression: the Mire Ferry (#996), choice keys + flip conveyor + lure.

Headless proof for the optional Toxic Mire pocket that
  * it is built in the mirrored cell on every sampled seed, with the
    authored tiles, and never touches the dungeon's solved bits,
  * every cell is reachable from the always-open entrance once its doors
    are open, and nothing locked stands between the hero and the exit,
  * a wrong key (or none) is refused at a door and nothing is spent, one
    key of each type is the cap, and a matching key opens its door,
  * a guide inside the entry hall talks (A) about the lure,
  * the lure drops anywhere in the pocket, START is cued on pickup and
    again past the Star door, and the lure wakes the Stone Jagger, which
    the east belt keeps carrying back, even from a drop on the entry side,
  * the flip plate turns the lane west, the belt ferries the Jagger onto
    the weight plate, and the plate holds the gate open,
  * one Heart key buys one of two rooms: the vault restores HP and MP, the
    closet pays 5 coins, each once per room build,
  * the Jagger never does damage and eats shots (the cell's own monsters
    may still land a hit; those are not counted against it),
  * Pack RESET ROOM, the entrance plate and walking out each restore the
    entry state, and a payout never comes back.
"""
import os
import re
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import ferry_cell_candidates  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STAGE = 4
SEED = int(os.environ.get("FERRY_SEED", "0xCAFE1234"), 16)
EXTRA_SEEDS = (0x1818E811, 0x0BADF00D, 0x5EED5EED)
PUZZLE_RIME_ROOM = 7
X0, Y0, W, H = 18, 11, 12, 18
FLOOR, WALL, FLOOR2, LOCKED, SWITCH, PRESSED = 1, 2, 19, 126, 33, 122

A = tsa.addr
RS, PL, EN = tsa.RS, tsa.PL, tsa.EN
LIVE, CELL, CHARGE, RESETS = (A(n) for n in (
    "_rime_live", "_rime_cell", "_rime_charge", "_rime_resets"))
JX, JY = A("_rime_jx"), A("_rime_jy")
HELD, PED, OPEN, PAID, DIR, GATE, WPRESS, LURE, JST, REFUSE = (A(n) for n in (
    "_ferry_held", "_ferry_ped", "_ferry_open", "_ferry_paid", "_ferry_dir",
    "_ferry_gate", "_ferry_wpress", "_ferry_lure", "_ferry_jst",
    "_ferry_refusals"))
HINTS = A("_ferry_hints")
DLG_KIND, DLG_TOPIC = A("_dialog_kind"), A("_dialog_topic")
SCREEN_DIALOG = 10
PICKUP_WAYFARER, FERRY_GUIDE = 21, 16
KIND = A("_room_puzzle_kind")
SCREEN = A("_loop_current_screen")
FRAME = A("_loop_frame_counter")
SEL = A("_selected_tool")
ENC_PHASE = A("_room_encounter_phase")
TM, EXT, BOT = (A("_room_tilemap"), A("_room_world_extension"),
                A("_room_world_bottom"))
TOOL_LURE, TOOL_RESET = 4, 5
HEART, STAR = 1, 2
DOOR_STAR, DOOR_W, DOOR_E = 1, 2, 4
PAID_COIN, PAID_VAULT = 1, 2
J_SEEK, J_SETTLED = 1, 2
PICKUP_COIN_5 = 2
RS_PUZZLES = 27   # run_state.dungeon_puzzles (as test_crux_room reads it)


def read_layout():
    src = (ROOT / "src/game/ferry_room.c").read_text()
    body = src.split("FERRY-LAYOUT-BEGIN")[1].split("FERRY-LAYOUT-END")[0]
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


# -- the layout as a graph -------------------------------------------------
def reach(open_doors):
    solid = set("#=") | ({"s", "h", "g"} - set(open_doors))
    start = (0, 6)
    seen, q = {start}, deque([start])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in seen \
                    and LAYOUT[ny][nx] not in solid:
                seen.add((nx, ny))
                q.append((nx, ny))
    return seen


def check_layout():
    closed = reach("")
    for c in [(2, 1), (5, 1), (8, 1), (1, 4)]:
        assert c in closed, f"entry-hall fixture {c} is not reachable"
    assert not any(LAYOUT[y][x] in "eWG" for x, y in closed), (
        "the ferry hall is reachable with the Star door locked")
    full = reach("shg")
    walkable = {(x, y) for y, row in enumerate(LAYOUT)
                for x, c in enumerate(row) if c not in "#="}
    assert walkable <= full, f"unreachable: {sorted(walkable - full)[:6]}"
    hall = reach("s")
    assert not any(LAYOUT[y][x] == "G" for x, y in hall), (
        "the vault is reachable with the gate shut")
    assert LAYOUT[6][0] == "." and LAYOUT[7][0] == ".", "entrance is not open"


class Run:
    def __init__(self, pb):
        self.pb = pb
        self.hurts = 0
        self.other_hurts = 0
        self.lane_violations = 0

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

    def clear_enemies(self):
        for i in range(32):
            e = EN + i * 28
            if self.m(e) == 2:
                self.pb.memory[e] = self.pb.memory[e + 1] = 0
        # Retire the room's Director directive too (phase 2 = done, as
        # finish_directive leaves it). A Wave directive answers an empty room
        # with Flutterbats, and whether one reaches the hero moved with frame
        # timing: main failed 2 of 12 start phases on "no damage" (#1098).
        self.pb.memory[ENC_PHASE] = 2

    def tick(self, n=1):
        for _ in range(n):
            hp0 = self.hp()
            self.pb.tick()
            if self.m(SCREEN) == 5 and self.m(LIVE) == 3:
                jx, jy = self.m(JX), self.m(JY)
                if self.hp() < hp0:
                    # The cell's own monsters respawn after clear_enemies
                    # and can land a shot; that is not the Jagger. Count a
                    # hurt against it only when the hero's hurtbox is within
                    # a few pixels of the Jagger's touch box (the Crucible's
                    # rime_jagger_hazards box, jx+2..jx+14, jy+2..jy+16).
                    if self.near_jagger(jx, jy):
                        self.hurts += 1
                    else:
                        self.other_hurts += 1
                if not (PX(1) <= jx <= PX(9) and jy == PY(11)):
                    self.lane_violations += 1

    def near_jagger(self, jx, jy, slack=4):
        x, y = self.pos()
        hx, hy = x + 5, y + 9                     # hero hurtbox, 6x6
        bx, by = jx + 2 - slack, jy + 2 - slack
        return (hx + 6 > bx and hx < bx + 12 + 2 * slack
                and hy + 6 > by and hy < by + 14 + 2 * slack)

    def walk(self, lx, ly, limit=500, axis_first="x"):
        """Hold the d-pad until the hero's feet are mid-cell or it stalls
        (held, never re-tapped: a double tap is a dodge-dash)."""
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

    def nudge_right(self, lx):
        """Step right one frame at a time until the hero is at or right of
        cell lx's centre."""
        tx = at(lx, 0)[0]
        for _ in range(30):
            if self.pos()[0] >= tx:
                break
            self.press("right", 1, 6)
        return self.pos()

    def press(self, btn, held=5, rel=6):
        self.pb.button_press(btn)
        self.tick(held)
        self.pb.button_release(btn)
        self.tick(rel)

    def pack(self, tool):
        self.press("start", 5, 6)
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


EXPECT0 = {"#": WALL, ".": FLOOR, "J": FLOOR, "e": FLOOR2, "p": FLOOR2,
           "=": LOCKED, "s": LOCKED, "h": LOCKED, "g": LOCKED, "W": SWITCH,
           "G": SWITCH, "r": SWITCH, "f": SWITCH}


def check_tiles(r, label):
    grid = world_tiles(r.pb)
    bad = [(x, y, LAYOUT[y][x], grid[Y0 + y][X0 + x])
           for y in range(H) for x in range(W)
           if grid[Y0 + y][X0 + x] != EXPECT0[LAYOUT[y][x]]]
    assert not bad, f"{label}: tiles off the layout: {bad[:6]}"


def open_room(seed):
    cands = ferry_cell_candidates(seed, STAGE)
    assert cands, "no Mire Ferry candidate cell"
    pb = tsa.generated_room(STAGE, seed, local_room=cands[0],
                            keep_running=True)
    real = pb.memory[CELL]
    assert real == cands[0], (
        f"_rime_cell {real} is not the mirrored cell {cands[0]}")
    assert pb.memory[KIND] == PUZZLE_RIME_ROOM, (
        f"room_puzzle_kind={pb.memory[KIND]} (cell {real})")
    assert pb.memory[LIVE] == 3, f"rime_live={pb.memory[LIVE]}"
    return Run(pb), real


def enter(r):
    r.set_pos(*at(-1, 6))
    r.tick(2)
    r.walk(2, 6)
    assert r.cell() == (2, 6), f"could not walk in: {r.cell()}"


def entry_state(r, label):
    assert r.m(HELD) == 0 and r.m(PED) == HEART | STAR, (
        f"{label}: keys held={r.m(HELD)} ped={r.m(PED)}")
    assert r.m(OPEN) == 0 and r.m(GATE) == 0 and r.m(DIR) == 0, (
        f"{label}: open={r.m(OPEN)} gate={r.m(GATE)} dir={r.m(DIR)}")
    assert r.m(LURE) == 0 and r.m(CHARGE) == 0, f"{label}: lure={r.m(LURE)}"
    assert r.m(JST) == 0 and r.m(JX) == PX(9), (
        f"{label}: Jagger st={r.m(JST)} x={r.m(JX)}")
    for (x, y) in cells("s") + cells("h") + cells("g"):
        assert tile(r, x, y) == LOCKED, f"{label}: door {x},{y} not relocked"


def coin_in_closet(r):
    for i in range(32):
        e = EN + i * 28
        if r.m(e) == 3 and r.m(e + 1) & 1 and r.m(e + 17) == PICKUP_COIN_5:
            x = r.m(e + 3) | r.m(e + 4) << 8
            y = r.m(e + 7) | r.m(e + 8) << 8
            if PX(1) <= x < PX(3) and PY(15) <= y < PY(17):
                return True
    return False


def main():
    check_layout()
    puzzles = RS + RS_PUZZLES
    for seed in EXTRA_SEEDS:
        r, cell = open_room(seed)
        check_tiles(r, f"seed {seed:#x}")
        r.pb.stop(save=False)
        print(f"[ferry] seed {seed:#x}: cell {cell}, layout exact")

    r, cell = open_room(SEED)
    check_tiles(r, "entry")
    solved0 = r.m(puzzles)
    r.clear_enemies()
    # The guide: a wayfarer inside the entry hall at (9..10, 4..5). A talks.
    r.set_pos(PX(9), PY(6))
    r.tick(2)
    r.press("up", 3, 4)
    r.press("a", 4, 30)
    assert r.m(SCREEN) == SCREEN_DIALOG, f"guide did not talk: screen {r.m(SCREEN)}"
    assert r.m(DLG_KIND) == PICKUP_WAYFARER and r.m(DLG_TOPIC) == FERRY_GUIDE, (
        f"guide dialog kind {r.m(DLG_KIND)} topic {r.m(DLG_TOPIC)}")
    for _ in range(8):
        if r.m(SCREEN) == 5:
            break
        r.press("b", 4, 40)
    assert r.m(SCREEN) == 5, f"guide dialog did not close: screen {r.m(SCREEN)}"
    r.tick(30)
    enter(r)
    entry_state(r, "entry")

    # Paths keep to row 3 and the doorways: pedestals fill rows 1-2 and the
    # reset plate is (1..2, 4..5).
    def to_ped(lx):
        r.walk(lx, 3, axis_first="y")
        r.walk(lx, 3)
        r.walk(lx, 2, axis_first="y")

    def to_star_door():
        r.walk(r.cell()[0], 3, axis_first="y")
        r.walk(5, 3)
        r.walk(5, 7, axis_first="y")
        r.press("down", 12, 4)

    def down_to_ante():
        for _ in range(3):           # the belt drifts the hero sideways
            r.walk(5, 13)
            if r.cell() == (5, 13):
                break
        assert r.cell() == (5, 13), f"could not cross the lane: {r.cell()}"
        r.walk(5, 15, axis_first="y")

    # Keys: a bump with no key, then a wrong key, is refused and spends nothing.
    r.walk(5, 7)
    r.press("down", 12, 4)
    assert r.m(REFUSE) >= 1 and r.m(OPEN) == 0, "a keyless bump opened the door"
    to_ped(3)
    assert r.m(HELD) == HEART, f"Heart key not taken: held={r.m(HELD)}"
    refusals = r.m(REFUSE)
    to_star_door()
    assert r.m(REFUSE) > refusals, "the Heart key was not refused at the Star door"
    assert r.m(HELD) == HEART and r.m(OPEN) == 0, "a wrong key was spent"
    # The cap: a second Heart key is refused (poke one back on its stand).
    r.pb.memory[PED] = r.m(PED) | HEART
    refusals = r.m(REFUSE)
    to_ped(3)
    assert r.m(REFUSE) > refusals and r.m(PED) & HEART, "a second Heart key was taken"
    r.pb.memory[PED] = r.m(PED) & ~HEART
    to_ped(6)
    assert r.m(HELD) == HEART | STAR, f"Star key not taken: held={r.m(HELD)}"

    # Lure: carried from its stand, with LURE then START on the HUD.
    hints = r.m(HINTS)
    to_ped(9)
    assert r.m(LURE) == 1 and r.m(CHARGE) == 1, "lure not carried"
    assert r.m(HINTS) == hints + 1, f"no START cue on pickup: {r.m(HINTS)}"
    r.walk(9, 3, axis_first="y")
    r.walk(4, 3)

    # The Star key opens its door and is spent.
    to_star_door()
    assert r.m(OPEN) & DOOR_STAR and not r.m(HELD) & STAR, (
        f"Star door: open={r.m(OPEN)} held={r.m(HELD)}")
    assert tile(r, 5, 8) == FLOOR and tile(r, 6, 8) == FLOOR
    r.walk(5, 9, axis_first="y")
    assert r.m(HINTS) == hints + 2, f"no START cue past the Star door: {r.m(HINTS)}"
    r.walk(2, 9)
    assert r.cell() == (2, 9), f"not in the ferry hall: {r.cell()}"
    r.pack(TOOL_LURE)
    assert r.m(LURE) == 2 and r.m(JST) == J_SEEK, (
        f"lure drop: lure={r.m(LURE)} jagger={r.m(JST)}")

    # The east belt keeps carrying the woken Jagger back. Belt (2 px a frame
    # east) against seek (0.5 px west) wobbles it over 207..209, so judge
    # the whole wait, not one frame of it (#1004): it never leaves the east
    # end of the lane (a crossing ends at PX(1)) and is still seeking.
    xs = []
    for _ in range(240):
        r.tick()
        xs.append(r.m(JX))
    assert min(xs[60:]) >= PX(7) and r.m(JST) == J_SEEK, (
        f"Jagger crossed the east belt: x {min(xs[60:])}..{max(xs[60:])}, "
        f"state {r.m(JST)}")
    assert r.m(GATE) == 0

    # Flip: the lane runs west and ferries it onto the weight plate.
    r.walk(6, 9)
    assert r.m(DIR) == 1, "the flip plate did not turn the belt"
    assert tile(r, 6, 9) == PRESSED and tile(r, 7, 10) == PRESSED, (
        "the flip plate (a BG switch, #1003) does not show the west belt")
    for _ in range(240):
        if r.m(JST) == J_SETTLED:
            break
        r.tick()
    assert r.m(JST) == J_SETTLED and r.m(JX) == PX(1), (
        f"Jagger not ferried: st={r.m(JST)} x={r.m(JX)}")
    for _ in range(8):
        if r.m(GATE):
            break
        r.tick()
    assert r.m(GATE) == 1 and r.m(WPRESS) == 1, "the weight plate did not open the gate"
    r.tick(6)       # one full-room repaint spans a couple of frames
    assert tile(r, 5, 14) == FLOOR and tile(r, 1, 11) == PRESSED, (
        f"gate tile {tile(r, 5, 14)}, W tile {tile(r, 1, 11)}")

    # One Heart key, two doors: the vault restores HP and MP.
    down_to_ante()
    r.walk(6, 15)
    r.pb.memory[PL + 2] = 2
    r.press("right", 14, 4)
    assert r.m(OPEN) & DOOR_E and not r.m(HELD) & HEART, (
        f"Heart door E: open={r.m(OPEN)} held={r.m(HELD)}")
    refusals = r.m(REFUSE)
    r.walk(4, 15)
    r.press("left", 14, 4)
    assert r.m(REFUSE) > refusals and not r.m(OPEN) & DOOR_W, (
        "the closet door opened without a key")
    r.walk(9, 15)
    r.walk(9, 16, axis_first="y")
    assert r.m(PAID) & PAID_VAULT, "the vault goal did not pay"
    assert r.hp() == r.m(PL + 1) and r.m(PL + 4) == r.m(PL + 3), (
        f"vault: hp {r.hp()}/{r.m(PL + 1)} mp {r.m(PL + 4)}/{r.m(PL + 3)}")
    assert tile(r, 9, 16) == PRESSED

    # Pack RESET ROOM: entry state, hero in the entry hall, HP kept.
    hp = r.hp()
    r.pack(TOOL_RESET)
    r.tick(4)
    entry_state(r, "pack reset")
    assert r.cell()[1] < 8, f"reset left the hero at {r.cell()}"
    assert r.hp() == hp and r.m(PAID) & PAID_VAULT
    assert r.m(RESETS) == 1

    # The closet (poked to the gate-open state): 5 coins, once per build.
    r.pb.memory[OPEN] = DOOR_STAR
    r.pb.memory[JX] = PX(1)
    r.pb.memory[JST] = J_SETTLED
    r.pb.memory[HELD] = HEART
    r.tick(4)
    assert r.m(GATE) == 1, "gate not open for the closet run"
    r.walk(5, 7)
    r.walk(5, 9, axis_first="y")
    down_to_ante()
    r.walk(4, 15)
    coins0 = r.m(PL + 16) | r.m(PL + 17) << 8
    r.press("left", 14, 4)
    assert r.m(OPEN) & DOOR_W and r.m(PAID) & PAID_COIN, (
        f"closet: open={r.m(OPEN)} paid={r.m(PAID)}")
    # Magnetism may already be carrying it to the hero: a pickup in the
    # closet, or 5 coins banked, both prove the payout.
    for _ in range(180):
        coins = r.m(PL + 16) | r.m(PL + 17) << 8
        if coin_in_closet(r) or coins >= coins0 + 5:
            break
        r.tick()
    assert coin_in_closet(r) or coins >= coins0 + 5, (
        f"no 5-coin payout from the closet: coins {coins0} -> {coins}")

    # The entrance plate resets too, and the coin never pays again.
    # Back up across the lane at column 3: the east belt drifts the hero
    # right, and the flip plate is at columns 6-7.
    r.walk(5, 13)
    # At or right of mid-cell: one pixel left of it (inside walk's
    # tolerance) the hero's feet touch the weight plate column and it cannot
    # climb column 3, so the next walk crosses row 13 and climbs onto the
    # flip plate instead. Which side of the cell a walk stops on moves with
    # how far a pass moves the hero in a frame (#1194).
    r.walk(3, 13)
    r.nudge_right(3)
    r.walk(3, 9, axis_first="y")
    r.walk(5, 9)
    assert r.m(DIR) == 0, "the climb back stepped on the flip plate"
    r.walk(5, 7, axis_first="y")
    r.walk(1, 7)
    # Hold UP onto the plate only until it fires: it warps the hero, and a
    # walk that carried on would step back onto it.
    resets = r.m(RESETS)
    r.pb.button_press("up")
    for _ in range(90):
        r.tick()
        if r.m(RESETS) != resets:
            break
    r.pb.button_release("up")
    r.tick(4)
    entry_state(r, "plate reset")
    assert r.m(RESETS) == 2 and r.m(PAID) == PAID_COIN | PAID_VAULT, (
        f"resets {r.m(RESETS)} paid {r.m(PAID)}")

    # Walking out with a key in hand restores the room as well.
    to_ped(3)
    assert r.m(HELD) == HEART
    r.walk(3, 6, axis_first="y")
    r.walk(-3, 6)
    r.tick(4)
    entry_state(r, "walk out")

    # Anywhere: a lure dropped on the entry side still wakes the Jagger,
    # and after the flip the belt still ferries it onto the weight plate.
    enter(r)
    to_ped(6)
    to_ped(9)
    r.walk(9, 3, axis_first="y")
    r.walk(4, 3)
    r.pack(TOOL_LURE)
    assert r.m(LURE) == 2 and r.m(JST) == J_SEEK, (
        f"entry-side drop: lure={r.m(LURE)} jagger={r.m(JST)}")
    to_star_door()
    assert r.m(OPEN) & DOOR_STAR, "Star door did not open for the entry-side run"
    r.walk(5, 9, axis_first="y")
    r.walk(6, 9)
    assert r.m(DIR) == 1, "the flip plate did not turn the belt"
    for _ in range(300):
        if r.m(JST) == J_SETTLED:
            break
        r.tick()
    assert r.m(JST) == J_SETTLED and r.m(JX) == PX(1), (
        f"entry-side lure: Jagger st={r.m(JST)} x={r.m(JX)}")
    r.walk(5, 9)
    r.walk(5, 7, axis_first="y")
    r.walk(-3, 7)
    r.tick(4)
    entry_state(r, "walk out after the entry-side drop")

    # The Jagger eats shots and only ever shoves.
    assert r.hurts == 0, f"the Jagger cost the hero HP {r.hurts} times"
    assert r.lane_violations == 0, f"Jagger left its lane {r.lane_violations}x"
    assert r.m(puzzles) == solved0, (
        f"dungeon_puzzles changed {solved0:#x} -> {r.m(puzzles):#x}")
    r.pb.stop(save=False)
    print(f"[ferry] PASS seed {SEED:#x} cell {cell}: keys refused/spent, lure "
          "anywhere + cues, guide talks, belt struggle, flip ferry, gate, "
          "vault + closet once, three resets, "
          f"no Jagger damage ({r.other_hurts} monster hits), no solved bit")


if __name__ == "__main__":
    main()
