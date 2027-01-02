#!/usr/bin/env python3
"""The Push Seal's crate is free, its tune is not (#1770).

On the live ROM, with real shoves from the hero, for Trials of stages 1 and 2
over several seeds:
- the crate starts 5-6 tiles across and 3-4 up or down from the gold, and the
  room is the one quintra-procgen push_seal.rs proves solvable;
- any shove in the crate's field is allowed. Off the route it plays nothing
  and resets nothing, and the tune goes on once the crate is back on it;
- the crate stops short of the walls, so the hero always fits behind it;
- the gold reached without the whole tune buzzes and puts the crate back;
- twice the route's shoves put it back too. The last four tick or sing, and
  the crate blinks amber;
- leaving the room and coming back starts it afresh;
- the whole tune opens the room;
- the crate wears the turn mark's crystal colour (BGPAL_CRYSTAL) until the
  solve, never plain stone, not even in the frames after a shove, and is
  plain stone again once seated (#2066: cover crates and hidden cairns share
  its stone and gate nothing).

QUINTRA_PUSH_SHOTS=dir saves pictures.
"""
import os
import re
from pathlib import Path

import test_puzzles as tp
import test_stage_archetypes as tsa
from make_stage_states import symbol_addresses
from quintra_topology import dungeon_size, mission_graph
from quintra_vram import vram

SHOTS = os.environ.get("QUINTRA_PUSH_SHOTS")
PUSH = 1
SHOVES = tp.addr("_room_rune_pitch")          # puzzle.h PUSH_SEAL_SHOVES
SX, SY = tp.addr("_room_socket_x"), tp.addr("_room_socket_y")
HDR = (tp.ROOT / "src/game/puzzle.h").read_text()
MIN, MAX_X, MAX_Y, WARN = (int(re.search(rf"#define {n}\s+(\d+)", HDR).group(1)) for n in (
    "PUSH_SEAL_MIN", "PUSH_SEAL_MAX_X", "PUSH_SEAL_MAX_Y", "PUSH_WARN"))
DIRS = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}
BACK = {"right": "left", "left": "right", "up": "down", "down": "up"}


def palettes():
    text = (tp.ROOT / "src/render/tiles.h").read_text()
    return [int(re.search(rf"#define BGPAL_{n}\s+(\d+)", text).group(1))
            for n in ("CRACK", "WALL", "CRYSTAL")]


CRACK, WALL, CRYSTAL = palettes()


def room(seed):
    """prepare_push: crate, turn mark, socket."""
    s = [seed >> i & 1 for i in range(7)]
    x, y = 4 + s[4], 4 + s[5]
    sx, sy = x + 5 + s[2], y + 3 + s[3]
    if not s[0]:
        x, sx = 18 - x, 18 - sx
    if not s[1]:
        y, sy = 15 - y, 15 - sy
    return (x, y), ((x, sy) if s[6] else (sx, y)), (sx, sy)


