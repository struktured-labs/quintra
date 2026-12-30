#!/usr/bin/env python3
"""Briar Crown gives time to be read (#1766).

An average player sees a mark after 21 ticks and needs 14 to walk out of the
lunge's lane.

 - The lunge marks its lane for 36 ticks in Acts II and IV (it was 24 and 20),
   40 on Easy.
 - She throws no needle at a hero within 56 px: the same fan comes as petals,
   which take twice as long. From further off it is needles.
 - Her snakelets bite, but do not bleed. An ordinary Rope still does.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_briar_fair.py
"""
from test_boss_identity import EN, PL, addr, enter_boss, put16
import test_briar_volley as bv

NEEDLE, STAR = 0, 5
STATUS, TICKS = addr("_player_status_kind"), addr("_player_status_ticks")
LUNGE_T = addr("_br_lunge_t")
ROPE, SNAKELET, BLEED = 9, 79, 9


def lunge(act, easy=False):
    """Ticks from the lane's first mark to the dash, on her own clock: a frame
    the arena drops does not count."""
    pb, core = enter_boss(1, keep_open=True, clock=777, easy=easy)[:2]
    m = pb.memory
    share = (100, 70, 45, 20)[act]
    n, was = 0, None
    for frame in range(3000):
        m[bv.FORCE] = 0xFF
        m[bv.UNWINDS] = 0
        m[core + 14] = max(1, m[core + 23] * share // 100)
        m[PL + 2], m[PL + 15] = m[PL + 1], 60
        put16(pb, PL + 9, 150 if m[core + 3] < 100 else 40)
        put16(pb, PL + 11, 80)
        pb.tick()
        if frame < 200:                             # the act change has settled
            continue
        if m[core + 15] == bv.TELL:
            # Her timer's own steps: two ticks in one frame count two. A frame
            # can end between her new mode and the timer it sets, so the first
            # TELL frame may still read the old timer (0): that frame is one
            # tick of the mark, not a 220-tick wrap of (0 - 36) & 255.
            step = 1 if was is None else (was - m[LUNGE_T]) & 255
            n += 1 if step > 128 else step
            was = m[LUNGE_T]
        elif n:
            assert m[core + 15] == bv.DASH, m[core + 15]
            break
    pb.stop(save=False)
    return n


def thorns(act, beat, off, easy=False, down=0):
    """The styles of one volley at a hero `off` px beside the crown, or `down` px
    under it."""
    hero = [30, 96]
    pb, m, core, step = bv.stage(act, beat, easy, hero=hero)
    cx, cy = m[core + 3] + 12, m[core + 7] + 8
    side = 1 if cx < 112 else -1
    hero[0], hero[1] = cx + side * off - 8, max(16, min(cy - 12, 108))
    if down:
        assert cy + down - 12 <= 112, (cy, down)
        hero[1] = cy + down - 12
    got = bv.fire(m, step)
    styles = {v[2] for i, v in bv.kit(m).items() if i in got}
    pb.stop(save=False)
    return styles


def bites(tile):
    """A Rope drawn as `tile` on the hero, time after time: (HP lost, bleeds)."""
    pb, core = enter_boss(1, keep_open=True, clock=777)[:2]
    m = pb.memory
    slot = EN + 30 * 28
    lost = bled = 0
    for _ in range(60):
        for _ in range(12):
            m[bv.FORCE] = 0xFF
            m[core + 18] = 90                       # no volley
            for i in range(32):
                e = EN + i * 28
                if e not in (core, slot) and m[e] in (1, 2):
                    m[e] = m[e + 1] = 0
            m[PL + 1] = m[PL + 2] = 12
            m[STATUS] = m[TICKS] = 0
            m[PL + 15] = m[PL + 20] = 0
            put16(pb, PL + 9, 30)
            put16(pb, PL + 11, 100)
            for k in range(28):
                m[slot + k] = 0
            m[slot], m[slot + 1] = 2, 7
            put16(pb, slot + 3, 32)
            put16(pb, slot + 7, 104)
            m[slot + 12], m[slot + 13], m[slot + 14] = tile, 6, 1
            m[slot + 17], m[slot + 25], m[slot + 26] = ROPE, 0x77, 4
            pb.tick()
            if m[PL + 15]:                          # it bit
                pb.tick()
                lost += 12 - m[PL + 2]
                bled += m[STATUS] == BLEED
                break
    pb.stop(save=False)
    return lost, bled


def main():
    for act, easy, want in ((1, False, 36), (3, False, 36), (1, True, 40)):
        got = lunge(act, easy)
        print(f"  act {act + 1}, {'Easy' if easy else 'Normal'}: the lane is marked {got} ticks")
        # One more when a frame ends between her new mode and the timer it sets.
        assert want - 2 <= got <= want + 1, (act, easy, got)
    for easy in (False, True):
        for act, beat in ((0, 0), (0, 2), (1, 2), (2, 1)):
            near, far = thorns(act, beat, 40, easy), thorns(act, beat, 90, easy)
            print(f"  act {act + 1}, beat {beat}, {'Easy' if easy else 'Normal'}: near {near}, far {far}")
            assert near == {STAR} and far == {NEEDLE}, (act, beat, easy, near, far)
    under = thorns(0, 0, 0, down=64)
    print(f"  act 1, straight under her, 64 px: {under}")
    assert under == {NEEDLE}, under
    snake, rope = bites(SNAKELET), bites(SNAKELET - 1)
    print(f"  (HP lost, bleeds) in 60 tries: her snakelet {snake}, an ordinary Rope {rope}")
    assert snake[0] >= 5 and snake[1] == 0, snake
    assert rope[1] >= 3, rope
    print("[briar-fair] PASS")


if __name__ == "__main__":
    main()
