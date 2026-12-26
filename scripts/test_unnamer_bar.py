#!/usr/bin/env python3
"""Live-ROM contract for The Unnamer's boss bar v2 (#1585).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
  - World Collapse becomes the Doom Strike once in Acts II and III (twice in
    Act IV): the announced corner keeps the calm (crystal) palette through
    the omen; there the hero is spared, in the open they drop to one heart;
  - tearing a tenth of its health away during the omen breaks the Collapse:
    no strike, and the blast deals nothing;
  - Falling Stars (boss_floor BF_COMET) from Act II, Void Rifts (BF_VOID)
    from Act III;
  - Void Halos join at Act II, two at most.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_unnamer_bar.py
"""
import re
from pathlib import Path

from quintra_vram import vram
from test_boss_identity import EN, PL, addr, enter_boss, put16

ROOT = Path(__file__).resolve().parent.parent
BAR_H = (ROOT / "src/game/unnamer_bar.h").read_text()
CORNER = int(re.search(r"#define UB_CORNER +(\d+)", BAR_H).group(1))
SHOTS = ROOT / "tmp"
DOOM = addr("_reach_queue") + 614
HP, IFRAMES = PL + 2, PL + 15
FORCE = addr("_ub_force")
ACT = addr("_boss_act")
BF_KIND = addr("_bf_kind")
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
VOID_HALO = 31
BF_VOID, BF_COMET = 3, 4
CRYSTAL_PAL = 2
W, H = 28, 17


def attr(pb, x, y):
    a = 0x9800 + ((pb.memory[ORIGIN_Y] + y) & 31) * 32 + ((pb.memory[ORIGIN_X] + x) & 31)
    return vram(pb, 1, a, a + 1)[0]


