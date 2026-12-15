#!/usr/bin/env python3
"""ROM contract (#1301 step 2): world-space boss part bodies.

A part body (boss_arena.c) is a giant Colossus anchor whose body is a ROM
table of parts, each a grid of 8x8 cells at a world offset from the anchor.
This drives the test body (ARENA_BODY_TEST: a core 2x2 HURT|TOUCH at +0,+0,
an arm 2x2 HURT at +160,+0, a tail 4x1 TOUCH at +0,+40) on the stage-1
Colossus in its 224x136 arena, the Wolfkin boss checkpoint. The body is begun
by writing its scratch state the way boss_arena_body_begin does; the scrolling
camera of step 1 moves the view; the anchor is pinned at (8, 40), so the arm
is in view only with the camera east and the core only with it west.

Arms:
  draw     camera west: the core and the tail drawn cell for cell at their
           world position minus the camera, the arm not drawn; camera east:
           the arm drawn, the core and tail not; never over the HUD
  live     with the camera east the anchor is far outside the old padded
           view, yet it keeps EF_ON_SCREEN
  hit      a shot on the arm (in view) strikes part 1, and a shot on the
           core (out of view) strikes part 0: the anchor loses HP both times
  pass     a shot on the tail (TOUCH only) and one on a broken arm strike
           nothing
  touch    the hero on the tail is hurt; on the arm (HURT only) is not
  repair   a room render's rescan marker (large_boss_index = 254) is undone
           by the next draw
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-stage-01-boss-wolfkin.pyboy"
ENTITY = 28
EF_ON_SCREEN = 0x04
ANCHOR = (8, 40)
PARTS = {  # part: (ox, oy, cols, rows, first tile)
    "core": (0, 0, 2, 2, 128),
    "arm": (160, 0, 2, 2, 132),
    "tail": (0, 40, 4, 1, 136),
}


class Rig:
    def __init__(self, env):
        self.pb, self.mem, a = env.pb, env.pb.memory, env.addrs
        self.pl, self.en = a["_player"], a["_entities"]
        self.cx, self.cy = a["_room_camera_x"], a["_room_camera_y"]
        noi = Path(DEFAULT_ROM).with_suffix(".noi").read_text()
        sym = lambda n: int(re.search(rf"DEF {n} 0x([0-9A-Fa-f]+)", noi).group(1), 16)
        self.arena = sym("_reach_queue") + 642
        self.lbi = sym("_large_boss_index")
        self.fails = []
        self.slot = None

    def check(self, ok, msg):
        if not ok:
            self.fails.append(msg)
        return ok

    # scratch: +0 on, +1 id, +2 phase, +3 focus; +26 body, +27 live,
    # +28 hit part, +29 slot (boss_arena.h)
    def body(self, part):
        return self.mem[self.arena + part]

    def begin(self, slot):
        m, a = self.mem, self.arena
        m[a + 1], m[a + 2], m[a + 3], m[a] = 0, 0, 0xFF, 1   # the camera
        m[a + 29], m[a + 27], m[a + 28], m[a + 26] = slot, 0xFF, 0xFF, 1
        m[self.lbi] = slot
        m[self.en + slot * ENTITY + 1] |= EF_ON_SCREEN
        self.slot = slot

    def anchor(self):
        return self.en + self.slot * ENTITY

    def pin(self, hero):
        m, p, e = self.mem, self.pl, self.anchor()
        m[p + 9], m[p + 10], m[p + 11], m[p + 12] = hero[0], 0, hero[1], 0
        m[e + 3], m[e + 4], m[e + 7], m[e + 8] = ANCHOR[0], 0, ANCHOR[1], 0
        m[e + 10] = m[e + 11] = 0
        m[e + 14] = max(m[e + 14], 40)     # the fight never ends here

    def frames(self, n, hero, iframes=255):
        for _ in range(n):
            self.pin(hero)
            self.mem[self.pl + 15] = iframes
            self.mem[self.pl + 2] = self.mem[self.pl + 1]
            self.pb.tick()

    def oam(self):
        cells = set()
        for i in range(40):
            y, x, t, f = (self.pb.memory[0xFE00 + i * 4 + k] for k in range(4))
            if f & 8 and 128 <= t < 140:
                cells.add((y, x, t))
        return cells

    def expect_cells(self, name):
        ox, oy, cols, rows, tile = PARTS[name]
        cx, cy = self.mem[self.cx], self.mem[self.cy]
        cells = set()
        for r in range(rows):
            for c in range(cols):
                sx = ANCHOR[0] + ox + c * 8 - cx + 8
                sy = ANCHOR[1] + oy + r * 8 - cy + 16
                if 0 < sx < 168 and 8 < sy < 152:
                    cells.add((sy, sx, tile + r * cols + c))
        return cells

    def shot(self, x, y):
        m = self.mem
        for i in range(31, -1, -1):
            ep = self.en + i * ENTITY
            if not m[ep + 1] & 1:
                for b in range(ENTITY):
                    m[ep + b] = 0
                m[ep], m[ep + 1] = 1, 0x11
                m[ep + 3], m[ep + 7] = x, y
                m[ep + 14], m[ep + 16] = 1, 40
                m[ep + 25], m[ep + 26] = 0x66, 1
                return ep
        raise AssertionError("no free slot for a shot")

    def strike(self, label, x, y, hero, want_part):
        """One stationary shot at world (x, y): the part it strikes or none."""
        hp0 = self.mem[self.anchor() + 14]
        self.mem[self.arena + 28] = 0xFF
        self.shot(x, y)
        hit = 0xFF
        for _ in range(8):
            self.pin(hero)
            self.mem[self.pl + 15] = 255
            self.pb.tick()
            if self.mem[self.arena + 28] != 0xFF:
                hit = self.mem[self.arena + 28]
        hp1 = self.mem[self.anchor() + 14]
        print(f"  {label:<22} hit part {hit if hit != 0xFF else '-'}  anchor HP {hp0}->{hp1}")
        if want_part is None:
            self.check(hit == 0xFF and hp1 >= hp0,
                       f"{label}: struck part {hit}, HP {hp0}->{hp1}; want nothing")
        else:
            self.check(hit == want_part and hp1 < hp0,
                       f"{label}: struck part {hit}, HP {hp0}->{hp1}; want part {want_part} and damage")


def giant_slot(rig):
    for i in range(32):
        e = rig.en + i * ENTITY
        if rig.mem[e + 1] & 1 and rig.mem[e] == 2 and rig.mem[e + 17] == 1 and rig.mem[e + 20] & 1:
            return i
    return None


def main():
    if not STATE.exists():
        print(f"FAIL: {STATE} missing; run make stage-states")
        return 1
    env = QuintraPyBoyEnv()
    try:
        env.load_state(STATE)
        rig = Rig(env)
        slot = giant_slot(rig)
        if slot is None:
            print("FAIL: no giant Colossus anchor in the checkpoint")
            return 1
        rig.begin(slot)
        west, east = (24, 60), (200, 60)

        # draw + live, camera west then east.
        rig.frames(90, west)
        cells = rig.oam()
        cam = rig.mem[rig.cx]
        want = rig.expect_cells("core") | rig.expect_cells("tail")
        print(f"camera {cam}: {len(cells)} body cells, want {len(want)}")
        rig.check(cam == 0, f"draw: the camera did not settle west ({cam})")
        rig.check(cells == want, f"draw west: cells {sorted(cells)} want {sorted(want)}")
        rig.frames(90, east)
        cells = rig.oam()
        cam = rig.mem[rig.cx]
        want = rig.expect_cells("arm")
        print(f"camera {cam}: {len(cells)} body cells, want {len(want)}")
        rig.check(cam == 64, f"draw: the camera did not settle east ({cam})")
        rig.check(cells == want and len(want) == 4,
                  f"draw east: cells {sorted(cells)} want {sorted(want)}")
        rig.check(rig.mem[rig.anchor() + 1] & EF_ON_SCREEN,
                  "live: the anchor lost EF_ON_SCREEN with the camera east")

        # hit and pass, camera east (the core and tail out of view).
        ax, ay = ANCHOR
        rig.strike("arm, in view", ax + 164, ay + 4, east, 1)
        rig.strike("core, out of view", ax + 4, ay + 4, east, 0)
        rig.strike("tail (touch only)", ax + 12, ay + 41, east, None)
        rig.mem[rig.arena + 27] = 0xFF & ~0x02                 # break the arm
        rig.strike("broken arm", ax + 164, ay + 4, east, None)
        rig.frames(2, east)
        rig.check(not rig.oam(), f"pass: a broken arm still drawn {sorted(rig.oam())}")
        rig.mem[rig.arena + 27] = 0xFF

        # touch: the hero on the tail, then on the arm.
        for label, hero, hurt in (("tail", (ax + 8, ay + 40 - 9), True),
                                  ("arm", (ax + 160, ay - 9 + 4), False)):
            rig.frames(60, hero)                          # let the camera settle
            # A touch sets the hero's iframes even when the early-stage
            # soak (#661) takes the damage to nothing.
            hp0, touched = rig.mem[rig.pl + 2], False
            for _ in range(6):
                rig.pin(hero)
                rig.mem[rig.pl + 15] = 0
                rig.pb.tick()
                touched |= rig.mem[rig.pl + 15] > 0
            hp1 = rig.mem[rig.pl + 2]
            at = (rig.mem[rig.pl + 9], rig.mem[rig.pl + 11])
            print(f"  hero on the {label:<5} at {at} touched {touched} HP {hp0}->{hp1}")
            rig.check(touched == hurt,
                      f"touch {label}: touched {touched} at {at}, want {hurt}")
            rig.mem[rig.pl + 2] = rig.mem[rig.pl + 1]

        # repair: a room render's rescan marker.
        rig.mem[rig.lbi] = 254
        rig.frames(2, east)
        rig.check(rig.mem[rig.lbi] == slot,
                  f"repair: large_boss_index {rig.mem[rig.lbi]}, want {slot}")
    finally:
        env.close()
    for f in rig.fails:
        print("FAIL:", f)
    print("PASS" if not rig.fails else f"FAIL ({len(rig.fails)})")
    return 0 if not rig.fails else 1


if __name__ == "__main__":
    sys.exit(main())
