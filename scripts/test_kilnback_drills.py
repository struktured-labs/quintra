#!/usr/bin/env python3
"""Act I of the Kiln King (#1752, #1753): aimed shots, tough Kilnbacks, drills.

From the stage-3 Colossus checkpoint (Wolfkin, Normal and Easy):

  aim      with the hero parked at several spots, every loose formation's
           wound-up shot must start on a line that passes within AIM_PX of
           him, after at least KP_TELL - 2 passes of kp_tell on one body;
  hits     strong shots planted in the open vent: a Kilnback takes at least
           KP_HITS (KP_HITS_EASY) of them, and does fall;
  contact  walking into one costs half a heart, standing under one nothing,
           and neither does while the vent is open;
  drills   each drill's line at the charge: a still hero is hit by all three,
           the tell lasts, and a hero who steps to the gap is never hit.

Honours QUINTRA_TEST_ROM and QUINTRA_STATE_DIR.
"""
from __future__ import annotations

import io
import math
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
STATES = Path(os.environ.get("QUINTRA_STATE_DIR", ROOT / "tmp/stage-states"))

from quintra_pass_input import PassInput  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ES = 28
WALL, PINCER, CHAIN = 4, 5, 6
AIM_PX = 14        # half an angle step (5.6 degrees) at 140 px
HDR = (ROOT / "src/game/kiln_pack.h").read_text()


def define(name: str) -> int:
    return int(re.search(rf"#define {name} (\d+)", HDR)[1])


def sym(rom: Path) -> dict[str, int]:
    out = {}
    for line in rom.with_suffix(".noi").read_text().splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "DEF":
            out[parts[1]] = int(parts[2], 16) & 0xFFFF
    return out


class Fight:
    """The live pack; hook(self) runs at every room_tick entry."""

    def __init__(self, easy: bool):
        self.s = sym(ROM)
        self.env = QuintraPyBoyEnv(ROM)
        name = "quintra-stage-03-boss-wolfkin" + ("-easy" if easy else "")
        self.env.load_state(STATES / f"{name}.pyboy")
        self.m = self.env.pb.memory
        self.pl = self.s["_player"]
        self.hook = None
        self.keys = 0
        self.pin = None
        self.pi = PassInput(self.env.pb, ROM, on_pass=self._pass, keys=lambda _n: self.keys)
        for _ in range(3000):
            self.env.pb.tick()
            if self.g("_cinder_pack_active") and self.g("_cinder_timer") > 2:
                break
        else:
            raise AssertionError("the pack never started")
        self.boss = self.s["_entities"] + self.g("_cinder_boss_index") * ES
        self.snap = io.BytesIO()
        self.env.pb.save_state(self.snap)

    def g(self, name, i=0):
        # A cartridge from before the drills has no kp_tell: nothing winds up.
        return self.m[self.s[name] + i] if name in self.s else 0

    def put(self, name, value, i=0):
        self.m[self.s[name] + i] = value

    def hero(self):
        p = self.pl
        return self.m[p + 9] | self.m[p + 10] << 8, self.m[p + 11] | self.m[p + 12] << 8

    def place(self, x, y):
        p = self.pl
        self.m[p + 9], self.m[p + 10], self.m[p + 11], self.m[p + 12] = x, 0, y, 0

    def _pass(self, _n):
        if self.pin:
            self.place(*self.pin)
        self.m[self.pl + 2] = self.m[self.pl + 1]
        if self.hook:
            self.hook()

    def begin(self, pattern, pin, timer=0):
        self.hook = None
        self.snap.seek(0)
        self.env.pb.load_state(self.snap)
        for i in range(32):                       # no old shots
            ep = self.s["_entities"] + i * ES
            if self.m[ep] == 1:
                self.m[ep + 1] = 0
        self.put("_cinder_pattern", pattern)
        self.put("_cinder_timer", timer)
        self.pin = pin

    def run(self, frames):
        for _ in range(frames):
            self.env.pb.tick()

    def shots(self):
        for i in range(32):
            ep = self.s["_entities"] + i * ES
            if self.m[ep] == 1 and self.m[ep + 1] & 1 and not self.m[ep + 1] & 0x10:
                yield i, ep


def check_aim(f: Fight, bad: list) -> None:
    seen = []
    for pattern in (0, 1, 2, 3):
        for pin in ((30, 90), (104, 60), (180, 30)):
            live, tell, last = {}, [0, 0], [0]

            def hook():
                t = f.g("_cinder_timer")
                now = f.g("_kp_tell")
                tell[0], tell[1] = (tell[0] + 1, now) if now else (0, tell[0] and last[0])
                if now:
                    last[0] = tell[0]
                for i, ep in f.shots():
                    if i in live or t < 3:
                        continue
                    x, y = f.m[ep + 3] | f.m[ep + 4] << 8, f.m[ep + 7] | f.m[ep + 8] << 8
                    live[i] = 1
                    if pattern == 1 and 96 <= t <= 99:
                        continue                  # the Press's upward lanes
                    a = f.m[ep + 17] * math.pi / 16
                    hb = f.m[ep + 25]
                    dx = pin[0] + 8 - x - (hb >> 5)
                    dy = pin[1] + 12 - y - ((hb & 15) >> 1)
                    off = abs(dx * -math.cos(a) - dy * math.sin(a))
                    ahead = dx * math.sin(a) - dy * math.cos(a) > 0
                    seen.append((pattern, pin, t, round(off, 1), ahead, last[0]))
            f.begin(pattern, pin)
            f.hook = hook
            f.run(150)
    wide = [s for s in seen if s[3] > AIM_PX or not s[4]]
    short = [s for s in seen if s[5] < define("KP_TELL") - 2]
    print(f"[drills] aim: {len(seen)} shots, worst {max((s[3] for s in seen), default=0)} px off")
    if len(seen) < 24:
        bad.append(f"only {len(seen)} aimed shots in twelve formations")
    if wide:
        bad.append(f"shots not at the hero: {wide[:4]}")
    if short:
        bad.append(f"shots without their wind-up: {short[:4]}")


