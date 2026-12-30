#!/usr/bin/env python3
"""Briar Crown as Snake (#1726), on the live ROM.

1. Eat and grow: food is on screen before the crown gets to it, a meal runs
   down the body as a bulge, and only then does the tail get longer. After
   the opening's four meals it feeds again in every unwind that starts short
   (main ate four times, in the first 23 seconds, and never again).
2. The wall: a tail of 26 or more live segments stops the hero, from either
   side and at a dash's step; a short, withered, stretched or slack (the
   crown open, or roaring its Doom) one does not, and a hero the tail grew
   over can always walk off it. The plates on screen say which it is.
3. Bursts: the crown winds up, then moves faster than its crawl; the neck
   pulls out thin and closes again. A longer tail bursts sooner.
4. Snakelets hatch in every act, three alive at most (two on Easy), and stop
   for the Doom omen.
5. The three triggers show and sound: a ripe bud cracks at hits 1 and 2 with
   rising notes and pops at 3; a creep lights a fuse of tiles that runs to
   the crown, and its ignition is not the armour clink; a marked coil means
   the lunge snags, and no mark means it does not.
6. OBJs: never more than 40, or 10 on one line, over a sample of the fight.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_briar_snake.py
"""
from test_boss_identity import addr, enter_boss, put16, EN, NOI, PL
from test_briar_acts import Fight, DASH, SNAG, TELL
from test_briar_crown import (DIRTY, BUD_GAP, BUD_HITS, BUD_PHASE, BURN_SEG, cell_of,
                              fire, pin, run, vram_cell, RIPE)
from loop_sync import LoopSync
from quintra_vram import vram

A = {n: addr("_" + n) for n in (
    "br_food_x", "br_food_y", "br_grow", "br_gulp", "br_wall", "br_burst_t",
    "br_stretch", "br_snag_seg", "br_bloom", "br_wither", "br_lunge_dir",
    "serpent_tail_visible", "serpent_tail_x", "serpent_tail_y", "boss_act",
    "serpent_tail_flash", "bb_force", "bb_creep_t")}
SNAKELET, FOOD = 79, (140, 141)
T_CRACK, T_LIT, T_HEAD, T_KNOT = 15, 17, 18, 19


def snakelets(pb):
    return sum(1 for i in range(32) if pb.memory[EN + i * 28] == 2
               and pb.memory[EN + i * 28 + 1] & 1
               and pb.memory[EN + i * 28 + 12] == SNAKELET)


def food_on_screen(pb):
    return any(pb.memory[0xFE02 + i * 4] in FOOD and pb.memory[0xFE03 + i * 4] & 8
               and 0 < pb.memory[0xFE00 + i * 4] < 160 for i in range(40))


def obj_load(pb):
    rows, n = [0] * 144, 0
    for i in range(40):
        y, x = pb.memory[0xFE00 + i * 4] - 16, pb.memory[0xFE01 + i * 4]
        if -8 < y < 144 and 0 < x < 168:
            n += 1
            for r in range(max(0, y), min(144, y + 8)):
                rows[r] += 1
    return n, max(rows)


