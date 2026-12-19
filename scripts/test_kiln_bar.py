#!/usr/bin/env python3
"""Live-ROM contract for the Kiln King's boss bar v2 (#1580).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
  - Kiln Eruption (the Doom Strike): the pools cool, every chimney smokes,
    three slag islands clear of the body keep the calm (crystal) palette for
    KB_DOOM_OMEN ticks; a hero on an island is spared, a hero in the open
    drops to one heart, and the kiln stands split open after the strike;
  - every floor cell outside the body reaches an island within 3/4 of the
    omen at the slowest hero's pace, wherever the kiln stands;
  - choking all three chimneys in the omen smothers it: no strike, a
    backdraft, and the kiln loses a tenth of its health;
  - Cinderlings: in Act III Cinder Kites hop out of burning pools, two at
    most;
  - Brick Fall: Act IV drops brick slabs (boss_floor BF_COMET) across the
    hero's row.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_kiln_bar.py
"""
import re
from pathlib import Path

from quintra_vram import vram
from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_kiln_king import (ACT, CHIM, DOOR, FIRE_TTL, MODE, ON, T, TX, TY,
                            KC_SMOKE, KM_BACKDRAFT, KM_CRACKED, fuse, map_addr,
                            shot_at)

ROOT = Path(__file__).resolve().parent.parent
BAR_H = (ROOT / "src/game/kiln_bar.h").read_text()
BAR_C = (ROOT / "src/game/kiln_bar.c").read_text()
KILN_H = (ROOT / "src/game/kiln.h").read_text()
SHOTS = ROOT / "tmp"


def const(text, name):
    return int(re.search(rf"#define {name} +(\d+)", text).group(1))


def islands():
    tx = re.search(r"isl_tx\[KB_LAYOUTS\]\[3\] = \{(.*?)\};", BAR_C).group(1)
    ty = re.search(r"isl_ty\[KB_LAYOUTS\]\[3\] = \{(.*?)\};", BAR_C).group(1)
    xs = [list(map(int, g.split(","))) for g in re.findall(r"\{([^{}]*)\}", tx)]
    ys = [list(map(int, g.split(","))) for g in re.findall(r"\{([^{}]*)\}", ty)]
    return [list(zip(a, b)) for a, b in zip(xs, ys)]


OMEN = const(BAR_H, "KB_DOOM_OMEN")
ISL = const(BAR_H, "KB_ISLAND")
KM_DOOM = const(KILN_H, "KM_DOOM")
LAYOUTS = islands()
DOOM = addr("_reach_queue") + 614
HP, IFRAMES = PL + 2, PL + 15
FORCE, LAYOUT = addr("_kb_force"), addr("_kb_layout")
BF_KIND = addr("_bf_kind")
CINDER_KITE = 25
CRYSTAL_PAL = 2
BF_COMET = 4
SLOWEST_PX_PER_FRAME = 0.8


def overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def layout_for(tx, ty):
    body = (tx, ty, 8, 6)
    for k, lay in enumerate(LAYOUTS):
        if all(not overlap((x, y, ISL, ISL), body) for x, y in lay):
            return k
    return None


def reachability():
    """Wherever the kiln stands (TX 2..18, TY 2..9), a layout keeps all three
    islands off its body, and every floor cell walks to one in time."""
    worst = 0
    for tx in range(2, 19):
        for ty in range(2, 10):
            k = layout_for(tx, ty)
            assert k is not None, f"no island layout clears a kiln at {tx},{ty}"
            cells = [(x + i, y + j) for x, y in LAYOUTS[k]
                     for i in range(ISL) for j in range(ISL)]
            for hy in range(1, 16):
                for hx in range(1, 27):
                    if overlap((hx, hy, 1, 1), (tx, ty, 8, 6)):
                        continue
                    worst = max(worst, min(abs(hx - a) + abs(hy - b) for a, b in cells) * 8)
    budget = OMEN * SLOWEST_PX_PER_FRAME
    assert worst <= budget * 0.75, f"an island is {worst} px away, past 3/4 of {budget:.0f} px"
    return worst


def attr(pb, x, y):
    a = map_addr(pb, x, y)
    return vram(pb, 1, a, a + 1)[0]


