#!/usr/bin/env python3
"""Briar Crown opens by itself, and its body hurts (#1726, #1751).

1. The body, Normal and Easy. The hero walks onto each kind of live segment
   (straight across, straight down, a corner, the neck, the tip; thorn wall or
   slack vine): every touch costs what boss_touch.c says, grants 60 i-frames
   (Easy 180) and throws the hero off that segment. A hero held against a wall
   goes out the other side. Withered twigs and the neck a burst pulls thin do
   neither.
2. Winded. With the hero idle, an attack that ends 12 s or more after the crown
   last shut leaves it panting in place: a 30-tick tell, shut, then 90 ticks
   open (Easy 135). It happens in all four acts; one that shut a moment ago
   goes straight on.
3. Lightning races down the hedge and opens the crown, for less than any other
   creep but fire's.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_briar_open.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from boss_touch_table import touch_cost, touch_iframes  # noqa: E402
import test_briar_crown as bc  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss, put16  # noqa: E402
from test_briar_acts import DASH, SNAG, TELL, Fight, g16  # noqa: E402

RS_DIFFICULTY = addr("_run_state") + 26
VISIBLE, WITHER = addr("_serpent_tail_visible"), addr("_br_wither")
WALL, STRETCH = addr("_br_wall"), addr("_br_stretch")
PASSES = addr("_loop_frame_counter")
BLOOM, WIND, AUTO = addr("_br_bloom"), addr("_br_wind"), addr("_br_auto_open")
SHUT_AT, TIMER = addr("_br_shut_at"), addr("_run_state") + 7
BURN_SEG = addr("_br_burn_seg")
ENTITIES, ROPE = addr("_entities"), 9
MUZZLE = int(re.search(r"#define SPR_FX_MUZZLE\s+(\d+)", (ROOT / "src/render/tiles.h").read_text())[1])
_COIL = (ROOT / "src/game/briar_coil.c").read_text()
_CROWN = (ROOT / "src/game/briar_crown.c").read_text()


def const(src, name):
    return int(re.search(rf"#define {name}\s+(\d+)", src)[1])


GAP, TELL_T, OPEN = (const(_COIL, n) for n in ("WIND_GAP", "WIND_TELL", "WIND_OPEN"))
SAFE = {0: touch_iframes(False), 1: touch_iframes(True)}
COST = {0: touch_cost(1), 1: touch_cost(1, easy=True)}


def ok(cond, msg):
    assert cond, msg
    print("ok   " + msg)


def paint(pb, cx, cy, tile, attr):
    """One BG map cell, both banks."""
    pb.memory[0, 0x9800 + cy * 32 + cx] = tile
    pb.memory[1, 0x9800 + cy * 32 + cx] = attr


def kinds():
    """One segment of each kind on test_briar_crown's fixed trail."""
    p = [bc.trail_point(i) for i in range(49)]
    row = lambda i: p[i - 1][1] == p[i][1] == p[i + 1][1]  # noqa: E731
    col = lambda i: p[i - 1][0] == p[i][0] == p[i + 1][0]  # noqa: E731
    mid = [i for i in range(10, 44) if 24 < p[i][0] < 190]
    out = {"across": next(i for i in mid if row(i))}
    down = next((i for i in mid if col(i)), None)
    corner = next((i for i in mid if not row(i) and not col(i)), None)
    if down:
        out["down"] = down
    if corner:
        out["corner"] = corner
    out["neck"] = 4
    out["near the tip"] = 47
    out["tip"] = 48
    return out


