#!/usr/bin/env python3
"""Live-ROM contract for Briar Crown's boss bar v2 (#1579).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
  - Crown of Thorns (the Doom Strike) ends an Act II+ constrict in place of
    the lunge: the crown holds, two rose patches of plain floor clear of
    the hedge and the crown keep the calm (crystal) palette for
    BB_DOOM_OMEN ticks; on a patch the hero is spared, in the open they
    drop to one heart, and the crown then stands open, tangled;
  - the nearer patch is in reach: within 3/4 of the omen at the slowest
    hero's pace;
  - popping a ripe bud in the omen wilts it: no strike, the crown blooms;
  - Bramble Creep: from Act II thorns grow out of the wall nearest the hero
    (dry twigs, then live hedge-coloured thorn), bite the hero standing in
    them, recede after BB_CREEP_HOLD and give the floor back; in Act IV two
    walls at once;
  - Budlings: Bramble Sprites hatch from the hedge in Acts II-III, two at
    most.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_briar_bar.py
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, put16
from test_briar_acts import ACT, Fight, clear_shots
from test_briar_crown import (BLOOM, BUD_GAP, BUD_PHASE, BUD_X, BUD_Y, RIPE,
                              WITHER, shot_at, vram_cell)

ROOT = Path(__file__).resolve().parent.parent
BAR_H = (ROOT / "src/game/briar_bar.h").read_text()
SHOTS = ROOT / "tmp"


def const(name):
    return int(re.search(rf"#define {name} +(\d+)", BAR_H).group(1))


OMEN, ROSE = const("BB_DOOM_OMEN"), const("BB_ROSE")
HOLD = const("BB_CREEP_HOLD")
DOOM = addr("_reach_queue") + 614
HP, IFRAMES = PL + 2, PL + 15
FORCE = addr("_bb_force")
ROSE_TX, ROSE_TY = addr("_bb_rose_tx"), addr("_bb_rose_ty")
PHASE, SIDE, CREEP_T = addr("_bb_phase"), addr("_bb_side"), addr("_bb_creep_t")
ST_SNAG, ST_DOOM = 5, 7
BBC_HOLD = 3
BRAMBLE_SPRITE = 27
CRYSTAL_PAL = 2
ATTR_LIVE = 0x0E
SLOWEST_PX_PER_FRAME = 0.8


def hero_at_tile(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def feet(pb):
    x = pb.memory[PL + 9] | pb.memory[PL + 10] << 8
    y = pb.memory[PL + 11] | pb.memory[PL + 12] << 8
    return (x + 8) >> 3, (y + 12) >> 3


def roses(pb):
    return [(pb.memory[ROSE_TX + k], pb.memory[ROSE_TY + k]) for k in range(2)]


def sprites(pb):
    return sum(1 for i in range(32)
               if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1
               and pb.memory[EN + i * 28 + 17] == BRAMBLE_SPRITE)


def erupt(f, hp, wither=True):
    """End a constrict with the eruption pinned: the crown holds in its omen."""
    pb = f.pb
    pb.memory[CREEP_T] = 250
    pb.memory[FORCE] = 1
    # The constrict's last ticks (Fight.constrict_end's, with room for a
    # braced hedge: a ripe bud halves the crown's pace).
    pb.memory[f.boss + 15] = 1
    pb.memory[f.boss + 10] = 3
    for _ in range(20):
        if wither:
            pb.memory[WITHER] = 1
        f.tick(hp=hp)
        if pb.memory[f.boss + 15] != 1:
            break
    st = pb.memory[f.boss + 15]
    assert st == ST_DOOM, f"the constrict ended in state {st}, not Crown of Thorns"
    assert pb.memory[DOOM] == 1, f"no omen (doom {pb.memory[DOOM]})"
    f.tick(6, hp=hp)                       # the patch cells recolour


def run_omen(f, hp, where, start_hp=10, wither=True):
    pb = f.pb
    for n in range(OMEN * 2):
        hero_at_tile(pb, *where)
        pb.memory[IFRAMES] = 0
        if wither:
            pb.memory[WITHER] = 1
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = start_hp
        clear_shots(pb, f.boss)
        pb.memory[f.boss + 14] = hp
        pb.tick(1, render=True, sound=False)
        if pb.memory[DOOM] != 1:
            return n + 1, pb.memory[HP]
    raise AssertionError("the omen never struck")


def main():
    SHOTS.mkdir(exist_ok=True)
    f = Fight()
    pb, boss = f.pb, f.boss
    try:
        f.hero = (40, 100)
        hp = f.set_act(1)
        f.full_growth(hp)

        # 1. The omen: the crown holds, two calm rose patches.
        f.hero = None
        hero_at_tile(pb, 4, 13)
        erupt(f, hp)
        assert pb.memory[boss + 15] == ST_DOOM, "the crown left its omen"
        (ax, ay), (bx, by) = roses(pb)
        for x, y in ((ax, ay), (bx, by)):
            _, a = vram_cell(pb, (x + 1, y + 1))
            assert a & 7 == CRYSTAL_PAL, f"rose patch {x},{y} is not safe-coloured ({a:#x})"
        hx, hy = feet(pb)
        walk = min(abs(hx - x) + abs(hy - y) for x in range(ax, ax + ROSE)
                   for y in range(ay, ay + ROSE)) * 8
        budget = OMEN * SLOWEST_PX_PER_FRAME
        assert walk <= budget * 0.75, f"the nearer rose is {walk} px away, past 3/4 of {budget:.0f}"
        pb.screen.image.save(SHOTS / "briar-thorns-omen.png")

        # 2. On a rose: spared; the crown stands open after.
        frames, got = run_omen(f, hp, (ax + 1, ay + 2))
        assert frames + 6 >= OMEN, f"omen {frames + 6} ticks, want {OMEN}"
        assert got == 10, f"a hero on a rose was struck: hp {got}"
        assert pb.memory[boss + 15] == ST_SNAG and pb.memory[BLOOM] > 0, (
            f"the crown is not open after the strike (state {pb.memory[boss + 15]}, "
            f"bloom {pb.memory[BLOOM]})")
        f.tick(150, hp=hp)

        # 3. In the open: one heart.
        hero_at_tile(pb, 4, 13)
        erupt(f, hp)
        (ax, ay), (bx, by) = roses(pb)
        cx, cy = (pb.memory[boss + 3] + 8) >> 3, (pb.memory[boss + 7] + 8) >> 3
        spot = next((x, y) for y in range(2, 15) for x in range(2, 26)
                    if all(not (rx - 1 <= x <= rx + ROSE and ry - 1 <= y <= ry + ROSE)
                           for rx, ry in ((ax, ay), (bx, by)))
                    and abs(x - cx) + abs(y - cy) > 6
                    and vram_cell(pb, (x, y))[1] & 0x0F == 0)
        _, got = run_omen(f, hp, spot)
        assert got == 2, f"Crown of Thorns left {got} half-hearts, want 2"
        f.tick(150, hp=hp)

        # 4. A ripe bud popped in the omen wilts the thorns.
        pb.memory[WITHER] = 0xFF
        pb.memory[BUD_GAP] = 0
        f.hero = (40, 100)
        def ripe_bud():
            for k in range(3):
                x, y = pb.memory[BUD_X + k], pb.memory[BUD_Y + k]
                if pb.memory[BUD_PHASE + k] == RIPE and 2 <= x <= 25 and 2 <= y <= 14:
                    return k
            return None
        k = None
        for _ in range(1500):
            pb.memory[CREEP_T] = 250
            pb.memory[BUD_GAP] = 0
            f.tick(hp=hp)
            k = ripe_bud()
            if k is not None:
                break
        assert k is not None, "no bud ripened clear of the walls"
        f.hero = None
        hero_at_tile(pb, 4, 13)
        erupt(f, hp, wither=False)
        assert pb.memory[BUD_PHASE + k] == RIPE, "the bud was lost at the omen"
        bud = (pb.memory[BUD_X + k], pb.memory[BUD_Y + k])
        for _ in range(3):
            e = shot_at(pb, bud[0] * 8 + 4, bud[1] * 8 + 4)
            f.tick(6, hp=hp)
            pb.memory[e] = pb.memory[e + 1] = 0
        f.tick(2, hp=hp)
        assert pb.memory[DOOM] != 1, "the popped bud did not wilt Crown of Thorns"
        assert pb.memory[boss + 15] == ST_SNAG and pb.memory[BLOOM] > 60, (
            f"the wilted crown is not open (state {pb.memory[boss + 15]}, bloom {pb.memory[BLOOM]})")
        f.tick(200, hp=hp)
        assert pb.memory[DOOM] == 0, "the wilted omen never cleared"

        # 5. Bramble Creep from the nearest wall: it bites, then recedes.
        f.hero = (100, 24)                    # beside the north wall
        pb.memory[CREEP_T] = 1
        bitten, band = False, None
        for _ in range(HOLD + 160):
            f.tick(safe=False, hp=hp)
            pb.memory[HP] = 10
            if pb.memory[PHASE] == BBC_HOLD:
                if band is None:
                    band = feet(pb)
                    assert pb.memory[SIDE] == 0, f"the creep came from side {pb.memory[SIDE]}, not north"
                    _, a = vram_cell(pb, band)
                    assert a == ATTR_LIVE, f"the thorn under the hero is {a:#x}, not live hedge"
                    pb.screen.image.save(SHOTS / "briar-bramble-creep.png")
                pb.memory[IFRAMES] = 0
                f.tick(safe=False, hp=hp)
                if pb.memory[HP] < 10:
                    bitten = True
            if band and pb.memory[PHASE] == 0:
                break
        assert band, "no Bramble Creep in Act II"
        assert bitten, "the thorns never bit the hero standing in them"
        f.hero = (40, 100)
        f.tick(4, hp=hp)
        _, a = vram_cell(pb, band)
        assert a & 0x0F == 0, f"the floor did not come back after the creep ({a:#x})"

        # 6. Budlings in Act II.
        seen = 0
        for _ in range(700):
            pb.memory[CREEP_T] = 250
            f.tick(hp=hp)
            n = sprites(pb)
            assert n <= 2, f"{n} Budlings, want 2 at most"
            seen = max(seen, n)
            if seen:
                break
        assert seen, "no Budling hatched in Act II"

        # 7. Act IV: two walls at once; the Budlings are gone.
        f.hero = (100, 24)
        hp = f.set_act(3)
        assert sprites(pb) == 0, "the Budlings outlived Act III"
        pb.memory[CREEP_T] = 1
        both = False
        for _ in range(120):
            f.tick(hp=hp)
            if pb.memory[PHASE] and pb.memory[PHASE + 1]:
                both = True
                break
        assert both, "Act IV's creep came from one wall"
    finally:
        pb.stop(save=False)
    print(f"[briar-bar] PASS Crown of Thorns (roses safe, open -> one heart, the crown opens, "
          f"a popped bud wilts it), Bramble Creep bites and recedes (two walls in Act IV), "
          f"Budlings in Act II; rose walk {walk} px of a {OMEN}-tick omen")


if __name__ == "__main__":
    main()
