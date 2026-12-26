#!/usr/bin/env python3
"""Corvin's Max-Will A lands on the Colossi and draws cleanly there (#1736).

A Boss Rush playtest found the full-Will A useless on bosses and broken to
look at. A rush starts at mastery L1, whose two feathers flew 40 px and cut
only within 12 px of a body's centre: they missed Colossi an ordinary A hit,
and one hit was all a Colossus took, half of what that A does.

Live Boss Rush arenas, Corvin picked on the build screen, the boss held open
where it has armour:

  1. from beside the boss and from range, a MAX takes at least what one
     ordinary A takes from the same spot, at every mastery level;
  2. an armoured or shut boss still takes nothing, and does not cost the art
     its carrier (the damage of every other body it meets);
  3. Hexa Dragmar's open heart takes the MAX, its closed one does not;
  4. while the art runs, OBJ palette 2 (boss shots, Briar's warning) keeps
     the quill's colours until the snap; the art's tiles stay its own; a
     cell it leaves unlit never blanks another body's; a tile body's ground
     follows the room's wash;
  5. nothing of the art is left behind.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_corvin_max_boss.py
"""
import io
import sys

import quintra_rush_page as page
from quintra_vram import vram
from test_boss_identity import addr, put16
from test_boss_rush import (BOSS, ENT, Emu, HEXA_CORE, HEXA_ON, IS_BOSS, PL, PL_HP,
                            ROOM, TITLE)

CORVIN = 2
LIVE, TICK = addr("_will_maxfx_live"), addr("_will_maxfx_t")
LOCK = addr("_picsean_vortex_slow_charge")
ART_OAM, SHADOW = addr("_will_maxfx_oam"), addr("_shadow_OAM")
DRAW, GUARD_END = addr("_will_maxfx_draw"), addr("_oam_guard_end")
OBJ_PAL, BG_PAL = addr("_palette_obj_shadow"), addr("_palette_bg_shadow")
WILL, PIPS, MASTERY = PL + 42, PL + 48, PL + 49
ART_TILES = range(200, 204)
WY_OPEN, WY_MODE = addr("_wy_open"), addr("_wy_mode")
HK_WINDOW, BOG_OPEN = addr("_hk_window"), addr("_bog_open")
HEART = addr("_hexa_heart_open")
HEAD_OPEN = addr("_hexa_head_open")
OWED = addr("_hexa_brood_owed")      # a hatchling cleared is a point off the bar
# The bosses an ordinary A can always reach once held open, and how.
OPEN = {3: ((WY_OPEN, 60), (WY_MODE, 4)), 4: ((BOG_OPEN, 60),), 5: (), 6: ()}
NAMES = {1: "Briar Crown", 3: "Rimeweaver", 4: "Bogheart", 5: "Duskharrow",
         6: "Sun Golem"}
# From the core's x to the hero's, so his lane is the soft part's middle.
LANE = {3: 4, 4: -4}
FRAMES = 110
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    failures += not ok


def arena(k):
    e = Emu()
    assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
    e.tick(20)
    e.tap("b")
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(25)
    page.pick_hero(e.pb, CORVIN)
    page.to_row(e.pb, page.OPT_BOSS)
    for _ in range(min(k, 10 - k)):
        e.tap("right" if k <= 5 else "left")
        e.tick(18)
    e.tap("a")
    assert e.until(lambda: e.scr() == ROOM and e.m[HEXA_ON if k == 9 else IS_BOSS], 1200) >= 0
    assert e.m[PL] == CORVIN
    for _ in range(150):
        e.m[PL + 15], e.m[PL + PL_HP] = 255, 8
        e.tick()
    buf = io.BytesIO()
    e.pb.save_state(buf)
    return e, buf


def core(e):
    if e.m[HEXA_ON]:
        return ENT + e.m[HEXA_CORE] * 28
    return next(b for b in range(ENT, ENT + 32 * 28, 28)
                if e.m[b] == 2 and e.m[b + 20] & 1 and e.m[b + 14])


def word(m, a):
    return m[a] | m[a + 1] << 8


def cast(e, buf, level, gap, hold=(), each=None, below=32, lane=8):
    """Fire up from `gap` px under the boss. level 0: one ordinary A."""
    buf.seek(0)
    e.pb.load_state(buf)
    m, b = e.m, core(e)
    hx = (word(m, b + 3) + lane) & 0xFFFF
    hy = min(word(m, b + 7) + below + gap, 112)
    m[MASTERY] = max(level, 1)
    m[WILL], m[PIPS], m[LOCK] = (90, 1, 0) if level else (0, 0, 0)
    m[PL + 8] = 0                                   # LCK 0: no crits
    for i in range(32):                             # no shot blocks the lane
        s = ENT + i * 28
        if m[s] == 1:
            m[s] = m[s + 1] = 0
    lost, live = 0, 0
    for f in range(FRAMES):
        if f == 0:
            e.pb.button_press("up")
        elif f == 2:
            e.pb.button_press("a")
        elif f == 8:
            e.pb.button_release("a")
            e.pb.button_release("up")
        m[PL + 15], m[PL + PL_HP] = 3, 8
        if not level:
            m[WILL] = 0
        put16(e.pb, PL + 9, hx)
        put16(e.pb, PL + 11, hy)
        for a, v in hold:
            m[a] = v
        hp, owed = m[b + 14], m[OWED]
        e.tick()
        hp -= max(0, owed - m[OWED]) if m[HEXA_ON] else 0
        if m[b] == 2 and m[b + 14] < hp:
            lost += hp - m[b + 14]
        live += m[LIVE] != 0
        if each:
            each(e, f)
    assert not level or live > 15, f"the L{level} MAX never fired"
    assert not m[LIVE], f"the L{level} art never ended"
    return lost