def hero_at_tile(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def calm(pb, boss):
    for i in range(32):
        e = EN + i * 28
        if e != boss and pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def run(pb, boss, frames, hp=None, hero=(4, 8)):
    for _ in range(frames):
        pb.memory[HP] = max(pb.memory[HP], 8)
        pb.memory[IFRAMES] = 60
        if hp is not None:
            pb.memory[boss + 14] = hp
        if hero:
            hero_at_tile(pb, *hero)
        calm(pb, boss)
        pb.tick()


def halos(pb):
    return sum(1 for i in range(32)
               if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1
               and pb.memory[EN + i * 28 + 17] == VOID_HALO)


def corner_rect(pb):
    tx, ty, w, h = (pb.memory[DOOM + 4 + j] for j in range(4))
    return tx, ty, w, h


def collapse(pb, boss, hp):
    """Pin the next Collapse to be the doom and run until its omen."""
    pb.memory[FORCE] = 1
    for _ in range(900):
        run(pb, boss, 1, hp)
        if pb.memory[DOOM] == 1:
            break
    assert pb.memory[DOOM] == 1, f"no Doom Strike Collapse (doom {pb.memory[DOOM]})"
    assert pb.memory[DOOM + 3] == 1, f"{pb.memory[DOOM + 3]} safe rects, want the one corner"
    run(pb, boss, 4, hp)


def run_omen(pb, boss, hp, where, start_hp=10):
    for n in range(400):
        hero_at_tile(pb, *where)
        pb.memory[IFRAMES] = 0
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = start_hp
        pb.memory[boss + 14] = hp
        calm(pb, boss)
        pb.tick()
        if pb.memory[DOOM] != 1:
            return n + 1, pb.memory[HP]
    raise AssertionError("the omen never struck")


def main():
    SHOTS.mkdir(exist_ok=True)
    pb, boss = enter_boss(8, keep_open=True)
    try:
        top = pb.memory[boss + 23] or pb.memory[boss + 14]
        hp = top * 3 // 4 - 2
        run(pb, boss, 120, hp)
        assert pb.memory[ACT] == 1, f"no Act II (act {pb.memory[ACT]})"
        n = halos(pb)
        assert 1 <= n <= 2, f"Act II brought {n} Void Halos, want 1-2"

        # 1. Falling Stars in Act II.
        stars = False
        for _ in range(450):
            run(pb, boss, 1, hp)
            if BF_COMET in [pb.memory[BF_KIND + k] for k in range(4)]:
                stars = True
                break
        assert stars, "no Falling Stars in Act II"
        pb.screen.image.save(SHOTS / "unnamer-falling-stars.png")

        # 2. The doom Collapse: the corner is calm; there the hero is spared.
        collapse(pb, boss, hp)
        tx, ty, w, h = corner_rect(pb)
        assert (w, h) == (CORNER, CORNER), (w, h)
        assert attr(pb, tx + 2, ty + 2) & 7 == CRYSTAL_PAL, "the safe corner is not safe-coloured"
        assert halos(pb) == 0, "the Halos outlived the omen"
        pb.screen.image.save(SHOTS / "unnamer-collapse-omen.png")
        frames, got = run_omen(pb, boss, hp, (tx + 2, ty + 2))
        assert frames + 4 >= 150, f"omen {frames + 4} ticks, want 150"
        run(pb, boss, 30, hp, None)
        assert got == 10, f"a hero in the safe corner was struck: hp {got}"
        run(pb, boss, 200, hp)

        # 3. In the open: one heart.
        collapse(pb, boss, hp)
        tx, ty, w, h = corner_rect(pb)
        spot = (14, 8)
        assert not (tx <= spot[0] < tx + w and ty <= spot[1] < ty + h)
        _, got = run_omen(pb, boss, hp, spot)
        assert got == 2, f"the doom Collapse left {got} half-hearts, want 2"
        run(pb, boss, 200, hp)

        # 4. A tenth of its health torn away in the omen breaks it.
        collapse(pb, boss, hp)
        cut = hp - top // 10 - 2
        # Off the body: touching it costs a heart and pauses the fight (#1828).
        tx, ty, w, h = corner_rect(pb)
        spot = next(c for c in ((14, 13), (6, 13), (21, 13))
                    if not (tx <= c[0] < tx + w and ty <= c[1] < ty + h))
        hero_at_tile(pb, *spot)
        pb.memory[HP] = 10
        pb.memory[IFRAMES] = 0
        pb.memory[boss + 14] = cut
        pb.tick()
        pb.tick()
        assert pb.memory[DOOM] != 1, "a torn Unnamer kept its Collapse"
        pb.memory[FORCE] = 0xFF            # the blast alone: no star, no rift,
        blast = 0                          # and no curtain after it (#1766)
        for _ in range(200):
            hero_at_tile(pb, *spot)
            pb.memory[IFRAMES] = 0
            pb.memory[boss + 14] = cut
            calm(pb, boss)
            pb.tick()
            blast += pb.memory[boss + 21] != 1
            if blast > 20:
                break
        assert blast > 20, "the broken Collapse never went off"
        pb.memory[FORCE] = 0
        assert pb.memory[HP] == 10, f"the broken Collapse still hit: hp {pb.memory[HP]}"

        # 5. Void Rifts in Act III.
        hp = top // 2 - 2
        rifts = False
        for _ in range(900):
            run(pb, boss, 1, hp, (14, 8))
            if pb.memory[ACT] == 2 and BF_VOID in [pb.memory[BF_KIND + k] for k in range(4)]:
                rifts = True
                break
        assert pb.memory[ACT] == 2, f"no Act III (act {pb.memory[ACT]})"
        assert rifts, "no Void Rift in Act III"
        pb.screen.image.save(SHOTS / "unnamer-void-rift.png")
    finally:
        pb.stop(save=False)
    print("[unnamer-bar] PASS doom Collapse (corner safe, open -> one heart, a torn Unnamer "
          "breaks it), Falling Stars in Act II, Void Rift in Act III, Void Halos at Act II")


if __name__ == "__main__":
    main()
