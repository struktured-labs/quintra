#!/usr/bin/env python3
"""ROM contract (#1300 step 4): Hexa Dragmar's living sanctum.

The beast is 31x31 cells of BG art (render/hexa_bg.c). Its heads change pose
by swapping cells, its coils light up as hazards, and a head or the tail
winding up out of view chirps and is cued. This pins, against the real
cartridge:

  poses     every head and the tail reach their open-mouth pose,
            and while a pose is shown its cells in VRAM are exactly the
            exported pose cells (tile and attribute)
  coil      a wave warns (flashes) for at least ARENA_CUE_MIN_WARN (30)
            frames before it burns, as scheduled and as drawn in VRAM (a lit
            cell's palette 4 to its BG priority), burns, then rests
  damage    standing on a lit segment during the warning costs nothing; the
            same cell once it burns hurts
  phases    the waves grow with the phase: 2 segments in phase 0, 4 in
            phase 2 (three phases)
  off-view  from either corner, every head or the tail that is out of view
            during its wind-up chirps (its own pitch) at least 30 frames
            before it strikes, whether or not it got one of the two cue slots
  export    render/hexa_sanctum_art.{c,h} are what scripts/gen_hexa_sanctum.py
            makes of assets/hexa/sanctum31.json (its --check)

  uv run --with pyboy python scripts/test_hexa_sanctum.py
"""
from __future__ import annotations

import re
import subprocess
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
ACTIVE_STATE = 2   # HEXA_LIMB_ACTIVE
ART_H = (ROOT / "src/render/hexa_sanctum_art.h").read_text()
LIMB = list(zip(*[[int(v) for v in re.search(rf"#define {n}\s+\{{([^}}]*)\}}", ART_H)
                  .group(1).split(",")] for n in ("HEXA31_LIMB_X", "HEXA31_LIMB_Y")]))


def pose_cells(limb, _pose):
    k = limb                               # one drawn pose a limb (#1765)
    return [tuple(POSE_CELLS[i * 4:i * 4 + 4]) for i in range(POSE_OFS[k], POSE_OFS[k + 1])]