class Seal:
    def __init__(self, stage, role, seed):
        self.pb = tp.enter_mission_cell(stage, role, seed=seed, want_kind=PUSH)
        self.m = self.pb.memory
        assert self.m[tp.KIND] == PUSH and self.m[tp.LOCKED] == 1
        self.stage, self.role = stage, role
        self.quiet()
        self.read()
        self.heard = []
        self.stone = []         # (shove, from) where a locked crate showed plain stone
        for name in ("sfx_play_rune", "sfx_play_buzz", "sfx_play_tone_miss", "sfx_play_rune_final"):
            at = tp.addr(f"_{name}")
            self.pb.hook_register(at >> 16, at & 0xFFFF, self.heard.append, name[9:])
        at = tp.addr("_sfx_play")
        tick = tick_id()
        self.pb.hook_register(at >> 16, at & 0xFFFF, lambda _: self.heard.append("tick")
                              if self.pb.register_file.A == tick else None, None)

    def read(self):
        self.start = self.crate()
        self.gold = self.m[SX], self.m[SY]
        turn = [(x, y) for y in range(1, 16) for x in range(1, 19)
                if self.m[tp.TM + y * 20 + x] == 20]
        self.turn = min(turn)
        self.legs = []
        at = self.start
        for goal in (self.turn, self.gold):
            for axis, (minus, plus) in ((0, ("left", "right")), (1, ("up", "down"))):
                d = goal[axis] - at[axis]
                self.legs += [plus if d > 0 else minus] * abs(d)
            at = goal
        self.n = len(self.legs)

    def quiet(self):
        """No hostiles and no sources: the crate alone (they have their own test)."""
        for i in tp.active_hostiles(self.pb):
            self.m[tp.EN + i * 28] = self.m[tp.EN + i * 28 + 1] = 0
        self.m[tp.SPAWNER_STATE] = 0

    def tick(self, n=1):
        for _ in range(n):
            self.m[tp.PL + 2] = max(self.m[tp.PL + 2], 6)
            self.pb.tick()

    def crate(self):
        for _ in range(8):
            at = [(x, y) for y in range(1, 16) for x in range(1, 19)
                  if self.m[tp.TM + y * 20 + x] == 25]
            if len(at) == 1:
                return at[0]
            self.pb.tick()
        raise AssertionError(f"no single crate: {at}")

    def shove(self, way, moves=True):
        """One shove from the hero's own pad; what was heard during it."""
        self.quiet()
        at, done = self.crate(), len(self.heard)
        shoves = self.m[SHOVES]
        dx, dy = DIRS[way]
        x = at[0] * 8 + (-14 if dx > 0 else 15 if dx < 0 else 0)
        y = at[1] * 8 + (-16 if dy > 0 else 17 if dy < 0 else -8 if dx else 0)
        tp.put16(self.pb, tp.PL + 9, x)
        tp.put16(self.pb, tp.PL + 11, y)
        self.pb.button_press(way)
        for _ in range(60):
            self.tick()
            if self.m[SHOVES] != shoves or not self.m[tp.LOCKED]:
                break
        self.pb.button_release(way)
        for _ in range(14):
            self.tick()
            if self.m[tp.LOCKED] and self.crate_colour() == WALL:
                self.stone.append((way, at))
        moved = self.m[SHOVES] != shoves or not self.m[tp.LOCKED]
        assert moved == moves, f"{way} from {at}: moved {moved} (crate {self.crate()})"
        return self.heard[done:]

    def shot(self, name):
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            self.pb.screen.image.save(Path(SHOTS) / f"{name}.png")

    def crate_colour(self):
        x, y = self.crate()
        return vram(self.pb, 1, 0x9800 + y * 32 + x) & 7

    def close(self):
        self.pb.stop(save=False)


def tick_id():
    body = (tp.ROOT / "src/audio/sfx.h").read_text().split("enum {", 1)[1].split("};", 1)[0]
    return re.findall(r"^\s*(SFX_[A-Z_0-9]+)", body, re.M).index("SFX_TICK")


def side_step(s):
    """A shove off the route's first leg that stays off it, and its way back."""
    for way in ("up", "down", "left", "right"):
        if way in s.legs:
            continue
        x, y = s.start[0] + DIRS[way][0], s.start[1] + DIRS[way][1]
        if MIN <= x <= MAX_X and MIN <= y <= MAX_Y and not forbidden(x, y):
            return way
    raise AssertionError("no free side step")


def forbidden(x, y):
    return ((x <= 3 or x >= 15) and 6 <= y <= 10) or ((y <= 3 or y >= 12) and 6 <= x <= 12)


def far_start(s):
    want = [room(v) for v in range(128)]
    assert (s.start, s.turn, s.gold) in want, (s.start, s.turn, s.gold)
    assert abs(s.start[0] - s.gold[0]) >= 5 and abs(s.start[1] - s.gold[1]) >= 3
    assert 8 <= s.n <= 10
    s.tick(10)
    assert s.crate_colour() == CRYSTAL, f"the crate is not in the crystal colour: {s.crate_colour()}"
    s.shot(f"stage{s.stage}-start")


def free(s):
    """A detour before the first note and one mid-tune cost nothing but shoves."""
    way = side_step(s)
    assert not {"rune", "buzz", "tone_miss"} & set(s.shove(way)), "an off-route shove sang"
    assert s.crate() != s.start, "an off-route shove reset the crate"
    s.shove(BACK[way])
    assert s.crate() == s.start and s.m[SHOVES] == 2
    for i, leg in enumerate(s.legs):
        if i == 2:
            x, y = s.crate()
            for turn in ("up", "down", "left", "right"):
                nx, ny = x + DIRS[turn][0], y + DIRS[turn][1]
                if turn not in (leg, BACK[leg]) and not forbidden(nx, ny):
                    assert "rune" not in s.shove(turn)
                    assert "rune" not in s.shove(BACK[turn])
                    break
        heard = s.shove(leg)
        if i == s.n - 1:
            assert "rune_final" in heard and "buzz" not in heard, heard
        else:
            assert "rune" in heard, f"note {i} is silent: {heard}"
            assert s.m[tp.LOCKED], "a part of the tune opened the room"
        if i == 3:
            s.shot(f"stage{s.stage}-tune")
    assert s.crate() == s.gold and not s.m[tp.LOCKED], "the whole tune did not open the room"
    assert not s.stone, f"the locked crate showed plain stone after shoves {s.stone}"
    s.tick(20)
    assert s.crate_colour() == WALL, f"the seated crate kept the crystal colour: {s.crate_colour()}"
    s.shot(f"stage{s.stage}-solved")


