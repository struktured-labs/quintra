#!/usr/bin/env python3
"""ROM contract (#1301 step 3): off-screen threat cues in a boss arena.

boss_arena_cue(wx, wy, frames, flags) warns of an attack from a world point:
while the point is out of view a blinking arrow sits on the view's edge
facing it (right at OBJ 255 in VRAM bank 1, flipped for left; down at OBJ
255 in bank 0, flipped for up), cleared when the point comes into view or
the frames run out. The function is called for real, from a PyBoy hook, the
way compiled code calls a BANKED function (quintra_rom_call). The arena is
the stage-1 Colossus fight (Wolfkin boss checkpoint) with the test part body
begun and the step-1 camera driven by the pinned hero.

Arms:
  tiles     on boss-room entry both arrow tiles hold boss_arena.c's art
  inview    a point in view is refused (0) and takes no slot
  right     a point east of the view: 1; the right arrow at the east edge,
            level with it, blinking (shown on some frames, not all)
  left      camera east, a point west of it: the mirrored arrow at x 8
  up        a 248-tall world, camera low: a point above: the down arrow
            flipped, at the top edge, level with it horizontally
  arrive    a cued point the camera reaches is cleared at once
  timeout   a cue's frames run out
  full      two live cues: a third is refused
  rumble    CUE_RUMBLE starts the room shake
  nobody    with no part body live the call does nothing
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv
from quintra_rom_call import BankedCall, noi_symbols

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-stage-01-boss-wolfkin.pyboy"
ENTITY = 28
VIEW_W, VIEW_H = 160, 136
FLIPX, FLIPY = 0x20, 0x40


def cue_art():
    src = (ROOT / "src/game/boss_arena.c").read_text()
    body = re.search(r"cue_art\[32\] = \{(.*?)\};", src, re.S).group(1)
    data = [int(b, 16) for b in re.findall(r"0x([0-9A-Fa-f]{2})", body)]
    return tuple(data[:16]), tuple(data[16:])


class Rig:
    def __init__(self, env):
        self.env, self.pb, self.mem = env, env.pb, env.pb.memory
        a = env.addrs
        self.sym = noi_symbols(DEFAULT_ROM)
        self.pl, self.en = a["_player"], a["_entities"]
        self.cx, self.cy, self.wh = a["_room_camera_x"], a["_room_camera_y"], a["_room_world_height"]
        self.arena = self.sym["_reach_queue"] + 642
        src = (ROOT / "src/game/boss_arena.h").read_text()
        self.cues = self.sym["_reach_queue"] + int(
            re.search(r"define ARENA_CUE\(n\)\s+\(\(u8 \*\)reach_queue \+ (\d+)", src).group(1))
        self.fails = []
        self.hero = (24, 60)
        self.slot = None

    def check(self, ok, msg):
        if not ok:
            self.fails.append(msg)
        return ok

    def begin(self, slot):
        m, a = self.mem, self.arena
        m[a + 1], m[a + 2], m[a + 3], m[a] = 0, 0, 0xFF, 1        # the camera
        m[a + 29], m[a + 27], m[a + 28], m[a + 26] = slot, 0xFF, 0xFF, 1
        m[self.sym["_large_boss_index"]] = slot
        m[self.en + slot * ENTITY + 1] |= 0x04
        self.slot = slot

    def pin(self):
        m, p = self.mem, self.pl
        m[p + 9], m[p + 10], m[p + 11], m[p + 12] = self.hero[0], 0, self.hero[1], 0
        m[p + 15] = 255
        m[p + 2] = m[p + 1]
        if self.slot is None:
            return
        e = self.en + self.slot * ENTITY
        m[e + 3], m[e + 4], m[e + 7], m[e + 8] = 8, 0, 40, 0
        m[e + 14] = max(m[e + 14], 40)

    def tick(self, n=1):
        for _ in range(n):
            self.pin()
            self.pb.tick()

    def cue(self, x, y, frames, flags=0):
        self.pin()
        return BankedCall(self.pb, DEFAULT_ROM, "boss_arena_cue",
                          [x, y, frames, flags], "room_draw").run()

    def slot_of(self, n):
        return tuple(self.mem[self.cues + n * 3 + k] for k in range(3))

    def clear_cues(self):
        for n in range(2):
            self.mem[self.cues + 2 + n * 3] = 0

    def arrows(self):
        """(y, x, prop) of every cue arrow in hardware OAM."""
        out = []
        for i in range(40):
            y, x, t, f = (self.pb.memory[0xFE00 + i * 4 + k] for k in range(4))
            if t == 255 and 0 < y < 160:
                out.append((y, x, f & 0x6C))
        return out

    def watch(self, n):
        """Arrows over n frames: the frames with one, and every arrow seen."""
        shown, seen = 0, set()
        for _ in range(n):
            self.tick()
            a = self.arrows()
            shown += bool(a)
            seen.update(a)
        return shown, seen

    def settle(self, hero, frames=90):
        self.hero = hero
        self.tick(frames)


def main():
    if not STATE.exists():
        print(f"FAIL: {STATE} missing; run make stage-states")
        return 1
    env = QuintraPyBoyEnv()
    try:
        env.load_state(STATE)
        rig = Rig(env)
        m = rig.mem

        # tiles: uploaded on boss-room entry.
        right, down = cue_art()
        b1 = tuple(m[1, 0x8000 + 255 * 16 + k] for k in range(16))
        b0 = tuple(m[0, 0x8000 + 255 * 16 + k] for k in range(16))
        rig.check(b1 == right, f"tiles: bank-1 OBJ 255 is {b1}, want the right arrow")
        rig.check(b0 == down, f"tiles: bank-0 OBJ 255 is {b0}, want the down arrow")

        # nobody: no part body yet.
        r = rig.cue(220, 60, 60)
        rig.check(r == 0 and rig.slot_of(0)[2] == 0, f"nobody: returned {r}, slot {rig.slot_of(0)}")

        slot = next(i for i in range(32)
                    if m[rig.en + i * ENTITY + 1] & 1 and m[rig.en + i * ENTITY] == 2
                    and m[rig.en + i * ENTITY + 17] == 1 and m[rig.en + i * ENTITY + 20] & 1)
        rig.begin(slot)
        rig.settle((24, 60))
        cam = (m[rig.cx], m[rig.cy])
        print(f"camera west {cam}")

        # inview
        r = rig.cue(100, 60, 60)
        rig.check(r == 0 and all(rig.slot_of(n)[2] == 0 for n in range(2)),
                  f"inview: returned {r}, slots {rig.slot_of(0)} {rig.slot_of(1)}")

        # right
        r = rig.cue(220, 60, 120)
        shown, seen = rig.watch(40)
        want = (60 - cam[1] + 16, VIEW_W - 8 + 8, 0x0C)
        print(f"  right: returned {r}, arrow on {shown}/40 frames, seen {sorted(seen)}")
        rig.check(r == 1, f"right: returned {r}")
        rig.check(seen == {want}, f"right: arrows {sorted(seen)}, want {want}")
        rig.check(8 <= shown <= 32, f"right: shown on {shown}/40 frames, want a blink")
        rig.clear_cues()

        # left: camera east.
        rig.settle((200, 60))
        cam = (m[rig.cx], m[rig.cy])
        r = rig.cue(20, 60, 120)
        shown, seen = rig.watch(16)
        want = (60 - cam[1] + 16, 8, 0x0C | FLIPX)
        print(f"  left (camera {cam}): returned {r}, seen {sorted(seen)}")
        rig.check(r == 1 and seen == {want}, f"left: returned {r}, arrows {sorted(seen)}, want {want}")
        rig.clear_cues()

        # up: a 248-tall world with the camera low.
        wh = m[rig.wh]
        m[rig.wh] = 248
        rig.settle((100, 200), 120)
        cam = (m[rig.cx], m[rig.cy])
        r = rig.cue(100, 20, 120)
        shown, seen = rig.watch(16)
        want = (16, 100 - cam[0] + 8, 0x04 | FLIPY)
        print(f"  up (camera {cam}): returned {r}, seen {sorted(seen)}")
        rig.check(cam[1] > 20 and r == 1 and seen == {want},
                  f"up: camera {cam}, returned {r}, arrows {sorted(seen)}, want {want}")
        rig.clear_cues()
        m[rig.wh] = wh
        rig.settle((24, 60))

        # arrive: cue east, then walk the camera there.
        r = rig.cue(200, 60, 250)
        rig.hero = (200, 60)
        arrived = None
        for f in range(120):
            rig.tick()
            if rig.slot_of(0)[2] == 0:
                arrived = (f, m[rig.cx])
                break
        print(f"  arrive: returned {r}, cleared at frame/camera {arrived}")
        rig.check(r == 1 and arrived is not None and arrived[1] + VIEW_W > 200,
                  f"arrive: returned {r}, cleared {arrived}")
        # The cue is gone from the state; the sprites follow at the next upload.
        late = 0
        while rig.arrows() and late < 4:
            rig.tick()
            late += 1
        print(f"  arrive: the arrow leaves the screen {late} frames later")
        rig.check(late <= 2, f"arrive: arrows left {rig.arrows()} after {late} frames")
        rig.clear_cues()
        rig.settle((24, 60))

        # timeout
        r = rig.cue(220, 60, 20)
        rig.tick(30)
        rig.check(r == 1 and rig.slot_of(0)[2] == 0 and not rig.arrows(),
                  f"timeout: returned {r}, slot {rig.slot_of(0)}, arrows {rig.arrows()}")

        # full
        a, b, c = rig.cue(220, 50, 200), rig.cue(220, 70, 200), rig.cue(220, 90, 200)
        print(f"  full: {a} {b} {c}")
        rig.check((a, b, c) == (1, 1, 0), f"full: returned {(a, b, c)}, want (1, 1, 0)")
        rig.clear_cues()

        # rumble
        shake = rig.sym["_shake_timer"]
        m[shake] = 0
        r = rig.cue(220, 60, 60, 1)
        rig.check(r == 1 and m[shake] > 0, f"rumble: returned {r}, shake_timer {m[shake]}")
        rig.clear_cues()
    finally:
        env.close()
    for f in rig.fails:
        print("FAIL:", f)
    print("PASS" if not rig.fails else f"FAIL ({len(rig.fails)})")
    return 0 if not rig.fails else 1


if __name__ == "__main__":
    sys.exit(main())
