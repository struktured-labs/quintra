#!/usr/bin/env python3
"""The Unnamer is a full fight, and lands on nobody for a price (#1872).

He had 55 HP and fell in half a minute, so most of his acts went unseen.

 - Normal campaign: he takes UB_PHASE_HP back as each act begins, never past
   his full health, and no longer heals a point at a time in between.
 - Boss Rush (#1910): the same, with UB_PHASE_HP_RUSH at an act.
 - Sauran (#1910): UB_PHASE_HP_SAURAN in the campaign, who hits at half the
   others' pace; Boss Rush gives him the same against every hero.
 - Vespine (#1910): UB_PHASE_HP_VESPINE in the campaign (she won in six
   minutes); Boss Rush the same as every hero.
 - In Boss Rush his shots cost at least a whole heart, whatever the hero's DEF
   (RUSH_UNNAMER_HIT_BONUS, #1910): his rings and blasts, not the kit's
   bullets, which keep their own price; in the campaign a half-heart.
 - Easy and the post-win descent: no health at an act, and the old
   slow healing.
 - A hero he comes down on is thrown clear for nothing; one who stays under
   his next landing spot does not pay when the grace runs out.
 - Fair marks: the ring on the hero's old spot stands 48 ticks, and the
   pilot sees it; a Collapse charges 132 ticks also below half health; no Rift
   Lance flies out of a rift beside the hero, nor out of one that showed no
   mark, wherever the hero walks in between.
 - His bullets deal 1 there and 3 elsewhere.
 - For UNNAMER_LANDED ticks after a landing his body costs nothing. After
   that, running into it costs what the table says.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_unnamer_fight.py
"""
import re
from pathlib import Path

from boss_touch_table import touch_cost
from test_boss_identity import EN, PL, ROM, addr, enter_boss, put16

SRC = Path(__file__).resolve().parent.parent / "src/game"
PHASE_HP = int(re.search(r"#define UB_PHASE_HP +(\d+)",
                         (SRC / "unnamer_bar.h").read_text()).group(1))
PHASE_HP_RUSH = int(re.search(r"#define UB_PHASE_HP_RUSH +(\d+)",
                              (SRC / "unnamer_bar.h").read_text()).group(1))
PHASE_HP_SAURAN = int(re.search(r"#define UB_PHASE_HP_SAURAN +(\d+)",
                                (SRC / "unnamer_bar.h").read_text()).group(1))
PHASE_HP_VESPINE = int(re.search(r"#define UB_PHASE_HP_VESPINE +(\d+)",
                                 (SRC / "unnamer_bar.h").read_text()).group(1))
LANDED = int(re.search(r"#define UNNAMER_LANDED +(\d+)",
                       (SRC / "boss_touch.c").read_text()).group(1))
assert LANDED >= 22, "an average player sees his landing after 21 ticks"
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


def acts(kind, hero=None):
    """HP gained at each act, and by standing about for eight seconds."""
    pb, boss = enter_boss(8, keep_open=True, easy=kind == "easy",
                          beaten=17 if kind == "descent" else None)
    m = pb.memory
    if kind == "rush":
        m[RUSH] = 1
    if hero is not None:
        m[PL] = hero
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
    assert touch_cost(8, False) <= lost <= max(3, touch_cost(8, False)), lost   # the table, or half a raw hit
    assert LANDED <= first <= LANDED + 4, (first, LANDED)
    pb.stop(save=False)


def shots(m):
    """Live kit bullets: {slot: (style, centre x, centre y, damage)}."""
    return {i: (m[e + 15], m[e + 3] + 3, m[e + 7] + 3, m[e + 26])
            for i in range(32) for e in [EN + i * 28]
            if m[e] == 1 and m[e + 1] & 1 and m[e + 17 + 6] == 0xD1}


def bullets(kind):
    """What the first kit bullet of a fight deals."""
    pb, boss = enter_boss(8, keep_open=True, beaten=17 if kind == "descent" else None)
    m = pb.memory
    if kind == "rush":
        m[RUSH] = 1
    for _ in range(900):
        m[PL + 2], m[PL + 15] = m[PL + 1], 60
        pb.tick()
        got = shots(m)
        if got:
            break
    pb.stop(save=False)
    return {s[3] for s in got.values()}


