#!/usr/bin/env python3
"""Briar Crown's thorns and petals (#1766, briar_volley.c), on the cart.

The four acts go through test_hydra_volley's fight, on Normal and Easy: each
act's own styles, a hero-sized walk through every curtain, the shot, slot and
OBJ limits, and 1 damage a bullet. Then her rests, which must stay rests:
- not one new bullet from the lunge's tell to the end of the snag, winded, or
  in the Doom's omen, rosebuds that burst included;
- as the crown opens, by whatever way, what is still to come is called off: a
  flying rosebud or carrier, a corner's ring, a storm that has not fallen;
- a Pollen Storm drops its grains whatever flies, and none starts in the coil;
- on Easy every fan has wider lanes.

  uv run --with pyboy python scripts/test_briar_volley.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import hold, kit, put  # noqa: E402
import test_hydra_volley as hv  # noqa: E402
from test_hydra_volley import ACT, FAILS, check  # noqa: E402

FORCE, BLOOM, BEAT = addr("_bb_force"), addr("_br_bloom"), addr("_br_beat")
UNWINDS, VOLLEYS, POLLEN, ROSE = (addr(n) for n in ("_br_unwinds", "_br_volleys", "_br_pollen_t", "_br_rose_dir"))
RING = addr("_br_ring_t")
FLEW = addr("_wr_flew")
BOLT = 1                                   # bullet_kit.h KIT_BOLT
STATE, CLOCK = 15, 18
FEED, COIL, UNWIND, TELL, DASH, SNAG, LAST, DOOM = range(8)
# needle 0, shard 2, blade 3, star 5, orb 6, carrier 7
WANT = [{0, 5}, {0, 2, 3, 5}, {0, 2, 5, 6}, {0, 3, 5, 7}]


def wreath(m, e):
    # A frame can end between a wreath's shot and its mark: its clock is full,
    # on the tick it flew (her volley waits a tick then).
    return m[e + 22] == 0xB2 or m[BLOOM] and m[FLEW] and m[e + 16] == 240 and m[e + 23] == 0xD1


def plain(m):
    """Her bullets but the wreath's (#1968, test_briar_wreath.py)."""
    return {i: v for i, v in kit(m).items() if not wreath(m, EN + i * 28)}


