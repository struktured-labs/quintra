#!/usr/bin/env python3
"""The Unnamer's Refusal (#1910, unnamer_refuse.c), played on the real pad.

  * It opens Act III and Act IV, after any rush rally: he holds still, and
    while the ring is shut nothing costs him health: shots, a spell, a hit
    written straight into his health.
  * Every hero bats his orb home with A alone. Each return but the last comes
    back faster, never in under 28 ticks; the last breaks the ring for the
    orb's 10 damage and he stands open for RF_REEL_TICKS.
  * He throws from no nearer than RF_NEAR, and the orb comes at the hero.
  * A hero who never bats is hurt a little at a time and is not stuck: after
    RF_GIVES_UP misses the ring falls by itself.
  * Easy needs one return fewer. The post-win descent has no Refusal.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_unnamer_refuse.py
"""
import re
import sys
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16

SRC = (Path(__file__).resolve().parent.parent / "src/game/unnamer_refuse.h").read_text()
C = {n: int(v) for n, v in re.findall(r"#define (RF_\w+) +(\d+)", SRC)}
STATE, BYTES, ACT = addr("_rf_state"), addr("_rf_bytes"), addr("_boss_act")
FORCE = addr("_ub_force")
DOOM = addr("_reach_queue") + 614
NEED, MISS = BYTES, BYTES + 1
HP, FULL, X_PAD = 14, 23, 5
HALO = int(re.search(r"#define ENEMY_VOID_HALO +(\d+)", (Path(__file__).resolve().parent.parent / "src/generated/enemies.h").read_text()).group(1))
PEARL, KIT, BATTED = 8, 0xD1, 0xD2
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


class Fight:
    def __init__(self, act, hero=0, easy=False, beaten=None):
        self.pb, self.boss = enter_boss(8, keep_open=True, hero=hero, easy=easy, beaten=beaten)
        self.m = self.pb.memory
        for _ in range(60):
            self.tick()
        self.enter(act)

    def tick(self, hurt=False):
        m = self.m
        if not hurt:
            m[PL + 2] = m[PL + 1]
            m[PL + 15] = 60
        self.pb.tick()

    def enter(self, act):
        """One act at a time, as a fight goes, to `act` (0..3)."""
        m, b = self.m, self.boss
        for a in range(m[ACT] + 1, act + 1):
            for _ in range(400):
                if m[STATE]:
                    m[STATE] = 0              # an earlier act's, skipped here
                m[b + HP] = m[b + FULL] * (4 - a) // 4 - 1
                self.tick()
                if m[ACT] >= a:
                    break

    def orb(self):
        for i in range(32):
            e = EN + i * 28
            if self.m[e] == 1 and self.m[e + 1] & 1 and self.m[e + 23] in (KIT, BATTED) \
                    and (self.m[e + 23] == BATTED or self.m[e + 15] == PEARL):
                return e
        return None

    def gap(self, e):
        return max(abs(self.m[e + 3] + 8 - self.m[PL + 9] - 8), abs(self.m[e + 7] + 8 - self.m[PL + 11] - 12))

    def rally(self, limit=1500):
        """Bat every orb with A as it comes near. The ticks each took to come."""
        m, flights, born, a = self.m, [], None, 0
        for n in range(limit):
            e = self.orb()
            if e is None or m[e + 23] == BATTED:
                if born is not None and e is not None:
                    flights.append(n - born)
                    born = None
            else:
                if born is None:
                    born = n
                    self.start = self.gap(e)
                if self.gap(e) <= 13 and not a:
                    self.pb.button_press("a")
                    a = 4
            if a:
                a -= 1
                if not a:
                    self.pb.button_release("a")
            self.tick()
            if not m[STATE]:
                return flights
        return None


