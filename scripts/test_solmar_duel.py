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
    DUEL_SWAP_II attacks, his magic counted. The wings are spread for DUEL_FAN ticks (Easy
    DUEL_FAN_EASY); a dot shows each feather's way; a hero who stays is hit
    for half a heart, one who takes 21 ticks to react and then walks 14 px aside is
    not;
  * never two warnings at once: no new one while a feather is in the air;
  * Act III borrows from all five in turn. Sauran's charge, Picsean's bubbles,
    Vespine's three stings, his magic and his Convergence each warn for their
    ticks; who stays is hit for their price, who reacts after 21 ticks and walks at
    0.8 px a tick is not;
  * a bubble on its way hurts nobody, whoever stands there; its marks stay up until
    it hangs;
  * a whole duel goes on to its end, with never two warnings at once and at most
    ten sprites on a line;
  * equal hearts: the hero's go down to DUEL_HEARTS as he greets them and come back,
    won or lost; his row has as many an act and shows every hit;
  * a feather costs all five heroes the same heart; their cuts elsewhere are off
    here and back on the title. Only Corvin's own feathers, in Act II, cost Corvin
    half;
  * the arena keeps its colours and walls after any hero's MAX and after the Pack;
    SELECT opens no map;
  * from farther than DUEL_CLASH_NEAR a shot is a shot: blades meet only near;
  * in the last act his sword throws its feathers from afar, dotted outside its reach;
  * six blue motes are his ward, and nothing but a mark is a yellow square;
  * a win leaves the twin spark and the time, by tier, in a save block of its own;
    a cart without it reads as never beaten;
  * as Solmar you meet your twin, who begins with the attack you picked;
  * his ward turns shots for DUEL_WARD_TICKS, and costs magic, which runs out;
  * he answers habits from Act II, never on Easy, never twice in a row, and only
    what he saw 21 ticks before: who goes the same way round each time finds the next
    attack set for that side, who changes sides does not; who stands still gets his
    magic; who swings the moment he is near sees him dash back;
  * a paused adventure is untouched by it: started, lost and won;
  * lost or won, the title comes back.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow --with numpy python scripts/test_solmar_duel.py
