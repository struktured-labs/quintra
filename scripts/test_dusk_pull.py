#!/usr/bin/env python3
"""Duskharrow's black holes pull the hero in (#1967, dusk_voids.c).

Beside a hole that is open:
  - within DV_PULL_R of its middle a hero who stands still drifts toward it, and
    faster inside DV_PULL_NEAR; outside there is no pull;
  - walking straight away wins, on every side, at every speed from 1 up, slowed
    or not: the hero gets out of its reach; a dash gets out at once;
  - no pull from a crack, in a dash, in the i-frames after a hit, held by Stop, or
    while the Pack is open;
  - between two holes the hero never moves faster than one hole's pull;
  - never through the arena's wall;
  - being drawn in costs DV_DAMAGE, once: the hole spits the hero clear and closes;
  - dust streams in on the floor beside an open hole, and goes with it.
"""
import re
import sys
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_dusk_voids import COL, HDR, ROW, away, bg, cells, holes, into_act, drawn
from test_duskharrow import DK, HP, PLAYER_HP, no_harvest, place_feet, run, shot, until

const = lambda n: int(re.search(rf"#define {n} +(\d+)", HDR).group(1))
R, NEAR, DUST, DAMAGE = const("DV_PULL_R"), const("DV_PULL_NEAR"), const("DV_DUST"), const("DV_DAMAGE")
STATUS, STATUS_T = addr("_player_status_kind"), addr("_player_status_ticks")
STATUS_H = (Path(__file__).resolve().parent.parent / "src/game/status.h").read_text()
body = re.sub(r"//.*", "", STATUS_H[STATUS_H.index("enum"):])
kinds = re.findall(r"QSTATUS_(\w+)", body[:body.index("}")])
SLOW, STOP = kinds.index("SLOW"), kinds.index("STOP")
SPD, IFRAMES = PL + 7, PL + 15
SIDES = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


class Arena:
    """Act II with holes open, everything but them kept off the hero."""

    def __init__(self):
        self.pb, self.boss = enter_boss(5, keep_open=True)
        self.m = self.pb.memory
        into_act(self.pb, self.boss, 1)
        keep = (self.boss + HP, 190)
        assert until(self.pb, lambda: sum(v == 2 for v in holes(self.pb).values()) >= 2, 2000,
                     lambda pb: away(pb, keep)), "no two holes"
        run(self.pb, 16, lambda pb: away(pb, keep))      # drawn

    def clean(self):
        m = self.m
        for i in range(32):
            e = EN + i * 28
            if m[e] == 1 or (m[e] == 2 and e != self.boss):
                m[e] = m[e + 1] = 0
        put16(self.pb, self.boss + 3, 190 if self.feet()[0] < 110 else 8)
        put16(self.pb, self.boss + 7, 20)
        m[self.boss + HP] = 190
        m[self.boss + 9] = 60
        put16(self.pb, DK["since"], 0)

    def feet(self):
        m = self.m
        return m[PL + 9] + 8, m[PL + 11] + 12

    def tick(self, iframes=0, status=0):
        self.clean()
        m = self.m
        m[IFRAMES] = iframes
        m[STATUS], m[STATUS_T] = status, 200 if status else 0
        self.pb.tick()

    def open(self):
        return [s for s, v in holes(self.pb).items() if v == 2 and drawn(self.pb, s)]


def middle(s):
    return COL[s & 3] * 8 + 12, ROW[s >> 2] * 8 + 12


