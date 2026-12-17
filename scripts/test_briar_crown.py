#!/usr/bin/env python3
"""Briar Crown (#1467): buds, pruning, withering and regrowth on the live ROM.

The hedge is pinned every frame to a fixed shape (a column, then two rows),
so trail segment k always sits on a known 8x8 cell. Stationary player shots
probe it: the hedge and buds retire a shot that stands on a live cell, and
a shot on a withered cell lives on.

1. A bud swells on segment 24 (VRAM bank-1 tile 52, hedge palette), then
   ripens (53).
2. A shot on the swelling bud is taken but not counted.
3. Three shots on the ripe bud pop it: the hedge withers from segment 24
   (dead-twig tiles 9..11, floor palette, bank 1), and the crown blooms.
4. While it blooms, a shot on the crown does damage; withered cells let
   shots through and never lash, and live hedge still blocks and lashes.
5. The withered hedge regrows one segment per 16 ticks back to whole.
6. Burn (way to win 3): a fire shot on live hedge lights it. The front
   creeps to the crown, one segment per 8 ticks; there the crown blooms,
   catches the burn status and loses HP, and the burnt hedge withers.
   A plain shot lights nothing.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_briar_crown.py
"""
from test_boss_identity import addr, enter_boss, put16, EN, PL, TM
from quintra_vram import vram

TAIL_X, TAIL_Y = addr("_serpent_tail_x"), addr("_serpent_tail_y")
VISIBLE, DIRTY = addr("_serpent_tail_visible"), addr("_serpent_body_dirty")
LIVE, CELLS = addr("_serpent_body_live"), addr("_serpent_body_cells")
BLOOM, WITHER = addr("_br_bloom"), addr("_br_wither")
BUD_SEG, BUD_PHASE = addr("_br_bud_seg"), addr("_br_bud_phase")
BUD_X, BUD_Y = addr("_br_bud_x"), addr("_br_bud_y")
BUD_GAP, BUD_HITS = addr("_br_bud_gap"), addr("_br_bud_hits")
HEAD_X, HEAD_Y = 112, 16
SWELL, RIPE = 1, 2
T_BUD, T_DEAD = 52, 9


def trail_point(i):
    """Segment i of the pinned hedge: down column x=76 (cells 9, 4..14),
    right along y=116 (row 14) from x=84, then left along y=124 (row 15)."""
    if i <= 11:
        return 76, 36 + 8 * (i - 1)
    if i <= 28:
        return 76 + 8 * (i - 11), 116
    return 212 - 8 * (i - 29), 124


def cell_of(i):
    x, y = trail_point(i)
    return x >> 3, y >> 3


def pin(pb, boss):
    put16(pb, boss + 3, HEAD_X)
    put16(pb, boss + 7, HEAD_Y)
    pb.memory[boss + 15] = 0
    pb.memory[boss + 10] = 200        # feed cue timer: never reach a turn
    pb.memory[TAIL_X] = HEAD_X + 12
    pb.memory[TAIL_Y] = HEAD_Y + 12
    for i in range(1, 49):
        x, y = trail_point(i)
        pb.memory[TAIL_X + i] = x
        pb.memory[TAIL_Y + i] = y
    pb.memory[VISIBLE] = 48
    for i in range(32):               # no hostile shots in the fixture
        e = EN + i * 28
        if e != boss and pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def run(pb, boss, frames, hero=(16, 64), safe=True):
    """safe: the hero has i-frames. Otherwise they are cleared every frame,
    so contact lashes every frame and the #661 soak (27% on stage 2, the
    remainder carried) still shows a loss within a few lashes."""
    for _ in range(frames):
        pin(pb, boss)
        put16(pb, PL + 9, hero[0])
        put16(pb, PL + 11, hero[1])
        pb.memory[PL + 15] = 120 if safe else 0
        pb.tick(1, render=True, sound=False)


BURN_SEG = addr("_br_burn_seg")
STATUS_KIND = addr("_enemy_status_kind")
QSTATUS_BURN = 2


