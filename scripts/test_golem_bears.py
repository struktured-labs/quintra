#!/usr/bin/env python3
"""The Sun Golem's bears (#1908, golem_bears.c).

In Acts II and III his third fist drops to the floor, curls up and unrolls as a
bear. Live ROM, Normal and Easy:

  * none in Act I, one at a time in Acts II and III, none in Act IV;
  * it comes away from the hero; a ring of its own size shows for BEAR_MARK_TICKS
    where it will land; and the drop and the
    curled second after it harm nobody;
  * it rears up for BEAR_TELL ticks (Easy BEAR_TELL_EASY) before it lunges; a
    hero who stays is hit (Easy: half a heart), one who takes 21 ticks to react
    and then walks off its row at the slowest hero's pace is not;
  * BEAR_HITS hero shots (Easy half) send it home, a ball takes none;
  * it never walks into a pillar, and one between it and the hero does not hold
    it: it goes past by the nearer end (#1974);
  * while one is out: no sweep, no Solar Grid; at most two of his fists and
    bears together are at the hero;
  * the balance pilot reads its lane: whatever spot a lunge hits is in the box
    it is told of, for the whole of the warning;
  * it obeys his call: a Solar Judgment and the giant fist still come, with a
    bear out when they fall due; it leaves by itself after BEAR_LIFE.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_golem_bears.py
"""
import re
import sys

from quintra_pyboy_env import QuintraPyBoyEnv as PILOT_ENV
from test_boss_identity import PL, addr, enter_boss, put16
from test_sun_golem import PLAYER_HP, ROOT, SCRATCH, SG, SS, SUN, hold, run, to_act

H = (ROOT / "src/game/golem_bears.h").read_text() + (ROOT / "src/game/golem_fuse.h").read_text()
EN, IFRAMES = addr("_entities"), PL + 15
DROP, CURL, WALK, REAR, LUNGE, REST = 8, 9, 10, 11, 12, 13
SWEEP, RETURN = 5, 4
FULL = 12
fails, report = [], []
PILOT = PILOT_ENV.__new__(PILOT_ENV)


def num(name):
    m = re.search(rf"#define {name} +(\d+)", H)
    return int(m[1]) if m else 0


FIST2, WAIT, LIFE = SUN + num("SS_FIST2"), SUN + num("SS_BEAR_WAIT"), SUN + num("SS_BEAR_LIFE")


def ok(cond, what):
    if not cond and what not in fails:
        fails.append(what)


def fist(k):
    return SCRATCH + k * 5 if k < 2 else FIST2 + (k - 2) * 5


def st(pb, k):
    return pb.memory[fist(k) + 3] & 0x7F


def bears(pb):
    return [k for k in range(2, pb.memory[SUN + num("SS_FISTS")]) if st(pb, k) >= DROP]


def hero(pb, x, y):
    put16(pb, PL + 9, int(x))
    put16(pb, PL + 11, int(y))


def quiet(pb, fists=True):
    """No Judgment, meteor or bullet, and the first two fists stay home."""
    m = pb.memory
    put16(pb, SUN + SS["SINCE"], 0)
    put16(pb, SUN + SS["MET_CD"], 600)
    if not m[SUN + SS["GRID"]]:
        put16(pb, SUN + SS["GRID_CD"], 600)
    for i in range(32):
        e = EN + i * 28
        if m[e] == 1 and not m[e + 1] & 0x10:
            m[e + 1] = 0
    if fists:
        for k in range(m[SUN + num("SS_FISTS")]):
            if st(pb, k) == 0:
                m[fist(k) + 4] = 200


def fight(act, easy=False):
    pb, boss = enter_boss(6, keep_open=True, easy=easy)
    pb.memory[PL + 15] = 255
    run(pb, 20, hold)
    for a in range(1, act + 1):
        to_act(pb, boss, a)
    for _ in range(90):
        hold(pb)
        quiet(pb)
        pb.memory[WAIT] = 200
        pb.tick()
    return pb, boss


def step(pb, spot, safe=True):
    hero(pb, *spot)
    quiet(pb)
    pb.memory[IFRAMES] = 255 if safe else 0
    pb.memory[PLAYER_HP] = FULL
    pb.tick()
    return FULL - pb.memory[PLAYER_HP]


def call_bear(pb, spot, until=WALK, safe=True):
    """One bear, from its mark to the state `until`. The health lost meanwhile."""
    pb.memory[WAIT] = 0
    lost = 0
    for _ in range(400):
        lost += step(pb, spot, safe)
        b = bears(pb)
        if b and st(pb, b[0]) == until:
            return b[0], lost
    return None, lost


SPOT = (100, 104)