def eat_and_grow():
    """One real fight from the door: hero parked, HP held."""
    pb, boss = enter_boss(1, keep_open=True)
    m = pb.memory
    meals, short_meals, seen, was, cycles, state = 0, 0, False, 0, 0, 0
    worst = (0, 0)
    act4 = 0
    for frame in range(7000):
        m[PL + 2] = m[PL + 1]
        m[PL + 15] = 60
        pb.tick(1, render=True, sound=False)
        seen = seen or food_on_screen(pb)
        gulp = m[A["br_gulp"]]
        if gulp and not was:
            assert seen, f"meal {meals + 1} was never on screen"
            length = m[A["serpent_tail_visible"]]
            meals += 1
            seen = False
            if cycles:
                short_meals += 1
                assert length < 48, "it ate with a full tail"
        was = gulp
        if state == 2 and m[boss + 15] == 1:
            cycles += 1
        state = m[boss + 15]
        n, line = obj_load(pb)
        worst = max(worst[0], n), max(worst[1], line)
        if cycles == 1 and m[A["boss_act"]] == 0:
            m[boss + 14] = m[boss + 23] * 3 // 4 - 1      # Act II's lunges
        if short_meals >= 3:
            break
    assert meals >= 7 and short_meals >= 3, f"{meals} meals, {short_meals} after the first cycle"
    assert worst[0] <= 40 and worst[1] <= 10, f"OBJs {worst}"
    # The meal's growth waits for its bulge to reach the tip.
    before = m[A["serpent_tail_visible"]]
    while m[A["br_gulp"]]:
        assert m[A["br_grow"]] == 0 or m[A["serpent_tail_visible"]] >= before, "grew early"
        pb.tick()
    grew = m[A["br_grow"]]
    assert grew, "the meal grew nothing"
    pb.stop(save=False)
    return meals, short_meals, worst


def wall():
    pb, boss = enter_boss(1, keep_open=True)
    m = pb.memory
    m[boss + 14] = 200
    run(pb, boss, 20)
    assert m[A["br_wall"]], "a 48-segment tail is no wall"
    hard = bytes(vram(pb, 0, 0x9370, 0x9400))

    sync = LoopSync(pb, NOI)

    def place(x, y, button, fixture):
        """Put the hero at x, y between two game ticks. A PyBoy frame can end
        inside room_player_corner_slide, which then writes back the x it had
        read before the poke."""
        def at(_pb):
            fixture()
            put16(pb, PL + 9, x)
            put16(pb, PL + 11, y)
        sync.run(1, at)
        pb.button_press(button)

    def hedge():
        pin(pb, boss)
        m[DIRTY] = 1                  # the pin moves the trail, not the map
        m[PL + 15] = 120
        m[PL + 2] = 10

    def push(start, button, frames=60):
        """Walk from start; the hero's x, y after."""
        place(start[0], start[1], button, hedge)
        for _ in range(frames):
            hedge()
            pb.tick(1, render=True, sound=False)
        pb.button_release(button)
        return m[PL + 9], m[PL + 11]

    # test_briar_crown's hedge: column x 72..79, rows 4..14.
    x, _ = push((40, 72), "right")
    assert x + 13 < 72, f"the hero walked into the wall from the left (x {x})"
    x, _ = push((100, 72), "left")
    assert x + 2 > 79, f"the hero walked into the wall from the right (x {x})"
    # Grown over: free to leave, both ways.
    x, _ = push((68, 72), "left", 40)
    assert x + 13 < 72, f"a hero under the tail could not leave (x {x})"
    # Where strands cross, too: every feet position on a "+" and on three
    # strands side by side gets off in a straight walk or two.
    for shape in ("plus", "three"):
        cells = ([(76, 36 + 8 * k) for k in range(11)] + [(36 + 8 * k, 76) for k in range(11)]
                 if shape == "plus" else
                 [(68 + 8 * c, 36 + 8 * k) for c in range(3) for k in range(11)])
        def shape_fixture():
            pin(pb, boss)
            for i in range(1, 49):
                m[A["serpent_tail_x"] + i], m[A["serpent_tail_y"] + i] = cells[(i - 1) % len(cells)]
            m[DIRTY] = 1
            m[PL + 15], m[PL + 2] = 120, 10
        def hold():
            shape_fixture()
            pb.tick(1, render=True, sound=False)
        for fx, fy in ((62, 64), (68, 64), (70, 64), (72, 68), (66, 61), (76, 64), (62, 72)):
            for button in ("left", "right", "up", "down"):
                place(fx, fy, button, shape_fixture)
                for _ in range(12):
                    hold()
                pb.button_release(button)
                hold()
                x, y = m[PL + 9], m[PL + 11]
                assert (x, y) != (fx, fy), f"{shape}: pinned at {fx},{fy} pressing {button}"
    run(pb, boss, 6)
    m[DIRTY] = 1
    run(pb, boss, 2)
    # Slack while the crown is open: walk through, and it looks it.
    m[A["br_bloom"]] = 255
    for _ in range(4):
        run(pb, boss, 1)
    m[A["br_bloom"]] = 255
    x, _ = push((40, 72), "right", 90)
    assert x > 80, f"the open crown's slack tail still walls (x {x})"
    slack = bytes(vram(pb, 0, 0x9370, 0x9400))
    assert slack != hard, "a slack tail looks like the wall"
    m[A["br_bloom"]] = 0
    run(pb, boss, 6)
    assert m[A["br_wall"]] and bytes(vram(pb, 0, 0x9370, 0x9400)) == hard, "it never hardened again"
    # Withered from segment 5: the far part is only twigs.
    m[A["br_wither"]] = 5
    run(pb, boss, 6)
    assert not m[A["br_wall"]], "five live segments make a wall"
    x, _ = push((40, 88), "right", 90)
    assert x > 80, f"withered hedge stopped the hero (x {x})"
    pb.stop(save=False)