def wrong_tune(s):
    """The other way round the L reaches the gold with notes missing."""
    first = [w for w in s.legs if w != s.legs[0]]
    other = first + [s.legs[0]] * (s.n - len(first))
    for leg in other[:-1]:
        assert "buzz" not in s.shove(leg)
    heard = s.shove(other[-1])
    assert "buzz" in heard and "rune_final" not in heard, heard
    assert s.crate() == s.start and s.m[tp.LOCKED] and s.m[SHOVES] == 0
    s.tick(30)
    assert [vram(s.pb, 0, 0x9800 + (s.start[1] + d // 2) * 32 + s.start[0] + d % 2)
            for d in range(4)] == [25, 28, 29, 30], "the crate is not drawn at its start"
    assert vram(s.pb, 0, 0x9800 + s.gold[1] * 32 + s.gold[0]) == 1, "a ghost crate on the gold"
    assert s.crate_colour() == CRYSTAL, f"the reset crate lost the crystal colour: {s.crate_colour()}"


def budget(s):
    """Back and forth beside the start: the 2n-th shove resets."""
    way = side_step(s)
    for i in range(2 * s.n):
        heard = s.shove(way if i % 2 == 0 else BACK[way])
        left = 2 * s.n - 1 - i
        if left:
            assert s.m[SHOVES] == i + 1 and "tone_miss" not in heard, (i, heard)
            assert ("tick" in heard) == (left <= WARN), (left, heard)
            seen = set()
            for _ in range(20):
                s.tick()
                seen.add(s.crate_colour())
            assert (CRACK in seen) == (left <= WARN) and CRYSTAL in seen \
                and WALL not in seen, (left, seen)
            if left == WARN - 1 and SHOTS:
                while s.crate_colour() != CRACK:
                    s.tick()
                s.tick(3)                     # the change is on the screen too
                s.shot(f"stage{s.stage}-warning")
        else:
            assert "tone_miss" in heard and "buzz" not in heard, heard
    assert s.crate() == s.start and s.m[SHOVES] == 0 and s.m[tp.LOCKED]


def walls(s):
    """Shoved toward a wall until it stops, the hero still fits behind it."""
    way = "left" if s.start[0] < 9 else "right"
    while True:
        x, y = s.crate()
        nx = x + DIRS[way][0]
        if not MIN <= nx <= MAX_X or forbidden(nx, y):
            break
        s.shove(way)
    s.shove(way, moves=False)
    assert MIN <= s.crate()[0] <= MAX_X


def again(s):
    """Out by a real door and back in: the crate is at its start."""
    s.shove(s.legs[0])
    s.shove(s.legs[1])
    assert s.crate() != s.start and s.m[SHOVES] == 2
    seed = sum(s.m[tp.RS + 2 + i] << (8 * i) for i in range(4))
    local = mission_graph(dungeon_size(s.stage - 1), seed, s.stage - 1)[s.role]
    start, gold = s.start, s.gold
    tsa.enter_cell(s.pb, symbol_addresses(tp.ROM), s.stage - 1, seed, local)
    s.tick(90)
    s.quiet()
    s.read()
    assert (s.start, s.gold) == (start, gold), "the room came back different"
    assert s.m[SHOVES] == 0 and s.m[tp.LOCKED]
    for leg in s.legs:
        heard = s.shove(leg)
    assert "rune_final" in heard and not s.m[tp.LOCKED]


def main():
    cases = [(1, "trial", 0x51A6D00D), (1, "waystone", 0x0BADF00D), (2, "trial", 0x5EED5EED)]
    for stage, role, seed in cases:
        for check in (far_start, walls, wrong_tune, budget, again, free):
            s = Seal(stage, role, seed)
            try:
                check(s)
            finally:
                s.close()
        print(f"[push-seal] stage {stage} {role}: crate {s.start}, turn {s.turn}, gold {s.gold}, "
              f"{s.n} shoves, free, budget {2 * s.n}, buzz, re-entry", flush=True)
    print("[push-seal] PASS")


if __name__ == "__main__":
    main()