def check_hits(f: Fight, bad: list, least: int, tag: str) -> None:
    f.begin(0, (104, 60), timer=120)
    alive0, hits, last = f.g("_cinder_pack_alive"), 0, None
    for _ in range(2400):
        f.env.pb.tick()
        if f.g("_cinder_pack_alive") < alive0 or f.g("_cinder_phase"):
            break
        if not f.g("_cinder_damage_open"):
            if f.g("_cinder_timer") < 100:
                f.put("_cinder_pattern", 0)
                f.put("_cinder_timer", 119)
            continue
        if last is not None:
            if f.m[last + 1] & 1:
                continue
            hits += 1
            last = None
            continue
        ep = f.s["_entities"] + 31 * ES
        if f.m[ep + 1] & 1:
            continue
        for b in range(ES):
            f.m[ep + b] = 0
        v = f.g("_cinder_pack_alive") - 1
        x, y = f.g("_cinder_pack_x", v) + 5, f.g("_cinder_pack_y", v) + 5
        f.m[ep + 3], f.m[ep + 7] = x, y
        f.m[ep + 14], f.m[ep + 16], f.m[ep + 25], f.m[ep + 26] = 1, 40, 0x66, 9
        f.m[ep] = 1
        f.m[ep + 1] = 0x11
        last = ep
    fell = f.g("_cinder_pack_alive") < alive0
    print(f"[drills] {tag}: a Kilnback fell after {hits} hits of 9 (want >= {least})")
    if not fell or hits < least:
        bad.append(f"{tag}: fell={fell} after {hits} hits, want at least {least}")


J_UP = 0x04


def check_contact(f: Fight, bad: list) -> None:
    """#1828: walking into one costs half a heart, uncut; none while the vent is
    open. #1823: nor for a hero it walks over, outside a drill's charge."""
    for timer, keys, want in ((60, 0, 0), (60, J_UP, 1), (150, J_UP, 0)):
        f.begin(0, (104, 60), timer=timer)
        f.keys = keys
        lost = []

        def hook():                          # _pass has just filled the HP
            f.put("_cinder_pack_x", 104)
            f.put("_cinder_pack_y", 60)
        f.hook = hook
        f.m[f.pl + 15] = 0
        for _ in range(8):
            f.env.pb.tick()
            lost.append(f.m[f.pl + 1] - f.m[f.pl + 2])
        f.keys = 0
        what = f"{'walking into' if keys else 'standing under'} a Kilnback at timer {timer}"
        print(f"[drills] {what} costs {max(lost)}")
        if max(lost) != want:
            bad.append(f"{what} costs {max(lost)}, want {want}")


def check_drill(f: Fight, bad: list, drill: int, pin, step, tag: str) -> None:
    """Still: hit. Walking `step` px a frame from the first tell: not hit."""
    out = {}
    for mode in ("still", "steps"):
        hit, told, pos = [], [0], list(pin)
        f.begin(drill, tuple(pin))

        def hook():
            t = f.g("_cinder_timer")
            if t >= 119 or f.g("_cinder_pattern") != drill:
                return
            if f.g("_kp_tell"):
                told[0] += 1
            if t < 20:
                f.m[f.pl + 15] = 60               # forming up does not count
            elif t == 20:
                f.m[f.pl + 15] = 0
            if f.m[f.pl + 15] >= 30 and t > 24:
                hit.append(t)
            if mode == "steps" and t >= 36:
                pos[0], pos[1] = step(t, pos)
                f.pin = tuple(int(v) for v in pos)
        f.hook = hook
        f.run(160)
        out[mode] = (hit[:1], told[0])
    print(f"[drills] {tag}: still hero hit at {out['still'][0]}, stepping hero "
          f"{out['steps'][0]}, tell {out['still'][1]} passes")
    if not out["still"][0]:
        bad.append(f"{tag}: a hero who stands still is not hit")
    if out["steps"][0]:
        bad.append(f"{tag}: no way out, hit at {out['steps'][0]}")
    if out["still"][1] < 24:
        bad.append(f"{tag}: the tell lasts {out['still'][1]} passes")


def main() -> int:
    bad: list[str] = []
    for easy in (False, True):
        tag = "Easy" if easy else "Normal"
        f = Fight(easy)
        check_hits(f, bad, define("KP_HITS_EASY" if easy else "KP_HITS"), tag)
        if not easy:
            check_aim(f, bad)
            check_contact(f, bad)
        for y in (30, 60, 90):
            want = y + 21 if y < 56 else y - 21
            check_drill(f, bad, WALL, (70, y),
                        lambda t, p, w=want: (p[0], p[1] + max(-1, min(1, w - p[1]))),
                        f"{tag} wall y={y}")
        check_drill(f, bad, PINCER, (104, 60),
                    lambda t, p: (p[0], max(30, p[1] - 1)), f"{tag} pincer")
        check_drill(f, bad, CHAIN, (60, 60),
                    lambda t, p: (min(180, p[0] + 1), p[1]), f"{tag} chain")
        f.env.close()
    for b in bad:
        print(f"[drills] FAIL {b}")
    if not bad:
        print("[drills] PASS aimed wound-up shots, multi-hit Kilnbacks, hard contact, "
              "three drills with a tell and a way out")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
