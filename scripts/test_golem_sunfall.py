#!/usr/bin/env python3
"""The Sun Golem's Sunfall can be walked out of, and nobody melts him (#1908).

Sunfall strikes a square around the spot where the hero stood, at half and at a
quarter of his health. It warned for 48 and 36 ticks, and was 72 px wide. The
second one, late in Act IV, often finds the hero in the strip between the side
wall and his body: about 50 px. No step to a side led out of it, and it was the
last blow of a third of the lost fights.

Live ROM, Normal and Easy, both Sunfalls, the hero at three spots of the strip:
  * it warns for SG_SUNFALL_TELL ticks and its marks are drawn;
  * a hero who stays is hit (control);
  * a hero who takes 21 ticks to react and walks at the slowest hero's 0.8 px a
    tick, sideways only and never onto his body, is out of it in time.

And his shut heart takes SG_SHARE / 24 of a hit, by hero, SG_SHARE_EASY / 24 on
Easy, the remainder carried: a fight no hero ends much sooner than another.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_golem_sunfall.py
"""
import re

from test_boss_identity import PL, addr, enter_boss, put16
from test_sun_golem import ENT_PROJECTILE, PLAYER_HP, ROOT, SG, SOAK_CARRY, box_x, calm, hit_core, run, to_act

SUN_H = (ROOT / "src/game/sun_golem.h").read_text()
EN = addr("_entities")
IFRAMES, CLASS = PL + 15, PL
SPR_AURA = 127                 # the marks
REACT, PACE = 21, 0.8
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
WALL = 8                       # the hero's least x


def num(name):
    m = re.search(rf"#define {name} +(\d+)", SUN_H)
    return int(m[1]) if m else 0


def alone(pb):
    """Whatever hurts is Sunfall: no shot, fist or idol, and i-frames off."""
    calm(pb)
    pb.memory[IFRAMES] = 0
    pb.memory[SOAK_CARRY] = 0xFF               # the next hit lands, however small
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == ENT_PROJECTILE and not pb.memory[e + 1] & 0x10:
            pb.memory[e + 1] = 0


def sunfall(easy, second, x, walk):
    """One Sunfall with the hero's left edge at x: (ticks of warning, marks
    drawn, health lost, how far off its centre the hero ended)."""
    pb, boss = enter_boss(6, keep_open=True, easy=easy)
    m = pb.memory
    run(pb, 20, calm)
    # Normal refills him at each act, so half and a quarter come within Acts III
    # and IV; on Easy they are where those begin.
    for act in range(1, 2 + second + (not easy)):
        to_act(pb, boss, act)
    # ai_data[3]: 0x80 the first is spent, 0x20 the second, 0x40 one is charging.
    m[boss + 20] = m[boss + 20] & ~0xE0 | (0x80 if second else 0)
    m[boss + 14] = m[boss + 23] * 3 // 4
    y = 40
    room = box_x(pb) * 8 - 16                      # the last x clear of his body
    side = -1 if x - WALL >= room - x else 1
    for _ in range(40):
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
        alone(pb)
        pb.tick()
    m[boss + 14] = m[boss + 23] // (4 if second else 2) - 1
    m[PLAYER_HP] = 12
    warned = marks = lost = tell = 0
    at = float(x)
    for _ in range(400):
        charging = bool(m[boss + 20] & 0x40)
        if warned and not charging:
            break
        if walk and warned > REACT:
            at = min(max(at + side * PACE, WALL), room)
        put16(pb, PL + 9, int(at))
        put16(pb, PL + 11, y)
        alone(pb)
        pb.tick()
        lost = max(lost, 12 - m[PLAYER_HP])
        if charging and not warned:
            tell = m[boss + 18]                    # ai_data[1]: ticks to the strike
        warned += charging
        marks = max(marks, sum(m[EN + i * 28] == 4 and m[EN + i * 28 + 12] == SPR_AURA
                               for i in range(32)))
    for _ in range(3):
        lost = max(lost, 12 - m[PLAYER_HP])
        pb.tick()
    pb.stop(save=False)
    return tell, marks, lost, abs(int(at) - x), room


def shares(report, fails):
    table = [int(n) for n in re.search(r"#define SG_SHARE \{([^}]*)\}", SUN_H)[1].split(",")]
    for easy in (False, True):
        for k, hero in enumerate(HEROES):
            pb, boss = enter_boss(6, keep_open=True, easy=easy, hero=k)
            run(pb, 20, calm)
            assert pb.memory[CLASS] == k, f"{hero}: class {pb.memory[CLASS]}"
            taken = []
            for held in (200, 0):                  # the heart held open, then shut
                took = 0
                for _ in range(14):
                    pb.memory[SG["open"]] = held
                    pb.memory[boss + 14] = pb.memory[boss + 23]    # no act change
                    took += hit_core(pb, boss, 12)
                    for _ in range(30):            # his guard refuses a volley
                        pb.memory[SG["open"]] = held
                        run(pb, 1, calm)
                taken.append(took)
            full, dealt = taken[0] / 2, taken[1]   # open, it takes a hit double
            pb.stop(save=False)
            share = num("SG_SHARE_EASY") if easy else table[k]
            want = full * share / 24
            name = f"{'Easy' if easy else 'Normal'} {hero}"
            if full < 30 or abs(dealt - want) > 1 + want / 10:   # a hit can be critical
                fails.append(f"{name}: hits of {full:.0f} took {dealt}, want {want:.1f}")
            report.append(f"{name}: hits of {full:.0f} took {dealt} ({share}/24)")


def main():
    report, fails = [], []
    tell = num("SG_SUNFALL_TELL")
    for easy in (False, True):
        for second in (False, True):
            name = f"{'Easy' if easy else 'Normal'}, Sunfall {1 + second}"
            for x in (14, 32, 48):
                warned, marks, lost, _, room = sunfall(easy, second, x, False)
                if not tell - 2 <= warned <= tell:
                    fails.append(f"{name}: {warned} ticks of warning, want {tell}")
                if not marks:
                    fails.append(f"{name}: no mark drawn")
                if not lost:
                    fails.append(f"CONTROL {name}: a hero who stayed at x {x} was spared")
                _, _, lost, moved, room = sunfall(easy, second, x, True)
                if lost:
                    fails.append(f"{name}: hit for {lost} after walking {moved} px from x {x} "
                                 f"(strip {WALL} to {room})")
            report.append(f"{name}: {warned} ticks, walked out of from x 14, 32 and 48")
    shares(report, fails)
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[golem-sunfall] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
