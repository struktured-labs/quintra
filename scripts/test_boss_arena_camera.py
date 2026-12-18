#!/usr/bin/env python3
"""ROM contract (#1301): the scrolling boss arena camera.

A boss arena (boss_arena.c) steers room_camera_x/y by a per-phase ROM table
in place of the plain hero follow. This drives the generic arena
(ARENA_GENERIC) inside a real 224x136 Colossus fight, the stage-1 Wolfkin
boss checkpoint, by writing its scratch state (reach_queue + 642: on, id,
phase, focus) the way boss_arena_begin would. The hero, and the boss where it
is the focus, are pinned each frame so every target is exact.

Arms, each judged on every frame:
  entry   a boss room is entered with the arena off (procgen clears it)
  follow  phase 0: the camera reaches the hero's clamp (64 at the east end,
          0 at the west), never faster than 2 px a frame on an axis
  ylock   phase 1 in a 248-tall world: y holds at 0 with the hero at the
          bottom while x still follows; phase 0 there reaches y = 112
  focus   phase 2: the centre is half way between hero and boss, both ways
          round (a negative pull too)
  off     with the arena off the plain follow rules again
  bar     the boss HP bar's OAM cells keep their screen position throughout
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-stage-01-boss-wolfkin.pyboy"
SCREEN_ROOM = 5
VIEW_W, VIEW_H = 160, 136
ANCHOR_X, ANCHOR_Y = (VIEW_W - 16) // 2, (VIEW_H - 16) // 2
FRAMES = 150   # 2 px a frame covers the widest move (112 px) in 56
MAX_TICK_PX = 4   # 2 px a game frame, at most two game frames a tick
BAR_TILES = range(245, 251)


class Rig:
    def __init__(self, env: QuintraPyBoyEnv):
        self.pb, self.mem, a = env.pb, env.pb.memory, env.addrs
        self.pl, self.en = a["_player"], a["_entities"]
        self.cx, self.cy = a["_room_camera_x"], a["_room_camera_y"]
        self.ww, self.wh = a["_room_world_width"], a["_room_world_height"]
        noi = Path(DEFAULT_ROM).with_suffix(".noi").read_text()
        self.arena = int(re.search(r"DEF _reach_queue 0x([0-9A-Fa-f]+)", noi).group(1), 16) + 642
        # gh_statue (golem_huge.h): SCRATCH_GOLEM (reach_queue + 646) [12].
        self.statue = self.arena - 642 + 646 + 12
        self.fails: list[str] = []
        self.bar_pos = None

    def check(self, ok, msg):
        if not ok:
            self.fails.append(msg)
        return ok

    def cam(self):
        return self.mem[self.cx], self.mem[self.cy]

    def set_arena(self, on, phase=0, focus=0xFF):
        m = self.mem
        m[self.arena + 1] = 0          # ARENA_GENERIC
        m[self.arena + 2] = phase
        m[self.arena + 3] = focus
        m[self.arena] = on

    def pin_hero(self, x, y):
        m, p = self.mem, self.pl
        m[p + 9], m[p + 10] = x & 0xFF, (x >> 8) & 0xFF
        m[p + 11], m[p + 12] = y & 0xFF, (y >> 8) & 0xFF
        m[p + 2] = m[p + 1]            # full HP: a stray hit never ends it

    def pin_body(self, slot, x, y):
        # This fight is only a host. Harkstone (#1445) holds its core on a
        # well anchor every tick; with its statue flag down (HK_LIVE() 0)
        # the core is a plain anchor this test can place.
        self.mem[self.statue] = 0
        e = self.en + slot * 28
        self.mem[e + 3], self.mem[e + 4] = x & 0xFF, 0
        self.mem[e + 7], self.mem[e + 8] = y & 0xFF, 0

    def bar_cells(self):
        cells = []
        for i in range(40):
            y, x, t = (self.pb.memory[0xFE00 + i * 4 + k] for k in range(3))
            if t in BAR_TILES and 0 < y < 160:
                cells.append((y, x))
        return tuple(sorted(cells))

    def run(self, label, frames, hero, body=None, want=None):
        """Pin, tick, and judge the step limit each frame and `want` at the end.

        A heavy game frame can straddle a PyBoy tick, so one tick runs no
        camera step and the next runs two: a tick may move MAX_TICK_PX."""
        last = self.cam()
        self.settled = None
        for f in range(frames):
            self.pin_hero(*hero)
            if body:
                self.pin_body(*body)
            self.pb.tick()
            now = self.cam()
            if not self.check(max(abs(now[0] - last[0]), abs(now[1] - last[1])) <= MAX_TICK_PX,
                              f"{label}: frame {f} moved {last} -> {now}, over {MAX_TICK_PX} px"):
                break
            last = now
            if want is not None and now == tuple(want) and self.settled is None:
                self.settled = f + 1
            bar = self.bar_cells()
            if bar:
                if self.bar_pos is None:
                    self.bar_pos = bar
                self.check(bar == self.bar_pos,
                           f"{label}: frame {f} the boss bar moved {self.bar_pos} -> {bar}")
        if want is not None:
            self.check(tuple(want) == last, f"{label}: camera {last}, want {tuple(want)}")
        print(f"  {label:<14} hero {hero} camera {last}"
              + (f" want {tuple(want)}" if want is not None else ""))
        return last


def giant_slot(rig):
    for i in range(32):
        e = rig.en + i * 28
        if rig.mem[e + 1] & 1 and rig.mem[e + 17 + 3] & 1:
            return i
    return None


def main():
    if not STATE.exists():
        print(f"FAIL: {STATE} missing; run make stage-states")
        return 1
    env = QuintraPyBoyEnv()
    try:
        obs = env.load_state(STATE)
        rig = Rig(env)
        m = rig.mem
        assert obs["screen"] == SCREEN_ROOM, "not in a room"
        ww, wh = m[rig.ww], m[rig.wh]
        boss = giant_slot(rig)
        print(f"arena {ww}x{wh}, boss slot {boss}, camera {rig.cam()}")
        rig.check(ww == 224 and wh == 136, f"the Colossus arena is {ww}x{wh}, want 224x136")
        rig.check(boss is not None, "no live Colossus in the boss checkpoint")
        rig.check(m[rig.arena] == 0, f"entry: the arena is on ({m[rig.arena]}) before any begin")
        max_x = ww - VIEW_W

        # follow: phase 0 clamps at both ends.
        rig.set_arena(1, 0)
        rig.run("follow east", FRAMES, (200, 60), want=(max_x, 0))
        rig.run("follow west", FRAMES, (24, 60), want=(0, 0))

        # ylock: a 248-tall world (the camera's view of it only).
        m[rig.wh] = 248
        rig.set_arena(1, 0)
        rig.run("free y", FRAMES, (200, 200), want=(max_x, 248 - VIEW_H))
        # 112 px at 2 px a game frame: never fewer than 56 ticks (a tick is
        # at most one game frame on average; a lag tick only adds ticks).
        rig.check(rig.settled is not None and rig.settled >= (248 - VIEW_H) // 2,
                  f"free y: settled after {rig.settled} ticks, faster than 2 px a frame")
        print(f"  free y settled after {rig.settled} ticks")
        rig.set_arena(1, 1)
        rig.run("lock y", FRAMES, (24, 200), want=(0, 0))
        m[rig.wh] = wh
        rig.run("lock y back", 4, (24, 60))

        # focus: half way between the hero and the pinned boss, both signs.
        if boss is not None:
            rig.set_arena(1, 2, boss)
            for hx, bx in ((24, 184), (200, 40)):
                tx = hx + ((bx - hx) >> 1) - ANCHOR_X
                rig.run(f"focus {hx}<>{bx}", FRAMES, (hx, 60), (boss, bx, 60),
                        want=(max(0, min(max_x, tx)), 0))
            # A focus that is no live entity: the hero alone.
            rig.set_arena(1, 2, 31 if boss != 31 else 30)
            m[rig.en + (31 if boss != 31 else 30) * 28 + 1] &= 0xFE
            rig.run("focus dead", FRAMES, (200, 60), want=(max_x, 0))

        # off: the plain follow again (the hero has to move to arm it).
        rig.set_arena(0)
        rig.run("off start", 2, (24, 60))
        rig.run("off follow", FRAMES, (200, 60), want=(max_x, 0))

        rig.check(rig.bar_pos is not None, "bar: the boss HP bar was never on screen")
        print(f"  bar cells {rig.bar_pos}")
    finally:
        env.close()
    for f in rig.fails:
        print("FAIL:", f)
    print("PASS" if not rig.fails else f"FAIL ({len(rig.fails)})")
    return 0 if not rig.fails else 1


if __name__ == "__main__":
    sys.exit(main())
