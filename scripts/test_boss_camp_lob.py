#!/usr/bin/env python3
"""The Sun Golem and the Blood Hydra answer a hero who fires from one spot (#1996).

The mini-bosses' lob (#1928, miniboss_net.c), shortened for a Colossus. On the
cartridge, a hero pinned to one spot in the arena, firing:
  * gets a ring on that spot after about a second of firing (Normal), later
    on Easy; the ring's middle is the hero's feet;
  * the ring stands LOB_WARN ticks (Easy half again), then one hit lands there:
    a hero who stays is hurt, one who has stepped 24 px off is not;
  * stay, and the next ring comes in half the time;
  * a hero who stands there without firing gets none;
  * none while the Sun Golem's grid is up;
  * Harkstone (no BOSS_CAMP_SKINS bit) never does it.

  PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
      uv run --with pyboy==2.7.0 --with pillow python scripts/test_boss_camp_lob.py
"""
import re
import sys
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, put16
from test_huge_golem import clear_hostile_shots

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "src/game/miniboss_net.h").read_text()
NUM = {k: int(v) for k, v in re.findall(r"#define (\w+)\s+(\d+)u?\b", H)}
WARN, CAMP_T, AGAIN = NUM["LOB_WARN"], NUM["BOSS_CAMP_T"], NUM["BOSS_LOB_AGAIN"]
LOB = addr("_miniboss_lob_t")
SUN_GRID = addr("_sun_state") + 8
EN = addr("_entities")
HP, IFRAMES = PL + 2, PL + 15
SPOT = (40, 96)                 # well clear of every body
fails = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        fails.append(what)


class Fight:
    def __init__(self, skin, easy=False):
        self.pb, slot = enter_boss(skin, keep_open=True, authored_hp=True, easy=easy, hero=2)   # Corvin shoots
        self.m = self.pb.memory
        self.boss = EN + slot * 28 if isinstance(slot, int) and slot < 32 else next(
            EN + i * 28 for i in range(32) if self.m[EN + i * 28] == 2 and self.m[EN + i * 28 + 20] & 1)
        self.boss_hp = self.m[self.boss + 14]
        self.t = 0
        self.at = SPOT
        for _ in range(30):
            self.frame(fire=False)

    def frame(self, fire=True, guard=True, grid=False):
        """One frame pinned at self.at: A every other frame while firing. The
        boss's own shots are cleared and its HP held (no act change); with
        `guard` the hero has i-frames, so only an unguarded frame can hurt."""
        m = self.m
        put16(self.pb, PL + 9, self.at[0])
        put16(self.pb, PL + 11, self.at[1])
        m[PL + 13] = 1                       # facing right, at the floor
        m[IFRAMES] = 255 if guard else 0
        m[self.boss + 14] = self.boss_hp
        if grid:
            m[SUN_GRID] = 1
        self.clear_shots()
        if fire and self.t % 2 == 0:
            self.pb.button_press("a")
        else:
            self.pb.button_release("a")
        self.pb.tick()
        self.t += 1
        return m[LOB]

    def strike(self):
        """The lob's strike: a hostile shot with the 14x14 hitbox, or None."""
        for i in range(32):
            e = EN + i * 28
            if self.m[e] == 1 and self.m[e + 1] & 1 and not self.m[e + 1] & 0x10 and self.m[e + 25] == 0xEE:
                return e
        return None

    def clear_shots(self):
        keep = self.strike()
        clear_hostile_shots(self.pb) if keep is None else [
            self.m.__setitem__(EN + i * 28, 0) for i in range(32)
            if EN + i * 28 != keep and self.m[EN + i * 28] == 1 and not self.m[EN + i * 28 + 1] & 0x10]

    def until_ring(self, limit, **kw):
        for n in range(limit):
            if self.frame(**kw):
                return n + 1
        return None

    def land(self, step_off):
        """Ride out a ring. The hero is unguarded only on the tick it lands and
        while its strike is out, so nothing else can hurt them then. Returns
        the ring, whether the strike was seen, and the HP lost."""
        ring = (self.m[LOB + 1], self.m[LOB + 2])
        if step_off:
            self.at = (SPOT[0] - 24, SPOT[1])
        lost = seen = 0
        for _ in range(WARN * 2 + 30):
            left = self.m[LOB]
            out = self.strike() is not None
            seen |= out
            if not left and not out and seen:
                break
            hp = self.m[HP]
            self.frame(fire=False, guard=not (left == 1 or out))
            if hp > self.m[HP]:
                near = [(self.m[EN + i * 28], self.m[EN + i * 28 + 3], self.m[EN + i * 28 + 7], hex(self.m[EN + i * 28 + 25]))
                        for i in range(32) if self.m[EN + i * 28]]
                print(f"     hit {hp - self.m[HP]} at {self.at}, lob {left}, strike {out}, entities {near}")
            lost += max(0, hp - self.m[HP])
        self.m[HP] = self.m[PL + 1]
        self.at = SPOT
        return ring, seen, lost

    def stop(self):
        self.pb.stop(save=False)


def colossus(skin, name):
    f = Fight(skin)
    n = f.until_ring(240)
    check(n is not None and n <= CAMP_T // 5 + 30, f"{name}: a ring after {n} frames of firing from one spot")
    if n is None:
        f.stop()
        return
    check((f.m[LOB + 1], f.m[LOB + 2]) == (SPOT[0] + 8, SPOT[1] + 10), f"{name}: on the hero's feet "
          f"({f.m[LOB + 1]}, {f.m[LOB + 2]})")
    _, seen, lost = f.land(step_off=False)
    check(seen and lost > 0, f"{name}: a hero who stays is hit by its strike ({lost} HP)")
    again = f.until_ring(240)
    check(again is not None and again <= (CAMP_T - AGAIN) // 5 + 20 and again < n,
          f"{name}: stay, and the next comes sooner ({again} frames against {n})")
    if again:
        _, seen, lost = f.land(step_off=True)
        check(seen and lost == 0, f"{name}: a hero 24 px off it is not hit ({lost} HP)")
    for _ in range(300):                  # out of the near-ring window
        f.frame(fire=False)
    idle = f.until_ring(400, fire=False)
    check(idle is None, f"{name}: standing without firing for 400 frames draws none")
    if skin == 6:
        grid = f.until_ring(240, grid=True)
        check(grid is None, f"{name}: none while the Solar Grid is up")
    f.stop()


def main():
    colossus(6, "Sun Golem")
    colossus(7, "Blood Hydra")
    f = Fight(6, easy=True)
    n = f.until_ring(300)
    check(n is not None and n > CAMP_T // 5 + 10, f"Sun Golem, Easy: the ring takes longer ({n} frames)")
    if n:
        start = f.m[LOB]
        check(start >= WARN + WARN // 2 - 2, f"Sun Golem, Easy: it stands half again as long ({start} ticks)")
    f.stop()
    f = Fight(0)
    check(f.until_ring(300) is None, "Harkstone: none in 300 frames of firing")
    f.stop()
    if fails:
        sys.exit(f"FAIL: {len(fails)} check(s)")
    print("PASS: the Sun Golem and the Blood Hydra answer a hero who fires from one spot")


if __name__ == "__main__":
    main()