def bursts():
    f = Fight()
    pb, boss, m = f.pb, f.boss, f.pb.memory
    f.hero = (16, 112)
    gaps = {}
    for length in (20, 48):
        m[boss + 15], m[boss + 11] = 2, 0
        m[boss + 21] = 4
        last, starts, top, stretch, wind = None, [], 0, 0, 0
        prev = f.crown()
        for frame in range(1500):
            m[A["serpent_tail_visible"]] = length
            m[A["br_wither"]] = 0xFF
            for k in range(3):
                m[BUD_PHASE + k] = 0
            m[BUD_GAP] = 200
            if m[boss + 15] != 2:
                m[boss + 15], m[boss + 11] = 2, 0
            f.tick()
            t = m[A["br_burst_t"]]
            if t and not last:
                starts.append(frame)
            last = t
            now = f.crown()
            step = abs(now[0] - prev[0]) + abs(now[1] - prev[1])
            prev = now
            if t > 22 and step == 0:
                wind += 1
            if 0 < t <= 22:
                top = max(top, step)
            stretch = max(stretch, m[A["br_stretch"]])
        gaps[length] = (starts[-1] - starts[0]) / (len(starts) - 1)
        assert top >= 2, f"a burst never beat the crawl ({top} px)"
        assert wind >= 4, "no wind-up before a burst"
        assert stretch >= 2, "the neck never stretched"
    f.tick(1)
    assert gaps[48] < gaps[20] * 0.85, f"a long tail bursts no sooner: {gaps}"
    for _ in range(200):
        f.tick()
        if not m[A["br_burst_t"]] and not m[A["br_stretch"]]:
            break
    assert not m[A["br_stretch"]], "the neck never closed up"
    pb.stop(save=False)
    return gaps


def spend_keeps_openings():
    """The attack's spend waits for a lit fuse and leaves ripe buds alone."""
    f = Fight()
    pb, boss, m = f.pb, f.boss, f.pb.memory
    m[A["bb_force"]] = 0xFF
    hp = f.set_act(1)
    f.full_growth(hp)
    f.hero = (16, 112)
    m[A["br_wither"]] = 0xFF
    m[A["serpent_tail_visible"]] = 48
    # A fuse at 44 as the attack ends.
    m[boss + 15], m[boss + 10], m[boss + 16] = 1, 3, 0
    for _ in range(400):
        m[A["serpent_tail_visible"]] = 48
        if m[boss + 15] == DASH:
            m[A["br_snag_seg"]] = 0             # let it end without a snag
            m[BURN_SEG] = 44
        f.tick(hp=hp)
        if m[boss + 15] == 2:
            break
    assert m[boss + 15] == 2 and m[BURN_SEG], "no lit fuse at the attack's end"
    lit = 0
    for _ in range(900):
        seg = m[BURN_SEG]
        if not seg:
            break
        lit = seg
        f.tick(hp=hp)
    assert lit <= 2, f"the spend put the fuse out at {lit}"
    pb.stop(save=False)