def touch(pb, boss, seg, side=(0, 0), hold=8, keys=(), runs=False):
    """Walking onto segment seg until it bites: (HP lost, i-frames, px thrown, still on
    it), zeros if it never does. A hit can land a lag frame later, and a frame
    can end inside the throw, so wait for one and let the other finish."""
    x, y = bc.trail_point(seg)
    hx, hy = x - 8 + side[0], y - 12 + side[1]
    pb.memory[PL + 2] = 6
    # Briar's own Ropes wander here too: one on the hero bites first, soaked to
    # 0 for 30 i-frames, and the hedge never gets its turn (#1787's CI).
    for i in range(32):
        e = ENTITIES + i * 28
        if pb.memory[e] == 2 and pb.memory[e + 17] == ROPE:
            pb.memory[e] = pb.memory[e + 1] = 0
    for k in keys:
        pb.button_press(k)
    for n in range(hold):
        bc.pin(pb, boss)
        # Put back every frame, unless they run: put back in the middle of a
        # pass, a runner can be charged for a step they never took.
        if not (runs and n):
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
            pb.memory[PL + 15] = 0
        pb.tick(1, render=True, sound=False)
        moved = max(abs(g16(pb, PL + 9) - hx), abs(g16(pb, PL + 11) - hy))
        if pb.memory[PL + 15] or (not keys and moved >= 8):     # a still hero's throw is free
            break
    safe = pb.memory[PL + 15]
    for k in keys:
        pb.button_release(k)
    if safe:
        pb.tick(2, render=True, sound=False)
    # A frame can end inside the throw, on a way it tries and takes back, and
    # that pass can span frames: read the hero once two whole passes agree.
    nx, ny, seen = g16(pb, PL + 9), g16(pb, PL + 11), pb.memory[PASSES]
    for _ in range(24):
        pb.tick(1, render=True, sound=False)
        safe = max(safe, pb.memory[PL + 15])       # or the hit lands only now
        if (pb.memory[PASSES] - seen & 0xFF) < 2:
            continue
        was, (nx, ny) = (nx, ny), (g16(pb, PL + 9), g16(pb, PL + 11))
        seen = pb.memory[PASSES]
        if was == (nx, ny):
            break
    on = abs(nx + 8 - x) <= 7 and abs(ny + 12 - y) <= 7
    return 6 - pb.memory[PL + 2], safe, abs(nx - hx) + abs(ny - hy), on


SIDES = (((-6, 0), "right"), ((6, 0), "left"), ((0, -6), "down"), ((0, 6), "up"))


def walk_in(pb, boss, seg):
    """The first side a walk onto seg pays from. The strands lie close: from
    another side the walk can lead off the strand next to it, which is free."""
    for side, key in SIDES:
        got = touch(pb, boss, seg, side, 8, (key,))
        if got[0]:
            break
        bc.run(pb, boss, 2)
    return got


