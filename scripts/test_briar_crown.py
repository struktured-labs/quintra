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
5. The withered hedge does not regrow by itself; a meal greens it, one
   segment per 4 ticks (#1726).
6. Burn (way to win 3): a fire shot on live hedge lights it. The front
   creeps to the crown, one segment per 8 ticks; there the crown blooms,
   catches the burn status and loses HP, and the burnt hedge withers.
   A plain shot lights nothing.
7. A ripe bud braces the hedge to half pace, and the hedge still grows to
   full length and goes on to constrict: braced ticks keep the tail's
   growth phase (once, every other tick skipped it for good and the crown
   waited forever for a tail that never filled).
8. A withered hedge stays withered on screen while it moves: each 8 px
   step shifts the trail one index, and the cell at the wither boundary
   must be repainted (once it kept its live plate, and after ~24 steps the
   whole dead half looked live while it passed shots).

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
GROW = addr("_br_grow")
BRACE, ANIM = addr("_br_brace"), addr("_entity_anim_counter")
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
    """A stationary player shot whose hit point is pixel (px, py). From the top
    slot down: a tick can end inside entity_spawn, which takes the lowest free
    one (sparks and shots do all fight long)."""
    for i in range(31, -1, -1):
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
    # Walking in, from each side in turn: standing still is free (#1828).
    for key, sx, sy in (("right", -6, 0), ("left", 6, 0), ("down", 0, -6), ("up", 0, 6)):
        pb.button_press(key)
        for _ in range(15):           # stop at the first loss: the hero lives
            run(pb, boss, 1, hero=(lx - 8 + sx, ly - 12 + sy), safe=False)
            if pb.memory[PL + 2] < 10:
                break
        pb.button_release(key)
        if pb.memory[PL + 2] < 10:
            break
    assert pb.memory[PL + 2] < 10, "live hedge did not lash"
    pb.memory[PL + 2] = 10
    run(pb, boss, 2)

    # 5. Regrowth: never by itself, only from a meal's growth.
    pb.memory[BLOOM] = 0
    run(pb, boss, 200)
    assert pb.memory[WITHER] == 24, f"the hedge regrew unfed (to {pb.memory[WITHER]})"
    pb.memory[GROW] = 40
    for _ in range(600):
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


def brace_check(initial):
    """Step 7: an unpinned fight with a bud held ripe throughout. The tail
    grows only on ticks where entity_anim_counter & 3 == 0. The test pins
    the worst phase: the counter is 0 on braced ticks and 1 on the others,
    so a brace that skipped the tail update outright never grows it (the
    live stall needed lag frames to line up the same way)."""
    pb, boss = enter_boss(1, keep_open=True)
    pb.memory[boss + 14] = 200
    hero = PL + 9
    # An open crown increments this same counter. A ripe bud can take
    # over with bit 1 still set, as in skilled Vespine's seed 7008.
    pb.memory[BRACE] = initial
    grown = constricted = False
    moves = set()
    for _ in range(3000):
        # Hold bud 0 ripe on the hedge's first cell, which is always live.
        pb.memory[BUD_PHASE] = RIPE
        pb.memory[BUD_X] = pb.memory[TAIL_X + 1] >> 3
        pb.memory[BUD_Y] = pb.memory[TAIL_Y + 1] >> 3
        put16(pb, hero, 16)                # parked, out of the hedge's way
        put16(pb, hero + 2, 120)
        pb.memory[PL + 15] = 60
        pb.memory[ANIM] = 0 if (pb.memory[BRACE] & 1) == 0 else 1
        pb.tick()
        moves.add((pb.memory[boss + 3], pb.memory[boss + 7]))
        grown = grown or pb.memory[VISIBLE] >= 48
        constricted = constricted or pb.memory[boss + 15] == 1
        if grown and constricted:
            break
    pb.stop(save=False)
    assert grown, f"braced hedge stalled at {pb.memory[VISIBLE]} segments"
    assert constricted, "braced crown never reached its constrict"
    assert len(moves) > 40, f"braced crown barely moved ({len(moves)} poses)"


def drift_check():
    """Step 8: wither from segment 24, then let the hedge roam unpinned."""
    pb, boss = enter_boss(1, keep_open=True)
    pb.memory[boss + 14] = 200
    hero = PL + 9
    for _ in range(3000):                    # grow to full length
        put16(pb, hero, 16)
        put16(pb, hero + 2, 120)
        pb.memory[PL + 15] = 60
        pb.memory[BUD_GAP] = 200
        pb.tick()
        if pb.memory[VISIBLE] >= 48:
            break
    assert pb.memory[VISIBLE] >= 48, "hedge never grew"
    for k in range(68):                       # one full repaint to start
        pb.memory[addr("_serpent_body_touch") + k] = 0xFF
    pb.memory[WITHER] = 24
    pb.memory[DIRTY] = 1
    # Act IV: the dead half stays on the trail (before it, twigs crumble).
    pb.memory[boss + 14] = pb.memory[boss + 23] // 4 - 1
    moved = set()
    for _ in range(300):
        pb.memory[BUD_GAP] = 200
        put16(pb, hero, 16)
        put16(pb, hero + 2, 120)
        pb.memory[PL + 15] = 60
        pb.tick()
        moved.add((pb.memory[TAIL_X], pb.memory[TAIL_Y]))
    assert len(moved) > 20, f"hedge barely moved ({len(moved)} head cells)"
    pb.tick()
    wither = pb.memory[WITHER]
    assert 16 <= wither <= 24, f"the boundary ended at {wither}"
    cells = {}
    for i in range(1, 48):
        c = (pb.memory[TAIL_X + i] >> 3, pb.memory[TAIL_Y + i] >> 3)
        cells.setdefault(c, []).append(i)
    wrong = []
    for c, segs in cells.items():
        if not (1 <= c[1] <= 15):
            continue
        tile, at = vram_cell(pb, c)
        if min(segs) >= wither and at & 0x0F != 0x08:
            wrong.append((c, segs, "dead drawn live", tile, at))
        elif max(segs) < wither and at & 0x07 != 6:
            wrong.append((c, segs, "live drawn dead", tile, at))
    pb.stop(save=False)
    assert not wrong, f"{len(wrong)} hedge cells drawn wrong (boundary {wither}): {wrong[:4]}"


if __name__ == "__main__":
    main()
    brace_check(0)
    brace_check(2)
    drift_check()
    print("[briar-crown] PASS a moving withered hedge stays withered on screen")
    print("[briar-crown] PASS a braced hedge still grows and constricts")
