#!/usr/bin/env python3
"""Briar Crown (#1467): the four acts on the live ROM.

1. Acts: at 75 / 50 / 25% HP boss_act steps 1, 2, 3, each with the
   40-tick stagger.
2. Act II lunge: the constrict ends in a lane tell (36 ticks) aimed at the
   hero, then a dash. A hero who steps off the lane at the tell is never
   hit; one who stays on it is hit once, for 1.
3. Snag: old hedge (more than 12 segments back) across the lane tangles
   the crown: it opens for 120 ticks, the volley holds 40, and the hedge
   withers from the snagged segment.
4. Act III: the hedge flowers crown to tip (rose tiles, VRAM bank 1, hedge
   palette). Pollen Storm marks 4 floor columns (bank-1 tile 14) 24 ticks
   ahead, drops grains down them, then clears the marks back to floor. A
   hero between two marked columns is never hit.
5. Act IV: no buds, the hedge dies back to 16, each unwind corner sends a
   ring of blades 12 ticks later, and every 4th unwind is a Last Bloom
   at the arena centre: open, with slow spirals.
6. The wreck (#1443): the kill leaves no live hedge, but every hedge cell
   becomes dead bramble (floor palette, bank-1 9..11) under the wilted
   crown (40..50). It neither blocks shots nor lashes, and it is still
   there after the Pack opens and closes (a full arena redraw).

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_briar_acts.py
"""
from test_boss_identity import addr, enter_boss, put16, EN, PL
from test_briar_crown import vram_cell
from quintra_vram import vram as vram_raw


def vram_tiles(pb, bank):
    """The 32x17 BG map, one VRAM bank, read without touching VBK."""
    return vram_raw(pb, bank, 0x9800, 0x9800 + 32 * 17)

ACT = addr("_boss_act")
VISIBLE = addr("_serpent_tail_visible")
TAIL_X, TAIL_Y = addr("_serpent_tail_x"), addr("_serpent_tail_y")
BLOOM, WITHER = addr("_br_bloom"), addr("_br_wither")
ROSE, ROSE_DIR = addr("_br_rose"), addr("_br_rose_dir")
POLLEN_T, POLLEN_COL = addr("_br_pollen_t"), addr("_br_pollen_col")
SCREEN_ROOM, SCREEN_INVENTORY = 5, 9      # src/game/screen.h
VOLLEYS, UNWINDS = addr("_br_volleys"), addr("_br_unwinds")
LUNGE_DIR, DIEBACK_T = addr("_br_lunge_dir"), addr("_br_dieback_t")
BUD_PHASE, BUD_GAP = addr("_br_bud_phase"), addr("_br_bud_gap")
DEAD = addr("_br_dead")
TELL, DASH, SNAG, LAST = 3, 4, 5, 6