def every_hero():
    for hero, name in enumerate(HEROES):
        f = Fight(2, hero)
        m, b = f.m, f.boss
        check(m[STATE] and m[NEED] == 2, f"{name}: Act III opens with the Refusal, {m[NEED]} returns")
        put16(f.pb, PL + 9, 100)
        put16(f.pb, PL + 11, 104)
        for _ in range(60):
            f.tick()
        hp, at = m[b + HP], (m[b + 3], m[b + 7])
        flights = f.rally()
        check(flights is not None and len(flights) == 2, f"{name}: two returns break it {flights}")
        if not flights:
            continue
        for _ in range(4):
            f.tick()
        check(min(flights) >= 28 and flights[1] < flights[0], f"{name}: the second comes faster, in {flights} ticks")
        check(m[b + HP] == hp - 10, f"{name}: the orb costs him 10 ({hp} -> {m[b + HP]})")
        check(m[b + X_PAD] > C["RF_REEL_TICKS"] - 30, f"{name}: he stands open ({m[b + X_PAD]} ticks)")
        check((m[b + 3], m[b + 7]) == at, f"{name}: he held still")
        f.pb.stop(save=False)


def shut():
    f = Fight(2, 0)
    m, b = f.m, f.boss
    for _ in range(8):
        f.tick()
    hp, spent, planted = m[b + HP], 0, 0
    for n in range(90):
        if n % 6 == 0:
            for i in range(31, 15, -1):
                e = EN + i * 28
                if not m[e + 1] & 1:
                    for k in range(28):
                        m[e + k] = 0
                    for k, v in {0: 1, 1: 0x17, 3: m[b + 3] + 10, 7: m[b + 7] + 10, 14: 2, 16: 20, 25: 0xEE,
                                 26: 5}.items():
                        m[e + k] = v
                    planted += 1
                    f.tick()
                    f.tick()
                    f.tick()
                    spent += not m[e + 1] & 1 or m[e] != 1
                    break
        if n == 40:
            m[b + HP] = hp - 20
        f.tick()
    check(m[STATE] and m[b + HP] == hp, f"shut: {planted} shots and a 20-point hit cost nothing ({hp} -> {m[b + HP]})")
    check(spent >= planted - 2, f"shut: {spent} of {planted} shots are spent on the ring")
    f.pb.stop(save=False)


def never_bats():
    f = Fight(2, 0)
    m = f.m
    put16(f.pb, PL + 9, 100)
    put16(f.pb, PL + 11, 104)
    lost, worst, last, near = 0, 0, 20, 255
    m[PL + 1] = m[PL + 2] = 20
    for n in range(4000):
        m[PL + 15] = 0
        f.pb.tick()
        now = m[PL + 2]
        if now < last:
            lost += last - now
            worst = max(worst, last - now)
        m[PL + 2] = last = 20
        if m[STATE] == C["RF_ORB"]:
            near = min(near, 255 if f.orb() is None else f.gap(f.orb()))
        if not m[STATE]:
            break
    check(not m[STATE] and n < 1500, f"never batting: the ring falls by itself after {n} ticks")
    check(2 <= lost <= 6 and worst == 1, f"never batting: {C['RF_GIVES_UP']} orbs cost {lost} health, {worst} at most at once")
    check(near <= 12, f"the orb comes at the hero (within {near} px)")
    f.pb.stop(save=False)


def crowded():
    f = Fight(2, 0)
    m, b = f.m, f.boss
    put16(f.pb, PL + 9, 108)
    put16(f.pb, PL + 11, 48)
    for _ in range(200):
        f.tick()
        if f.orb() is not None:
            break
    got = f.orb()
    check(got is not None and f.gap(got) >= C["RF_NEAR"] - 6, f"a hero under him: he throws from {got and f.gap(got)} px")
    f.pb.stop(save=False)


def modes():
    f = Fight(3, 0)
    check(f.m[STATE] and f.m[NEED] == 3, f"Act IV: three returns ({f.m[NEED]})")
    flights = f.rally()
    check(flights is not None and len(flights) == 3 and min(flights) >= 28, f"Act IV: broken by {flights}")
    f.tick()
    halos = [i for i in range(32) if f.m[EN + i * 28] == 2 and f.m[EN + i * 28 + 1] & 1 and EN + i * 28 != f.boss]
    check(len(halos) >= 1, f"Act IV: his Halos come once the hero breaks it ({len(halos)})")
    f.pb.stop(save=False)
    f = Fight(2, 0, easy=True)
    check(f.m[STATE] and f.m[NEED] == 1, f"Easy: one return ({f.m[NEED]})")
    f.pb.stop(save=False)
    f = Fight(2, 0, beaten=17)
    check(not f.m[STATE], "the descent has no Refusal")
    f.pb.stop(save=False)