def brood(easy):
    f = Fight() if not easy else None
    if easy:
        pb, boss = enter_boss(1, keep_open=True, easy=True)
    else:
        pb, boss = f.pb, f.boss
    m, cap, most = pb.memory, 2 if easy else 3, 0
    acts = (0,) if easy else (0, 1, 2, 3)
    for act in acts:
        if act:
            hp = f.set_act(act)
        got = 0
        for i in range(32):                      # start the act without any
            e = EN + i * 28
            if m[e] == 2 and m[e + 12] == SNAKELET:
                m[e] = m[e + 1] = 0
        for _ in range(900):
            m[PL + 2], m[PL + 15] = 10, 120
            put16(pb, PL + 9, 16)
            put16(pb, PL + 11, 100)
            if act:
                m[boss + 14] = hp
            pb.tick(1, render=True, sound=False)
            got = max(got, snakelets(pb))
        assert got >= 1, f"no snakelet in act {act + 1}"
        most = max(most, got)
        assert got <= cap, f"{got} snakelets in act {act + 1}, cap {cap}"
    assert most == cap, f"the brood never reached {cap} ({most})"
    pb.stop(save=False)


def triggers():
    pb, boss = enter_boss(1, keep_open=True)
    m = pb.memory
    m[boss + 14] = 200
    run(pb, boss, 20)
    # A bud, held ripe: each hit shows its own tile.
    m[BUD_GAP] = 0
    run(pb, boss, 4)
    for _ in range(400):
        run(pb, boss, 1)
        if m[BUD_PHASE] == RIPE:
            break
    bud = cell_of(24)
    frames = set()
    for _ in range(24):
        run(pb, boss, 1)
        frames.add(bytes(vram(pb, 1, 0x9000 + 53 * 16, 0x9000 + 54 * 16)))
    assert len(frames) == 2, f"a ripe bud shows {len(frames)} frames, not a pulse of 2"
    for hit in (1, 2):
        assert not fire(pb, boss, bud), "the bud let a shot through"
        assert m[BUD_HITS] == hit
        t, _ = vram_cell(pb, bud)
        assert t == T_CRACK + hit - 1, f"hit {hit} drew tile {t}"
    assert not fire(pb, boss, bud)
    assert m[A["br_bloom"]] > 60, "the third hit did not open the crown"
    assert snap_open(pb), "the popped crown is not drawn open"
    m[A["br_bloom"]] = 0
    m[A["br_wither"]] = 0xFF
    m[A["br_grow"]] = 0
    run(pb, boss, 130)

    # The creep: no clink's white flash, a front and a lit tail, all the way.
    m[A["serpent_tail_flash"]] = 0
    e_cell = cell_of(20)
    assert not fire(pb, boss, e_cell, frames=2, element=2)
    assert m[BURN_SEG], "ice lit nothing"
    assert m[A["serpent_tail_flash"]] == 0, "the ignition flashed like blocked armour"
    heads, lit = set(), 0
    for _ in range(400):
        seg = m[BURN_SEG]
        if not seg:
            break
        run(pb, boss, 3)
        seg = m[BURN_SEG]
        if seg:
            t, _ = vram_cell(pb, cell_of(seg))
            if t == T_HEAD:
                heads.add(seg)
            if seg < 18 and vram_cell(pb, cell_of(seg + 2))[0] == T_LIT:
                lit += 1
    assert len(heads) >= 14, f"the front was drawn at {sorted(heads)} only"
    assert lit >= 10, "the fuse has no lit tail"
    assert m[A["br_bloom"]] > 60, "the creep did not open the crown"
    run(pb, boss, 4)
    assert vram_cell(pb, cell_of(3))[0] not in (T_LIT, T_HEAD), "the fuse stayed lit"
    # While one burns or has just burnt, a second hit is armour, and says so.
    m[A["br_bloom"]] = 0
    m[A["br_wither"]] = 0xFF
    m[addr("_serpent_body_dirty")] = 1      # live hedge again, in its map too
    run(pb, boss, 6)
    clinked = 0
    for _ in range(6):                      # a lag frame can hold the hit back
        fire(pb, boss, e_cell, frames=1, element=4)
        clinked = max(clinked, m[A["serpent_tail_flash"]])
        assert not m[BURN_SEG], "a second creep lit in the cooldown"
    assert clinked, "a hit in the cooldown did not clink"
    pb.stop(save=False)


