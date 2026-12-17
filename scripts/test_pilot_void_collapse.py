#!/usr/bin/env python3
"""The PyBoy pilot reaches World Collapse's safe corner without touching the
Void Lord, and ignores a stale corner (#1253).

The stage-9 Colossus (room 220) announces one safe corner for a 132-tick
charge, then a blast hurts a hero more than 20 px (Manhattan) from it
(enemy_boss_volley.c case 8). Meanwhile its core blinks between four fixed
anchors every 36 ticks (enemy_boss_motion.c case 8), and the 6-wide body
hurts on contact (large_boss_contact). lane6's stage 7-9 QA sweep lost 16
Normal runs in the stage 8-9 Colossus rooms (Sauran 5 of 8 seeded stage-9
runs). Body contact was most of the HP, and in the stage-9 deaths:
  - the pilot's Collapse run walked a straight line through the body, or
    stood at the safe pocket's edge (it stopped at 16 px) where the core
    blinked onto it: 8 of 13 close body hits came during a Collapse run;
  - it also ran for the corner on collapse 2 and 3, the act's lance and rift
    beats after the blast, with the corner stale (15-25% of the fight).

The charge arm, on the real room and cart, for Sauran and Wolfkin: per start
pose x corner on its half x anchor phase, force a fresh charge and let the pilot
(controller_action, every layer) play it to the blast.
  - The cart's own contact test (large_boss_contact) is never true.
  - The hero is within 20 px of the corner when the blast resolves.
The stale arm: the act's rift beat (collapse 3), the hero near the old
corner. The pilot must not park there: fewer than STALE_PARK of
STALE_FRAMES frames within 20 px of it.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
      python scripts/test_pilot_void_collapse.py
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

HEROES = ("sauran", "wolfkin")
SCREEN_ROOM = 2
ROOM = 220
SAFE = ((20, 20), (188, 20), (20, 100), (188, 100))     # enemy_boss_volley.c
ANCHORS = ((40, 32), (104, 32), (160, 64), (104, 40))   # enemy_boss_motion.c
SAFE_RADIUS = 20
CHARGE = 132          # the announced charge, ai_data[1], in AI ticks
CHARGE_FRAMES = 400   # ticks run once per loop pass: 132 take ~200 frames
# Open floor across the arena, between and beside the anchors.
STARTS = ((100, 92), (60, 76), (76, 52), (100, 18), (36, 60),
          (150, 100), (150, 36), (130, 96), (124, 18),
          # Inside an anchor's margin, its core elsewhere (Corvin, seed
          # 0x1A2B3C4D: no clear first step, so the old route went through).
          (67, 38), (130, 30))
HALF = 112            # ROOM_COLOSSUS_W_PX / 2: the corner is on the hero's half
PHASES = (0, 1, 2, 3)  # the core's anchor when the charge starts
STALE_FRAMES = 150
STALE_PARK = 60       # frames within the safe radius of the stale corner
ENT_SIZE = 28


def i16(mem, a: int) -> int:
    v = mem[a] | mem[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def put16(mem, a: int, v: int) -> None:
    mem[a], mem[a + 1] = v & 0xFF, (v >> 8) & 0xFF


class Arena:
    """The stage-9 boss state, advanced to the live fight, as a base frame."""

    def __init__(self, hero: str):
        self.env = QuintraPyBoyEnv(ROOT / "rom/working/quintra.gbc")
        self.env.load_state(ROOT / f"tmp/stage-states/quintra-stage-09-boss-{hero}.pyboy")
        self.mem = self.env.pb.memory
        self.pl = self.env.addrs["_player"]
        self.ents = self.env.addrs["_entities"]
        self.screen = self.env.addrs["_loop_current_screen"]
        for _ in range(600):
            if self.void() is not None and self.mem[self.screen] == SCREEN_ROOM:
                break
            self.env.pb.tick()
        obs = self.env.observe()
        if obs["room"] != ROOM or self.void() is None:
            raise SystemExit(f"FAIL {hero}: no live Void Lord in room {ROOM} "
                             f"(room {obs['room']}): the stage-9 boss state moved")
        self.base = io.BytesIO()
        self.env.pb.save_state(self.base)

    def void(self):
        for slot in range(32):
            b = self.ents + slot * ENT_SIZE
            if (self.mem[b] == 2 and self.mem[b + 1] & 1 and self.mem[b + 17 + 3] & 1
                    and self.mem[b + 17 + 2] == 8):
                return b
        return None

    def reset(self, hero_xy, phase: int, collapse: int, slot: int, timer: int) -> int:
        self.base.seek(0)
        self.env.pb.load_state(self.base)
        self.env._held = 0
        self.env._set_action(0)
        m, b = self.mem, self.void()
        for s in range(32):                         # no stray shots
            e = self.ents + s * ENT_SIZE
            if m[e] == 1:
                m[e] = 0
        put16(m, self.pl + 9, hero_xy[0])
        put16(m, self.pl + 11, hero_xy[1])
        m[self.pl + 15] = 0                         # i-frames
        m[b + 15], m[b + 16] = phase, 0             # anchor, its 36-tick hold
        put16(m, b + 3, ANCHORS[phase][0])
        put16(m, b + 7, ANCHORS[phase][1])
        m[b + 17 + 3] &= ~0x40 & 0xFF               # no signature charge
        m[b + 17 + 4], m[b + 17 + 5], m[b + 17 + 1] = collapse, slot, timer
        return b

    def touching(self, b: int) -> bool:
        """large_boss_contact (render/large_boss.c), 6 wide."""
        m = self.mem
        px, py = i16(m, self.pl + 9), i16(m, self.pl + 11)
        x, y = i16(m, b + 3) + 4 - 6, i16(m, b + 7) + 4
        return px + 11 > x and px + 5 < x + 36 and py + 15 > y and py + 9 < y + 24

    def play(self, frames: int, judge) -> None:
        m = self.mem
        for n in range(frames):
            obs = self.env.observe()
            self.env._set_action(pilot.controller_action(obs, n))
            m[self.pl + 2] = m[self.pl + 1]         # HP: a hit must not end the run
            self.env.pb.tick()
            if judge(n):
                return


def charge_arm(arena: Arena, hero: str) -> tuple[list[str], str]:
    fails, runs, touched, missed = [], 0, 0, 0
    m = arena.mem
    for start in STARTS:
        for slot in range(4):
            # The cart announces a corner on the hero's own half
            # (ai_data[5] bit 0 = player.x >= HALF), top or bottom at random.
            if (slot & 1) != (start[0] >= HALF):
                continue
            for phase in PHASES:
                sx, sy = SAFE[slot]
                ax, ay = ANCHORS[phase]
                if (start[0] + 11 > ax - 2 and start[0] + 5 < ax + 34
                        and start[1] + 15 > ay + 4 and start[1] + 9 < ay + 28):
                    continue                    # the core starts on the hero
                if abs(start[0] - sx) + abs(start[1] - sy) <= SAFE_RADIUS:
                    continue
                b = arena.reset(start, phase, 1, slot, CHARGE)
                if not pilot.pose_open(arena.env.observe(), *start):
                    fails.append(f"{hero}: start {start} is not open floor: the arena moved")
                    return fails, ""
                st = {"touch": None, "blast": None}

                def judge(n):
                    if st["touch"] is None and arena.touching(b):
                        st["touch"] = (n, i16(m, arena.pl + 9), i16(m, arena.pl + 11))
                    if m[b + 17 + 4] != 1:
                        px, py = i16(m, arena.pl + 9), i16(m, arena.pl + 11)
                        st["blast"] = (abs(px - sx) + abs(py - sy), px, py)
                        return True
                    return False

                arena.play(CHARGE_FRAMES, judge)
                runs += 1
                tag = f"{hero} start {start} corner {slot} anchor {phase}"
                if st["blast"] is None:
                    fails.append(f"{tag}: the blast never resolved")
                    continue
                if st["touch"]:
                    touched += 1
                    fails.append(f"{tag}: touched the Void Lord at frame {st['touch'][0]} "
                                 f"pose {st['touch'][1:]}")
                if st["blast"][0] > SAFE_RADIUS:
                    missed += 1
                    fails.append(f"{tag}: {st['blast'][0]} px from the corner at the blast "
                                 f"pose {st['blast'][1:]}")
    return fails, f"{hero}: {runs} charges, {touched} touched the body, {missed} missed the corner"


def stale_arm(arena: Arena, hero: str) -> tuple[list[str], str]:
    fails, notes = [], []
    m = arena.mem
    for start, slot in (((36, 92), 2), ((172, 92), 3), ((172, 28), 1)):
        sx, sy = SAFE[slot]
        b = arena.reset(start, 1, 3, slot, 255)
        st = {"park": 0, "n": 0}

        def judge(n):
            if m[b + 17 + 4] != 3:
                return True                         # the beat ended: stop judging
            st["n"] += 1
            d = abs(i16(m, arena.pl + 9) - sx) + abs(i16(m, arena.pl + 11) - sy)
            st["park"] += d <= SAFE_RADIUS
            return n >= STALE_FRAMES

        arena.play(STALE_FRAMES + 1, judge)
        notes.append(f"corner {slot}: parked {st['park']}/{st['n']}")
        if st["n"] < STALE_FRAMES // 2:
            fails.append(f"{hero} stale corner {slot}: the rift beat lasted {st['n']} frames")
        elif st["park"] >= STALE_PARK:
            fails.append(f"{hero} stale corner {slot}: parked at it {st['park']} of "
                         f"{st['n']} frames of the rift beat (>= {STALE_PARK})")
    return fails, f"{hero} stale: " + ", ".join(notes)


def main() -> int:
    fails = []
    for hero in HEROES:
        arena = Arena(hero)
        for arm in (charge_arm, stale_arm):
            f, note = arm(arena, hero)
            print(f"[pilot-void-collapse] {note}")
            fails += f
        arena.env.pb.stop(save=False)
    for f in fails[:40]:
        print(f"[pilot-void-collapse] FAIL {f}")
    if len(fails) > 40:
        print(f"[pilot-void-collapse] ... {len(fails) - 40} more")
    print("PASS: test_pilot_void_collapse" if not fails else
          f"FAIL: test_pilot_void_collapse ({len(fails)})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