"""
import math
import re
import sys
from pathlib import Path

import duel_harness as d
from duel_harness import BOW, CLASH, D, DASH, FALL, HP, IFRAMES, PL, RAISE, REST, SWAP, SWING, WALK, CAST, WARD, GLOW, BURN
from test_boss_identity import addr, put16
from test_title_stage_warp import SCREEN, TITLE

H = (Path(__file__).resolve().parent.parent / "src/game/duel.h").read_text()
EN = addr("_entities")
ATK = PL + 5
fails, report, MARKS = [], [], {}
# His module's private bytes, by the linker's map (tests only).
BUB_T, GLOW_CD, SPELLS, WARDED = (addr(f"_duel_{n}") for n in ("bub_t", "glow_cd", "spells", "warded"))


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
    until(pb, WALK, 200)
    hp = m[PL + 1]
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
    until(pb, RAISE, 3000, lambda p: p.memory.__setitem__(IFRAMES, 200))
    while st(pb) == RAISE and m[D["t"]] > 5:       # the same shot, the hero far away
        m[IFRAMES] = 200
        d.hero(pb, 20 if m[D["x"]] > 72 else 124, m[D["y"]])
        pb.tick()
    had = m[D["hits"]]
    shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
    for _ in range(4):
        m[IFRAMES] = 200
        pb.tick()
    ok(m[D["hits"]] == had - 1 and st(pb) != CLASH, f"a shot from afar: {had - m[D['hits']]} hits, state {st(pb)}")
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
        ghost += sum(103 <= m[0xFE02 + i * 4] < 107 and m[0xFE03 + i * 4] & 15 == 13 for i in range(4, 40)) == 4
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
        if s != before and s in (RAISE, CAST):
            kits.append(m[D["kit"]])
            ok(not m[live], f"{name}: a warning with {m[live]} feathers in the air")
            if s == RAISE and kits[-1] == 2 and len(seen) < 2:
                seen.append(feathers(pb, easy, name, walks=bool(seen), hp=hp))
                s = st(pb)
        before = s
        if len(kits) >= 10:
            break
    ok(kits[:3] == [2] * 3 and kits[3:6] == [0] * 3 and kits[6:9] == [2] * 3, f"{name}: Act II's attacks {kits}")
    ok(seen == [1 if easy else num("DUEL_HURT"), 0], f"{name}: his feathers cost {seen}")
    finish_act(pb)
    ok(m[D["act"]] == 2, f"{name}: act III did not come: {m[D['act']]}")
    report.append(f"{name}: Act II's attacks {kits}, feathers cost {seen}, swap {long} ticks")
    pb.stop(save=False)


def to_act_iii(easy, hero=0):
    pb = d.enter(hero, easy=easy)
    until(pb, WALK, 200)
    for _ in range(2):
        finish_act(pb)
        until(pb, WALK, 200)
    return pb


# kit, its warning, its price, the way out: px, and along the lane's other axis
# ("side") or straight away from the mark ("off")
def one(pb, easy, name, what, begin, state, tell, price, step, keep=False):
    """One attack, stood out and walked out of: what each cost, ticks told."""
    m, hp, costs, told = pb.memory, 10, [], 0
    for walks in (False, True):
        for _ in range(600):                       # nothing of another attack
            if st(pb) == WALK and not busy(pb):
                break
            m[IFRAMES] = 200
            pb.tick()
        begin(pb)
        for n in range(1500):
            begin(pb)
            m[IFRAMES] = 200
            m[HP] = hp
            pb.tick()
            if st(pb) == state:
                break
        ok(st(pb) == state, f"{name}, {what}: it never came")
        at = [float(m[PL + 9]), float(m[PL + 11])]
        first, told, lost, since, left = list(at), 0, 0, 0, False
        for n in range(700):
            s = st(pb)
            if s == state:
                told += 1
                since += 1
                MARKS[what] = m[D["marks"]]
            elif keep:                             # still walking as it drifts in
                since += 1
            else:
                since = 0
                first = list(at)
            if walks and since > 21:
                dx, dy = step(pb, at, first)
                at[0] = min(max(at[0] + dx * .8, 8), 136)
                at[1] = min(max(at[1] + dy * .8, 4), 112)
            m[HP], m[IFRAMES] = hp, 0
            d.hero(pb, int(at[0]), int(at[1]))
            pb.tick()
            lost = max(lost, hp - m[HP])
            left = left or (told and st(pb) not in (state, SWING))
            if left and (st(pb) in (REST, WALK) and not busy(pb) or st(pb) in (RAISE, CAST, SWAP)):
                break
        costs.append(lost)
    ok(costs == [1 if easy else price, 0], f"{name}, {what}: cost {costs}, want {[1 if easy else price, 0]}")
    report.append(f"{name}, {what}: warned {told}, cost {costs}")
    return told


def busy(pb):
    return pb.memory[addr("_kit_live")] or any(pb.memory[BUB_T + i] for i in range(3))


def act_iii(easy):
    name = "Easy" if easy else "Normal"
    pb = to_act_iii(easy)
    m = pb.memory
    ok(m[D["act"]] == 2 and m[D["kit"]] == 1, f"{name}: Act III begins with act {m[D['act']]}, kit {m[D['kit']]}")

    def kit(k):
        def begin(pb):
            pb.memory[D["kit"]] = k
            pb.memory[D["mp"]] = 0
            put16(pb, GLOW_CD, 900)
            if st(pb) == WALK:
                pb.memory[D["hits"]] = num("DUEL_HITS") // (2 if easy else 1)
        return begin

    def side(pb, at, first):                       # off his row or column
        n = m[D["face"]] in (0, 2)
        gone = abs(at[0] - first[0]) + abs(at[1] - first[1])
        if gone >= 15:
            return 0, 0
        return ((1 if first[0] < 72 else -1), 0) if n else (0, (1 if first[1] < 60 else -1))

    def away(pb, at, first):                       # out of the marked square
        if abs(at[0] - first[0]) + abs(at[1] - first[1]) >= 17:
            return 0, 0
        return (1 if first[0] < 72 else -1), 0

    e = "_EASY" if easy else ""
    t = one(pb, easy, name, "charge", kit(1), RAISE, num("DUEL_CHARGE" + e), num("DUEL_HURT"), side)
    ok(abs(t - num("DUEL_CHARGE" + e)) <= 2, f"{name}: he crouched for {t}")
    t = one(pb, easy, name, "stings", kit(4), RAISE, num("DUEL_STING" + e), num("DUEL_HURT"), away)
    ok(abs(t - 3 * num("DUEL_STING" + e)) <= 6, f"{name}: three stings warned {t} in all")

    t = one(pb, easy, name, "bubbles", kit(3), RAISE, num("DUEL_BUBBLE" + e), num("DUEL_HURT"), away, keep=True)
    ok(MARKS["bubbles"] == num("DUEL_BUBBLES"), f"{name}: {MARKS['bubbles']} bubbles marked")
    ok(abs(t - num("DUEL_BUBBLE" + e)) <= 2, f"{name}: his cheeks were full for {t}")

    for _ in range(600):                           # the last ones have to go first
        if not busy(pb):
            break
        m[IFRAMES] = 200
        pb.tick()
    for _ in range(1500):                          # stand on a bubble all its way
        if st(pb) != RAISE:
            kit(3)(pb)
        m[IFRAMES] = 200
        d.hero(pb, 24, 90)
        pb.tick()
        if any(m[BUB_T + i] for i in range(3)):
            break
    m[HP] = 10
    bx, by, way = addr("_duel_bub_x"), addr("_duel_bub_y"), 0
    while m[BUB_T] > 104 and way < 90:
        ok(m[D["marks"]] == 3, f"{name}: the bubbles' marks went out on the way")
        d.hero(pb, m[bx] - 8, m[by] - 12)
        m[IFRAMES] = 0
        pb.tick()
        way += 1
    ok(m[HP] == 10 and way > 30, f"{name}: a bubble hurt on its way ({10 - m[HP]}, {way})")

    def cast(pb):
        kit(0)(pb)
        pb.memory[D["mp"]] = 6
        pb.memory[SPELLS] = 9
        pb.memory[WARDED] = 1
    t = one(pb, easy, name, "magic", cast, CAST, num("DUEL_CAST" + e), num("DUEL_HURT"), away)
    ok(abs(t - num("DUEL_CAST" + e)) <= 2, f"{name}: his magic warned {t}")

    def glow(pb):
        kit(0)(pb)
        put16(pb, GLOW_CD, 0 if st(pb) == WALK else 900)

    def gap(pb, at, first):                        # between two lanes, where he stands
        return 0, 0
    # Between two lanes nothing comes; on one it costs his Convergence's price.
    for on_lane in (True, False):
        for _ in range(900):
            m[IFRAMES] = 200
            m[HP] = 10
            glow(pb)
            pb.tick()
            if st(pb) == GLOW:
                break
        ok(st(pb) == GLOW, f"{name}: no Convergence")
        lane = (m[D["gap"]] + 2) % 8 if on_lane else m[D["gap"]]
        x, y = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))[lane]
        r = 40 if x and y else 50
        told = lost = 0
        for _ in range(400):
            told += st(pb) == GLOW and m[D["t"]] > 0
            m[HP], m[IFRAMES] = 10, 0
            d.hero(pb, 72 + x * r, 60 - 4 + y * r)
            pb.tick()
            lost = max(lost, 10 - m[HP])
            if st(pb) == REST and not m[addr("_kit_live")]:
                break
        # Frames: a pass that runs long shows a tick for two of them.
        ok(0 <= told - num("DUEL_GLOW" + e) + 2 <= 10, f"{name}: the lanes showed for {told}")
        want = (1 if easy else num("DUEL_HURT")) if on_lane else 0
        ok(lost == want, f"{name}: his Convergence cost {lost} {'on a lane' if on_lane else 'in the gap'}, want {want}")
    report.append(f"{name}: his Convergence warned {told}")
    pb.stop(save=False)


def never_stops():
    """A whole duel, two clean hits in each of his rests: he goes on to the end,
    with never two warnings at once and never more than ten sprites on a line."""
    for easy in (False, True):
        pb = d.enter(1, easy=easy)
        m, n, quiet, doubled, line, seen = pb.memory, 0, 0, 0, 0, set()
        while st(pb) != FALL and n < 30000 and quiet < 900:
            s = st(pb)
            m[IFRAMES] = 200
            x = 30 + (n // 5) % 90 if (n // 450) & 1 else 120 - (n // 5) % 90
            d.hero(pb, x, 100 if (n // 900) & 1 else 24)
            if s == REST and m[D["t"]] in (17, 3):
                shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
            pb.tick()
            n += 1
            s = st(pb)
            quiet = quiet + 1 if s == WALK else 0
            ok(s != SWAP or not any(m[BUB_T + i] for i in range(3)), "he swaps while his bubbles hang")
            if s in (RAISE, CAST, GLOW) and m[D["t"]]:      # at 0 it is over: they fly
                seen.add((m[D["act"]] + 1, "magic" if s == CAST else "convergence" if s == GLOW else m[D["kit"]]))
                alive = any(m[EN + i * 28] == 1 and m[EN + i * 28 + 1] & 1 and m[EN + i * 28 + 23] == 0xD1 for i in range(32))
                doubled += alive or any(m[BUB_T + i] for i in range(3))
                # Marks on the floor are this attack's own, not left from the last.
                doubled += s != CAST and m[D["marks"]] and not (s == RAISE and m[D["kit"]] in (3, 4))
            rows = [0] * 160
            for i in range(40):
                y = m[0xFE00 + i * 4]
                for q in range(max(0, y - 16), min(160, y - 8)) if 0 < y < 160 else ():
                    rows[q] += 1
            line = max(line, max(rows))
        name = "Easy" if easy else "Normal"
        ok(st(pb) == FALL, f"{name}: he stopped: state {st(pb)} in act {m[D['act']] + 1} after {n} frames")
        ok(not doubled, f"{name}: {doubled} frames with two warnings")
        ok(line <= 10, f"{name}: {line} sprites on a line")
        report.append(f"{name}: a whole duel in {n / 60:.0f} s, at most {line} sprites on a line, saw {sorted(map(str, seen))}")
        pb.stop(save=False)


def ward():
    pb = d.enter(0)
    m = pb.memory
    until(pb, WALK, 200)
    m[D["hits"]] = 10
    n = until(pb, WARD, 1500, lambda p: p.memory.__setitem__(IFRAMES, 200))
    ok(n is not None, "no ward at half an act")
    ok(m[D["mp"]] == num("DUEL_MP") - 2, f"his ward left him {m[D['mp']]} magic")
    until(pb, WALK, 60)
    had, stood, motes, squares = m[D["hits"]], 0, 0, 0
    while m[D["ward"]]:
        if st(pb) == WALK:
            motes = max(motes, sum(m[0xFE02 + i * 4] == 102 for i in range(40)))
            squares += sum(m[0xFE02 + i * 4] == 88 and 0 < m[0xFE00 + i * 4] < 160 for i in range(40))
        m[IFRAMES] = 200
        if m[D["ward"]] > 6:
            shoot(pb, m[D["x"]] + 5, m[D["y"]] + 6)
        pb.tick()
        stood += 1
        if stood > 300:
            break
    ok(m[D["hits"]] == had, f"shots went through his ward: {had - m[D['hits']]}")
    ok(abs(stood - num("DUEL_WARD_TICKS")) <= 2, f"his ward stood {stood}")
    ok(motes == 6 and not squares, f"his ward: {motes} motes, {squares} yellow squares")
    pb.stop(save=False)


def feathers(pb, easy, name, walks, hp):
    m = pb.memory
    at = [float(m[PL + 9]), float(m[PL + 11])]
    told, lost, to = 0, 0, None
    for _ in range(260):
        if st(pb) == RAISE:
            told += 1
            seen = [m[0xFE02 + i * 4] for i in range(40) if 0 < m[0xFE00 + i * 4] < 160]
            wings, dots = seen.count(91), seen.count(88)
            if told == 8:
                ok(wings == 2 and dots == 5, f"{name}: {wings} wings, {dots} dots")
            if told == 8 and dots == 5:
                # The dots show the feathers' ways: into the nearest gap.
                cx, cy = m[D["x"]] + 8, m[D["y"]] + 8
                ways = sorted(math.atan2(m[0xFE00 + i * 4] - 12 - cy, m[0xFE01 + i * 4] - 4 - cx)
                              for i in range(40) if m[0xFE02 + i * 4] == 88 and 0 < m[0xFE00 + i * 4] < 160)
                if ways[-1] - ways[0] > math.pi:
                    ways = sorted(w + (2 * math.pi if w < 0 else 0) for w in ways)
                dx, dy = at[0] + 8 - cx, at[1] + 12 - cy
                me, far = math.atan2(dy, dx), math.hypot(dx, dy)
                turn = min((((a + b) / 2 - me + math.pi) % (2 * math.pi) - math.pi for a, b in zip(ways, ways[1:])), key=abs)
                to = (cx - 8 + far * math.cos(me + turn), cy - 12 + far * math.sin(me + turn))
        if walks and told > 21 and to:
            for k in (0, 1):
                at[k] += max(-0.8, min(0.8, to[k] - at[k]))
        m[HP], m[IFRAMES] = hp, 0
        d.hero(pb, int(at[0]), int(at[1]))
        pb.tick()
        lost = max(lost, hp - m[HP])
        if told and st(pb) != RAISE and not m[addr("_kit_live")]:
            break
    want = num("DUEL_FAN_EASY" if easy else "DUEL_FAN")
    ok(abs(told - want) <= 2, f"{name}: wings spread for {told} ticks, not {want}")
    return lost


def habit_run(easy, way, exchanges=9):
    """Act II: once each attack is out the hero goes `way(n)` round him (1
    clockwise, -1 not). The lead of each attack, and the answers he counted."""
    pb = d.enter(0, easy=easy)
    m = pb.memory
    until(pb, WALK, 200)
    finish_act(pb)
    until(pb, WALK, 200)
    # The hero is where he last put him: 40 px to his right, then up or down.
    leads, prev, side, home = [], WALK, 0, None
    for _ in range(9000):
        m[IFRAMES] = 200
        m[PL + 2] = m[PL + 1]
        m[addr("_duel_still")] = 0             # one habit at a time
        s = st(pb)
        if s in (RAISE, CAST) and prev not in (RAISE, CAST):
            leads.append((m[addr("_duel_lead")] + 128) % 256 - 128)
            home = (m[PL + 9], m[PL + 11])
            ox, oy = home[0] - m[D["x"]], home[1] - m[D["y"]]
            side = way(len(leads))
            if len(leads) == exchanges:
                break
        if s == REST and prev != REST and home:
            # A quarter round him, from where the attack found them.
            step = (0, 16 * side if ox > 0 else -16 * side) if abs(ox) >= abs(oy) else (-16 * side if oy > 0 else 16 * side, 0)
            d.hero(pb, home[0] + step[0], home[1] + step[1])
        prev = s
        pb.tick()
    n = m[addr("_duel_answers")]
    pb.stop(save=False)
    return leads, n


def habits():
    for way, name, want in ((lambda n: 1, "clockwise", 1), (lambda n: -1, "the other way", -1)):
        leads, _ = habit_run(False, way)
        ok(set(leads) <= {0, want} and leads.count(want) >= 2, f"always {name}: he led {leads}")
        ok(not any(a and b for a, b in zip(leads, leads[1:])), f"always {name}: two answers running {leads}")
    leads, _ = habit_run(False, lambda n: 1 if n & 1 else -1)
    ok(not any(leads), f"now one side, now the other: he led {leads}")
    leads, n = habit_run(True, lambda n: 1)
    ok(not any(leads) and not n, f"Easy: he led {leads}, {n} answers")
    report.append("habits: he leads who always goes one way round, not who changes, nor on Easy")
    # Standing still, and swinging as soon as he is near.
    for what in ("still", "rush"):
        pb = d.enter(0)
        m = pb.memory
        until(pb, WALK, 200)
        finish_act(pb)
        until(pb, WALK, 200)
        seen = None
        for _ in range(2400):
            m[IFRAMES] = 200
            m[PL + 2] = m[PL + 1]
            m[D["hits"]] = 24
            if what == "still":
                d.hero(pb, 24, 90)
            else:
                d.hero(pb, min(m[D["x"]] + 22, 136), m[D["y"]] + (m[0xFF04] & 8))
                shoot(pb, 8, 24)
            before, x = m[addr("_duel_answers")], m[D["x"]]
            pb.tick()
            if m[addr("_duel_answers")] != before and not m[addr("_duel_lead")]:
                seen = (st(pb), x)
                break
        want = CAST if what == "still" else DASH
        ok(seen and seen[0] == want, f"habit '{what}': he answered with {seen}")
        pb.stop(save=False)


def hearts():
    """Equal hearts: the hero's go to DUEL_HEARTS as he greets them and come back
    when it is over; his row has as many an act, and shows every hit."""
    five = num("DUEL_HEARTS")
    for easy in (False, True):
        name = "Easy" if easy else "Normal"
        pb = d.enter(1, easy=easy)
        m, full = pb.memory, num("DUEL_HITS") // (2 if easy else 1)
        own = (m[PL + 1], m[HP])
        ok(own[0] > 2 * five, f"{name}: he came with {own}, nothing to lend out")
        steps = []
        while st(pb) == BOW:
            if m[PL + 1] not in steps:
                steps.append(m[PL + 1])
            pb.tick()
        ok(steps == list(range(own[0], 2 * five - 1, -2)), f"{name}: his hearts went {steps}")
        ok((m[PL + 1], m[HP]) == (2 * five, 2 * five), f"{name}: he fights with {m[HP]} of {m[PL + 1]}")
        each = full // five
        for hits in (full, full - 1, full - 2, 5, 1):
            m[D["hits"]] = hits
            for _ in range(3):
                m[IFRAMES] = 200
                pb.tick()
            row = [m[0, 0x9800 + 18 - five + k] - 22 for k in range(five + 1)]
            want = [0] + [1 + min(max(hits - k * each, 0), each) * 6 // each for k in range(five)]
            ok(row == want, f"{name}: {hits} hits show as {row}, want {want}")
        for _ in range(3):
            finish_act(pb)
            until(pb, WALK, 200) if st(pb) == SWAP else None
        ok(st(pb) == FALL, f"{name}: no end, state {st(pb)}")
        for _ in range(60):
            pb.tick()
        ok((m[PL + 1], m[HP]) == own, f"{name}: his own hearts {own}, after the win {(m[PL + 1], m[HP])}")
        pb.stop(save=False)
    pb = d.enter(1)
    m = pb.memory
    own = m[PL + 1]
    until(pb, WALK, 300)
    m[HP] = 0
    for _ in range(600):
        pb.tick()
        if m[SCREEN] == TITLE:
            break
    ok(m[SCREEN] == TITLE and m[PL + 1] == own, f"lost: screen {m[SCREEN]}, hearts {m[PL + 1]}, not {own}")
    pb.stop(save=False)


def prices():
    """A feather costs every hero the same heart, whatever cuts they have
    elsewhere; and those are back on the title, also after the four buttons."""
    carry, costs = addr("_colossus_soak_carry"), []
    for hero in range(5):
        pb = to_act_iii(False, hero)
        m = pb.memory
        for _ in range(3000):
            m[IFRAMES], m[HP], m[D["kit"]], m[D["mp"]] = 200, 10, 0, 0
            put16(pb, GLOW_CD, 900)
            if st(pb) == WALK:
                d.hero(pb, min(m[D["x"]] + 60, 136) if m[D["x"]] < 72 else m[D["x"]] - 60, m[D["y"]] - 4)
            pb.tick()
            if m[addr("_kit_live")]:
                break
        x, y, lost = m[PL + 9], m[PL + 11], 0
        for _ in range(120):
            m[IFRAMES], m[HP] = 0, 10
            d.hero(pb, x, y)
            pb.tick()
            lost = max(lost, 10 - m[HP])
            if lost:
                break
        costs.append(lost)
        if hero == 4:
            for k in ("start", "select", "a", "b"):
                pb.button_press(k)
            for _ in range(20):
                pb.tick()
            for k in ("start", "select", "a", "b"):
                pb.button_release(k)
            for _ in range(400):
                pb.tick()
                if m[SCREEN] == TITLE:
                    break
            for _ in range(30):
                pb.tick()
            ok(m[SCREEN] == TITLE and not m[carry], f"the four buttons: screen {m[SCREEN]}, cuts {m[carry]:#x}")
        pb.stop(save=False)
    ok(costs == [num("DUEL_HURT")] * 5, f"in Act III a feather costs the five heroes {costs}")
    # In Act II Corvin's own feathers cost Corvin half; Vespine pays in full.
    own = []
    for hero in (2, 4):
        pb = d.enter(hero)
        m = pb.memory
        until(pb, WALK, 300)
        finish_act(pb)
        until(pb, WALK, 300)
        lost = 0
        for _ in range(4000):
            if m[D["kit"]] != 2 and st(pb) == WALK:
                m[D["kit"]] = 2
            m[D["mp"]] = 0
            flying = m[addr("_kit_live")]
            m[IFRAMES], m[HP] = 0 if flying else 200, 10
            pb.tick()
            lost = max(lost, 10 - m[HP])
            if lost:
                break
        own.append(lost)
        pb.stop(save=False)
    ok(own == [num("DUEL_HURT") // 2, num("DUEL_HURT")], f"in Act II a feather costs Corvin and Vespine {own}")


def looks():
    """The arena keeps its own colours and walls: after each hero's MAX, after the
    Pack; and SELECT opens no map."""
    shadow = addr("_palette_bg_shadow")
    for hero in range(5):
        pb = d.enter(hero)
        m = pb.memory
        until(pb, WALK, 300)

        def look():
            cells = {m[0, 0x9800 + y * 32] for y in range(17)}      # the wall's
            art = [m[0, (0x9000 + t * 16 if t < 128 else 0x8000 + t * 16) + i] for t in sorted(cells) for i in range(16)]
            return list(m[shadow:shadow + 40]), sorted(cells), art

        def calm(n):
            for _ in range(n):
                m[IFRAMES], m[HP] = 200, 10
                pb.tick()
        calm(10)
        was = look()
        m[PL + 42], m[PL + 49] = 90, 4             # a full Will at its top level
        pb.button_press("right")
        pb.button_press("a")
        used = False
        for _ in range(60):
            calm(1)
            used = used or m[PL + 42] == 0
        pb.button_release("a")
        pb.button_release("right")
        calm(500)
        now = look()
        ok(used, f"hero {hero}: no MAX came")
        ok(now[0] == was[0], f"hero {hero}: colours changed after the MAX: slots {[i // 8 for i in range(40) if was[0][i] != now[0][i]]}")
        if not hero:
            pb.button("select")
            calm(30)
            ok(m[SCREEN] == d.ROOM, f"SELECT opened screen {m[SCREEN]}")
            pb.button("start")
            for _ in range(60):
                pb.tick()
            ok(m[SCREEN] != d.ROOM, "START opened no Pack")
            pb.button("start")
            for _ in range(90):
                pb.tick()
            ok(m[SCREEN] == d.ROOM, f"the Pack did not close: {m[SCREEN]}")
            calm(5)
            ok(look() == was, "the arena looks different after the Pack")
        pb.stop(save=False)


def thrown():
    """Act III: his sword throws its feathers from afar. Their dots stand outside its reach;
    who stays pays a heart, who walks at 0.8 px a tick after 21 ticks, out of the
    reach and into the nearest gap, nothing."""
    costs = []
    for walks in (False, True):
        pb = to_act_iii(False)
        m, to, told, lost = pb.memory, None, 0, 0
        for _ in range(3000):
            m[IFRAMES] = 200
            m[D["kit"]], m[D["mp"]] = 0, 0
            put16(pb, GLOW_CD, 900)
            if st(pb) == WALK:
                d.hero(pb, 72, 60)
            pb.tick()
            if st(pb) == RAISE:
                break
        at = [float(m[PL + 9]), float(m[PL + 11])]
        cx, cy = m[D["x"]] + 8, m[D["y"]] + 8
        for _ in range(200):
            told += st(pb) == RAISE
            if told == 8:
                far = [(m[0xFE01 + i * 4] - 4 - cx, m[0xFE00 + i * 4] - 12 - cy) for i in range(40)
                       if m[0xFE02 + i * 4] == 88 and 0 < m[0xFE00 + i * 4] < 160]
                ways = sorted(math.atan2(y, x) for x, y in far if math.hypot(x, y) > 33)
                # One or two may be off the floor, past the wall.
                ok(num("DUEL_FEATHERS_III") - 2 <= len(ways) <= num("DUEL_FEATHERS_III"), f"his sword's feathers: {len(ways)} dots of {len(far)}")
                if ways and ways[-1] - ways[0] > math.pi:
                    ways = sorted(w + (2 * math.pi if w < 0 else 0) for w in ways)
                me = math.atan2(at[1] + 12 - cy, at[0] + 8 - cx)
                turn = min((((a + b) / 2 - me + math.pi) % (2 * math.pi) - math.pi for a, b in zip(ways, ways[1:])), key=abs)
                to = (cx - 8 + 42 * math.cos(me + turn), cy - 12 + 42 * math.sin(me + turn))
            if walks and told > 21 and to:
                for k in (0, 1):
                    at[k] += max(-0.8, min(0.8, to[k] - at[k]))
            m[HP], m[IFRAMES] = 10, 0
            d.hero(pb, int(at[0]), int(at[1]))
            pb.tick()
            lost = max(lost, 10 - m[HP])
            if told and st(pb) not in (RAISE, SWING) and not m[addr("_kit_live")]:
                break
        costs.append(lost)
        pb.stop(save=False)
    ok(costs == [num("DUEL_HURT"), 0], f"his sword's feathers cost {costs}")
    report.append(f"Act III: the sword's feathers cost {costs}")


def twin():
    for k in (1, 3):
        pb = d.enter(0, solmar=True, attack=k)
        m = pb.memory
        ok(m[PL] == k, f"Solmar carries {m[PL]}'s attack, not {k}'s")
        ok(m[D["kit"]] == k, f"his twin begins with {m[D['kit']]}, you picked {k}")
        until(pb, WALK, 200)
        finish_act(pb)
        until(pb, WALK, 200)
        ok(m[D["kit"]] == 2, f"his twin's Act II begins with {m[D['kit']]}")
        pb.stop(save=False)


def pages():
    """The twin spark and the time, only once he is beaten."""
    from test_duel_entry import title
    from test_title_stage_warp import ticks
    say = "DUEL 2M13S"
    for tier, secs in ((0, 0), (1, 133), (2, 133)):
        pb = title()
        b = [68, 1, tier] + [secs if tier == 2 else 255, 0 if tier == 2 else 255] + [secs if tier == 1 else 255, 0 if tier == 1 else 255]
        if tier:
            for i, v in enumerate(b + [sum(b) & 255]):
                pb.memory[1, 0xA000 + 28 + i] = v
        pb.button("select")
        ticks(pb, 90)
        row = pb.memory[0x9800 + 6 * 32 + 4:0x9800 + 6 * 32 + 14]
        want = [0 if c == " " else ord(c) - 47 if c.isdigit() else ord(c) - 54 for c in say]
        got = [a for a, w in zip(row, want) if w]
        ok((got == [w for w in want if w]) == bool(tier), f"Records, tier {tier}: {list(row)}")
        pb.button("b")
        ticks(pb, 90)
        pb.button("start")
        ticks(pb, 120)
        at = 0x9800 + 2 * 32 + 8
        spark = pb.memory[0, at] == 120 and bool(pb.memory[1, at] & 8)
        ok(spark == bool(tier), f"class select, tier {tier}: spark {spark}")
        ok(not tier or pb.memory[1, at] & 7 == (1 if tier == 2 else 3), f"tier {tier}: its colour {pb.memory[1, at] & 7}")
        pb.stop(save=False)


def block(pb):
    return [pb.memory[1, 0xA000 + i] for i in range(28, 36)]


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
            b = block(pb)
            if won:
                ok(b[0] == 68 and b[2] == 2 and b[7] == sum(b[:7]) & 255, f"the win's block: {b}")
                ok(0 < b[3] + b[4] * 256 < 600 and b[5] == b[6] == 255, f"its time: {b}")
            else:
                ok(b[0] != 68, f"a lost duel wrote {b}")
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
    act_iii(False)
    act_iii(True)
    ward()
    habits()
    hearts()
    prices()
    looks()
    thrown()
    twin()
    pages()
    never_stops()
    ends()
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[solmar-duel] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