def rests():
    """Acts II to IV run by themselves, the hero moving about: when bullets are
    born, by the crown's state."""
    pb, core = enter_boss(1, keep_open=True, clock=777)
    m = pb.memory
    top, born, ticks, omen, held = m[core + 23], {}, {}, 0, set()
    big = 0
    for act, share in ((1, 70), (2, 45), (3, 20)):
        m[core + 14] = max(1, top * share // 100)
        for frame in range(4200):
            hold(m)
            m[core + 14] = max(1, top * share // 100)
            spot = ((40, 40), (150, 40), (150, 90), (40, 90))[frame // 300 & 3]
            put(m, PL + 9, spot[0])
            put(m, PL + 11, spot[1])
            if frame == 1200:
                m[FORCE] = 1                       # this coil ends in the Doom
            st = m[core + STATE]
            pb.tick()
            now = set(plain(m))
            big += any(kit(m)[i][2] in (6, 7) for i in now - held)
            if st == m[core + STATE]:              # not the frame it changed on
                ticks[st] = ticks.get(st, 0) + 1
                born[st] = born.get(st, 0) + len(now - held)
            held = now
        check(m[ACT] == act, f"act {act + 1} held")
    names = {TELL: "the lunge's tell", DASH: "the lunge", SNAG: "snagged or winded", DOOM: "the omen"}
    for st, what in names.items():
        check(ticks.get(st, 0) >= 20 and not born.get(st), f"{what}: {born.get(st, 0)} new bullets "
              f"in {ticks.get(st, 0)} frames")
    check(born.get(FEED, 0) + born.get(COIL, 0) + born.get(UNWIND, 0) >= 60,
          f"control: {born} born by state")
    check(big >= 1, f"control: {big} rosebuds and carriers flew")
    pb.stop(save=False)


def stage(act, beat, easy=False, state=UNWIND, hero=(30, 96)):
    """Her arena in `act`, quiet, `beat` the next one, the hero far off."""
    pb, core = enter_boss(1, keep_open=True, clock=777, easy=easy)[:2]
    m = pb.memory
    share = (100, 70, 45, 20)[act]

    def step(n=1, clock=90, st=state, bloom=0):
        for _ in range(n):
            hold(m)
            m[FORCE] = 0xFF
            m[core + 14] = max(1, m[core + 23] * share // 100)
            m[core + STATE], m[core + 11], m[UNWINDS] = st, 0, 0
            m[BLOOM] = bloom
            if st == COIL:
                m[core + 10], m[core + 16] = 60, 1     # half of it still to run
            if clock is not None:
                m[core + CLOCK] = clock
            put(m, PL + 9, hero[0])
            put(m, PL + 11, hero[1])
            pb.tick()
    step(200)
    wipe(m)
    m[BEAT] = beat
    return pb, m, core, step


def wipe(m):
    for i in range(32):
        if m[EN + i * 28] == 1:
            m[EN + i * 28] = m[EN + i * 28 + 1] = 0


def hostile(m):
    return {i for i in range(32) if m[EN + i * 28] == 1 and m[EN + i * 28 + 1] & 0x11 == 1
            and not wreath(m, EN + i * 28)}


def fire(m, step):
    """One volley now: the bullets it threw."""
    before = m[BEAT], set(kit(m))
    step(1, clock=1)
    for _ in range(8):
        if m[BEAT] != before[0]:
            break
        step(1, clock=None)
    step(3)
    return set(kit(m)) - before[1]


def openings():
    """She opens with a rosebud (Act III) or a carrier (IV) in the air: it
    never bursts, and the next volley is skipped; then her volley goes on beside
    her wreath (#1968). Control: left shut, it does."""
    for act, beat, name in ((2, 2, "orb"), (3, 2, "carrier")):
        for opens in (False, True):
            pb, m, core, step = stage(act, beat)
            got = fire(m, step)
            check([v[2] for i, v in kit(m).items() if i in got] == [6 if act == 2 else 7],
                  f"act {act + 1}: one {name} flies")
            step(20)
            held, new = hostile(m), 0
            last = held
            m[RING] = 6                        # and a corner's ring is due
            for _ in range(110):
                step(1, bloom=100 if opens else 0)
                # Seen two frames running: a frame can end inside a wreath's
                # shot, before its mark.
                now = hostile(m)
                cur, last = now & last, now
                new, held = new + len(cur - held), cur
            check((new == 0) == opens, f"act {act + 1}, {'opened under' if opens else 'control:'} "
                  f"a flying {name}: {new} new bullets")
            if opens:
                beats = []
                for _ in range(2):
                    was = m[BEAT]
                    step(1, clock=1, bloom=100)
                    step(7, clock=None, bloom=100)
                    beats.append((m[BEAT] - was) & 255)
                check(beats == [0, 1], f"act {act + 1}: then a volley skipped, and one thrown ({beats})")
            pb.stop(save=False)


def storm():
    """Act III's Pollen Storm: every grain falls, also behind a ring of petals.
    None starts while she coils, and one that has not fallen is called off as
    she opens."""
    for what, state, bloom in (("unwinding", UNWIND, False), ("coiling", COIL, False),
                               ("opened in its tell", UNWIND, True)):
        pb, m, core, step = stage(2, 0)
        step(400)                              # the hedge flowers to its tip
        wipe(m)
        m[BEAT] = 0
        fire(m, step)                          # a ring of petals first
        step(40)
        m[ROSE], m[VOLLEYS] = 2, 2
        for k in range(8):
            m[ROSE] = 2
            step(1, clock=None if k else 1, st=state)
            if m[POLLEN]:
                break
        began, held, grains = m[POLLEN] > 0, hostile(m), 0
        for _ in range(130):
            m[ROSE] = 2
            step(1, st=state, bloom=100 if bloom else 0)
            now = hostile(m)
            # Grains are bolts (a frame can end inside another shot, half made).
            grains += sum(m[EN + i * 28 + 15] == BOLT and m[EN + i * 28 + 11] < 128 and m[EN + i * 28 + 7] < 40
                          for i in now - held)
            held = now
        want = state == UNWIND
        check(began == want and (grains >= 6 if want and not bloom else grains == 0),
              f"{what}: storm {'began' if began else 'held back'}, {grains} grains fell")
        pb.stop(save=False)


def lanes():
    """The narrowest lane in every fan: a third wider on Easy."""
    width = {}
    for easy in (False, True):
        for act in range(4):
            pb, m, core, step = stage(act, 0, easy)
            for beat in range(4):
                wipe(m)
                m[BEAT] = beat
                got = fire(m, step)
                if len(got) > 1 and not (act, beat) in ((2, 0), (3, 3)):       # not the rings
                    width.setdefault(easy, []).append(spacing([heading(m, i) for i in got if i in kit(m)]))
            pb.stop(save=False)
    check(len(width[False]) == len(width[True]) == 12 and min(width[False]) >= 28
          and min(width[True]) >= 40, f"twelve fans, lanes of {min(width[False]):.0f} degrees or "
          f"more, on Easy {min(width[True]):.0f}")


def heading(m, slot):
    b = EN + slot * 28
    sx = lambda a: m[a] - 256 if m[a] > 127 else m[a]  # noqa: E731
    return math.degrees(math.atan2(sx(b + 10) + m[b + 5] / 256, -(sx(b + 11) + m[b + 9] / 256)))


def spacing(angles):
    a = sorted(x % 360 for x in angles)
    return min((b - c) % 360 for b, c in zip(a[1:] + a[:1], a))


def main():
    # The pace is no slower than her old volleys' (main a49635a3d). Her body is 12
    # OBJs, so a bullet born under it is often not drawn yet.
    kw = dict(stage=1, force=FORCE, want=WANT, spots=((104, 96), (48, 64)), pace=(1.20, 1.27, 1.37, 1.44),
              drawn_min=0.75)
    hv.fight(False, **kw)
    hv.fight(True, **kw)
    rests()
    openings()
    storm()
    lanes()
    print(f"[briar-volley] FAIL {len(FAILS)}" if FAILS else
          "[briar-volley] PASS four acts, walkable, inside every budget; her rests are rests")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
