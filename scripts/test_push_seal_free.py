#!/usr/bin/env python3
"""The Push Seal: a long tune that goes the wrong way first (#2065), a free
crate (#1770), and a crate that shows it matters (#2066).

On the live ROM, with real shoves from the hero, for Trials and a Waystone of
stages 1 and 2:
- the room holds the route push_seal.c's table gives its seed: 14 shoves in
  stage 1, 18 in stage 2, the first away from the gold, crossing itself, the
  gold 4 to 7 tiles off the start's row and column (quintra-procgen
  push_seal.rs proves every one solvable);
- the room plays the whole tune when the hero walks in, a note per shove in
  the route's order (down C, left E, right G, up B), again after a reset, and
  again when the hero stands on the gold;
- each shove on the route plays its way's note, and the last one opens the
  room. Any other shove is allowed and plays nothing, and the tune goes on
  once the crate is back;
- the obvious way, straight to the gold, buzzes and puts the crate back;
- twice the route's shoves put it back too. The last four tick or sing, and
  the crate blinks amber;
- the crate stops short of the walls, so the hero always fits behind it;
- leaving the room and coming back starts it afresh;
- the crate wears the crystal colour (BGPAL_CRYSTAL, gold on the room's own
  notes) until the solve, never plain stone, and is plain stone once seated
  (#2066: cover crates and hidden cairns share its stone and gate nothing).

QUINTRA_PUSH_SHOTS=dir saves pictures.
"""
import os
import re
from pathlib import Path

import quintra_push_seal as qps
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
DIRS = qps.STEP
BACK = {"right": "left", "left": "right", "up": "down", "down": "up"}


def palettes():
    text = (tp.ROOT / "src/render/tiles.h").read_text()
    return [int(re.search(rf"#define BGPAL_{n}\s+(\d+)", text).group(1))
            for n in ("CRACK", "WALL", "CRYSTAL", "DOOR")]


CRACK, WALL, CRYSTAL, DOOR = palettes()


class Seal:
    def __init__(self, stage, role, seed):
        self.pb = tp.enter_mission_cell(stage, role, seed=seed, want_kind=PUSH)
        self.m = self.pb.memory
        assert self.m[tp.KIND] == PUSH and self.m[tp.LOCKED] == 1
        self.stage, self.role = stage, role
        self.heard = []            # what played, in order: (name, degree)
        for name in ("sfx_play_rune", "sfx_play_buzz", "sfx_play_tone_miss", "sfx_play_rune_final"):
            at = tp.addr(f"_{name}")
            self.pb.hook_register(at >> 16, at & 0xFFFF,
                                  lambda n: self.heard.append((n, self.pb.register_file.A)), name[9:])
        at = tp.addr("_sfx_play")
        tick = tick_id()
        self.pb.hook_register(at >> 16, at & 0xFFFF, lambda _: self.heard.append(("tick", 0))
                              if self.pb.register_file.A == tick else None, None)
        self.stone = []            # (shove, from) where a locked crate showed plain stone
        self.quiet()
        self.read()

    def read(self):
        self.start, self.legs, self.tiles = qps.live(self.pb, tp.RS, self.stage)
        self.gold = self.m[SX], self.m[SY]
        assert self.crate() == self.start, f"crate {self.crate()}, route starts {self.start}"
        assert self.tiles[-1] == self.gold, f"gold {self.gold}, route ends {self.tiles[-1]}"
        self.n = len(self.legs)
        self.tune = [qps.NOTE[w] for w in self.legs]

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

    def park(self, x, y):
        tp.put16(self.pb, tp.PL + 9, x)
        tp.put16(self.pb, tp.PL + 11, y)

    def shove(self, way, moves=True):
        """One shove from the hero's own pad; what was heard during it."""
        self.quiet()
        at, done = self.crate(), len(self.heard)
        shoves = self.m[SHOVES]
        dx, dy = DIRS[way]
        self.park(at[0] * 8 + (-14 if dx > 0 else 15 if dx < 0 else 0),
                  at[1] * 8 + (-16 if dy > 0 else 17 if dy < 0 else -8 if dx else 0))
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
        return [n for n, _ in self.heard[done:]]

    def listen(self, frames):
        """The notes the room plays by itself over some frames, hero still."""
        done = len(self.heard)
        self.tick(frames)
        return [d for n, d in self.heard[done:] if n == "rune"]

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
    """A shove off the route's first step that stays off it, and its way back."""
    for way in ("up", "down", "left", "right"):
        if way == s.legs[0]:
            continue
        x, y = s.start[0] + DIRS[way][0], s.start[1] + DIRS[way][1]
        if MIN <= x <= MAX_X and MIN <= y <= MAX_Y and not forbidden(x, y):
            return way
    raise AssertionError("no free side step")


def forbidden(x, y):
    return ((x <= 3 or x >= 15) and 6 <= y <= 10) or ((y <= 3 or y >= 12) and 6 <= x <= 12)


def long_route(s):
    """The table's route, long, the wrong way first, and played on arrival."""
    assert s.n == (14 if s.stage == 1 else 18), s.n
    dx, dy = s.gold[0] - s.start[0], s.gold[1] - s.start[1]
    assert 4 <= abs(dx) + abs(dy) <= 7 and dx and dy, (s.start, s.gold)
    wx, wy = DIRS[s.legs[0]]
    assert wx * dx + wy * dy <= 0, "the first shove heads for the gold"
    assert len(set([s.start] + s.tiles)) < s.n + 1, "the route never crosses itself"
    # The room plays the tune by itself, a note per shove, in order. The
    # crate is never plain stone meanwhile, and flashes gold with the notes.
    colours, done = set(), len(s.heard)
    for _ in range(40 + 16 * s.n):
        s.tick()
        colours.add(s.crate_colour())
    # The harness may attach its hooks after the first notes (again()
    # hears the arrival whole): what it hears must end the tune.
    played = [d for n, d in s.heard[done:] if n == "rune"]
    assert played and played == s.tune[-len(played):], \
        f"the room played {played}, the route is {s.tune}"
    assert WALL not in colours and CRYSTAL in colours and DOOR in colours, colours
    s.tick(30)
    assert s.listen(60) == [], "the tune played twice unasked"
    s.shot(f"stage{s.stage}-start")