def body(easy):
    name = "Easy" if easy else "Normal"
    pb, boss = enter_boss(1, keep_open=True)
    pb.memory[RS_DIFFICULTY] = easy
    pb.memory[BLOOM] = 0
    for i in range(20 * 17):                # open floor round the fixed trail
        if pb.memory[bc.TM + i] not in (0, 3):
            pb.memory[bc.TM + i] = 1
    bc.run(pb, boss, 30)
    pb.memory[STRETCH] = 0
    for wall in (0, 1):
        for kind, seg in kinds().items():
            got = []
            for _ in range(6):
                pb.memory[WALL] = wall
                pb.memory[WITHER] = 0xFF
                got.append(walk_in(pb, boss, seg))
                bc.run(pb, boss, 2)
            # Hemmed in, the throw keeps the best short way it found (boss_touch.c):
            # 2 of 864 walks over 12 start frames, with or without #1910's sky.
            # One of the six may be such a one; it is as safe as the rest.
            far = [g for g in got if g[2] >= 8 and not g[3]]
            ok(all(g[0] == COST[easy] and SAFE[easy] - 1 <= g[1] <= SAFE[easy] for g in got)
               and len(far) >= 5,
               f"{name}, {'thorn wall' if wall else 'slack vine'}, {kind}: every touch costs {COST[easy]}, "
               f"{got[0][1]} i-frames, {len(far)} of 6 thrown {min((g[2] for g in far), default=0)} px clear")
        # #1828: grown over a hero who stands still, it moves them for nothing.
        lost, safe, moved, on = touch(pb, boss, kinds()["across"])
        ok(not lost and not safe and moved >= 8 and not on,
           f"{name}, {'thorn wall' if wall else 'slack vine'}: a still hero goes {moved} px clear, unhurt")
        bc.run(pb, boss, 2)
        # Running along a strand that came up beside them is not walking in.
        ran = []
        for n in range(6):
            ran.append(touch(pb, boss, kinds()["across"], (-3, -6), 6, ("right",), runs=True))
            bc.run(pb, boss, 2 + n)
        ok(all(not g[0] and g[2] >= 8 for g in ran),
           f"{name}: a hero running along it goes {min(g[2] for g in ran)} px clear, unhurt, 6 times of 6")
        bc.run(pb, boss, 12)            # the pad's release, and any dash, are over
    seg = kinds()["across"]
    for what, a, v in (("withered twigs", WITHER, seg - 1), ("the stretched neck", STRETCH, seg + 2)):
        for _ in range(6):
            pb.memory[a] = v
            lost, safe, moved, _ = touch(pb, boss, seg, (0, 0), 1, ())
            assert not lost and not safe and not moved, f"{what} hurt or pushed"
        pb.memory[WITHER], pb.memory[STRETCH] = 0xFF, 0
        print(f"ok   {name}: {what}: no cost, no push")
    # In a corner of rock, both ways out blocked: back through the hedge.
    x, y = bc.trail_point(kinds()["corner"])
    cells = [(x // 8 - 2, y // 8 + dy) for dy in range(-3, 3)] + \
            [(x // 8 + dx, y // 8 + 1) for dx in range(-2, 3)]
    keep = [pb.memory[bc.TM + cy * 20 + cx] for cx, cy in cells]
    got = []
    for _ in range(6):
        for cx, cy in cells:
            pb.memory[bc.TM + cy * 20 + cx] = 2             # BGT_WALL
        pb.memory[WITHER], pb.memory[WALL] = 0xFF, 0
        got.append(touch(pb, boss, kinds()["corner"]))
    for (cx, cy), v in zip(cells, keep):
        pb.memory[bc.TM + cy * 20 + cx] = v
    if "-v" in sys.argv:
        print(got)
    ok(all(g[2] >= 8 and not g[3] for g in got),
       f"{name}: in a corner of rock it still throws the hero clear ({min(g[2] for g in got)} px)")
    # Live thorn where the throw would land: it goes another way (#1785).
    seg = kinds()["across"]
    x, y = bc.trail_point(seg)
    for way in (-1, 1):
        plain = touch(pb, boss, seg, side=(0, way * 3))
        ly = g16(pb, PL + 11) + 12
        spots = [((x >> 3) + dx, (ly >> 3) + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        spots = [c for c in spots if abs(c[1] * 8 + 4 - y) > 12]
        old = [bc.vram_cell(pb, c) for c in spots]
        for cx, cy in spots:
            paint(pb, cx, cy, 9, 6 | 8)          # BR_T_DEAD on ATTR_LIVE
        # Many a touch ends before the hedge's turn (0 px), and the odd one is
        # read between two throws: of eight starts, judge those that threw.
        tries = []
        for n in range(8):
            got = touch(pb, boss, seg, side=(0, way * 3))
            cell = ((g16(pb, PL + 9) + 8) >> 3, (g16(pb, PL + 11) + 12) >> 3)
            tries.append((got[2], cell))
            assert not got[0], (plain, got)
            bc.run(pb, boss, n + 1)
        for c, (t, a) in zip(spots, old):
            paint(pb, *c, t, a)
        assert plain[2] >= 8 and not plain[0], plain
        far = [c for px, c in tries if px >= 8]
        onto = sum(c in spots for c in far)
        ok(len(far) - onto >= 2 and onto <= 1,
           f"{name}: thorn on the {'upper' if way < 0 else 'lower'} side, {len(far) - onto} of {len(far)} throws land elsewhere {tries}")
    # Live thorn on every side: the free throw ends on it, with time to leave.
    spots = [((x >> 3) + dx, (y >> 3) + dy) for dx in range(-4, 5) for dy in range(-4, 5)]
    old = [bc.vram_cell(pb, c) for c in spots]
    for c in spots:
        paint(pb, *c, 9, 6 | 8)
    lost, safe, _, _ = touch(pb, boss, seg)   # the most it granted: they run out
    for c, (t, a) in zip(spots, old):
        paint(pb, *c, t, a)
    ok(not lost and 28 <= safe <= 30, f"{name}: thorn all round costs nothing at once, {safe} i-frames")
    # Against a wall: out the other side.
    x, y = bc.trail_point(kinds()["down"])
    cells = [((x + 12) // 8 + dx, y // 8 + dy) for dx in (0, 1) for dy in (-2, -1, 0, 1)]
    keep = [pb.memory[bc.TM + cy * 20 + cx] for cx, cy in cells]
    got = []
    for _ in range(8):
        for cx, cy in cells:
            pb.memory[bc.TM + cy * 20 + cx] = 0
        pb.memory[WITHER], pb.memory[WALL] = 0xFF, 0
        got.append(touch(pb, boss, kinds()["down"], side=(0, 0)))
    for (cx, cy), v in zip(cells, keep):
        pb.memory[bc.TM + cy * 20 + cx] = v
    if "-v" in sys.argv:
        print(got, bc.trail_point(kinds()["down"]), cells)
    ok(all(not g[3] for g in got if g[2] >= 8) and any(g[2] >= 8 for g in got),
       f"{name}: with a wall on one side it goes out the other")
    pb.stop(save=False)


def winded(easy):
    name = "Easy" if easy else "Normal"
    f = Fight()
    pb, boss, m = f.pb, f.boss, f.pb.memory
    m[RS_DIFFICULTY] = easy
    want = OPEN + OPEN // 2 if easy else OPEN
    m[addr("_bb_force")] = 0xFF                        # no Doom Strike
    f.hero = (196, 104)
    for act in range(4):
        hp = f.set_act(act) if act else f.max
        f.full_growth(hp)
        for fresh in (True, False):
            for _ in range(400):                       # whatever runs, ends
                m[BLOOM] = min(m[BLOOM], 1)
                m[addr("_br_unwinds")] = 0
                f.tick(hp=hp)
                if m[boss + 15] == 2 and not m[BLOOM]:
                    break
            now = m[TIMER]
            m[SHUT_AT] = now if fresh else (now - GAP) & 0xFF
            f.constrict_end(hp)
            state, tell, opened = m[boss + 15], 0, 0
            for _ in range(700):
                m[WITHER] = 1                          # no snag, no lash
                if fresh and m[boss + 15] in (TELL, DASH):
                    m[SHUT_AT] = m[TIMER]
                f.tick(hp=hp)
                state = m[boss + 15]
                if state == SNAG and not m[BLOOM]:
                    tell += 1
                elif m[BLOOM]:
                    opened += 1
                    assert m[AUTO], "it opened, but not by itself"
                elif state == 2:
                    break
            if fresh:
                ok(not opened and not tell, f"{name}, act {act + 1}: just shut, it goes straight on")
            else:
                ok(TELL_T - 2 <= tell <= TELL_T * 2 and want - 2 <= opened <= want * 2,
                   f"{name}, act {act + 1}: it pants {tell} frames shut, then hangs open {opened}")
    pb.stop(save=False)


def lightning():
    import test_briar_reach as br
    pb, boss = enter_boss(1, keep_open=True)
    for i in range(20 * 17):
        if pb.memory[bc.TM + i] not in (0, 3):
            pb.memory[bc.TM + i] = 1
    pb.memory[boss + 14] = 200
    bc.run(pb, boss, 20)
    took = {}
    for elem, name in ((br.ELEM_LIGHTNING, "lightning"), (br.ELEM_ICE, "ice")):
        br.fresh(pb, boss)
        bc.run(pb, boss, 130)
        br.fire(pb, boss, bc.cell_of(20), element=elem)
        assert pb.memory[BURN_SEG], f"{name} lit nothing"
        n, flames = 0, 0
        while pb.memory[BURN_SEG] and n < 400:
            bc.run(pb, boss, 1)
            n += 1
            flames += any(pb.memory[EN + i * 28] == 4 and pb.memory[EN + i * 28 + 12] == MUZZLE
                          for i in range(32))
        assert flames, f"{name}'s front shows no flames"
        assert pb.memory[BLOOM], f"{name} did not open the crown"
        took[name] = n
    ok(took["lightning"] * 2 < took["ice"],
       f"lightning runs 20 segments to the crown in {took['lightning']} frames, ice in {took['ice']}")
    want = const(_CROWN, "BLOOM_LIGHTNING")
    ok(want < min(const(_CROWN, f"BLOOM_{e}") for e in ("ICE", "POISON", "SHADOW")),
       f"and opens it for less than ice, poison or shadow ({want} ticks)")
    pb.stop(save=False)


def main():
    for easy in (0, 1):
        body(easy)
        winded(easy)
    lightning()
    print("[briar-open] PASS")


if __name__ == "__main__":
    main()
