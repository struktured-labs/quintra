#!/usr/bin/env python3
"""ROM contract (#1301 step 4): Hexa Dragmar runs on the boss arena engine.

At its one-screen size (160x128) the fight is unchanged: a game-frame-exact
trace (hero, HP, RNG, every Hexa state byte, camera and shadow OAM) matched
main for 13,000 frames over all three phases and broken limbs when this
landed. This test pins the engine side, and widens the sanctum to 248 px to
exercise what #1300 will use:

  register  sanctum entry: arena ARENA_HEXA on, focus the core, a FREE body
            anchored on the core and NOT bound to large_boss_index; the cue
            arrows uploaded (OBJ 255, both banks)
  onescreen camera 0, every limb's four cells at OAM 4 + 4i, as before
  scroll    world 248 wide, hero east: the camera follows to 88; each frame
            the visible limb cells sit at world - camera in OAM 4.., cells
            out of view are skipped, and the rest of 4..23 is parked
  live      the core (out of view) keeps EF_ON_SCREEN
  strike    a player shot on an out-of-view limb strikes it (flash, damage)
  cue       a limb winding up out of view is cued (its world point), shows
            a left arrow at the view's west edge, and telegraphs >= 30 frames
  phase     hexa_phase 1 and 2 set the arena phase; phase 2 pulls the
            camera half way toward the core
  death     an inactive core ends the arena and the body
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402

ENTITY = th.ENTITY
FLIPX = 0x20
ARENA_HEXA = 1
ARENA_BODY_FREE = 1
TELEGRAPH, BROKEN = 1, 4
CUE_MIN_WARN = 30
LIMB_X = (32, 112, 24, 120, 72)
LIMB_Y = (72, 72, 32, 32, 16)
HEXA_LIMB_TILE = int(re.search(r"#define HEXA_LIMB_TILE\s+(\d+)",
                               (ROOT / "src/game/hexa_boss.h").read_text()).group(1))


def s8(v):
    return v - 256 if v > 127 else v


class Rig:
    def __init__(self, pb):
        self.pb, self.m = pb, pb.memory
        a = th.addr
        q = a("_reach_queue")
        self.arena = q + 642
        src = (ROOT / "src/game/boss_arena.h").read_text()
        self.cues = q + int(re.search(
            r"define ARENA_CUE\(n\)\s+\(\(u8 \*\)reach_queue \+ (\d+)", src).group(1))
        self.lbi = a("_large_boss_index")
        self.core = self.m[th.HEXA_CORE]
        self.ce = th.EN + self.core * ENTITY
        self.cx, self.cy = a("_room_camera_x"), a("_room_camera_y")
        self.ww = a("_room_world_width")
        self.wh = a("_room_world_height")
        self.ox, self.oy = a("_hexa_limb_ox"), a("_hexa_limb_oy")
        self.flash = a("_hexa_limb_flash")
        self.shadow = a("_shadow_OAM")
        self.hero = (72, 96)
        self.fails = []
        # A tick can end between Hexa's tick and its draw, so cells are
        # judged per game frame: the expectation is taken at the draw's entry
        # (state final for the frame) and checked against shadow OAM at the
        # next room_draw entry (the finished build of that frame).
        self.expect, self.bad, self.frames_checked = None, None, 0
        self.judging = False
        hd, rd = a("_hexa_boss_draw"), a("_room_draw")
        pb.hook_register(hd >> 16, hd & 0xFFFF, self._at_draw, None)
        pb.hook_register(rd >> 16, rd & 0xFFFF, self._at_room_draw, None)

    def _at_draw(self, _):
        if self.judging:
            self.expect = self.want_cells()

    def _at_room_draw(self, _):
        if not self.judging or self.expect is None:
            return
        r = self.match_frame(self.expect)
        self.frames_checked += 1
        if r and self.bad is None:
            self.bad = r
        self.expect = None

    def judge(self, on):
        self.judging, self.expect, self.bad, self.frames_checked = on, None, None, 0

    def check(self, ok, msg):
        if not ok:
            self.fails.append(msg)
        return ok

    def pin(self):
        m, p = self.m, th.PL
        m[p + 9], m[p + 10], m[p + 11], m[p + 12] = self.hero[0], 0, self.hero[1], 0
        m[p + 15] = 255
        m[p + 2] = m[p + 1] or 8

    def tick(self, n=1):
        for _ in range(n):
            self.pin()
            self.pb.tick()

    def cells(self):
        """Shadow OAM 4..23 as (y, x, tile, prop)."""
        m, s = self.m, self.shadow
        return [tuple(m[s + i * 4 + k] for k in range(4)) for i in range(4, 24)]

    def want_cells(self):
        """The limb cells the draw must emit, from Hexa's live state."""
        m = self.m
        cam_x, cam_y = m[self.cx], m[self.cy]
        out = []
        for i in range(5):
            st = m[th.LIMB_STATE + i]
            pose = 4 if st in (1, 2) else 0
            sx = LIMB_X[i] + s8(m[self.ox + i]) + 8 - cam_x
            sy = LIMB_Y[i] + s8(m[self.oy + i]) + 16 - cam_y + (4 if st == BROKEN else 0)
            for c in range(4):
                x = sx + (8 if c & 1 else 0)
                y = sy + (8 if c & 2 else 0)
                if x <= 0 or x >= 168 or y <= 8 or y >= 152:
                    continue
                out.append((y, x, HEXA_LIMB_TILE + i * 8 + pose + c))
        return out

    def match_frame(self, want):
        """None if shadow OAM 4..23 holds exactly the visible limb cells,
        then only cue arrows (tile 255), then parked cells."""
        got = self.cells()
        head = [(y, x, t) for (y, x, t, _p) in got[:len(want)]]
        if head != want:
            return f"limb cells {head} != {want}"
        for (y, x, t, _p) in got[len(want):]:
            if t == 255:
                continue
            if y != 0:
                return f"unparked cell {(y, x, t)} after the limbs"
        return None