class Rig:
    def __init__(self, pb):
        self.pb, self.m = pb, pb.memory
        a = th.addr
        q = a("_reach_queue")
        self.have, self.want, self.segs = q + 646, q + 652, q + 661
        self.coil = a("_hexa_coil_phase")
        self.chirps, self.chirp_limb = a("_hexa_chirp_count"), a("_hexa_chirp_limb")
        self.mask = a("_hexa_chirp_mask")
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
    gen = subprocess.run([sys.executable, str(ROOT / "scripts/gen_hexa_sanctum.py"), "--check"],
                         capture_output=True, text=True)
    print(f"export: gen_hexa_sanctum.py --check exit {gen.returncode} {gen.stdout.strip()[-120:]}")
    if gen.returncode:
        print(gen.stderr[-400:])
        print("FAIL: the sanctum export is stale; run scripts/gen_hexa_sanctum.py")
        return 1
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
        rig.check(all(shown[i] == {TELE} for i in range(6)),
                  f"poses: not every head opened its mouth {shown}")
        rig.check(not wrong, f"poses: shown poses differ from the export {wrong[:3]}")

        # coil: time the states of a few waves, and the warning as drawn:
        # from a lit cell turning palette 4 in VRAM to it taking BG priority.
        # #1300 step 5: the coil wave is one of the area attacks; its runs
        # are the ones whose kind is HEXA_AREA_COIL (0).
        kind_at = th.AREA_KIND
        runs, state, count = [], m[rig.coil], 0
        kinds = [m[kind_at]]
        drawn, cell, warn_at = [], None, None
        for f in range(5400):             # the tail takes turns too (#1914)
            rig.tick()
            s_ = m[rig.coil]
            if s_ == WARN and cell is None and rig.lit():
                seg = rig.lit()[0]
                cell = next((i % N, i // N) for i in range(N * N) if SEG[i] == seg)
                warn_at = None
            if cell is not None:
                attr = rig.vram(*cell)[1]
                if warn_at is None and attr & 7 == 4 and not attr & 0x80:
                    warn_at = f
                if warn_at is not None and attr & 0x80:
                    drawn.append(f - warn_at)
                    cell = None
            if s_ == state:
                count += 1
                continue
            runs.append((state, count, kinds[-1]))
            if s_ == WARN:
                kinds.append(m[kind_at])
            state, count = s_, 1
        warns = [c for s_, c, k in runs[1:] if s_ == WARN and k == 0]
        hots = [c for s_, c, k in runs[1:] if s_ == HOT and k == 0]
        order = [s_ for s_, _, _ in runs]
        print(f"coil: warn lengths {warns}, hot lengths {hots}, order {order[:9]}, "
              f"drawn warnings {drawn}")
        rig.check(warns and min(warns) >= CUE_MIN_WARN and min(warns) >= WARN_FRAMES - 1,
                  f"coil: a warning shorter than {CUE_MIN_WARN} frames: {warns}")
        rig.check(len(drawn) >= 3 and min(drawn) >= CUE_MIN_WARN,
                  f"coil: a drawn warning shorter than {CUE_MIN_WARN} frames: {drawn}")
        rig.check(hots and min(hots) >= HOT_FRAMES - 1, f"coil: burns {hots}")
        rig.check(all(order[i + 1] == (order[i] + 1) % 3 for i in range(len(order) - 1)),
                  f"coil: states out of order {order}")

        # damage: the hero's feet on a lit cell, in the warning then burning.
        while True:
            while m[rig.coil] != OFF:
                rig.tick()
            while m[rig.coil] != WARN:
                rig.tick()
            if m[kind_at] == 0:
                break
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
        for phase in (0, 1, 2):
            if phase:
                # #1300 step 4: a phase begins when the last one's broods
                # are cleared.
                th.clear_to_phase(rig.pb, phase)
            seen = 0
            for _ in range(2400):
                rig.tick()
                if m[th.PHASE] == phase and m[rig.coil] == HOT and m[kind_at] == 0:
                    seen = max(seen, len(rig.lit()))
                if seen and m[rig.coil] == OFF:
                    break
            sizes[phase] = (m[th.PHASE], seen)
        print(f"phases: (phase, lit segments) {sizes}")
        rig.check(sizes[0] == (0, 2) and sizes[1] == (1, 3) and sizes[2] == (2, 4),
                  f"phases: wave sizes {sizes}")

        m[th.addr("_hexa_doom_force")] = 0xFF   # the ordinary attacks only (#1586)
        # off-view strikes: with the hero in a corner several heads (or the
        # tail) are out of view. Every one that is out of view at any point
        # of its wind-up must have chirped at least 30 frames before it
        # strikes, cue slot or not. A strike without a chirp fails.
        for corner in ((20, 20), (220, 230)):
            rig.hero = corner
            rig.tick(60)
            m[rig.mask] = 0
            chirped = [None] * 6
            hidden = [False] * 6
            prev = [m[th.LIMB_STATE + i] for i in range(5)] + [m[rig.want + 5]]
            # A wind-up already running began (and may have chirped) before
            # the mask was cleared: judge only wind-ups that start here.
            skip = [p == TELE for p in prev]
            leads, silent = [], []
            struck = False
            for f in range(1500):
                rig.tick()
                bits = m[rig.mask]
                m[rig.mask] = 0
                cam = (m[rig.cx], m[rig.cy])
                # The tail keeps one pose from wind-up to strike (#1765): its
                # strike is its first shot, or its band turning hot.
                if not m[rig.want + 5]:
                    struck = False
                elif not struck:
                    struck = (m[rig.coil] == HOT and m[kind_at] == 2) or any(
                        m[th.EN + e * 28] == 1 and m[th.EN + e * 28 + 1] & 1
                        and m[th.EN + e * 28 + 22] & 0x87 == 0x85
                        # A wave: the heart's own volley of bolts has the same tag.
                        and m[th.EN + e * 28 + 18] == 1 for e in range(32))
                for i in range(6):
                    st = m[th.LIMB_STATE + i] if i < 5 else (
                        ATTACK if struck else m[rig.want + 5])
                    winding = st == TELE   # limb state 1, or the tail's wind-up pose
                    if winding and prev[i] != st:
                        chirped[i], hidden[i], skip[i] = None, False, False
                    if winding and not (cam[0] <= LIMB[i][0] < cam[0] + VIEW_W
                                        and cam[1] <= LIMB[i][1] < cam[1] + VIEW_H):
                        hidden[i] = True
                    if bits >> i & 1 and chirped[i] is None:
                        chirped[i] = f
                    strike = (st == ACTIVE_STATE) if i < 5 else (st == ATTACK)
                    if strike and prev[i] != st and hidden[i] and not skip[i]:
                        if chirped[i] is None:
                            silent.append(i)
                        else:
                            leads.append((i, f - chirped[i]))
                        hidden[i] = False
                    prev[i] = st
            print(f"off-view {corner}: chirp-to-strike {leads}, silent strikes {silent}")
            rig.check(not silent, f"off-view {corner}: struck without a chirp {silent}")
            rig.check(leads and min(l for _, l in leads) >= CUE_MIN_WARN,
                      f"off-view {corner}: chirp leads {leads}, want >= {CUE_MIN_WARN}")
            if corner == (20, 20):
                rig.check(5 in {i for i, _ in leads} | set(silent),
                          "off-view: the tail never struck out of view")
    finally:
        pb.stop(save=False)
    for f in rig.fails:
        print("FAIL:", f)
    print("PASS" if not rig.fails else f"FAIL ({len(rig.fails)})")
    return 0 if not rig.fails else 1


if __name__ == "__main__":
    sys.exit(main())