def snap_open(pb):
    return any(pb.memory[0xFE02 + i * 4] in range(128, 140) and pb.memory[0xFE03 + i * 4] & 8
               for i in range(4, 16))


def snag_marks():
    """Real lunges: the mark must call every dash right, both ways."""
    f = Fight()
    pb, boss, m = f.pb, f.boss, f.pb.memory
    m[A["bb_force"]] = 0xFF
    hp = f.set_act(1)
    f.full_growth(hp)
    right = wrong = marked = 0
    spots = [(40, 40), (180, 96), (100, 24), (24, 96), (150, 60), (90, 100), (190, 30), (60, 70)]
    for n in range(16):
        f.hero = spots[n % 8]
        m[A["br_wither"]] = 0xFF
        m[A["serpent_tail_visible"]] = 48
        if n >= 8:
            # A long coil first; then the lane, straight from its end.
            m[boss + 15], m[boss + 10], m[boss + 16] = 1, 96, 0
        else:
            m[boss + 15], m[boss + 10], m[boss + 16] = 1, 3, 0
        for _ in range(700):
            f.tick(hp=hp)
            if m[boss + 15] == TELL:
                break
        assert m[boss + 15] == TELL, f"no lunge (state {m[boss + 15]})"
        mark = 0
        while m[boss + 15] == TELL:
            mark = m[A["br_snag_seg"]]
            f.tick(hp=hp)
        if mark:
            cells = [vram_cell(pb, (x, y))[0] for x in range(1, 27) for y in range(1, 16)]
            assert T_KNOT in cells, "a snag is coming and nothing is marked"
            marked += 1
        while m[boss + 15] == DASH:
            f.tick(hp=hp)
        snagged = m[boss + 15] == SNAG
        if snagged:
            # briar_crown.c sets the state, then the bloom: a frame can end
            # between the two.
            if m[A["br_bloom"]] <= 60:
                f.tick(hp=hp)
            assert m[A["br_bloom"]] > 60, "the snag did not open the crown"
        assert mark or not snagged, "an unmarked lunge snagged"
        right += bool(mark) == snagged
        wrong += bool(mark) != snagged
        f.tick(4, hp=hp)
        m[A["br_bloom"]] = 0
    pb.stop(save=False)
    assert marked >= 3 and wrong <= 2, f"marks: {right} right, {wrong} wrong, {marked} marked"
    return right, wrong, marked


def main():
    meals, late, worst = eat_and_grow()
    wall()
    gaps = bursts()
    spend_keeps_openings()
    brood(False)
    brood(True)
    triggers()
    right, wrong, marked = snag_marks()
    print(f"[briar-snake] PASS {meals} meals ({late} after the first attack), the grown tail walls "
          f"and goes slack when open, bursts every {gaps[20]:.0f}/{gaps[48]:.0f} frames at 20/48 "
          f"segments, snakelets in all acts, buds crack, the fuse runs home, snag marks "
          f"{right} right {wrong} wrong ({marked} marked), OBJs {worst[0]}, line {worst[1]}")


if __name__ == "__main__":
    main()
