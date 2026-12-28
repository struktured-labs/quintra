#!/usr/bin/env python3
"""The Solmar duel, his walk and his sword (#1915), on the live cart.

  * DOWN and B on the title, class select, and the hero stands in his arena with
    a last stage's gear; Solmar greets first and nobody can be hurt meanwhile;
  * he keeps inside the walls, and a dash is the heroes' own: 20 px, six frames;
  * the sword is up for DUEL_RAISE ticks (Easy DUEL_RAISE_EASY) before it falls. A
    hero who stays is hit for a heart (Easy half), one who takes 21 ticks to react
    and backs off at the slowest hero's 0.8 px a tick is not, nor is one behind him;
  * a clean hit takes one of his DUEL_HITS, whatever the hero's ATK; past
    DUEL_HIT_CAP between two attacks it clinks;
  * blades that meet push both back and hurt neither;
  * a paused adventure is untouched by it: started, lost and won;
  * lost or won, the title comes back.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow --with numpy python scripts/test_solmar_duel.py
"""
import re
import sys
from pathlib import Path

import duel_harness as d
from duel_harness import BOW, CLASH, D, DASH, FALL, HP, IFRAMES, PL, RAISE, REST, SWING, WALK
from test_boss_identity import addr, put16
from test_title_stage_warp import SCREEN, TITLE

H = (Path(__file__).resolve().parent.parent / "src/game/duel.h").read_text()
EN = addr("_entities")
ATK = PL + 5
fails, report = [], []


def num(name):
    return int(re.search(rf"#define {name} +(\d+)", H)[1])


def ok(cond, what):
    if not cond and what not in fails:
        fails.append(what)


def st(pb):
    return pb.memory[D["state"]]


def until(pb, state, limit, each=None):
    for n in range(limit):
        if st(pb) == state:
            return n
        if each:
            each(pb)
        pb.tick()
    return None


def shoot(pb, x, y):
    """A hero's bullet at (x, y), in the last slot."""
    m, e = pb.memory, EN + 31 * 28
    for i in range(28):
        m[e + i] = 0
    m[e] = 1
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    m[e + 25], m[e + 26], m[e + 16], m[e + 14] = 0x66, 9, 20, 1
    m[e + 1] = 0x13