def main():
    pb = th.qualified_sanctum()
    try:
        rig = Rig(pb)
        m = rig.m

        # register
        reg = (m[rig.arena], m[rig.arena + 1], m[rig.arena + 3],
               m[rig.arena + 26], m[rig.arena + 29], m[rig.lbi])
        print(f"register: on/id/focus/body/slot/large_boss_index = {reg}, core {rig.core}")
        rig.check(reg == (1, ARENA_HEXA, rig.core, ARENA_BODY_FREE + 1, rig.core, 255),
                  f"register: {reg}")
        arrows = (bytes(m[1, 0x8000 + 255 * 16 + k] for k in range(16)),
                  bytes(m[0, 0x8000 + 255 * 16 + k] for k in range(16)))
        rig.check(all(any(a) for a in arrows), "register: cue arrows not uploaded")

        # onescreen
        rig.judge(True)
        visible = set()
        for _ in range(60):
            rig.tick()
            visible.add(len(rig.want_cells()))
            if m[rig.cx] or m[rig.cy]:
                rig.bad = rig.bad or f"camera moved to {(m[rig.cx], m[rig.cy])}"
        bad, n = rig.bad, rig.frames_checked
        rig.judge(False)
        print(f"onescreen: {n} frames, cells {'ok' if bad is None else bad}, visible {visible}")
        rig.check(bad is None and n >= 40 and visible == {20}, f"onescreen: {bad} {n} {visible}")

        # scroll
        m[rig.ww] = 248
        rig.hero = (220, 96)
        rig.tick(70)
        cam = m[rig.cx]
        print(f"scroll: camera x {cam}")
        rig.check(cam == 88, f"scroll: camera {cam}, want 88")
        rig.judge(True)
        visible = set()
        for _ in range(240):
            rig.tick()
            visible.add(len(rig.want_cells()))
        bad, n = rig.bad, rig.frames_checked
        rig.judge(False)
        print(f"  {n} frames, cells {'ok' if bad is None else bad}, visible cell counts {sorted(visible)}")
        rig.check(bad is None and n >= 180 and max(visible) < 20,
                  f"scroll: {bad} {n} {sorted(visible)}")

        # cue: watch out-of-view limbs (0, 2, 4) enter their telegraph.
        cued, tele_ok, arrow = [], [], set()
        prev = [m[th.LIMB_STATE + i] for i in range(5)]
        for _ in range(400):
            rig.tick()
            for i in (0, 2, 4):
                st = m[th.LIMB_STATE + i]
                if st == TELEGRAPH and prev[i] != TELEGRAPH:
                    pt = (LIMB_X[i] + 8, LIMB_Y[i] + 8)
                    slots = [tuple(m[rig.cues + n * 3 + k] for k in range(3)) for n in range(2)]
                    hit = [s for s in slots if (s[0], s[1]) == pt and s[2]]
                    if hit:
                        cued.append(i)
                        tele_ok.append(m[th.LIMB_TIMER + i] >= CUE_MIN_WARN - 2)
                prev[i] = st
            for (y, x, t, p) in rig.cells():
                if t == 255 and y:
                    arrow.add((x, p & FLIPX))
        print(f"cue: cued limbs {cued}, telegraph >= min {tele_ok}, arrows {sorted(arrow)}")
        rig.check(len(cued) >= 2, f"cue: only {cued} cued")
        rig.check(tele_ok and all(tele_ok), f"cue: telegraphs short of the minimum {tele_ok}")
        rig.check(arrow and all(x == 8 and f for (x, f) in arrow),
                  f"cue: arrows {sorted(arrow)}, want left arrows at x 8")

        # live: a tall world with the hero at the bottom takes the core (its
        # 48 px padded box) wholly out of view, which the visibility pass
        # (on every 16 px camera sector) would otherwise clear.
        m[rig.wh] = 248
        rig.hero = (220, 230)
        lost = 0
        for _ in range(90):
            rig.tick()
            lost += not (m[rig.ce + 1] & 0x04)
        print(f"live: camera {(m[rig.cx], m[rig.cy])}, core flags {m[rig.ce + 1]:02x}, frames without EF_ON_SCREEN {lost}")
        rig.check(m[rig.cy] >= 96 and lost == 0,
                  f"live: camera {(m[rig.cx], m[rig.cy])}, core off-screen flag lost on {lost} frames")

        # strike: a shot on limb 0 (out of view) strikes it.
        hp0 = m[rig.ce + 14] = 200
        struck = False
        for attempt in range(40):
            if m[th.LIMB_STATE + 0] != BROKEN and m[th.PHASE] == 0:
                x = LIMB_X[0] + s8(m[rig.ox]) + 4
                y = LIMB_Y[0] + s8(m[rig.oy]) + 4
                for i in range(31, -1, -1):
                    ep = th.EN + i * ENTITY
                    if not m[ep + 1] & 1:
                        for b in range(ENTITY):
                            m[ep + b] = 0
                        m[ep], m[ep + 1] = 1, 0x11
                        m[ep + 3], m[ep + 7] = x, y
                        m[ep + 14], m[ep + 16] = 1, 40
                        m[ep + 25], m[ep + 26] = 0x66, 1
                        break
                rig.tick()
                if m[rig.flash] or m[rig.ce + 14] < hp0:
                    struck = True
                    break
            rig.tick(3)
        print(f"strike: out-of-view limb 0 struck {struck}, core HP {hp0}->{m[rig.ce + 14]}")
        rig.check(struck, "strike: an out-of-view limb took no hit")

        # phase
        m[rig.ce + 14] = 100
        rig.tick(4)
        p1 = (m[th.PHASE], m[rig.arena + 2])
        m[rig.ce + 14] = 50
        rig.tick(4)
        p2 = (m[th.PHASE], m[rig.arena + 2])
        rig.tick(60)
        cam = m[rig.cx]
        # focus pull: hero 220, core 72: centre 220 + (72 - 220) / 2 = 146.
        print(f"phase: (hexa, arena) {p1} {p2}; camera with the focus pull {cam}")
        rig.check(p1 == (1, 1) and p2 == (2, 2), f"phase: {p1} {p2}")
        rig.check(70 <= cam <= 78, f"phase: camera {cam}, want ~74 (pulled toward the core)")

        # death
        m[rig.ce + 1] &= 0xFE
        rig.tick(3)
        end = (m[th.HEXA_ON], m[rig.arena], m[rig.arena + 26])
        print(f"death: hexa/arena/body = {end}")
        rig.check(end == (0, 0, 0), f"death: {end}")
    finally:
        pb.stop(save=False)
    for f in rig.fails:
        print("FAIL:", f)
    print("PASS" if not rig.fails else f"FAIL ({len(rig.fails)})")
    return 0 if not rig.fails else 1


if __name__ == "__main__":
    sys.exit(main())