def shot_at(pb, px, py, element=0):
    """A stationary player shot whose hit point is pixel (px, py)."""
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 0:
            break
    else:
        raise AssertionError("no free entity slot")
    for k in range(28):
        pb.memory[e + k] = 0
    pb.memory[e] = 1                  # ENT_PROJECTILE
    pb.memory[e + 1] = 0x11           # EF_ACTIVE | EF_PLAYER_PROJ
    put16(pb, e + 3, px - 3)          # hitbox 0x77: centre +3, +3
    put16(pb, e + 7, py - 3)
    pb.memory[e + 12] = 33
    pb.memory[e + 13] = 2
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 60
    pb.memory[e + 18] = element       # ai_data[1]: the shot's element bits
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 4
    return e


def shot_alive(pb, e):
    return pb.memory[e] == 1 and pb.memory[e + 1] & 0x01


def fire(pb, boss, cell, frames=6, element=0):
    e = shot_at(pb, cell[0] * 8 + 4, cell[1] * 8 + 4, element)
    run(pb, boss, frames)
    alive = shot_alive(pb, e)
    pb.memory[e] = pb.memory[e + 1] = 0
    return alive


def vram_cell(pb, cell):
    """(tile id, attr) of the BG map cell. Read both VRAM banks without
    touching VBK: a write there can land the game's next upload in the
    wrong bank (#1276, #1307)."""
    a = 0x9800 + cell[1] * 32 + cell[0]
    return vram(pb, 0, a, a + 1)[0], vram(pb, 1, a, a + 1)[0]


def live(pb, cell):
    x, y = cell
    return bool(pb.memory[LIVE + y * 4 + (x >> 3)] & (1 << (x & 7)))