def hit_bonus(kind):
    """enemy_curve_hit_bonus() in his arena, called on the cart (#1910)."""
    import test_sound_slides as ts
    pb, boss = enter_boss(8, keep_open=True)
    m = pb.memory
    if kind == "rush":
        m[RUSH] = 1
    for _ in range(30):
        quiet(pb, boss)
    c = ts.Cart.__new__(ts.Cart)
    c.pb, c.m = pb, m
    c.sym = {k: int(v, 16) for k, v in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)",
                                                  ts.ROM.with_suffix(".noi").read_text())}
    c.at = c.sym["s__HEAP"] + 48
    full, out = c.sym["_enemy_curve_hit_bonus"], c.at + 72
    tramp = c.sym["___sdcc_bcall_ehl"]
    code = [0xF5, 0xC5, 0xD5, 0xE5, 0x08, out & 255, out >> 8,
            0x1E, full >> 16, 0x21, full & 255, full >> 8 & 255, 0xCD, tramp & 255, tramp >> 8,
            0xEA, (out + 2) & 255, (out + 2) >> 8,
            0xFA, out & 255, out >> 8, 0x6F, 0xFA, (out + 1) & 255, (out + 1) >> 8, 0x67, 0xF9,
            0xE1, 0xD1, 0xC1, 0xF1, 0xC9]
    for k, b in enumerate(code):
        m[c.at + k] = b
    m[out + 2] = 0xEE
    r = pb.register_file
    back, sp = r.PC, r.SP - 2
    m[sp], m[sp + 1] = back & 255, back >> 8
    r.SP, r.PC = sp, c.at
    pb.tick()
    got = m[out + 2]
    pb.stop(save=False)
    return got


def in_act(act, easy=False):
    pb, boss = enter_boss(8, keep_open=True, easy=easy)
    m = pb.memory
    m[FORCE] = 0xFF                             # no doom, floor, adds or health
    for _ in range(20):
        quiet(pb, boss)
    hp = m[boss + FULL] * (4 - act) // 4 - 2
    for _ in range(120):
        m[boss + HP] = hp
        quiet(pb, boss)
    assert m[ACT] == act, (act, m[ACT])
    return pb, boss, hp


def marks():
    from quintra_pyboy_env import QuintraPyBoyEnv, _symbol_addresses
    # The ring: its first tick, its strike, and what the pilot is shown.
    pb, boss, hp = in_act(2)
    m = pb.memory
    armed, clock = addr("_boss_area_armed"), addr("_boss_phase_clock")
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.addrs = _symbol_addresses(ROM)
    seen, first, last = [], None, None
    while m[armed]:                             # the one that is out already
        m[boss + HP] = hp
        quiet(pb, boss)
    for _ in range(700):
        was = m[armed]
        m[boss + HP] = hp
        quiet(pb, boss)
        if m[armed]:
            first = m[clock] if first is None else first
            seen += env._area_strike(m, [{"giant": True, "pattern": 8}])
        elif was and first is not None and m[clock] >= 96:
            last = m[clock]
            break
    assert (first, last) == (48, 96), (first, last)
    x, y = FAR[0] + 8, FAR[1] + 12
    assert seen and all(h["x0"] == x - 17 and h["y1"] == y + 18 for h in seen), seen[:1]
    assert seen[0]["delay"] >= 46, seen[0]
    pb.stop(save=False)

    # World Collapse's charge below half health.
    for easy, want in ((False, 132), (True, 114)):
        pb, boss, hp = in_act(3, easy)
        m = pb.memory
        for _ in range(900):
            was = m[boss + 21]
            m[boss + HP] = hp
            quiet(pb, boss)
            if m[boss + 21] == 1 and was != 1:
                break
        got = m[boss + 18]
        print(f"  Collapse below half, {'Easy' if easy else 'Normal'}: {got} ticks of warning")
        assert want - 2 <= got <= want, (easy, got)
        pb.stop(save=False)

    # Rift Lances, the hero beside one of the rifts and then far from all.
    pb, boss, hp = in_act(1)
    m = pb.memory
    rifts = ((52, 44), (116, 44), (172, 76), (116, 52))
    out = {}
    for name, hero in (("beside", (70, 60)), ("far", (100, 112))):
        out[name] = [0, 0, 0, 0]
        old = {}
        for _ in range(1500):
            m[boss + HP] = hp
            m[PL + 2], m[PL + 15] = m[PL + 1], 60
            put16(pb, PL + 9, hero[0])
            put16(pb, PL + 11, hero[1])
            pb.tick()
            now = shots(m)
            for i, (style, x, y, _) in now.items():
                if style == 0 and (i not in old or old[i][0] != 0):
                    k = min(range(4), key=lambda k: abs(rifts[k][0] - x) + abs(rifts[k][1] - y))
                    out[name][k] += 1
            old = now
    pb.stop(save=False)
    print("  needles by rift:", out)
    assert out["beside"][0] == 0 and sum(out["beside"]) > 0, out
    assert out["far"][0] > 0, out
    walked_off()