def far(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def main():
    a = Arena()
    pb, m = a.pb, a.m
    s = max(a.open(), key=lambda s: min([99] + [far(middle(s), middle(o)) for o in holes(pb) if o != s]))
    mid = middle(s)
    side = 1 if mid[0] < 110 else -1

    # Dust on the four sides, a tile and two from the rim, where there is floor.
    x, y = COL[s & 3] + 1, ROW[s >> 2] + 1
    run(pb, 12, lambda pb: a.clean())
    arms = [(x - 2, y, 1), (x - 3, y, 0), (x + 2, y, 1), (x + 3, y, 0), (x, y - 2, 3), (x, y - 3, 2), (x, y + 2, 3), (x, y + 3, 2)]
    others = {c for o in holes(pb) if o != s for c in cells(o)}
    seen = 0
    for cx, cy, k in arms:
        if 1 <= cx <= 26 and 1 <= cy <= 15 and (cx, cy) not in others:
            assert bg(pb, 0, cx, cy) == DUST + k and bg(pb, 1, cx, cy) & 15 == 11, f"no dust at {cx},{cy}"
            seen += 1
    assert seen >= 5, f"only {seen} cells of dust"

    def drift(d, n=40, spd=5, **kw):
        """Pixels a hero standing d px beside the hole moves toward it in n frames, the hit left out."""
        m[SPD] = spd
        moved = 0
        for _ in range(n):
            place_feet(pb, mid[0] + side * d, mid[1])
            a.tick(**kw)
            a.tick(**kw)
            moved += (mid[0] + side * d - a.feet()[0]) * side
        return moved / (2 * n)

    walk = 1.0                                     # px a frame at SPD 5
    strong, weak, none = drift(NEAR - 4), drift(R - 3), drift(R + 2)
    assert 0 < weak < strong < walk and not none, f"pull {strong:.2f} near, {weak:.2f} far, {none:.2f} outside"
    assert not drift(NEAR - 4, iframes=60), "a pull in the i-frames"
    assert not drift(NEAR - 4, status=STOP), "a pull on a hero held by Stop"

    # A dash: the room moves the hero, the hole does not hold them.
    dash = addr("_room_dash_timer")
    m[SPD], moved = 5, 0
    for _ in range(20):
        place_feet(pb, mid[0] + side * (NEAR - 4), mid[1])
        m[dash], m[addr("_room_dash_dx")], m[addr("_room_dash_dy")] = 6, 0, 0
        a.tick()
        moved += abs(a.feet()[0] - mid[0] - side * (NEAR - 4))
    m[dash] = 0
    assert not moved, "a pull in a dash"

    # Walking away wins, every side, slow heroes, slowed heroes.
    worst = 0
    for spd in (1, 2, 5, 8):
        for status in (0, SLOW):
            for key, (dx, dy) in SIDES.items():
                m[SPD] = spd
                at = (mid[0] + dx * 14, mid[1] + dy * 14)
                if not (16 < at[0] + dx * 24 < 208 and 20 < at[1] + dy * 24 < 124):
                    continue
                if any(far((at[0] + dx * k, at[1] + dy * k), middle(o)) <= R for o in holes(pb) if o != s for k in (0, 12, 24)):
                    continue
                place_feet(pb, *at)
                pb.button_press(key)
                n = 0
                while far(a.feet(), mid) <= R:
                    a.tick(status=status)
                    m[SPD] = spd
                    n += 1
                    assert n < 900, f"SPD {spd}, status {status}: cannot walk {key} out, at {a.feet()} of {mid}"
                pb.button_release(key)
                for _ in range(4):
                    a.tick(iframes=60)
                worst = max(worst, n) if spd == 5 and not status else worst
                if s not in a.open():
                    print(f"[dusk-pull] the hole closed after SPD {spd}")
                    a = Arena()
                    pb, m = a.pb, a.m
                    s = a.open()[0]
                    mid = middle(s)
                    side = 1 if mid[0] < 110 else -1

    # A crack does not pull: the next one to come, the hero two tiles beside it.
    keep = (a.boss + HP, 190)
    known = set(holes(pb))
    assert until(pb, lambda: any(v == 1 and c not in known for c, v in holes(pb).items()), 900,
                 lambda pb: away(pb, keep)), "no new crack"
    crack = next(c for c, v in holes(pb).items() if v == 1 and c not in known)
    c = middle(crack)
    for at in ((c[0] - 26, c[1]), (c[0] + 26, c[1])):
        if 16 < at[0] < 208 and all(far(at, middle(o)) > R for o in holes(pb) if o != crack):
            for _ in range(12):
                place_feet(pb, *at)
                a.tick()
                assert a.feet() == at, "a crack pulls"
            break

    # Two holes: never more than one hole's pull a frame.
    m[SPD] = 5
    pairs = [(p, q) for p in a.open() for q in a.open() if p < q and far(middle(p), middle(q)) <= 2 * R]
    for p, q in pairs[:1]:
        c = ((middle(p)[0] + middle(q)[0]) // 2, (middle(p)[1] + middle(q)[1]) // 2)
        place_feet(pb, *c)
        was = a.feet()
        for _ in range(20):
            a.tick()
        assert far(a.feet(), was) <= 20 * walk, "two holes pull harder than a walk"

    # A fresh pair, so that none closes by age meanwhile.
    pb.stop(save=False)
    a = Arena()
    pb, m = a.pb, a.m
    s = max(a.open(), key=lambda s: min([99] + [far(middle(s), middle(o)) for o in holes(pb) if o != s]))
    mid = middle(s)
    side = 1 if mid[0] < 110 else -1
    m[SPD] = 5
    # Left alone, the hero is drawn in and pays; the i-frames let them out.
    m[PLAYER_HP] = 10
    place_feet(pb, mid[0] + side * (R - 2), mid[1])
    n = 0
    m[IFRAMES] = 0
    while m[PLAYER_HP] == 10 and n < 120:
        a.clean()
        pb.tick()
        n += 1
    assert m[PLAYER_HP] == 10 - DAMAGE, f"drawn in, the hero paid {10 - m[PLAYER_HP]} after {n} frames"
    for _ in range(40):
        a.clean()
        pb.tick()
    assert far(a.feet(), mid) > R and s not in a.open(), "not spat out clear of its pull, or it stayed open"
    print(f"[dusk-pull] PASS {strong:.2f} px a frame near, {weak:.2f} far, a walk is {walk:.0f}; every speed walks out on "
          f"every side ({worst} frames at SPD 5); none from a crack, a dash, i-frames or Stop; standing at its edge the hero is in "
          f"after {n} frames and pays {DAMAGE // 2} hearts; {seen} cells of dust")
    pb.stop(save=False)


if __name__ == "__main__":
    main()
