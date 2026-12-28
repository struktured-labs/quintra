#!/usr/bin/env python3
"""Live-ROM contract for Duskharrow's black holes (#1907, dusk_voids.c).

Spec: docs/superpowers/specs/2026-12-27-duskharrow-black-holes.md
  - none in Act I; from Act II two spots crack as the Soul Link is announced, for
    DV_WARN ticks at least, and hurt nobody until the hole is drawn;
  - none cracks or opens within a step of the hero: a crack they walk onto waits
    until they are off it (#1967);
  - a touch costs two hearts (#1967; Easy one), spits the hero out to open floor
    and closes the hole; two hearts or less leave half a heart, once; only the
    round shape bites; a hero one step outside never pays;
  - 3 / 4 / 4 open at once (Easy 2), really open and drawn, not only cracked
    (#1967); the oldest closes first, and a hole stays for more than one link; no
    spot of the four beside Nightfall's lanterns in Act IV;
  - with that many open the hero can still walk to both side walls;
  - his volleys come slower while DV_MANY are open;
  - every floor cell can be reached with all twelve spots taken, on lanes two
    tiles wide;
  - none left in the Harvest's omen, after an act change or after the kill,
    and the floor and the doors' colours are the room's own again;
  - the Pack leaves them as they were;
  - the pilot sees them.
"""
import re
import subprocess
import sys
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_duskharrow import (BOSS_ACT, DK, HP, LINK, MAXHP, PLAYER_HP, bg, force_harvest,
                             hold, no_harvest, place_feet, run, shot, until)

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/dusk_voids.h").read_text()
SRC = (ROOT / "src/game/dusk_voids.c").read_text()
DUSK = (ROOT / "src/game/duskharrow.c").read_text()
DUSK_H = (ROOT / "src/game/duskharrow.h").read_text()
DV_OPEN = addr("_dv_open")


def const(name):
    return int(re.search(rf"#define {name} +(\d+)", HDR).group(1))


def table(name, src=SRC):
    return [int(v) for v in re.findall(r"\d+", re.search(rf"{name}\[4\] = \{{(.*?)\}}|{name}\[3\] = \{{(.*?)\}}", src).group(0).split("=")[1])]


def step(fx, fy, spot):
    """Feet at (fx, fy) are within a step of the spot."""
    return abs(fx - COL[spot & 3] * 8 - 12) <= STEP and abs(fy - ROW[spot >> 2] * 8 - 12) <= STEP