def sword(easy):
    name = "Easy" if easy else "Normal"
    pb = d.enter(0, easy=easy)
    m = pb.memory
    ok(st(pb) == BOW, f"{name}: no greeting")
    ok(m[D["hits"]] == num("DUEL_HITS") // (2 if easy else 1), f"{name}: {m[D['hits']]} hits")
    hp = m[HP]
    until(pb, WALK, 200)
    ok(m[HP] == hp, f"{name}: hurt during the greeting")
    dashes, last = [], None
    for case in ("stays", "backs off", "behind"):
        for _ in range(3000):                          # to the next raised sword
            was, at = st(pb), (m[D["x"]], m[D["y"]])
            m[IFRAMES] = 200
            m[HP] = hp
            pb.tick()
            x, y = m[D["x"]], m[D["y"]]
            ok(8 <= x <= 136 and 6 <= y <= 112, f"{name}: he is in a wall at {x}, {y}")
            if st(pb) == DASH and was != DASH:
                last = (at, m[D["face"]])
            if last and was == DASH and st(pb) != DASH:
                dashes.append(max(abs(x - last[0][0]), abs(y - last[0][1])))
                last = None
            if st(pb) == RAISE and was != RAISE:
                break
        ok(st(pb) == RAISE, f"{name}: no sword")
        side = {0: (0, -1), 1: (1, 0), 2: (0, 1), 3: (-1, 0)}[m[D["face"]]]
        x, y = m[D["x"]], m[D["y"]]
        reach = 16.0 if case != "behind" else -16.0
        told = lost = 0
        for _ in range(120):
            if st(pb) == REST:
                break
            if st(pb) == RAISE:
                told += 1
                if case == "backs off" and told > 21:
                    reach += 0.8
            m[IFRAMES] = 0
            m[HP] = hp
            d.hero(pb, int(x + side[0] * reach), int(y + side[1] * reach))
            pb.tick()
            lost = max(lost, hp - m[HP])
        want = num("DUEL_RAISE_EASY" if easy else "DUEL_RAISE")
        ok(abs(told - want) <= 2, f"{name}: the sword was up for {told} ticks, not {want}")
        if case == "stays":
            ok(lost == (1 if easy else num("DUEL_HURT")), f"{name}: the sword cost {lost}")
        else:
            ok(lost == 0, f"{name}: a hero who {case} lost {lost}")
    ok(dashes and all(14 <= n <= 21 for n in dashes), f"{name}: his dashes went {dashes}")
    report.append(f"{name}: sword up {told}, dashes {sorted(set(dashes))} px")
    pb.stop(save=False)


def hits():
    pb = d.enter(0)
    m = pb.memory
    for atk in (2, 15):
        for _ in range(2):                             # a fresh exchange: the cap is new
            until(pb, RAISE, 3000, lambda p: p.memory.__setitem__(IFRAMES, 200))
            until(pb, REST, 200, lambda p: p.memory.__setitem__(IFRAMES, 200))
        had = m[D["hits"]]
        for n in range(1, 6):
            m[ATK], m[IFRAMES] = atk, 200
            d.hero(pb, 20, 100)
            shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
            for _ in range(14):
                pb.tick()
                m[IFRAMES] = 200
            want = min(n, num("DUEL_HIT_CAP"))
            if st(pb) in (REST, WALK):
                ok(had - m[D["hits"]] == want, f"ATK {atk}: {n} hits took {had - m[D['hits']]}, not {want}")
    # Blades meet: a blow as his comes down.
    until(pb, RAISE, 3000, lambda p: p.memory.__setitem__(IFRAMES, 200))
    x, y = m[D["x"]], m[D["y"]]
    left = m[D["face"]] == 3
    while st(pb) == RAISE and m[D["t"]] > 5:
        m[IFRAMES] = 0
        d.hero(pb, x + (-20 if left else 20), y)
        pb.tick()
    had, hp = m[D["hits"]], m[HP]
    gap = abs(m[PL + 9] - m[D["x"]])
    shoot(pb, x + 5, y + 6)
    for _ in range(4):
        pb.tick()
    ok(st(pb) == CLASH, f"no clash: state {st(pb)}")
    ok(m[D["hits"]] == had and m[HP] == hp, "blades met and somebody was hurt")
    ok(abs(m[PL + 9] - m[D["x"]]) >= gap + 8, f"blades met: {gap} px apart, then {abs(m[PL + 9] - m[D['x']])}")
    pb.stop(save=False)


def ends():
    from test_solmar_title import suspended
    from test_title_stage_warp import boot
    import test_duel_entry as entry
    ram, real = suspended(), entry.boot
    paused = [ram[i] for i in range(120)]
    entry.boot = lambda *a: boot(ram)
    try:
        for won in (False, True):
            pb = d.enter(1)
            m = pb.memory
            until(pb, WALK, 200)
            if won:
                for _ in range(60):
                    if st(pb) == FALL:
                        break
                    m[D["hits"]] = 1
                    m[IFRAMES] = 200
                    shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
                    for _ in range(14):
                        pb.tick()
                ok(st(pb) == FALL, "he does not fall")
            else:
                m[HP] = 0
            for _ in range(600):
                if m[SCREEN] == TITLE:
                    break
                pb.tick()
            what = "won" if won else "lost"
            ok(m[SCREEN] == TITLE, f"{what}: screen {m[SCREEN]}")
            for _ in range(60):
                pb.tick()
            now = [m[0, 0xA000 + i] for i in range(120)]
            ok(now == paused, f"{what}: the paused adventure changed")
            ok(not m[D["on"]], f"{what}: still a duel on the title")
            pb.stop(save=False)
    finally:
        entry.boot = real


def main():
    sword(False)
    sword(True)
    hits()
    ends()
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[solmar-duel] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
