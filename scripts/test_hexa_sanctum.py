#!/usr/bin/env python3
"""ROM contract (#1300 step 4): Hexa Dragmar's living sanctum.

The beast is 31x31 cells of BG art (render/hexa_bg.c). Its heads change pose
by swapping cells, its coils light up as hazards, and a head or the tail
winding up out of view chirps and is cued. This pins, against the real
cartridge:

  poses     every head and the tail reach their telegraph and attack poses,
            and while a pose is shown its cells in VRAM are exactly the
            exported pose cells (tile and attribute)
  coil      a wave warns (flashes) for at least ARENA_CUE_MIN_WARN (30)
            frames before it burns, burns for its set time, then rests
  damage    standing on a lit segment during the warning costs nothing; the
            same cell once it burns hurts
  phases    the waves grow with the phase: 2 segments in phase 0, 4 in
            phase 2 (three phases)
  tail      the tail, out of view, chirps (its own pitch) and is cued at
            least 30 frames before it strikes

  uv run --with pyboy python scripts/test_hexa_sanctum.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402

N = 31
CUE_MIN_WARN = 30
WARN_FRAMES, HOT_FRAMES = (int(re.search(rf"#define {n}\s+(\d+)", (
    ROOT / "src/game/hexa_boss.h").read_text()).group(1))
    for n in ("HEXA_COIL_WARN_FRAMES", "HEXA_COIL_HOT_FRAMES"))
ART = (ROOT / "src/render/hexa_sanctum_art.c").read_text()
OFF, WARN, HOT = 0, 1, 2
IDLE, TELE, ATTACK = 0, 1, 2
VIEW_W, VIEW_H = 160, 136


def array(name):
    body = re.search(rf"\b{name}\[\d+\] = \{{([^}}]*)\}}", ART).group(1)
    return [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]


POSE_OFS = array("hexa31_pose_ofs")
POSE_CELLS = array("hexa31_pose_cells")
SEG = array("hexa31_seg")
TAIL = (204, 220)


def pose_cells(limb, pose):
    k = limb * 2 + pose - 1
    return [tuple(POSE_CELLS[i * 4:i * 4 + 4]) for i in range(POSE_OFS[k], POSE_OFS[k + 1])]


class Rig:
    def __init__(self, pb):
        self.pb, self.m = pb, pb.memory
        a = th.addr
        q = a("_reach_queue")
        self.have, self.want, self.segs = q + 614, q + 620, q + 630
        self.coil = a("_hexa_coil_phase")
        self.chirps, self.chirp_limb = a("_hexa_chirp_count"), a("_hexa_chirp_limb")
        self.cx, self.cy = a("_room_camera_x"), a("_room_camera_y")
        src = (ROOT / "src/game/boss_arena.h").read_text()
        self.cues = q + int(re.search(
            r"define ARENA_CUE\(n\)\s+\(\(u8 \*\)reach_queue \+ (\d+)", src).group(1))
        self.hero = None
        self.fails = []

    def check(self, ok, msg):
        if not ok:
            self.fails.append(msg)
        return ok

    def tick(self, n=1, safe=True, clear_shots=False):
        m, p = self.m, th.PL
        for _ in range(n):
            if self.hero:
                m[p + 9], m[p + 10], m[p + 11], m[p + 12] = self.hero[0], 0, self.hero[1], 0
            if safe:
                th.hold_safe(self.pb)
            if clear_shots:
                for i in range(32):
                    base = th.EN + i * th.ENTITY
                    if m[base] == 1 and m[base + 1] & 1 and not m[base + 1] & 0x10:
                        m[base + 1] = 0
            self.pb.tick()

    def vram(self, x, y):
        at = 0x9800 + y * 32 + x
        return self.m[0, at], self.m[1, at]

    def lit(self):
        return [self.m[self.segs + k] for k in range(4) if self.m[self.segs + k]]


def main():
    pb = th.qualified_sanctum()
    rig = Rig(pb)
    m = rig.m
    try:
        # poses: watch every limb's shown pose; compare VRAM while it holds.
        shown = {i: set() for i in range(6)}
        wrong = []
        for f in range(900):
            rig.tick()
            for i in range(6):
                p = m[rig.have + i]
                if p in (TELE, ATTACK) and p == m[rig.want + i]:
                    shown[i].add(p)
                    if f % 3 == 0:
                        bad = [(x, y) for (x, y, t, a) in pose_cells(i, p)
                               if rig.vram(x, y) != (t, a)]
                        if bad:
                            wrong.append((i, p, bad[:2]))
        print(f"poses: shown {shown}, VRAM mismatches {len(wrong)} {wrong[:3]}")
        rig.check(all(shown[i] == {TELE, ATTACK} for i in range(6)),
                  f"poses: not every head showed both poses {shown}")
        rig.check(not wrong, f"poses: shown poses differ from the export {wrong[:3]}")

        # coil: time the states of a few waves.
        runs, state, count = [], m[rig.coil], 0
        for _ in range(1500):
            rig.tick()
            s = m[rig.coil]
            if s == state:
                count += 1
                continue
            runs.append((state, count))
            state, count = s, 1
        warns = [c for s, c in runs[1:] if s == WARN]
        hots = [c for s, c in runs[1:] if s == HOT]
        order = [s for s, _ in runs]
        print(f"coil: warn lengths {warns}, hot lengths {hots}, order {order[:9]}")
        rig.check(warns and min(warns) >= CUE_MIN_WARN and min(warns) >= WARN_FRAMES - 1,
                  f"coil: a warning shorter than {CUE_MIN_WARN} frames: {warns}")
        rig.check(hots and min(hots) >= HOT_FRAMES - 1, f"coil: burns {hots}")
        rig.check(all(order[i + 1] == (order[i] + 1) % 3 for i in range(len(order) - 1)),
                  f"coil: states out of order {order}")

        # damage: the hero's feet on a lit cell, in the warning then burning.
        while m[rig.coil] != OFF:
            rig.tick()
        while m[rig.coil] != WARN:
            rig.tick()
        seg = rig.lit()[0]
        cells = [(i % N, i // N) for i in range(N * N) if SEG[i] == seg]
        tx, ty = cells[len(cells) // 2]
        rig.hero = (8 * tx - 4, 8 * ty - 8)       # feet cell (tx, ty)
        hp = m[th.PL + 1] = 8
        m[th.PL + 2] = 8
        warn_loss = 0
        while m[rig.coil] == WARN:
            m[th.PL + 15] = 0
            rig.tick(safe=False, clear_shots=True)
            warn_loss = max(warn_loss, hp - m[th.PL + 2])
        hot_loss = 0
        for _ in range(20):
            if m[th.PL + 2] < hp:
                break
            m[th.PL + 15] = 0
            rig.tick(safe=False, clear_shots=True)
        hot_loss = hp - m[th.PL + 2]
        print(f"damage: feet on segment {seg} cell {(tx, ty)}: lost {warn_loss} "
              f"in the warning, {hot_loss} once lit")
        rig.check(warn_loss == 0, f"damage: the warning hurt ({warn_loss})")
        rig.check(hot_loss > 0, "damage: the lit coil did not hurt")
        m[th.PL + 2] = 8
        rig.hero = None

        # phases: wave size by phase.
        core = th.EN + m[th.HEXA_CORE] * th.ENTITY
        sizes = {}
        for phase, hp_core in ((0, None), (1, 100), (2, 40)):
            if hp_core is not None:
                m[core + 14] = hp_core
                m[core + 23] = 255
            seen = 0
            for _ in range(900):
                rig.tick()
                if m[th.PHASE] == phase and m[rig.coil] == HOT:
                    seen = max(seen, len(rig.lit()))
                if seen and m[rig.coil] == OFF:
                    break
            sizes[phase] = (m[th.PHASE], seen)
        print(f"phases: (phase, lit segments) {sizes}")
        rig.check(sizes[0] == (0, 2) and sizes[1] == (1, 3) and sizes[2] == (2, 4),
                  f"phases: wave sizes {sizes}")

        # tail: hero in the north-west corner, the tail out of view.
        rig.hero = (20, 20)
        rig.tick(60)
        cam = (m[rig.cx], m[rig.cy])
        out = not (cam[0] <= TAIL[0] < cam[0] + VIEW_W and cam[1] <= TAIL[1] < cam[1] + VIEW_H)
        leads, cued = [], []
        chirp_at = None
        for f in range(900):
            c0 = m[rig.chirps]
            prev = m[rig.want + 5]
            rig.tick()
            if m[rig.chirps] != c0 and m[rig.chirp_limb] == 5:
                chirp_at = f
                slots = [tuple(m[rig.cues + n * 3 + k] for k in range(3)) for n in range(2)]
                cued.append(any((s[0], s[1]) == TAIL and s[2] for s in slots))
            if prev != ATTACK and m[rig.want + 5] == ATTACK and chirp_at is not None:
                leads.append(f - chirp_at)
                chirp_at = None
        print(f"tail: out of view {out} (camera {cam}), cued {cued}, chirp-to-strike {leads}")
        rig.check(out, f"tail: in view from the corner (camera {cam})")
        rig.check(cued and all(cued), f"tail: chirps without a cue {cued}")
        rig.check(leads and min(leads) >= CUE_MIN_WARN,
                  f"tail: struck {leads} frames after its chirp, want >= {CUE_MIN_WARN}")
    finally:
        pb.stop(save=False)
    for f in rig.fails:
        print("FAIL:", f)
    print("PASS" if not rig.fails else f"FAIL ({len(rig.fails)})")
    return 0 if not rig.fails else 1


if __name__ == "__main__":
    sys.exit(main())