def both_sides(pb):
    """The hero's two-tile body can walk to the west and the east wall."""
    shut = {c for s, v in holes(pb).items() for c in cells(s)}
    free = lambda x, y: all(1 <= x + i <= 26 and 1 <= y + j <= 15 and (x + i, y + j) not in shut
                            for i in (0, 1) for j in (0, 1))
    m = pb.memory
    at = ((m[PL + 9] + 4) // 8, (m[PL + 11] + 8) // 8)
    todo = [min(((x, y) for x in range(1, 26) for y in range(1, 15) if free(x, y)),
                key=lambda c: abs(c[0] - at[0]) + abs(c[1] - at[1]))]
    seen = set(todo)
    while todo:
        x, y = todo.pop()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in seen and free(*n):
                seen.add(n)
                todo.append(n)
    return {1, 25} <= {x for x, _ in seen}


def warned(pb, boss):
    """Frames a fresh crack takes to open, the hero far from it."""
    m = pb.memory
    known = set(holes(pb))
    keep = (boss + HP, 190)
    assert until(pb, lambda: any(v == 1 and s not in known for s, v in holes(pb).items()), 900,
                 lambda pb: away(pb, keep)), "no second pair"
    spot = next(s for s, v in holes(pb).items() if v == 1 and s not in known)
    n = 0
    while holes(pb).get(spot) == 1 and n < 300:
        away(pb, keep)
        pb.tick()
        n += 1
    return n


COL, ROW, CAP = table("col_x"), table("row_y"), table("cap")
SLOTS, WARN, TILE, STEP = const("DV_SLOTS"), const("DV_WARN"), const("DV_TILE"), const("DV_STEP")
DAMAGE = const("DV_DAMAGE")
DV = {n: addr(f"_dv_{n}") for n in ("spot", "look", "rows", "warn")}
CLOCK = addr("_boss_phase_clock")
PAL = addr("_palette_bg_shadow")


def door(pb):
    return tuple(pb.memory[PAL + 24 + i] for i in range(8))


def holes(pb):
    """{spot: look} of the cracked (1) and open (2) ones."""
    m = pb.memory
    return {m[DV["spot"] + i]: m[DV["look"] + i] for i in range(SLOTS)
            if m[DV["spot"] + i] != 255 and m[DV["look"] + i]}


def drawn(pb, spot):
    i = next(i for i in range(SLOTS) if pb.memory[DV["spot"] + i] == spot)
    return pb.memory[DV["rows"] + i] >= 3


def cells(spot):
    return [(COL[spot & 3] + c, ROW[spot >> 2] + r) for r in range(3) for c in range(3)]


def painted(pb):
    """Arena cells showing a hole's tile, a door colour or a crack colour."""
    out = []
    for y in range(1, 16):
        for x in range(1, 27):
            a = bg(pb, 1, x, y)
            if (a & 8 and TILE <= bg(pb, 0, x, y) < TILE + 9) or a & 7 in (3, 4):
                out.append((x, y))
    return out


def floor_map(pb):
    return {(x, y): (bg(pb, 0, x, y), bg(pb, 1, x, y))
            for y in range(1, 16) for x in range(1, 27)}


def check_lanes():
    """All twelve spots taken: one connected floor, and a two-tile square of
    free floor can be walked from any lane to any other."""
    taken = {c for s in range(12) for c in cells(s)}
    free = {(x, y) for x in range(1, 27) for y in range(1, 16)} - taken
    def flood(nodes):
        nodes = set(nodes)
        todo = [next(iter(nodes))]
        seen = {todo[0]}
        while todo:
            x, y = todo.pop()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in nodes and n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen == nodes
    assert flood(free), "the holes cut the floor in two"
    wide = {(x, y) for x, y in free
            if all((x + dx, y + dy) in free for dx in (0, 1) for dy in (0, 1))}
    assert flood(wide), "a lane between the holes is one tile wide"
    posts = list(zip(*(table2(n) for n in ("post_x", "post_y"))))
    for s in range(12):
        if (s & 3) in (0, 3) and s >> 2 != 1:
            continue                         # shut in Act IV (asserted live)
        for px, py in posts:
            for x, y in cells(s):
                assert not (px - 1 <= x <= px + 2 and py - 1 <= y <= py + 2), (
                    f"spot {s} is within a step of the lantern at {px},{py}")


def table2(name):
    return [int(v) for v in re.findall(r"\d+", re.search(
        rf"{name}\[4\] = \{{(.*?)\}}", DUSK).group(1))]


def into_act(pb, boss, act):
    m = pb.memory
    run(pb, 90, no_harvest)
    for a, hp in ((1, 190), (2, 120), (3, 60)):
        if a > act:
            break
        m[boss + HP] = hp if m[boss + MAXHP] == 255 else m[boss + MAXHP] * hp // 255
        assert until(pb, lambda: m[BOSS_ACT] == a, 20, no_harvest), f"no act {a + 1}"
        run(pb, 60, no_harvest)
    return m[boss + HP]


def away(pb, hp):
    """The hero parked in a lane, unhurt, the boss's health held."""
    no_harvest(pb)
    place_feet(pb, 9 * 8, 11 * 8)
    pb.memory[hp[0]] = hp[1]


def main():
    subprocess.run([sys.executable, str(ROOT / "scripts/gen_dusk_voids.py"), "--check"], check=True)
    check_lanes()

    # 1. Act I: a full clock with no hole. Act II: the crack, its warning, the bite.
    pb, boss = enter_boss(5, keep_open=True)
    m = pb.memory
    run(pb, 90, no_harvest)
    plain, doors = floor_map(pb), door(pb)
    run(pb, 300, lambda pb: (no_harvest(pb), m.__setitem__(boss + HP, 255)))
    assert not holes(pb), "a black hole in Act I"
    into_act(pb, boss, 1)
    keep = (boss + HP, 190)
    assert until(pb, lambda: holes(pb), 400, lambda pb: away(pb, keep)), "no hole in Act II's link"
    assert m[CLOCK] >= 96 and not m[LINK], "the cracks came before or after the link's warning"
    first = holes(pb)
    assert len(first) == 2 and set(first.values()) == {1}, f"not two cracked: {first}"
    near = min((s for s in range(12) if not step(9 * 8, 11 * 8, s)), key=lambda s: abs(9 * 8 - COL[s & 3] * 8 - 12) + abs(11 * 8 - ROW[s >> 2] * 8 - 12))
    assert near in first, f"no crack nearest the hero: {first}, nearest {near}"
    shot(pb, "voids_marks")
    spot, frames = near, 0
    cx, cy = COL[spot & 3] * 8 + 12, ROW[spot >> 2] * 8 + 12

    def clean(pb):
        """No shot or body may touch the probe: only the hole."""
        for i in range(32):
            e = EN + i * 28
            if m[e] == 1 or (m[e] == 2 and e != boss):
                m[e] = m[e + 1] = 0
        put16(pb, boss + 3, 190 if cx < 110 else 10)
        put16(pb, boss + 7, 30 if cy > 70 else 90)
        m[boss + HP] = 190
        m[boss + 9] = 60                     # no teleport
        put16(pb, DK["since"], 0)

    def stand(pb, fx, fy):
        clean(pb)
        m[PL + 15] = 0
        place_feet(pb, fx, fy)

    # Walked onto while it cracks: it waits, and opens once the hero is off it.
    m[PLAYER_HP] = 10
    for _ in range(WARN * 3):
        stand(pb, cx, cy)
        pb.tick()
        assert holes(pb).get(spot) == 1, "a hole opened under the hero"
    for _ in range(3):
        stand(pb, cx + STEP + 1 if cx < 110 else cx - STEP - 1, cy)
        pb.tick()
    assert holes(pb).get(spot) == 2, "the crack did not open once they were off it"
    run(pb, 1, no_harvest)
    while holes(pb).get(spot) == 1:
        stand(pb, cx, cy)
        pb.tick()
        frames += 1
        assert m[PLAYER_HP] == 10, f"hurt {frames} frames into the warning"
        assert frames < 200, "the crack never opened"
    frames = warned(pb, boss)
    assert frames >= WARN - 2, f"only {frames} frames of warning"
    while not drawn(pb, spot):
        stand(pb, cx, cy)
        pb.tick()
        assert m[PLAYER_HP] == 10 or drawn(pb, spot), "hurt before the hole was drawn"
    shot(pb, "voids_open")
    # Round: the corners and one step outside are free.
    for dx, dy in ((11, 11), (-11, 11), (13, 0), (0, -13), (-13, 0), (0, 13)):
        m[PLAYER_HP] = 8
        for _ in range(8):
            stand(pb, cx + dx, cy + dy)
            pb.tick()
        assert m[PLAYER_HP] == 8, f"bitten {dx},{dy} from the middle"
    assert all(bg(pb, 0, *c) == TILE + k and bg(pb, 1, *c) & 7 == 3
               for k, c in enumerate(cells(spot))), "the hole is not its nine tiles"

    # 1b. One touch: two hearts at once, out of the hole toward open floor, and it
    # closes; no second bite for the i-frames. With two hearts or less half a heart
    # stays, once.
    for start, left in ((10, 10 - DAMAGE), (DAMAGE, 1), (3, 1), (1, 0)):
        if holes(pb).get(spot) != 2:
            assert until(pb, lambda: any(v == 2 and drawn(pb, s) for s, v in holes(pb).items()), 1500,
                         lambda pb: away(pb, keep)), "no hole to touch"
            spot = next(s for s, v in holes(pb).items() if v == 2 and drawn(pb, s))
            cx, cy = COL[spot & 3] * 8 + 12, ROW[spot >> 2] * 8 + 12
        clean(pb)
        place_feet(pb, cx, cy)
        m[PLAYER_HP], m[PL + 15] = start, 0
        pb.tick(2)
        assert m[PLAYER_HP] == left, f"a touch at {start} half-hearts left {m[PLAYER_HP]}, not {left}"
        if not left:
            break
        assert holes(pb).get(spot) != 2, "the hole stayed open"
        for _ in range(40):
            clean(pb)
            pb.tick()
        fx, fy = m[PL + 9] + 8, m[PL + 11] + 12
        assert max(abs(fx - cx), abs(fy - cy)) >= 30, f"spat only to {fx},{fy} from {cx},{cy}"
        assert 16 <= fx <= 208 and 20 <= fy <= 124, f"spat into a wall: {fx},{fy}"
        assert all(max(abs(fx - COL[o & 3] * 8 - 12), abs(fy - ROW[o >> 2] * 8 - 12)) > 11 for o in holes(pb)), "spat into a hole"
        assert m[PLAYER_HP] == left, "a second bite in the flight"
    pb.stop(save=False)
    pb, boss = enter_boss(5, keep_open=True)
    m = pb.memory
    into_act(pb, boss, 1)
    keep = (boss + HP, 190)
    until(pb, lambda: sum(v == 2 for v in holes(pb).values()) >= 2, 1500, lambda pb: away(pb, keep))
    run(pb, 12, lambda pb: away(pb, keep))

    # 2. The Pack leaves the holes as they were.
    before = {c: (bg(pb, 0, *c), bg(pb, 1, *c)) for s, v in holes(pb).items() if v == 2 for c in cells(s)}
    screen = addr("_loop_current_screen")
    for key, want in (("start", 9), ("b", 5)):
        m[PL + 15] = 255
        pb.button_press(key)
        assert until(pb, lambda: m[screen] == want, 200), f"no screen {want}"
        pb.button_release(key)
        run(pb, 30, hold)
    after = {c: (bg(pb, 0, *c), bg(pb, 1, *c)) for c in before
             if any(c in cells(s) for s, v in holes(pb).items() if v == 2)}
    assert after and all(before[c] == v for c, v in after.items()), "the Pack lost a hole"

    # 3. The Harvest's omen: every hole gone, floor and doors as they were.
    until(pb, lambda: 2 in holes(pb).values(), 1200, lambda pb: away(pb, keep))
    force_harvest(pb)
    assert until(pb, lambda: m[DK["mode"]] == 2, 200, hold), "no omen"
    assert not holes(pb), f"holes in the omen: {holes(pb)}"
    assert door(pb) == doors, "the doors kept the holes' colours in the omen"
    gen = [until(pb, lambda: m[DK["mode"]] == 0, 400, lambda pb: (hold(pb), holes(pb) and bad.append(1)))
           for bad in [[]]]
    assert gen[0], "the Harvest never ended"
    pb.stop(save=False)

    # 4. The caps, the lanterns' corners, and the act change.
    most, stays, shots = {}, {}, set()
    for act in (1, 2, 3):
        pb, boss = enter_boss(5, keep_open=True)
        m = pb.memory
        hp = into_act(pb, boss, act)
        assert not holes(pb) and not painted(pb), f"act {act + 1} began with holes"
        peak, spots, since, stay, wide, last = 0, set(), {}, [], 0, {}
        for _ in range(2600):
            away(pb, (boss + HP, hp))
            pb.tick()
            peak = max(peak, len(holes(pb)))
            real = [s for s, v in holes(pb).items() if v == 2 and drawn(pb, s)]
            wide = max(wide, len(real))
            for s, v in holes(pb).items():
                assert v != 2 or last.get(s) == 2 or not step(9 * 8, 11 * 8, s), f"spot {s} opened within a step"
            last = holes(pb)
            if len(real) == CAP[act]:
                assert both_sides(pb), f"act {act + 1}: shut in by {sorted(real)}"
                if wide == CAP[act] and act not in shots:
                    shots.add(act)
                    shot(pb, f"voids_act{act + 1}")
            spots |= set(holes(pb))
            now = {s for s, v in holes(pb).items() if v == 2}
            for s in now:
                since[s] = since.get(s, 0) + 1
            stay += [since.pop(s) for s in list(since) if s not in now]
        if act == 2:                             # his volley pause, slower among many holes
            slow, pause = int(re.search(r"#define DK_HOLES_BEAT (\d+)", DUSK_H).group(1)), boss + 18
            keep4 = (boss + HP, hp)
            assert until(pb, lambda: m[DV_OPEN] >= const("DV_MANY") and 120 < m[pause] < 250, 3000,
                         lambda pb: away(pb, keep4)), "no pause among many holes"
            was, n = m[pause], 0
            while n < 40 and m[DV_OPEN] >= const("DV_MANY"):
                away(pb, keep4)
                pb.tick()
                n += 1
            assert n == 40 and was - m[pause] <= 40 * (256 - slow) / 256 + 3, f"the pause ran {was - m[pause]} of {n}"
        most[act] = peak
        assert peak == CAP[act], f"act {act + 1}: {peak} at once, not {CAP[act]}"
        assert wide == CAP[act], f"act {act + 1}: {wide} open and drawn at once, not {CAP[act]}"
        stays[act] = sorted(stay)[len(stay) // 2]
        assert stays[act] >= 400, f"act {act + 1}: the holes stayed {stay} frames"
        if act == 3:
            shot(pb, "voids_night")
            assert not spots & {0, 3, 8, 11}, f"a hole beside a lantern: {sorted(spots)}"
        if act == 1:
            m[boss + HP] = 120
            until(pb, lambda: m[BOSS_ACT] == 2, 20, no_harvest)
            run(pb, 30, no_harvest)
            assert not holes(pb) and not painted(pb), "the act change left a hole"
            assert door(pb) == doors, "the act change left the doors violet"
        if act == 3:
            # 5. The kill.
            m[boss + HP] = 1
            for _ in range(200):
                hold(pb)
                if m[DK["dead"]]:
                    break
                e = next(EN + i * 28 for i in range(31, -1, -1) if not m[EN + i * 28 + 1] & 1)
                if not m[LINK]:
                    for j in range(28):
                        m[e + j] = 0
                    m[e], m[e + 1] = 1, 0x17
                    put16(pb, e + 3, (m[boss + 3] | m[boss + 4] << 8) + 6)
                    put16(pb, e + 7, (m[boss + 7] | m[boss + 8] << 8) + 6)
                    m[e + 14], m[e + 16], m[e + 25], m[e + 26] = 1, 120, 0xEE, 3
                pb.tick()
            assert m[DK["dead"]], "he did not fall"
            run(pb, 30, hold)
            assert not holes(pb) and door(pb) == doors, "the kill left a hole or violet doors"
            wreck = {(m[DK["wreck_tx"]] + x, m[DK["wreck_ty"]] + y) for x in range(4) for y in range(3)}
            now = floor_map(pb)
            left = [c for s in range(12) for c in cells(s) if c not in wreck and now[c] != plain[c]]
            assert not left, f"the floor is not the room's own again: {left[:4]}"
        pb.stop(save=False)

    # 6. Easy: two at once, half the damage, a longer warning.
    pb, boss = enter_boss(5, keep_open=True, easy=True)
    m = pb.memory
    hp = into_act(pb, boss, 1)
    peak, cracked = 0, 0
    for _ in range(1500):
        away(pb, (boss + HP, hp))
        pb.tick()
        peak = max(peak, len(holes(pb)))
        cracked = max(cracked, max((m[DV["warn"] + i] for i in range(SLOTS)), default=0))
    assert peak == const("DV_CAP_EASY"), f"Easy opened {peak}"
    assert cracked >= const("DV_WARN_EASY") - 2, f"Easy warned {cracked}"
    pb.stop(save=False)

    print(f"[dusk-voids] PASS none in Act I, {frames} frames of warning, two hearts a "
          f"touch inside the round shape only, then out and shut, at most {most[1]}/{most[2]}/{most[3]} (Easy {peak}) for "
          f"{stays[1]}/{stays[2]}/{stays[3]} frames, "
          "lanes two wide with all twelve taken, none by a lantern at Nightfall, none in the "
          "omen, after an act change or the kill; the Pack keeps them")


if __name__ == "__main__":
    main()
