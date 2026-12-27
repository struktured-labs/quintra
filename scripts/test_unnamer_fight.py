#!/usr/bin/env python3
"""The Unnamer is a full fight, and lands on nobody for a price (#1872).

He had 55 HP and fell in half a minute, so most of his acts went unseen.

 - Normal campaign: he takes UB_PHASE_HP back as each act begins, never past
   his full health, and no longer heals a point at a time in between.
 - Easy, Boss Rush and the post-win descent: no health at an act, and the old
   slow healing.
 - A hero he comes down on is thrown clear for nothing; one who stays under
   his next landing spot does not pay when the grace runs out.
 - For UNNAMER_LANDED ticks after a landing his body costs nothing. After
   that, running into it costs what the table says.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_unnamer_fight.py
"""
import re
from pathlib import Path

from boss_touch_table import touch_cost
from test_boss_identity import EN, PL, addr, enter_boss, put16

SRC = Path(__file__).resolve().parent.parent / "src/game"
PHASE_HP = int(re.search(r"#define UB_PHASE_HP +(\d+)",
                         (SRC / "unnamer_bar.h").read_text()).group(1))
LANDED = int(re.search(r"#define UNNAMER_LANDED +(\d+)",
                       (SRC / "boss_touch.c").read_text()).group(1))
HP, FULL, TIMER, STATE = 14, 23, 16, 15          # entity_t
ACT, FORCE, RUSH = addr("_boss_act"), addr("_ub_force"), addr("_rush_state")
FAR = (100, 104)                                # off every place he stands


def quiet(pb, boss, hero=FAR):
    """One tick with the hero safe, far off, and nothing else in the room."""
    m = pb.memory
    m[PL + 2], m[PL + 15] = m[PL + 1], 60
    if hero:
        put16(pb, PL + 9, hero[0])
        put16(pb, PL + 11, hero[1])
    for i in range(32):
        e = EN + i * 28
        if e != boss and m[e] in (1, 2):
            m[e] = m[e + 1] = 0
    pb.tick()


def acts(kind):
    """HP gained at each act, and by standing about for eight seconds."""
    pb, boss = enter_boss(8, keep_open=True, easy=kind == "easy",
                          beaten=17 if kind == "descent" else None)
    m = pb.memory
    if kind == "rush":
        m[RUSH] = 1
    for _ in range(20):
        quiet(pb, boss)
    full = m[boss + FULL]
    m[boss + HP] = full - 5
    seen = [m[boss + HP]]
    for _ in range(480):
        quiet(pb, boss)
        seen.append(m[boss + HP])
    healed = max(seen) - seen[0]
    gains = []
    for act in (1, 2, 3):
        line = full * (4 - act) // 4 - 1
        m[boss + HP] = line
        for _ in range(1200):                   # a Boss Rush rally holds him
            quiet(pb, boss)
            if m[ACT] == act:
                break
            m[boss + HP] = line
        assert m[ACT] == act, (kind, act, m[ACT])
        for _ in range(12):
            quiet(pb, boss)
        gains.append(m[boss + HP] - line)
    pb.stop(save=False)
    return full, healed, gains


def landing(pb, boss):
    """Run to the pass he lands on; returns where."""
    m = pb.memory
    was = m[boss + STATE]
    for _ in range(600):
        quiet(pb, boss)
        if m[boss + STATE] != was:
            return m[boss + 3], m[boss + 7]
    raise AssertionError("he never jumped")


def touches():
    pb, boss = enter_boss(8, keep_open=True)
    m = pb.memory
    m[FORCE] = 0xFF
    m[PL + 1] = 16

    def hold_fire():
        # No Collapse and no marked strike: his body is all there is.
        m[boss + 18], m[boss + 21], m[boss + 6] = 60, 0, 0

    def bare(frames, place=None):
        """Frames with an unprotected hero: (half-hearts lost, first loss)."""
        m[PL + 2], first = 16, None
        for n in range(frames):
            if place:
                put16(pb, PL + 9, place[0])
                put16(pb, PL + 11, place[1])
            for i in range(32):
                e = EN + i * 28
                if e != boss and m[e] in (1, 2):
                    m[e] = m[e + 1] = 0
            hold_fire()
            pb.tick()
            if first is None and m[PL + 2] < 16:
                first = m[boss + TIMER]
        return 16 - m[PL + 2], first

    # 1. He comes down on a hero who stands still.
    spots = set()
    for turn in range(4):
        landing(pb, boss)
        if turn == 2:
            landing(pb, boss)                   # the other two places
        for _ in range(28):
            quiet(pb, boss)
        k = (m[boss + STATE] + 1) & 3
        nx, ny = ((40, 32), (104, 32), (160, 64), (104, 40))[k]
        here = (nx + 9, ny + 2)
        put16(pb, PL + 9, here[0])
        put16(pb, PL + 11, here[1])
        spots.add((nx, ny))
        hold_fire()
        m[PL + 15] = 0
        lost = safe = 0
        for _ in range(42):                     # past the old 30-tick grace
            lost += bare(1)[0]
            safe = max(safe, m[PL + 15])
        moved = max(abs(m[PL + 9] - here[0]), abs(m[PL + 11] - here[1]))
        print(f"  landed on at {nx, ny}: costs {lost}, thrown {moved} px")
        assert lost == 0 and moved >= 12, (nx, ny, lost, moved)
        assert safe >= 28, f"landed on, with {safe} ticks of safety to walk off"
    assert len(spots) == 4, spots

    # 2. Running into him: free just after a landing, then the table's price.
    x, y = landing(pb, boss)
    for _ in range(3):                          # that pass is over
        quiet(pb, boss)
    m[PL + 15] = 0
    lost, first = bare(LANDED + 12, (x + 9, y + 2))
    print(f"  held in him from a landing: costs {lost}, first at tick {first}")
    assert touch_cost(8, False) <= lost <= 3, lost      # DEF 0 here: half a raw hit
    assert LANDED <= first <= LANDED + 4, (first, LANDED)
    pb.stop(save=False)


def main():
    for kind in ("normal", "easy", "rush", "descent"):
        full, healed, gains = acts(kind)
        print(f"  {kind}: full {full}, healed {healed} in 8 s, at the acts {gains}")
        if kind == "normal":
            assert gains == [min(PHASE_HP, full - (full * k // 4 - 1)) for k in (3, 2, 1)], gains
            assert healed == 0, f"he still heals {healed} between acts"
        else:
            assert max(gains) <= 1, f"{kind}: an act gave health {gains}"
            assert healed >= 2, f"{kind}: he lost his slow healing"
    touches()
    print("[unnamer-fight] PASS")


if __name__ == "__main__":
    main()
