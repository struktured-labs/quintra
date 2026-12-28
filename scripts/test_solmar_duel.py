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
  * blades that meet push both back and hurt neither; the world stands still for
    DUEL_FREEZE frames with a bright star between them;
  * an act ends with his last hit: the next hero shows over him for
    DUEL_SWAP_TICKS, nobody can be hurt, and he has a full row of hits again;
  * in Act II he swaps between the sword and Corvin's feathers after every
    DUEL_SWAP_II attacks. The wings are spread for DUEL_FAN ticks (Easy
    DUEL_FAN_EASY); a dot shows each feather's way; a hero who stays is hit
    for half a heart, one who takes 21 ticks to react and then walks 14 px aside is
    not;
  * never two warnings at once: no new one while a feather is in the air;
  * a paused adventure is untouched by it: started, lost and won;
  * lost or won, the title comes back.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow --with numpy python scripts/test_solmar_duel.py
"""
import re
import sys
from pathlib import Path

import duel_harness as d
from duel_harness import BOW, CLASH, D, DASH, FALL, HP, IFRAMES, PL, RAISE, REST, SWAP, SWING, WALK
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
    frozen = star = 0
    for _ in range(12):
        pb.tick()
        frozen += st(pb) == CLASH and bool(m[addr("_g_hitstop")])
        star = max(star, sum(m[0xFE02 + i * 4] in (92, 93, 94, 95) and bool(m[0xFE03 + i * 4] & 8) for i in range(40)))
    ok(3 <= frozen <= num("DUEL_FREEZE"), f"blades met: {frozen} frames of freeze")
    ok(star == 16, f"blades met: {star} sprites of the star")
    ok(st(pb) == CLASH, f"no clash: state {st(pb)}")
    ok(m[D["hits"]] == had and m[HP] == hp, "blades met and somebody was hurt")
    ok(abs(m[PL + 9] - m[D["x"]]) >= gap + 8, f"blades met: {gap} px apart, then {abs(m[PL + 9] - m[D['x']])}")
    pb.stop(save=False)


def finish_act(pb):
    m = pb.memory
    for _ in range(400):
        if st(pb) in (SWAP, FALL):
            return
        m[D["hits"]] = 1
        m[IFRAMES] = 200
        shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
        for _ in range(4):
            pb.tick()
            if st(pb) in (SWAP, FALL):
                return


def acts(easy):
    name = "Easy" if easy else "Normal"
    pb = d.enter(0, easy=easy)
    m, live = pb.memory, addr("_kit_live")
    until(pb, WALK, 200)
    ok(m[D["act"]] == 0 and m[D["kit"]] == 0, f"{name}: act {m[D['act']]}, kit {m[D['kit']]}")
    finish_act(pb)
    ok(st(pb) == SWAP and m[D["act"]] == 1, f"{name}: act I ends in state {st(pb)}, act {m[D['act']]}")
    full = num("DUEL_HITS") // (2 if easy else 1)
    hp, long, ghost = m[HP], 0, 0
    while st(pb) == SWAP and long < 300:
        m[IFRAMES] = 0
        if long < num("DUEL_SWAP_TICKS") - 6:
            shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
        pb.tick()
        long += 1
        ghost += sum(8 <= m[0xFE02 + i * 4] < 12 and m[0xFE03 + i * 4] & 15 == 5 for i in range(4, 40)) == 4
    ok(abs(long - num("DUEL_SWAP_TICKS")) <= 2, f"{name}: the swap lasts {long}")
    ok(m[HP] == hp and m[D["hits"]] == full, f"{name}: hurt during the swap: hero {hp - m[HP]}, he has {m[D['hits']]}")
    ok(ghost >= 20, f"{name}: Corvin showed for {ghost} frames")
    ok(m[D["kit"]] == 2, f"{name}: he borrows from {m[D['kit']]}")
    seen, kits, before = [], [], None
    for n in range(9000):
        m[HP], m[IFRAMES] = hp, 200
        d.hero(pb, 40 if n % 700 < 350 else 100, 60)
        pb.tick()
        s = st(pb)
        if s != before and s == RAISE:
            kits.append(m[D["kit"]])
            ok(not m[live], f"{name}: a warning with {m[live]} feathers in the air")
            if kits[-1] == 2 and len(seen) < 2:
                seen.append(feathers(pb, easy, name, walks=bool(seen), hp=hp))
                s = st(pb)
        before = s
        if len(kits) >= 10:
            break
    ok(kits[:3] == [2] * 3 and kits[3:6] == [0] * 3 and kits[6:9] == [2] * 3, f"{name}: Act II's attacks {kits}")
    ok(seen == [1, 0], f"{name}: his feathers cost {seen}")
    finish_act(pb)
    ok(m[D["act"]] == 2, f"{name}: act III did not come: {m[D['act']]}")
    report.append(f"{name}: Act II's attacks {kits}, feathers cost {seen}, swap {long} ticks")
    pb.stop(save=False)


def feathers(pb, easy, name, walks, hp):
    m = pb.memory
    at = [float(m[PL + 9]), float(m[PL + 11])]
    side = 1 if at[1] < 60 else -1
    told, lost, first = 0, 0, at[1]
    for _ in range(260):
        if st(pb) == RAISE:
            told += 1
            wings = sum(m[0xFE02 + i * 4] == 91 for i in range(40))
            dots = sum(m[0xFE02 + i * 4] == 88 for i in range(40))
            if told == 8:
                ok(wings == 2 and dots == 5, f"{name}: {wings} wings, {dots} dots")
        if walks and told > 21 and abs(at[1] - first) < 14:
            at[1] += side * 0.8
        m[HP], m[IFRAMES] = hp, 0
        d.hero(pb, int(at[0]), int(at[1]))
        pb.tick()
        lost = max(lost, hp - m[HP])
        if told and st(pb) != RAISE and not m[addr("_kit_live")]:
            break
    want = num("DUEL_FAN_EASY" if easy else "DUEL_FAN")
    ok(abs(told - want) <= 2, f"{name}: wings spread for {told} ticks, not {want}")
    return lost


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
                for _ in range(3):
                    finish_act(pb)
                    until(pb, WALK, 200)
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
    acts(False)
    acts(True)
    ends()
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[solmar-duel] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