def hushed():
    """The act turns early in a Collapse's charge: its wind-up stops too."""
    f = Fight(1, 0)
    m, b, left = f.m, f.boss, addr("_sfx_floor_left")
    for _ in range(1500):
        f.tick()
        if m[b + 21] == 1 and not m[DOOM] and 90 < m[b + 18] < 125 and m[left] > 80:
            break
    was = m[left]
    m[b + HP] = m[b + FULL] // 2 - 1
    for n in range(60):
        f.tick()
        if m[STATE] >= C["RF_GATHER"]:
            break
    f.tick()
    check(was > 80 and m[STATE] >= C["RF_GATHER"] and m[left] <= 20,
          f"a Collapse cut short: its warning sound stops ({was} ticks to come, then {m[left]})")
    f.pb.stop(save=False)


def horizon_after():
    """Half health also calls his Event Horizon: it waits for the ring and the
    opening, and then warns for its whole length."""
    f = Fight(2, 0, easy=True)              # Normal gives him health back first
    m, b = f.m, f.boss
    m[b + HP] = m[b + FULL] // 2 - 1
    early = f.rally() is None
    timer = 0
    for _ in range(900):
        f.tick()
        if m[b + 20] & 0x40:
            early |= bool(m[STATE])
            timer = max(timer, m[b + 18])
        elif timer:
            break
    check(not early and timer >= 47, f"after the ring his Event Horizon warns for {timer} ticks")
    f.pb.stop(save=False)


def cut_short():
    """The act turns with a Collapse late in its charge, then in a doom's omen."""
    for doom in (False, True):
        f = Fight(1, 0)
        m, b = f.m, f.boss
        what = "a doom's omen" if doom else "a Collapse 5 ticks from its blast"
        if doom:
            m[FORCE] = 1
        for _ in range(1500):
            f.tick()
            if m[b + 21] == 1 and (m[DOOM] == 1 if doom else not m[DOOM]):
                break
        for _ in range(40):
            f.tick()
        if not doom:
            m[b + 18] = 5
        cells = [0x9800 + y * 32 + x for y in range(17) for x in range(32)] if doom else []
        m[b + HP] = m[b + FULL] // 2 - 1
        f.tick()
        for _ in range(12):
            f.tick()
        blue = [a for a in cells if m[1, a] & 15 == 10 and m[0, a] in (36, 37)]
        check(m[STATE] and not m[DOOM] and not blue, f"{what}: the ring shuts on a clean floor ({len(blue)} blue cells)")
        adds = [i for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 1] & 1 and EN + i * 28 != b]
        check(not adds, f"{what}: he is alone ({len(adds)} others)")
        put16(f.pb, PL + 9, 100)
        put16(f.pb, PL + 11, 104)
        f.rally()
        hp = m[PL + 2] = m[PL + 1]
        for _ in range(C["RF_REEL_TICKS"] - 30):
            m[PL + 15] = 0
            f.pb.tick()
        check(m[PL + 2] == hp, f"{what}: nothing falls on the opening ({hp} -> {m[PL + 2]})")
        f.pb.stop(save=False)


def rush():
    f = Fight(2, 0)
    m, b = f.m, f.boss
    m[addr("_rush_state")] = 1
    m[STATE] = C["RF_WAIT"]
    esc, minion = addr("_rush_esc_state"), EN + 20 * 28
    for _ in range(3):
        for k in range(28):
            m[minion + k] = 0
        m[minion], m[minion + 1], m[minion + 14], m[minion + 17] = 2, 7, 8, HALO
        m[minion + 3], m[minion + 7] = 30, 100
        m[esc], m[esc + 3], m[esc + 7] = 1, 200, 21       # up, a Halo of its own alive
        f.tick()
    check(m[STATE] == C["RF_WAIT"], "Boss Rush: a rally's ward goes first")
    m[minion] = m[minion + 1] = m[esc] = 0
    f.tick()
    f.tick()
    check(m[STATE] == C["RF_GATHER"], "Boss Rush: then the ring")
    f.pb.stop(save=False)


def main():
    shut()
    every_hero()
    never_bats()
    crowded()
    modes()
    hushed()
    horizon_after()
    cut_short()
    rush()
    print(f"[unnamer-refuse] FAIL {len(FAILS)}" if FAILS else
          "[unnamer-refuse] PASS the ring holds, every hero can break it, and nobody is stuck behind it")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