def free(s):
    """A detour before the first note and one mid-tune cost nothing but shoves."""
    s.tick(60 + 16 * s.n)                     # the room's own playing ends first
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
                if turn not in (leg, BACK[leg]) and not forbidden(nx, ny) \
                        and MIN <= nx <= MAX_X and MIN <= ny <= MAX_Y \
                        and (nx, ny) != s.gold:
                    assert "rune" not in s.shove(turn)
                    assert "rune" not in s.shove(BACK[turn])
                    break
        done = len(s.heard)
        heard = s.shove(leg)
        # sfx_play_rune_final is BANKED: A is not its argument at the hook,
        # so the last shove is checked by name only.
        notes = [d for n, d in s.heard[done:] if n == "rune"]
        if i == s.n - 1:
            assert "rune_final" in heard and "buzz" not in heard, heard
        else:
            assert "rune" in heard, f"note {i} is silent: {heard}"
            assert s.m[tp.LOCKED], "a part of the tune opened the room"
        want = [] if i == s.n - 1 else [s.tune[i]]
        assert notes == want, f"shove {i} ({leg}) played {notes}, not {want}"
        if i == 3:
            s.shot(f"stage{s.stage}-tune")
    assert s.crate() == s.gold and not s.m[tp.LOCKED], "the whole tune did not open the room"
    assert not s.stone, f"the locked crate showed plain stone after shoves {s.stone}"
    s.tick(20)
    assert s.crate_colour() == WALL, f"the seated crate kept the crystal colour: {s.crate_colour()}"
    s.shot(f"stage{s.stage}-solved")


def obvious_way(s):
    """Straight to the gold: an L that stays in the field, then a buzz."""
    for first in ("x", "y"):
        x, y = s.start
        path, ok = [], True
        for axis in (first, "y" if first == "x" else "x"):
            d = (s.gold[0] - x) if axis == "x" else (s.gold[1] - y)
            way = ("right" if d > 0 else "left") if axis == "x" else ("down" if d > 0 else "up")
            for _ in range(abs(d)):
                x, y = x + DIRS[way][0], y + DIRS[way][1]
                ok &= not forbidden(x, y) and (x, y) != s.start
                path.append(way)
        if ok:
            break
    assert ok, "no straight L to the gold stays in the field"
    for way in path[:-1]:
        assert "buzz" not in s.shove(way)
    heard = s.shove(path[-1])
    assert "buzz" in heard and "rune_final" not in heard, heard
    assert s.crate() == s.start and s.m[tp.LOCKED] and s.m[SHOVES] == 0
    s.tick(30)
    assert [vram(s.pb, 0, 0x9800 + (s.start[1] + d // 2) * 32 + s.start[0] + d % 2)
            for d in range(4)] == [25, 28, 29, 30], "the crate is not drawn at its start"
    assert vram(s.pb, 0, 0x9800 + s.gold[1] * 32 + s.gold[0]) == 1, "a ghost crate on the gold"
    assert s.crate_colour() in (CRYSTAL, DOOR), f"the reset crate lost its colour: {s.crate_colour()}"
    # The reset plays the tune again.
    played = s.listen(40 + 16 * s.n)
    assert played == s.tune, f"after the reset the room played {played}"


def from_the_gold(s):
    """Standing on the gold plays the tune again."""
    s.tick(40 + 16 * s.n)                     # let the arrival's playing end
    s.park(s.gold[0] * 8 + 4, s.gold[1] * 8 - 4)
    played = s.listen(40 + 16 * s.n)
    assert played == s.tune, f"on the gold the room played {played}"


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
        if not MIN <= nx <= MAX_X or forbidden(nx, y) or (nx, y) == s.gold:
            break
        s.shove(way)
    if (s.crate()[0] + DIRS[way][0], s.crate()[1]) != s.gold:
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
    # The room's foes spawn in over the first seconds; one touching the
    # hero knocks them off their pad. Clear them as they come, and hear the
    # room play the whole tune on arrival.
    done = len(s.heard)
    for _ in range(120 + 16 * s.n):
        s.quiet()
        s.tick()
    s.quiet()
    s.read()
    played = [d for n, d in s.heard[done:] if n == "rune"]
    assert played == s.tune, f"on arrival the room played {played}, not {s.tune}"
    assert (s.start, s.gold) == (start, gold), "the room came back different"
    assert s.m[SHOVES] == 0 and s.m[tp.LOCKED]
    for leg in s.legs:
        heard = s.shove(leg)
    assert "rune_final" in heard and not s.m[tp.LOCKED]


def main():
    cases = [(1, "trial", 0x51A6D00D), (1, "waystone", 0x0BADF00D), (2, "trial", 0x5EED5EED)]
    for stage, role, seed in cases:
        for check in (long_route, from_the_gold, walls, obvious_way, budget, again, free):
            s = Seal(stage, role, seed)
            try:
                check(s)
            finally:
                s.close()
        print(f"[push-seal] stage {stage} {role}: crate {s.start}, gold {s.gold}, "
              f"{s.n} shoves {''.join(w[0].upper() for w in s.legs)}, played first, "
              f"free, straight line buzzes, budget {2 * s.n}, re-entry", flush=True)
    print("[push-seal] PASS")


if __name__ == "__main__":
    main()