def main():
    pb, boss = enter_boss(1, keep_open=True)
    for i in range(20 * 17):
        if pb.memory[TM + i] not in (0, 3):
            pb.memory[TM + i] = 1
    pb.memory[boss + 14] = 200
    run(pb, boss, 20)
    assert pb.memory[WITHER] == 0xFF, f"hedge withered at start: {pb.memory[WITHER]}"
    assert pb.memory[BLOOM] == 0, "crown open at start"

    # 1. A bud swells on segment 24, then ripens.
    pb.memory[BUD_GAP] = 0
    run(pb, boss, 12)
    assert pb.memory[BUD_PHASE] == SWELL and pb.memory[BUD_SEG] == 24, (
        "no swelling bud", pb.memory[BUD_PHASE], pb.memory[BUD_SEG])
    bud = cell_of(24)
    assert (pb.memory[BUD_X], pb.memory[BUD_Y]) == bud, (
        "bud not on its segment's cell", pb.memory[BUD_X], pb.memory[BUD_Y], bud)
    tile, attr = vram_cell(pb, bud)
    assert tile == T_BUD and attr == 0x0E, f"swelling bud drawn as {tile}/{attr:#x}"

    # 2. A shot on the swelling bud is taken, not counted.
    assert not fire(pb, boss, bud), "the bud let a shot through"
    assert pb.memory[BUD_HITS] == 0, "an unripe bud counted a hit"

    for _ in range(200):
        run(pb, boss, 1)
        if pb.memory[BUD_PHASE] == RIPE:
            break
    assert pb.memory[BUD_PHASE] == RIPE, "the bud never ripened"
    run(pb, boss, 4)
    tile, attr = vram_cell(pb, bud)
    assert tile == T_BUD + 1 and attr == 0x0E, f"ripe bud drawn as {tile}/{attr:#x}"

    # 3. Three hits pop it: the hedge withers from 24 and the crown blooms.
    hp = pb.memory[boss + 14]
    for n in range(3):
        assert not fire(pb, boss, bud), f"ripe bud let shot {n} through"
    assert pb.memory[BUD_PHASE] == 0, "the bud survived three hits"
    assert pb.memory[WITHER] == 24, f"withered from {pb.memory[WITHER]}, not 24"
    assert pb.memory[BLOOM] > 30, f"crown bloom {pb.memory[BLOOM]} after a prune"
    assert pb.memory[boss + 14] == hp, "a bud hit damaged the crown"
    run(pb, boss, 4)
    dead = cell_of(30)
    assert not live(pb, dead), "a withered cell still counts as live hedge"
    tile, attr = vram_cell(pb, dead)
    assert T_DEAD <= tile <= T_DEAD + 2 and attr == 0x08, (
        f"withered cell drawn as {tile}/{attr:#x}")
    living = cell_of(15)
    assert live(pb, living), "the prune withered hedge before the bud"
    tile, _ = vram_cell(pb, living)
    assert 55 <= tile <= 63, f"live hedge drawn as {tile}"

    # 4. While it blooms the crown takes damage; withered cells pass shots;
    # live hedge still blocks.
    pb.memory[BLOOM] = 60
    e = shot_at(pb, HEAD_X + 6, HEAD_Y + 6)     # inside hitbox 0xDD (13x13)
    run(pb, boss, 8)
    assert pb.memory[boss + 14] < hp, "the blooming crown took no damage"
    pb.memory[e] = pb.memory[e + 1] = 0
    assert fire(pb, boss, dead), "a withered cell blocked a shot"
    assert not fire(pb, boss, living), "live hedge let a shot through"

    # ...and only live hedge lashes.
    pb.memory[PL + 2] = 10
    pb.memory[PL + 15] = 0
    wx, wy = trail_point(36)
    run(pb, boss, 40, hero=(wx - 8, wy - 12), safe=False)
    assert pb.memory[PL + 2] == 10, f"withered hedge lashed ({pb.memory[PL + 2]})"
    lx, ly = trail_point(15)
    for _ in range(60):               # stop at the first loss: the hero lives
        run(pb, boss, 1, hero=(lx - 8, ly - 12), safe=False)
        if pb.memory[PL + 2] < 10:
            break
    assert pb.memory[PL + 2] < 10, "live hedge did not lash"
    pb.memory[PL + 2] = 10
    run(pb, boss, 2)

    # 5. Regrowth: one segment per 16 ticks, back to the whole hedge.
    pb.memory[BLOOM] = 0
    for _ in range(2400):
        run(pb, boss, 1)
        if pb.memory[WITHER] == 0xFF:
            break
    assert pb.memory[WITHER] == 0xFF, f"the hedge never regrew (at {pb.memory[WITHER]})"
    run(pb, boss, 4)
    assert live(pb, dead), "a regrown cell is not live"
    tile, attr = vram_cell(pb, dead)
    assert 55 <= tile <= 63 and attr == 0x06, f"regrown cell drawn as {tile}/{attr:#x}"
    # 6. Burn: a plain shot lights nothing; a fire shot lights segment 20.
    j = (boss - EN) // 28
    lit = cell_of(20)
    assert not fire(pb, boss, lit), "live hedge let a shot through"
    assert pb.memory[BURN_SEG] == 0, "a plain shot lit the hedge"
    assert not fire(pb, boss, lit, element=1), "live hedge let a fire shot through"
    assert pb.memory[BURN_SEG] in (19, 20), f"a fire shot lit {pb.memory[BURN_SEG]}, not 20"
    hp = pb.memory[boss + 14]
    frames = 0
    while pb.memory[BURN_SEG] and frames < 400:
        run(pb, boss, 1)
        frames += 1
    assert 150 <= frames < 400, f"the burn reached the crown in {frames} frames"
    assert pb.memory[BLOOM] > 25, f"the burn bloomed the crown for {pb.memory[BLOOM]}"
    assert pb.memory[STATUS_KIND + j] == QSTATUS_BURN, (
        f"the crown caught status {pb.memory[STATUS_KIND + j]}, not burn")
    assert pb.memory[WITHER] == 20, f"the burnt hedge withered from {pb.memory[WITHER]}"
    run(pb, boss, 40)
    assert pb.memory[boss + 14] < hp, "the burning crown lost no HP"
    pb.stop(save=False)
    print("[briar-crown] PASS bud swells and ripens, an unripe bud takes no count, "
          "three hits prune the hedge and bloom the crown, withered cells pass "
          "shots and never lash, the hedge regrows, a fire shot burns to the crown")


if __name__ == "__main__":
    main()