def walked_off():
    """The hero is elsewhere when the lances fly than when the rifts showed:
    only a rift that showed fires, and not into a hero who came up to it."""
    pb, boss, hp = in_act(1)
    m = pb.memory
    rifts = ((52, 44), (116, 44), (172, 76), (116, 52))
    away, beside = (100, 112), (44, 32)             # rift 0's own place
    for first, then in ((beside, away), (away, beside)) * 3:
        showed, fired, old, hero = set(), set(), {}, first
        beat = 0
        for _ in range(900):
            m[boss + HP] = hp
            m[PL + 2], m[PL + 15] = m[PL + 1], 60
            put16(pb, PL + 9, hero[0])
            put16(pb, PL + 11, hero[1])
            if not beat:
                old = shots(m)
            pb.tick()
            step = m[boss + 21] & 15                # 3 after RIFTS, 4 after LANCES
            if not beat and step == 3:
                beat, hero = 3, then
                kept = {k for k in range(4) if m[boss + 21] >> 4 + k & 1}
                showed = {k for k, (x, y) in enumerate(rifts) for i in range(32)
                          if m[EN + i * 28] == 4 and m[EN + i * 28 + 1] & 1
                          and (m[EN + i * 28 + 3], m[EN + i * 28 + 7]) == (x, y)}
                assert kept and kept <= showed, (kept, showed)     # his own jump sparks too
                showed = kept
            elif beat == 3 and step == 4:
                for i, (style, x, y, _) in shots(m).items():
                    if style == 0 and old.get(i, (9,))[0] != 0:
                        fired.add(min(range(4), key=lambda k: abs(rifts[k][0] - x) + abs(rifts[k][1] - y)))
                break
            elif not beat and step == 4:
                old = shots(m)
        assert beat, "no Rift Lances"
        print(f"  the hero goes {first} to {then}: showed {sorted(showed)}, fired {sorted(fired)}")
        assert fired <= showed, (first, then, showed, fired)
        assert 0 not in fired, (first, then, showed, fired)


def main():
    marks()
    got = {kind: bullets(kind) for kind in ("normal", "rush", "descent")}
    print("  a bullet deals", got)
    assert got == {"normal": {1}, "rush": {1}, "descent": {3}}, got
    for kind in ("normal", "easy", "rush", "descent"):
        full, healed, gains = acts(kind)
        print(f"  {kind}: full {full}, healed {healed} in 8 s, at the acts {gains}")
        if kind in ("normal", "rush"):
            back = PHASE_HP if kind == "normal" else PHASE_HP_RUSH
            assert gains == [min(back, full - (full * k // 4 - 1)) for k in (3, 2, 1)], gains
            assert healed == 0, f"he still heals {healed} between acts"
        else:
            assert max(gains) <= 1, f"{kind}: an act gave health {gains}"
            assert healed >= 2, f"{kind}: he lost his slow healing"
    assert PHASE_HP_SAURAN < PHASE_HP
    for kind, back in (("normal", PHASE_HP_SAURAN), ("rush", PHASE_HP_RUSH)):
        full, _, gains = acts(kind, hero=1)
        print(f"  Sauran, {kind}: at the acts {gains}")
        assert gains == [min(back, full - (full * k // 4 - 1)) for k in (3, 2, 1)], gains
    assert PHASE_HP_VESPINE < PHASE_HP
    for kind, back in (("normal", PHASE_HP_VESPINE), ("rush", PHASE_HP_RUSH)):
        full, _, gains = acts(kind, hero=4)
        print(f"  Vespine, {kind}: at the acts {gains}")
        assert gains == [min(back, full - (full * k // 4 - 1)) for k in (3, 2, 1)], gains
    bonus = {kind: hit_bonus(kind) for kind in ("normal", "rush")}
    print("  the hit floor's bonus in his arena", bonus)
    assert bonus == {"normal": 0, "rush": 1}, bonus
    touches()
    print("[unnamer-fight] PASS")


if __name__ == "__main__":
    main()