def g16(pb, a):
    v = pb.memory[a] | pb.memory[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def hostile_shots(pb, boss):
    out = []
    for i in range(32):
        e = EN + i * 28
        if e != boss and pb.memory[e] == 1 and pb.memory[e + 1] & 1 \
                and not pb.memory[e + 1] & 0x10:
            out.append(e)
    return out


def clear_shots(pb, boss):
    for e in hostile_shots(pb, boss):
        pb.memory[e] = pb.memory[e + 1] = 0


class Fight:
    def __init__(self):
        self.pb, self.boss = enter_boss(1, keep_open=True)
        self.max = self.pb.memory[self.boss + 23]
        self.hero = None

    def tick(self, n=1, safe=True, quiet=True, hp=None):
        pb, boss = self.pb, self.boss
        for _ in range(n):
            if self.hero:
                put16(pb, PL + 9, self.hero[0])
                put16(pb, PL + 11, self.hero[1])
            if safe:
                pb.memory[PL + 15] = 120
                pb.memory[PL + 2] = 10
            if quiet:
                clear_shots(pb, boss)
            if hp is not None:
                pb.memory[boss + 14] = hp
            pb.tick(1, render=True, sound=False)

    def mem(self, a):
        return self.pb.memory[a]

    def crown(self):
        return g16(self.pb, self.boss + 3), g16(self.pb, self.boss + 7)

    def set_act(self, act):
        hp = {0: self.max, 1: self.max * 3 // 4 - 1, 2: self.max // 2 - 1,
              3: self.max // 4 - 1}[act]
        self.pb.memory[self.boss + 14] = hp
        for _ in range(200):
            self.tick(hp=hp)
            if self.mem(ACT) == act:
                break
        assert self.mem(ACT) == act, f"boss_act {self.mem(ACT)}, wanted {act}"
        self.tick(44, hp=hp)          # the stagger
        return hp

    def full_growth(self, hp):
        pb, boss = self.pb, self.boss
        pb.memory[boss + 21] = 4      # growth
        pb.memory[VISIBLE] = 48
        self.tick(2, hp=hp)

    def constrict_end(self, hp, wither_all=True):
        """Force the constrict's last ticks; return when the next state starts."""
        pb, boss = self.pb, self.boss
        pb.memory[boss + 15] = 1
        pb.memory[boss + 10] = 3
        for _ in range(8):
            if wither_all:
                pb.memory[WITHER] = 1     # no lash, no snag
            self.tick(hp=hp)
            if pb.memory[boss + 15] != 1:
                return pb.memory[boss + 15]
        raise AssertionError("the constrict never ended")


def lane_hero(f, off_lane):
    """Put the hero due east of the crown, or 40 px below that lane."""
    cx, cy = f.crown()
    x = min(cx + 72, 196)
    y = cy + (40 if off_lane else 0)
    f.hero = (x, max(16, min(y, 100)))


def check_lunge(f, hp):
    for off_lane, label in ((True, "off"), (False, "on")):
        pb, boss = f.pb, f.boss
        put16(pb, boss + 3, 40)
        put16(pb, boss + 7, 52)
        lane_hero(f, off_lane=False)
        f.tick(2, hp=hp)
        st = f.constrict_end(hp)
        assert st == TELL, f"Act II constrict ended in state {st}, not the lunge tell"
        assert f.mem(LUNGE_DIR) == 2, f"lane {f.mem(LUNGE_DIR)} not aimed east at the hero"
        start = f.crown()
        tell = 0
        if off_lane:
            lane_hero(f, off_lane=True)
        while f.mem(boss + 15) == TELL:
            pb.memory[WITHER] = 1
            f.tick(hp=hp)
            tell += 1
            assert tell < 48, "the tell never ended"
        assert f.crown() == start, "the crown moved during its tell"
        assert tell >= 35, f"lunge tell only {tell} ticks"
        # A hit is the i-frames it starts: the #661 soak can turn a 1 into 0
        # HP on Normal stages 1-3, so HP alone would miss it.
        hits = 0
        pb.memory[PL + 15] = 0
        for _ in range(120):
            pb.memory[WITHER] = 1
            pb.memory[PL + 2] = 10
            was = pb.memory[PL + 15]
            f.tick(safe=False, hp=hp)
            if not was and pb.memory[PL + 15]:
                hits += 1
            if pb.memory[boss + 15] not in (DASH,):
                break
        assert f.crown()[0] > start[0] + 24, f"the dash went nowhere {start} -> {f.crown()}"
        assert pb.memory[boss + 15] == 2, f"after the dash: state {pb.memory[boss + 15]}"
        if off_lane:
            assert hits == 0, f"a hero off the lane was hit {hits}"
        else:
            assert hits == 1, f"a hero on the lane was hit {hits} times, not once"
        f.tick(30, hp=hp)
    return tell


def check_snag(f, hp):
    pb, boss = f.pb, f.boss
    put16(pb, boss + 3, 40)
    put16(pb, boss + 7, 52)
    lane_hero(f, off_lane=False)
    f.tick(2, hp=hp)
    assert f.constrict_end(hp) == TELL
    # Old hedge, segments 16..30, stands across the lane 48 px ahead, from the
    # start of the tell: only a marked coil snags (#1726).
    cx, cy = f.crown()
    for seg in range(1, 49):
        pb.memory[TAIL_X + seg] = cx + 60 if 16 <= seg <= 30 else 16
        pb.memory[TAIL_Y + seg] = 20 + 6 * (seg - 16) if 16 <= seg <= 30 else 120
    pb.memory[WITHER] = 0xFF
    pb.memory[VISIBLE] = 48
    while f.mem(boss + 15) == TELL:
        f.tick(hp=hp)
    for _ in range(60):
        f.tick(hp=hp)
        if f.mem(boss + 15) != DASH:
            break
    assert f.mem(boss + 15) == SNAG, f"no snag: state {f.mem(boss + 15)}"
    # A frame can end inside the snag's tick, before the hedge withers (#1968
    # moved the frame line there): let the tick finish.
    f.tick(hp=hp)
    assert f.mem(BLOOM) > 100, f"snag bloom {f.mem(BLOOM)}"
    assert f.mem(boss + 18) >= 30, f"the volley did not hold ({f.mem(boss + 18)})"
    # The boss skips frames to lag: the snag can show a frame before it sets
    # the wither count (#1972 moved the phase; any shift of 1-3 frames passed).
    for _ in range(3):
        if f.mem(WITHER) != 0xFF or f.mem(boss + 15) != SNAG:
            break
        f.tick(hp=hp)
    assert 13 <= f.mem(WITHER) < 48, f"snag withered from {f.mem(WITHER)}"
    hp0 = pb.memory[boss + 14]
    # 120 boss ticks; the boss skips some frames to lag, so wait on the state.
    frames = 0
    while f.mem(boss + 15) == SNAG and frames < 260:
        f.tick()
        frames += 1
    assert 110 <= frames < 260, f"the snag held {frames} frames"
    assert f.mem(boss + 15) == 2, f"after the snag: state {f.mem(boss + 15)}"
    pb.memory[boss + 14] = hp0


def vram(pb, cell):
    """(tile, attr) of a BG map cell, without touching VBK (#1276)."""
    return vram_cell(pb, cell)


def check_bloom(f):
    pb, boss = f.pb, f.boss
    hp = f.set_act(2)
    f.full_growth(hp)
    assert f.mem(ROSE_DIR) in (1, 2), f"Act III did not flower ({f.mem(ROSE_DIR)})"
    for _ in range(60):
        f.tick(hp=hp)
        if f.mem(ROSE_DIR) == 2:
            break
    assert f.mem(ROSE_DIR) == 2, "the rose wave never reached the tip"
    f.tick(4, hp=hp)
    roses = 0
    for seg in range(1, 40):
        t, at = vram(pb, (pb.memory[TAIL_X + seg] >> 3, pb.memory[TAIL_Y + seg] >> 3))
        if t in (12, 13) and at == 0x0E:
            roses += 1
    assert roses >= 10, f"only {roses} rose cells in flower"

    # Pollen Storm: the third volley in flower.
    pb.memory[VOLLEYS] = 2
    pb.memory[boss + 18] = 2
    f.hero = (100, 64)
    for _ in range(80):
        f.tick(hp=hp)
        if f.mem(POLLEN_T):
            break
    assert f.mem(POLLEN_T), "no Pollen Storm on the third volley"
    cols = [c for c in pb.memory[POLLEN_COL:POLLEN_COL + 4] if c]
    assert len(cols) >= 3, f"pollen columns {cols}"
    srt = sorted(cols)
    assert all(b - a >= 4 for a, b in zip(srt, srt[1:])), f"columns too close {srt}"
    f.tick(10, hp=hp)                 # one column a tick, and lag frames
    # The hedge draws over a mark, so look down the whole column.
    def column_marks(c):
        return sum(vram(pb, (c, y)) == (14, 0x08) for y in range(1, 16))
    marked = [c for c in cols if column_marks(c) >= 6]
    assert len(marked) >= 3, f"pollen marks drawn on {marked} of {cols}"
    # Stand between two marked columns: never hit.
    gap = next((a, b) for a, b in zip(srt, srt[1:]))
    safe_x = ((gap[0] + gap[1]) // 2) * 8 - 4
    f.hero = (safe_x, 64)
    hits = grains = 0
    for _ in range(160):                  # 96 boss ticks, and lag frames
        pb.memory[PL + 2] = 10
        pb.memory[PL + 15] = 0
        f.tick(safe=False, quiet=False, hp=hp)
        if pb.memory[PL + 15]:            # i-frames started: a hit (see above)
            hits += 1
        grains = max(grains, len(hostile_shots(pb, boss)))
        for e in hostile_shots(pb, boss):     # only the grains
            x = g16(pb, e + 3)
            if not any(abs(x - c * 8) <= 8 for c in cols):
                pb.memory[e] = pb.memory[e + 1] = 0
        if not f.mem(POLLEN_T):
            break
    assert grains >= 3, f"only {grains} pollen grains fell"
    assert hits == 0, f"a hero between marked columns was hit {hits} times"
    assert not f.mem(POLLEN_T), "the storm never ended"
    f.tick(3, hp=hp)
    left = [c for c in cols if column_marks(c)]
    assert not left, f"pollen marks left on {left}"
    return roses, grains


def check_wither(f):
    pb, boss = f.pb, f.boss
    hp = f.set_act(3)
    f.full_growth(hp)
    assert all(p == 0 for p in pb.memory[BUD_PHASE:BUD_PHASE + 3]), "buds in Act IV"
    pb.memory[BUD_GAP] = 0
    for _ in range(80):
        pb.memory[DIEBACK_T] = 31
        f.tick(hp=hp)
    assert all(p == 0 for p in pb.memory[BUD_PHASE:BUD_PHASE + 3]), "a bud grew in Act IV"
    assert f.mem(WITHER) == 16, f"the hedge died back to {f.mem(WITHER)}, not 16"

    # A corner sends an 8-way ring, 12 ticks later.
    put16(pb, boss + 3, 30)
    put16(pb, boss + 7, 18)
    pb.memory[boss + 15] = 2
    pb.memory[boss + 11] = 0
    f.hero = (100, 64)
    rings = 0
    for _ in range(60):
        f.tick(quiet=False, hp=hp)
        n = len(hostile_shots(pb, boss))
        if n >= 8:
            rings = n
            break
    assert rings >= 8, f"no thorn ring after the corner ({rings})"
    clear_shots(pb, boss)

    # Every 4th unwind: the Last Bloom at the centre.
    pb.memory[UNWINDS] = 3
    pb.memory[boss + 15] = 2
    pb.memory[boss + 11] = 3
    put16(pb, boss + 3, 20)
    put16(pb, boss + 7, 82)
    for _ in range(400):
        f.tick(hp=hp)
        if f.mem(boss + 15) == LAST and f.mem(BLOOM):
            break
    assert f.mem(boss + 15) == LAST and f.mem(BLOOM), "no Last Bloom on the 4th unwind"
    cx, cy = f.crown()
    assert abs(cx - 96) <= 4 and abs(cy - 56) <= 8, f"Last Bloom at {cx},{cy}, not centre"
    spirals = 0
    for _ in range(110):                  # 66 boss ticks, and lag frames
        if f.mem(boss + 15) != LAST:
            break
        f.tick(quiet=False, hp=hp)
        spirals = max(spirals, len(hostile_shots(pb, boss)))
    assert spirals >= 4, f"Last Bloom spirals {spirals}"
    assert f.mem(boss + 15) != LAST, "the Last Bloom never ended"


def wreck_counts(pb):
    tiles = vram_tiles(pb, 0)
    attrs = vram_tiles(pb, 1)
    bramble = sum(1 for t, a in zip(tiles, attrs) if a == 0x08 and 9 <= t <= 11)
    crown = sum(1 for t, a in zip(tiles, attrs) if a == 0x08 and 40 <= t <= 51)
    live = sum(1 for a in attrs if a & 7 == 6)
    return bramble, crown, live


def check_wreck():
    f = Fight()
    pb, boss = f.pb, f.boss
    pb.memory[boss + 21] = 4
    pb.memory[VISIBLE] = 48
    f.tick(200)
    hp_cells = wreck_counts(pb)[2]
    assert hp_cells >= 20, f"only {hp_cells} live hedge cells before the kill"
    pb.memory[boss + 14] = 1
    pb.memory[BLOOM] = 60
    cx, cy = f.crown()
    shot = next(EN + i * 28 for i in range(32) if pb.memory[EN + i * 28] == 0)
    for b in range(28):
        pb.memory[shot + b] = 0
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x17
    put16(pb, shot + 3, cx)
    put16(pb, shot + 7, cy)
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 40
    pb.memory[shot + 25] = 0xDD
    pb.memory[shot + 26] = 10
    for _ in range(40):
        pb.tick(1, render=True, sound=False)
        if pb.memory[boss] != 2 and pb.memory[DEAD]:
            break
    assert pb.memory[DEAD], "the kill left no wreck"
    pb.tick(6, render=True, sound=False)
    bramble, crown, live = wreck_counts(pb)
    assert live == 0, f"{live} live hedge cells after the kill"
    assert bramble >= 20, f"the dead hedge has only {bramble} cells"
    assert crown >= 8, f"the wilted crown has only {crown} tiles"
    pb.screen.image.save("tmp/briar-wreck.png")
    # The Pack opens and closes: the arena is redrawn, the wreck with it.
    # Wait on the screen itself: a press in the kill's aftermath can be
    # dropped, and then nothing was redrawn at all.
    screen = addr("_loop_current_screen")
    for button, want in (("start", SCREEN_INVENTORY), ("b", SCREEN_ROOM)):
        for _ in range(12):
            pb.button(button, 3)
            pb.tick(30, render=True, sound=False)
            if pb.memory[screen] == want:
                break
        assert pb.memory[screen] == want, (
            f"{button} left screen {pb.memory[screen]}, not {want}")
    pb.tick(30, render=True, sound=False)
    after = wreck_counts(pb)
    assert after[0] >= bramble - 2 and after[1] == crown, (
        f"the Pack's redraw lost the wreck: {bramble}/{crown} -> {after[0]}/{after[1]}")
    pb.stop(save=False)
    return bramble, crown


def main():
    bramble, crown = check_wreck()
    f = Fight()
    f.pb.memory[addr("_bb_force")] = 0xFF   # the boss bar v2 moves (#1579) have their own test
    hp = f.set_act(1)
    f.full_growth(hp)
    tell = check_lunge(f, hp)
    check_snag(f, hp)
    roses, grains = check_bloom(f)
    check_wither(f)
    f.pb.stop(save=False)
    print(f"[briar-acts] PASS acts 1-3, lunge tell {tell} ticks (off lane 0 hits, "
          f"on lane 1), snag, {roses} rose cells, pollen {grains} grains with the "
          f"gap safe, die-back to 16, corner ring, Last Bloom, wreck of {bramble} "
          f"bramble cells and {crown} crown tiles that survives a redraw")


if __name__ == "__main__":
    main()