def one_day(easy):
    name = "Easy" if easy else "Normal"
    pb, boss = fight(1, easy)
    m = pb.memory
    pb.memory[WAIT] = 0
    step(pb, SPOT)
    b = bears(pb)
    ok(b == [2], f"{name}: no bear came in Act II: {b}")
    if not b:
        return
    f = fist(2)
    ok(abs(m[f] + 12 - SPOT[0] - 8) >= 48, f"{name}: it comes {abs(m[f] + 12 - SPOT[0] - 8)} px from the hero")
    # Stand under it: the drop and the ball hurt nobody.
    under, lost, curled, ring = (m[f] + 4, m[f + 1]), 0, 0, 0
    for _ in range(300):
        if st(pb, 2) == WALK:
            break
        lost += step(pb, under, safe=False)
        curled += st(pb, 2) == CURL
        ring += sum(82 <= m[0xFE02 + i * 4] < 88 and bool(m[0xFE03 + i * 4] & 8)
                    and 0 < m[0xFE00 + i * 4] < 160 for i in range(40)) == 6    # all of it on screen
    ok(lost == 0, f"{name}: the drop or the ball hurt")
    # The camera is on its way to the teleported hero for the first few.
    ok(ring >= num("BEAR_MARK_TICKS") // 2, f"{name}: the whole ring showed for {ring} frames")
    ok(curled >= 55, f"{name}: curled for {curled} ticks")
    want = num("BEAR_TELL_EASY") if easy else num("BEAR_TELL")
    for walks in (False, True):
        at, tell, lost, seen = [SPOT[0], SPOT[1]], 0, 0, False
        for _ in range(900):
            s = st(pb, 2)
            m[LIFE] = 100
            if s == REAR:
                tell += 1
                if not walks:
                    boxes = PILOT._golem_bear(m[f], m[f + 1], m[f + 3], m[f + 4])
                    ok(len(boxes) == 1 and boxes[0]["x0"] <= at[0] + 8 < boxes[0]["x1"]
                       and boxes[0]["y0"] <= at[1] + 12 < boxes[0]["y1"]
                       and abs(boxes[0]["delay"] - (want - tell)) <= 3, f"{name}: the pilot is told {boxes}")
                if walks and tell > 21:
                    at[1] = max(at[1] - 0.8, 70)
            seen = seen or s == LUNGE
            # Its touch on the way is another matter: only the lunge counts.
            lost += step(pb, at, safe=s not in (REAR, LUNGE))
            if seen and s == REST:
                break
        ok(seen, f"{name}: it never lunged")
        ok(abs(tell - want) <= 1, f"{name}: it reared up for {tell} ticks, not {want}")
        if walks:
            ok(lost == 0, f"{name}: a slow walker was hit for {lost}")
        else:
            ok(lost == 1 if easy else lost == 2, f"{name}: the lunge cost {lost}")
            cost = lost
        for _ in range(200):
            if st(pb, 2) == WALK:
                break
            step(pb, SPOT)
    # Hits: none on a ball, BEAR_HITS on a bear.
    n = 0
    m[LIFE] = 200
    while st(pb, 2) >= WALK and n < 20:
        shoot(pb, 2)
        n += 1
        for _ in range(3):
            step(pb, (180, 104))
    want = num("BEAR_HITS") // (2 if easy else 1)
    ok(n == want, f"{name}: it fell in {n} hits, not {want}")
    ok(m[WAIT] > 200, f"{name}: the next comes {m[WAIT] * 4} ticks later")
    if call_bear(pb, SPOT, CURL)[0]:
        had = m[fist(2) + 2]
        shoot(pb, 2)
        step(pb, SPOT)
        ok(m[fist(2) + 2] == had, f"{name}: a ball took a hit")
    m[LIFE] = 1
    for _ in range(300):
        step(pb, (180, 66))
    ok(not bears(pb) or m[LIFE] > 1, f"{name}: it never went home by itself")
    report.append(f"{name}: curled {curled}, reared {tell}, a lunge costs {cost}, falls in {want} hits")
    pb.stop(save=False)


def shoot(pb, k):
    """A hero shot on bear k's middle, in the last slot (it runs first or last,
    never over a live body)."""
    m, f = pb.memory, fist(k)
    e = EN + 31 * 28
    for i in range(28):
        m[e + i] = 0
    m[e] = 1
    put16(pb, e + 3, m[f] + 8)
    put16(pb, e + 7, m[f + 1] + 4)
    m[e + 26] = 1
    m[e + 16] = 20
    m[e + 1] = 0x13


def crowd(act, frames, most):
    """A long stretch with his own timing: how many come, and what goes with them."""
    pb, boss = fight(act)
    m, seen, grids = pb.memory, 0, 0
    for n in range(frames):
        x = 100 + (n // 6) % 60 if (n // 360) & 1 else 160 - (n // 6) % 60
        hero(pb, x, 100 if (n // 700) & 1 else 72)
        hold(pb)
        m[boss + 14] = max(m[boss + 14], m[boss + 23] * (4 - act) // 4 - 3)
        put16(pb, SUN + SS["SINCE"], 0)
        m[WAIT] = min(m[WAIT], 40)
        pb.tick()
        b = bears(pb)
        seen = max(seen, len(b))
        grids += bool(m[SUN + SS["GRID"]])
        if not b:
            continue
        ok(st(pb, 0) != SWEEP and st(pb, 1) != SWEEP or st(pb, b[0]) == DROP,
           f"act {act + 1}: a sweep with a bear out")
        ok(not m[SUN + SS["GRID"]], f"act {act + 1}: the Solar Grid with a bear out")
        busy = sum(st(pb, k) not in (0, RETURN) for k in range(m[SUN + num("SS_FISTS")]))
        ok(busy <= 2, f"act {act + 1}: {busy} of his fists and bears at once")
        for k in b:
            f = fist(k)
            if m[SUN + 36] == 2 and st(pb, k) != DROP and m[f + 1] + 15 >= 96 and m[f + 1] + 8 < 112:
                for px in (64, 144):
                    ok(m[f] + 21 < px or m[f] + 2 >= px + 16, f"a bear stands in a pillar: {m[f]}, {m[f + 1]}")
    ok(seen == most, f"act {act + 1}: {seen} bears at once, not {most}")
    ok(act != 2 or grids, "the Solar Grid never came between bears")
    report.append(f"act {act + 1}: at most {seen} at once")
    pb.stop(save=False)


def round_pillar():
    """A pillar in its row, the hero beyond it: it reaches them all the same."""
    pb, boss = fight(2)
    m, took = pb.memory, []
    for _ in range(1500):
        if m[SUN + 36] == 2:
            break
        step(pb, (180, 66))
        m[WAIT] = 200
    ok(m[SUN + 36] == 2, "the pillars never stood")
    k, _ = call_bear(pb, (112, 100))
    ok(k is not None, "no bear by the pillars")
    for bx, at in ((36, (112, 100)), (36, (112, 88)), (172, (90, 100)), (172, (90, 88))):
        f = fist(2)
        for _ in range(300):
            if st(pb, 2) == WALK:
                break
            m[LIFE] = 100
            step(pb, at)
        m[f], m[f + 1] = bx, at[1]
        for n in range(400):
            m[LIFE] = 100
            step(pb, at)
            if st(pb, 2) == REAR:
                took.append(n)
                break
            ok(not (96 <= m[f + 1] + 15 and m[f + 1] + 8 < 112
                    and any(m[f] + 21 >= px and m[f] + 2 < px + 16 for px in (64, 144))),
               f"it went through the pillar at {m[f]}, {m[f + 1]}")
        else:
            ok(False, f"a pillar held it at {m[f]}, {m[f + 1]}, the hero at {at}")
    report.append(f"round a pillar and reared up after {took} ticks")
    pb.stop(save=False)


def called():
    """With a bear out: the Judgment (Acts II, III), then Act IV and its giant fist."""
    waits = []
    for act in (1, 2):
        pb, boss = fight(act)
        k, _ = call_bear(pb, SPOT)
        ok(k is not None, f"act {act + 1}: no bear to call in")
        put16(pb, SUN + SS["SINCE"], 1300)
        for n in range(700):
            hero(pb, *SPOT)
            hold(pb)
            put16(pb, SUN + SS["MET_CD"], 600)
            pb.tick()
            if pb.memory[SG["mode"]] == 1:
                break
        ok(pb.memory[SG["mode"]] == 1, f"act {act + 1}: a bear held up the Solar Judgment")
        ok(not bears(pb), f"act {act + 1}: a bear under the Solar Judgment")
        waits.append(n)
        pb.stop(save=False)
    pb, boss = fight(2)
    call_bear(pb, SPOT)
    to_act(pb, boss, 3)
    put16(pb, SUN + num("SS_FUSE_CD"), 5)
    fused = addr("_sg_fuse")
    for n in range(900):
        hero(pb, *SPOT)
        hold(pb)
        quiet(pb, fists=False)
        pb.tick()
        if pb.memory[fused]:
            break
    ok(pb.memory[fused], "a bear held up the giant fist")
    ok(not bears(pb), "a bear in Act IV")
    waits.append(n)
    report.append(f"called in: a Judgment after {waits[0]} and {waits[1]} ticks, the giant fist after {waits[2]}")
    pb.stop(save=False)


def main():
    ok(num("BEAR_TELL") >= 21 + 14 / 0.8 and num("BEAR_TELL_EASY") > num("BEAR_TELL"), "the tell is too short")
    for easy in (False, True):
        one_day(easy)
    crowd(0, 1500, 0)
    crowd(1, 3000, 1)
    crowd(2, 5000, 1)
    crowd(3, 1500, 0)
    round_pillar()
    called()
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[golem-bears] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