def hero_at_tile(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def calm(pb, boss):
    for i in range(32):
        e = EN + i * 28
        if e != boss and pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def run(pb, boss, frames, hero=(2, 14)):
    for _ in range(frames):
        pb.memory[HP] = max(pb.memory[HP], 8)
        pb.memory[IFRAMES] = 60
        hero_at_tile(pb, *hero)
        calm(pb, boss)
        pb.tick()


def kites(pb):
    return sum(1 for i in range(32)
               if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1
               and pb.memory[EN + i * 28 + 17] == CINDER_KITE)


def erupt(pb, boss, hero=(2, 14)):
    """Run the idle cycle with the next eruption pinned until the omen."""
    pb.memory[FORCE] = 1
    for _ in range(600):
        run(pb, boss, 1, hero)
        if pb.memory[MODE] == KM_DOOM:
            break
    assert pb.memory[MODE] == KM_DOOM, f"no Kiln Eruption (mode {pb.memory[MODE]})"
    assert pb.memory[DOOM] == 1, f"the eruption has no omen (doom {pb.memory[DOOM]})"
    run(pb, boss, 12, hero)                 # the island cells recolour


def island_tile(pb, k=0):
    lay = LAYOUTS[pb.memory[LAYOUT]]
    x, y = lay[k]
    return x + 1, y + 2


def run_omen(pb, boss, where, hp):
    for f in range(OMEN * 2):
        hero_at_tile(pb, *where)
        pb.memory[IFRAMES] = 0
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = hp
        calm(pb, boss)
        pb.tick()
        if pb.memory[DOOM] != 1:
            return f + 1, pb.memory[HP]
    raise AssertionError("the omen never struck")


def main():
    SHOTS.mkdir(exist_ok=True)
    worst = reachability()
    pb, boss = enter_boss(2, keep_open=True)
    try:
        fuse(pb, boss, (16, 112))
        assert pb.memory[ACT] == 1, f"the fused kiln is not in Act II (act {pb.memory[ACT]})"
        top = pb.memory[boss + 23]

        # 1. The omen: pools cool, chimneys smoke, the islands are calm.
        erupt(pb, boss)
        k = pb.memory[LAYOUT]
        assert k == layout_for(pb.memory[TX], pb.memory[TY]), f"layout {k} for the kiln's place"
        for x, y in LAYOUTS[k]:
            assert attr(pb, x + 1, y + 1) & 7 == CRYSTAL_PAL, f"island {x},{y} is not safe-coloured"
        assert all(pb.memory[FIRE_TTL + i] == 0 for i in range(8)), "a fire pool burns in the omen"
        assert all(pb.memory[CHIM + c] == KC_SMOKE for c in range(3)), "the chimneys are not smoking"
        pb.screen.image.save(SHOTS / "kiln-eruption-omen.png")

        # 2. On an island: spared; the kiln stands split open.
        frames, hp = run_omen(pb, boss, island_tile(pb), 10)
        assert frames + 14 >= OMEN, f"omen {frames + 14} ticks, want {OMEN}"
        assert hp == 10, f"a hero on a slag island was struck: hp {hp}"
        assert pb.memory[MODE] == KM_CRACKED and pb.memory[DOOR] == 1, (
            f"the kiln is not open after the strike (mode {pb.memory[MODE]} door {pb.memory[DOOR]})")
        run(pb, boss, 120)

        # 3. In the open: one heart.
        erupt(pb, boss)
        lay = LAYOUTS[pb.memory[LAYOUT]]
        open_cell = next((x, y) for x in range(2, 26) for y in range(2, 15)
                         if not overlap((x - 1, y - 1, 3, 3), (pb.memory[TX], pb.memory[TY], 8, 6))
                         and not any(overlap((x - 1, y - 1, 3, 3), (a, b, ISL, ISL)) for a, b in lay))
        _, hp = run_omen(pb, boss, open_cell, 10)
        assert hp == 2, f"Kiln Eruption left {hp} half-hearts, want 2"
        run(pb, boss, 120)

        # 4. All three chimneys choked in the omen: smothered.
        erupt(pb, boss)
        hp0 = pb.memory[boss + 14]
        bx, by = pb.memory[TX] * 8, pb.memory[TY] * 8
        for c in range(3):
            shot_at(pb, bx + 17 + c * 15, by + 6)
            run(pb, boss, 4)
        run(pb, boss, 2)
        assert pb.memory[DOOM] != 1, "choked chimneys did not smother the eruption"
        assert pb.memory[MODE] == KM_BACKDRAFT, f"no backdraft (mode {pb.memory[MODE]})"
        chunk = max(1, top // 10)
        assert pb.memory[boss + 14] <= hp0 - chunk + 1, (
            f"the smothered kiln lost nothing: HP {hp0} -> {pb.memory[boss + 14]}")
        run(pb, boss, 12)
        assert pb.memory[DOOM] == 0, "the smothered omen never cleared"
        run(pb, boss, 160)

        # 5. Cinderlings in Act III.
        pb.memory[boss + 14] = top // 2 - 2
        seen = 0
        for _ in range(1400):
            run(pb, boss, 1)
            if pb.memory[ACT] == 2:
                seen = max(seen, kites(pb))
                assert kites(pb) <= 2, f"{kites(pb)} Cinderlings, want 2 at most"
            if seen >= 1 and pb.memory[DOOM] == 0:
                break
        assert pb.memory[ACT] == 2, f"no Act III (act {pb.memory[ACT]})"
        assert seen >= 1, "no Cinderling hopped out of a pool in Act III"
        pb.screen.image.save(SHOTS / "kiln-cinderlings.png")

        # 6. Brick Fall in Act IV.
        pb.memory[boss + 14] = top // 4 - 2
        bricks = False
        for _ in range(900):
            run(pb, boss, 1, (13, 14))
            if pb.memory[ACT] == 3 and BF_COMET in [pb.memory[BF_KIND + i] for i in range(4)]:
                bricks = True
                break
        assert pb.memory[ACT] == 3, f"no Act IV (act {pb.memory[ACT]})"
        assert bricks, "no Brick Fall in Act IV"
        assert kites(pb) == 0, "the Cinderlings outlived Act III"
        pb.screen.image.save(SHOTS / "kiln-brick-fall.png")
        assert pb.memory[ON], "the kiln fell in the test"
    finally:
        pb.stop(save=False)
    print(f"[kiln-bar] PASS Kiln Eruption (islands safe, open -> one heart, the kiln opens, "
          f"choked chimneys smother it), Cinderlings in Act III, Brick Fall in Act IV; "
          f"worst island walk {worst} px of a {OMEN}-tick omen")


if __name__ == "__main__":
    main()