def damage():
    for k, hold in OPEN.items():
        e, buf = arena(k)
        for gap in (4, 32):
            lane = LANE.get(k, 8)
            tap = cast(e, buf, 0, gap, hold, lane=lane)
            got = [cast(e, buf, lv, gap, hold, lane=lane) for lv in (1, 2, 3, 4)]
            check(tap and all(g >= tap for g in got),
                  f"{NAMES[k]}, {gap} px off: MAX L1-L4 take {got}, one ordinary A {tap}")
            check(got == sorted(got), f"{NAMES[k]}, {gap} px off: no level hits softer")
        e.pb.stop(save=False)


def armour():
    e, buf = arena(3)
    shut = ((WY_OPEN, 0), (WY_MODE, 0))
    check(cast(e, buf, 4, 4, shut) == 0, "a shut Rimeweaver takes nothing")
    e.pb.stop(save=False)
    # Briar's shut crown is slot 0: a body in a later slot still takes both beats.
    e, buf = arena(1)
    m = e.m
    slot = ENT + 20 * 28

    def dummy(e, f):
        b = core(e)
        if f == 0:
            for i in range(28):
                m[slot + i] = 0
            m[slot], m[slot + 1] = 2, 7
            m[slot + 12], m[slot + 14] = 20, 200
            m[slot + 25] = 0x77
        put16(e.pb, slot + 3, word(m, b + 3) + 8)
        put16(e.pb, slot + 7, word(m, b + 7) + 10)
        m[slot + 16] = 120
        taken.append(200 - m[slot + 14])
    taken = []
    crown = cast(e, buf, 4, 30, (), dummy)
    check(crown == 0 and taken[-1] > 12,
          f"the shut crown ({crown}) does not swallow the art: the body beside it lost {taken[-1]}")
    e.pb.stop(save=False)


def hexa():
    e, buf = arena(9)
    for lit, name in ((0, "closed"), (1, "open")):
        got = [cast(e, buf, lv, 0, ((HEART, lit),), below=30, lane=0) for lv in (1, 4)]
        check(all(got) if lit else not any(got), f"Hexa's {name} heart takes {got}")
    # #1818: the core stands on an open head, and the art finds it there.
    buf.seek(0)
    e.pb.load_state(buf)
    for _ in range(4):
        e.m[HEAD_OPEN] = 2
        e.m[PL + 15] = 255
        e.tick()
    at = word(e.m, core(e) + 3), word(e.m, core(e) + 7)
    here = io.BytesIO()
    e.pb.save_state(here)
    got = [cast(e, here, lv, 0, ((HEAD_OPEN, 2),), below=30, lane=0) for lv in (1, 4)]
    check(at == (112, 24) and all(got), f"Hexa's open head at {at} takes {got}")
    e.pb.stop(save=False)


def clean_art():
    """Palettes, tiles and other bodies' cells while the art runs."""
    for k in (3, 6):
        for level in (1, 4):
            e, buf = arena(k)
            m = e.m
            quill = [word(m, OBJ_PAL + 16 + i * 2) for i in range(4)]
            before, blanked, tiles, pals, ground = {}, [], set(), set(), []

            def drawing(_):
                before.clear()
                before.update({s: tuple(m[SHADOW + s * 4 + i] for i in range(4))
                               for s in range(32, 36)})

            def built(_):
                if not m[LIVE] or not before:
                    return
                for s in range(32, 36):
                    was = before[s]
                    art = m[ART_OAM + (s - 32) * 4]
                    if was[0] and not (was[2] in ART_TILES and not was[3] & 8) \
                            and not art and not m[SHADOW + s * 4]:
                        blanked.append((m[TICK], s, was))
                before.clear()

            e.pb.hook_register(DRAW >> 16, DRAW & 0xFFFF, drawing, None)
            e.pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)

            def each(e, f):
                if not m[LIVE] or m[TICK] < 2:
                    return
                if m[TICK] < 40:
                    tiles.add(bytes(vram(e.pb, 0, 0x8000 + 200 * 16, 0x8000 + 204 * 16)))
                    pals.add(tuple(word(m, OBJ_PAL + 16 + i * 2) for i in range(4)))
                floor = [word(m, BG_PAL + i * 2) for i in range(4)]
                ground.append((m[TICK], word(m, BG_PAL + 5 * 8) in floor))
            cast(e, buf, level, 32, OPEN[k], each)
            name = f"{NAMES[k]} L{level}"
            check(pals == {tuple(quill)}, f"{name}: OBJ palette 2 keeps the quill's colours")
            check(len(tiles) == 1, f"{name}: the art's tiles are written once ({len(tiles)})")
            check(not blanked, f"{name}: no unlit cell blanks another body {blanked[:3]}")
            stray = [t for t, ok in ground if not ok]
            check(len(stray) <= 1, f"{name}: the body's ground follows the wash {stray[:6]}")
            left = [s for s in range(40) if m[SHADOW + s * 4]
                    and m[SHADOW + s * 4 + 2] in ART_TILES and not m[SHADOW + s * 4 + 3] & 8]
            check(not left, f"{name}: the art leaves no cell behind {left}")
            check([word(m, OBJ_PAL + 16 + i * 2) for i in range(4)] == quill,
                  f"{name}: OBJ palette 2 is the quill's again")
            e.pb.stop(save=False)


if __name__ == "__main__":
    damage()
    armour()
    hexa()
    clean_art()
    print(f"{failures} failures")
    sys.exit(bool(failures))
