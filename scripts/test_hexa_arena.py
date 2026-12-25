#!/usr/bin/env python3
"""ROM contract (#1301 step 4, #1300 step 4): Hexa Dragmar runs on the boss
arena engine in its 31x31-cell sanctum.

Since #1300 step 4 the beast is background art: the limbs are drawn in the
BG map (render/hexa_bg.c) and no longer use OBJ cells. This test pins the
engine side of the 248x248 sanctum:

  register  sanctum entry: arena ARENA_HEXA on, focus the core, a FREE body
            anchored on the core and NOT bound to large_boss_index; the cue
            arrows uploaded (OBJ 255, both banks)
  sanctum   the world is 248x248 and the camera follows the hero, clamped
            to the world, on both axes; shadow OAM 4..9 holds only cue
            arrows (tile 255) or parked cells, never limb quads
  cue       a head winding up out of view is cued at its own world point,
            chirps (its own pitch), shows an arrow, and telegraphs at least
            ARENA_CUE_MIN_WARN (30) frames before it can strike
  live      the core keeps EF_ON_SCREEN wherever the camera is
  strike    a player shot on the open heart strikes it (#1300 step 4: the
            limbs are no targets)
  phase     hexa_phase 1 and 2 set the arena phase; phase 2 pulls the
            camera half way toward the core
  death     an inactive core ends the arena and the body

  uv run --with pyboy --with pillow python scripts/test_hexa_arena.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402

ENTITY = th.ENTITY
ARENA_HEXA = 1
ARENA_BODY_FREE = 1
TELEGRAPH, BROKEN = 1, 4
CUE_MIN_WARN = 30
WORLD = 248
VIEW_W, VIEW_H = 160, 136


def sanctum_macro(name):
    text = (ROOT / "src/render/hexa_sanctum_art.h").read_text()
    return [int(v) for v in re.search(
        rf"#define {name}\s+\{{([^}}]*)\}}", text).group(1).split(",")]


# Cart limb order: wolf, lizard, crow, fish, wasp, tail (centres, world px).
LIMB_X = sanctum_macro("HEXA31_LIMB_X")
LIMB_Y = sanctum_macro("HEXA31_LIMB_Y")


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
        self.flash = a("_hexa_limb_flash")
        self.chirps = a("_hexa_chirp_count")
        self.chirp_limb = a("_hexa_chirp_limb")
        self.chirp_mask = a("_hexa_chirp_mask")
        self.shadow = a("_shadow_OAM")
        self.hero = (84, 152)
        self.fails = []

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
        """Shadow OAM 4..9 as (y, x, tile, prop)."""
        m, s = self.m, self.shadow
        return [tuple(m[s + i * 4 + k] for k in range(4)) for i in range(4, 10)]

    def camera(self):
        return self.m[self.cx], self.m[self.cy]

    def in_view(self, x, y):
        cx, cy = self.camera()
        return cx <= x < cx + VIEW_W and cy <= y < cy + VIEW_H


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

        # sanctum: the camera follows the hero over the whole world.
        world = (m[rig.ww], m[rig.wh])
        rig.check(world == (WORLD, WORLD), f"sanctum: world {world}, want 248x248")
        seen, stray = {}, []
        for hero in ((20, 20), (220, 20), (20, 220), (220, 220), (120, 120)):
            rig.hero = hero
            rig.tick(90)
            seen[hero] = rig.camera()
            for _ in range(30):
                rig.tick()
                for (y, x, t, _p) in rig.cells():
                    if y and t != 255:
                        stray.append((y, x, t))
        print(f"sanctum: world {world}, camera by hero {seen}, stray OAM {stray[:4]}")
        xs = {c[0] for c in seen.values()}
        ys = {c[1] for c in seen.values()}
        rig.check(min(xs) == 0 and max(xs) == WORLD - VIEW_W,
                  f"sanctum: camera x {sorted(xs)} does not span 0..{WORLD - VIEW_W}")
        rig.check(min(ys) == 0 and max(ys) == WORLD - VIEW_H,
                  f"sanctum: camera y {sorted(ys)} does not span 0..{WORLD - VIEW_H}")
        rig.check(not stray, f"sanctum: limb-like OBJ cells in OAM 4..9: {stray[:4]}")

        # cue: from the south-east corner the wolf, lizard, crow and wasp
        # heads are out of view. Watch them enter their telegraph.
        rig.hero = (220, 230)
        rig.tick(90)
        m[th.addr("_hexa_curtain_force")] = 0xFF   # the heads alone (#1765)
        cued, tele_ok, chirped, arrow = [], [], [], 0
        prev = [m[th.LIMB_STATE + i] for i in range(5)]
        for _ in range(600):
            c0 = m[rig.chirps]
            m[rig.chirp_mask] = 0
            rig.tick()
            for i in range(5):
                st = m[th.LIMB_STATE + i]
                if st == TELEGRAPH and prev[i] != TELEGRAPH \
                        and not rig.in_view(LIMB_X[i], LIMB_Y[i]):
                    slots = [tuple(m[rig.cues + n * 3 + k] for k in range(3))
                             for n in range(2)]
                    if any((s[0], s[1]) == (LIMB_X[i], LIMB_Y[i]) and s[2] for s in slots):
                        cued.append(i)
                        tele_ok.append(m[th.LIMB_TIMER + i] >= CUE_MIN_WARN - 2)
                    if m[rig.chirps] != c0:
                        # Two heads can chirp in one tick: the mask has both.
                        mask = m[rig.chirp_mask]
                        chirped.append((i, i if mask >> i & 1 else m[rig.chirp_limb]))
                prev[i] = st
            arrow += any(t == 255 and y for (y, _x, t, _p) in rig.cells())
        print(f"cue: cued heads {cued}, telegraph >= min {tele_ok}, chirps {chirped}, "
              f"frames with an arrow {arrow}")
        rig.check(len(set(cued)) >= 2, f"cue: only {cued} cued")
        rig.check(tele_ok and all(tele_ok), f"cue: telegraphs short of the minimum {tele_ok}")
        rig.check(chirped and all(i == limb for (i, limb) in chirped),
                  f"cue: chirps {chirped} (head, chirping head)")
        rig.check(arrow >= 30, f"cue: an arrow showed on only {arrow} frames")

        # live: wherever the camera is, the core stays EF_ON_SCREEN.
        lost = 0
        for hero in ((20, 20), (220, 230)):
            rig.hero = hero
            for _ in range(60):
                rig.tick()
                lost += not (m[rig.ce + 1] & 0x04)
        print(f"live: core flags {m[rig.ce + 1]:02x}, frames without EF_ON_SCREEN {lost}")
        rig.check(lost == 0, f"live: core off-screen flag lost on {lost} frames")

        # strike: the open heart takes a shot (#1300 step 4: the limbs are
        # no targets; the heart is the only one, once the broods are
        # cleared). It sits at the world's centre, inside every camera view
        # (a 160x136 view over 248x248), so this checks the hit, not a view.
        rig.hero = (8, 8)
        rig.tick(30)
        m[th.PHASE] = 2
        m[th.HEART] = 1
        hp0 = m[rig.ce + 14] = 50
        struck = False
        cex = m[rig.ce + 3] | (m[rig.ce + 4] << 8)
        cey = m[rig.ce + 7] | (m[rig.ce + 8] << 8)
        for _attempt in range(40):
            x, y = cex + 4, cey + 4
            # A hit is a drop from the HP read now, not from the 50 poked
            # above: pb.tick can stop mid-frame inside a write of the core's
            # HP, which then lands over the poke (seen in CI on #1433: the
            # poke read back 224 and every shot struck, 224 -> 185, while
            # the check waited for HP below 50).
            hp0 = m[rig.ce + 14]
            if True:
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
                if m[rig.ce + 14] < hp0:
                    struck = True
                    break
            rig.tick(3)
        print(f"strike: open heart struck {struck}, core HP {hp0}->{m[rig.ce + 14]}")
        rig.check(struck, "strike: the open heart took no hit")
        m[th.HEART] = 0
        m[th.PHASE] = 0

        # phase: the focus pull, from a hero where neither axis clamps.
        rig.hero = (150, 150)
        rig.tick(90)
        cam0 = rig.camera()
        th.clear_to_phase(rig.pb, 1)
        rig.tick(4)
        p1 = (m[th.PHASE], m[rig.arena + 2])
        th.clear_to_phase(rig.pb, 2)
        rig.tick(4)
        p2 = (m[th.PHASE], m[rig.arena + 2])
        rig.tick(90)
        cam2 = rig.camera()
        cex = m[rig.ce + 3] | (m[rig.ce + 4] << 8)
        cey = m[rig.ce + 7] | (m[rig.ce + 8] << 8)
        want = ((cex - 150) >> 1, (cey - 150) >> 1)
        got = (cam2[0] - cam0[0], cam2[1] - cam0[1])
        print(f"phase: (hexa, arena) {p1} {p2}; camera {cam0} -> {cam2}, "
              f"shift {got}, want {want} (half way to the core at {(cex, cey)})")
        rig.check(p1 == (1, 1) and p2 == (2, 2), f"phase: {p1} {p2}")
        rig.check(abs(got[0] - want[0]) <= 2 and abs(got[1] - want[1]) <= 2,
                  f"phase: camera shift {got}, want {want}")

        # death
        # Three times: the boss tick writes this byte too, and one poke can
        # fall between its read and its write.
        for _ in range(3):
            m[rig.ce + 1] &= 0xFE
            rig.tick(1)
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
