#!/usr/bin/env python3
"""Solmar swaps his A and B heroes mid-run on the Pack's KIT page (#1767).

Real ROM, a real Solmar run, driven through the Pack:
- START, SELECT, SELECT opens the page; for any other hero that second SELECT
  still opens PACK SLOTS;
- RIGHT walks his attack through all five heroes: class, weapon, the art of
  the slot he now draws from and his own colours follow, a found weapon stays,
  and a shot of the new hero's leaves on A;
- his magic walks the same way: the B power, the HUD's icon and the spell a B
  tap casts follow, and a B tool stays in hand;
- SPD: laps through Wolfkin never stack or lose his +1, at any SPD up to the
  cap;
- every hero's MAX, swapped away while live to each other hero, ends: no art,
  carrier or shot left, the floor and hero colours back, the recast lock kept;
- a live ward runs on, and a held B is dropped;
- over a pit as Corvin, in water as Picsean: heroes who could not stand there
  are skipped, or the swap is refused;
- the suspend save carries the swapped kit and the SPD bit, and still refuses
  a byte with stray bits;
- the same page works in a Boss Rush fight.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with "pyboy==2.7.0" \\
        python scripts/test_solmar_swap.py
"""
from __future__ import annotations

import os
import sys

import test_hero_win_crowns as hw
import test_solmar as ts
import test_solmar_views as tv
from test_enemy_shot_shapes import Caller
from test_will_max import clear_arena
from test_will_max_v2 import arm, carriers, crawler, press_max

addr, check = hw.addr, ts.check
PL, SCREEN = hw.PL, hw.SCREEN
SOLMAR, SPD, WEAPON, ITEM, MP, MP_MAX = ts.PL_SOLMAR, 7, 21, 18, 4, 3
KIT_OPEN, SWAP_FROM = addr("_solmar_kit_open"), addr("_solmar_swap_from")
KIT_ROW = addr("_solmar_kit_row")
LIVE, VORTEX = addr("_will_maxfx_live"), addr("_picsean_vortex_ticks")
WOLF_MODE, LOCK = addr("_wolfkin_max_mode"), addr("_picsean_vortex_slow_charge")
BG, OBJ = addr("_palette_bg_shadow"), addr("_palette_obj_shadow")
WARD, WARD_KIND = addr("_magic_ward_ticks"), addr("_magic_ward_kind")
ENT, TILEMAP = addr("_entities"), addr("_room_tilemap")
ROOM, PACK, SPD_CAPPED, SPD_MAX = 5, 9, 0x08, 12
NAMES = tv.NAMES
SHOTS = os.environ.get("QUINTRA_SHOT_DIR")


def tap(pb, button, n=1):
    for _ in range(n):
        pb.memory[PL + 15] = 200
        pb.button_press(button); pb.tick(4)
        pb.button_release(button); pb.tick(10)


def open_kit(pb):
    m = pb.memory
    m[PL + 45] &= 0x0F                   # no NEW B item: START opens the Pack
    for _ in range(4):
        tap(pb, "start")
        if m[SCREEN] == PACK:
            break
    assert m[SCREEN] == PACK, m[SCREEN]
    pb.tick(10)
    tap(pb, "select", 2)
    assert m[KIT_OPEN] == 1, "the KIT page did not open"


def leave(pb):
    tap(pb, "b")
    for _ in range(300):
        pb.memory[PL + 15] = 200
        if pb.memory[SCREEN] == ROOM and not pb.memory[addr("_palette_veil")]:
            break
        pb.tick()
    assert pb.memory[SCREEN] == ROOM
    pb.tick(12)


def colours(pb, base, slots):
    return [bytes(pb.memory[base + s * 8 + i] for i in range(8)) for s in slots]


def court(pb):
    clear_arena(pb)
    m = pb.memory
    m[PL + 9], m[PL + 10], m[PL + 11], m[PL + 12] = 72, 0, 60, 0
    pb.tick(20)


def player_shots(pb):
    m = pb.memory
    return [i for i in range(32) if m[ENT + i * 28] == 1
            and m[ENT + i * 28 + 1] & 0x11 == 0x11]


def walk_attack(pb):
    m = pb.memory
    court(pb)
    hero = colours(pb, OBJ, [1])
    for want in (1, 2, 3, 4, 0):
        open_kit(pb)
        tap(pb, "right")
        if SHOTS and want == 1:
            os.makedirs(SHOTS, exist_ok=True)
            pb.screen.image.resize((640, 576), 0).save(f"{SHOTS}/kit.png")
        leave(pb)
        name = NAMES[want]
        check((m[PL], m[PL + WEAPON]) == (want, want),
              f"attack of {name}: class {m[PL]}, weapon {m[PL + WEAPON]}")
        check(m[PL + SPD] == (6 if want == 0 else 5), f"  SPD {m[PL + SPD]}")
        front = all(ts.obj_tiles(pb, tv.BANDS[p][0] + want * 4, 4)[32:]
                    == ts.art(p)[32:] for p in ("idle", "walk_a", "walk_b"))
        check(front and colours(pb, OBJ, [1]) == hero,
              "  he still looks like himself, in his own colours")
        tile, _ = tv.face(pb, "down")
        check(tv.walk_slot(tile)[1] == want, f"  drawn from {name}'s slot")
        court(pb)
        m[PL + 22] = 0
        before = set(player_shots(pb))
        pb.button_press("a"); pb.tick(6); pb.button_release("a")
        fired = set(player_shots(pb)) - before
        check(bool(fired), f"  A fires ({len(fired)} parts)")
        pb.tick(40)
    m[PL + WEAPON] = 9
    open_kit(pb); tap(pb, "left"); leave(pb)
    check(m[PL] == 4 and m[PL + WEAPON] == 9, "a found A weapon stays in hand")
    m[PL + WEAPON] = 4
    open_kit(pb); tap(pb, "right"); leave(pb)


def walk_magic(pb):
    m = pb.memory
    icons = []
    for want in (1, 2, 3, 4, 0):
        open_kit(pb); tap(pb, "down"); tap(pb, "right"); leave(pb)
        check(m[PL + SOLMAR] == 0x80 | want and m[PL + ITEM] == 10 + want
              and m[PL] == 0, f"magic of {NAMES[want]}: byte "
              f"{m[PL + SOLMAR]:#x}, item {m[PL + ITEM]}")
        for _ in range(400):
            if not m[addr("_hud_notice_ticks")]:
                break
            pb.tick()
        icons.append(bytes(m[1, 0x9000 + 127 * 16 + i] for i in range(16)))
        court(pb)
        m[PL + MP] = m[PL + MP_MAX]
        m[addr("_magic_tap_cd")] = 0
        m[ts.LAST_SPELL] = 0xFF
        tap(pb, "b")
        check(m[ts.LAST_SPELL] == want * 2, f"  a B tap casts spell {m[ts.LAST_SPELL]}")
        pb.tick(30)
    check(len(set(icons)) == 5, "five powers, five HUD icons")
    m[PL + 44] |= 0x10
    m[PL + ITEM] = 45
    open_kit(pb); tap(pb, "down"); tap(pb, "right")
    check(m[PL + ITEM] == 45, "a B tool stays in hand")
    tap(pb, "left"); leave(pb)
    m[PL + ITEM] = 10


def speed(pb):
    m = pb.memory
    for start in (6, SPD_MAX - 1, SPD_MAX):
        m[PL] = 0; m[PL + SOLMAR] = 0x80; m[PL + WEAPON] = 0
        m[PL + SPD] = start
        open_kit(pb)
        seen = []
        for _ in range(3):
            tap(pb, "right"); seen.append(m[PL + SPD])
            tap(pb, "right", 4); seen.append(m[PL + SPD])
        tap(pb, "left"); tap(pb, "right"); seen.append(m[PL + SPD])
        leave(pb)
        check(seen == [start - 1, start] * 3 + [start] and m[PL] == 0,
              f"SPD {start}: three laps and back read {seen}")
    # His +1 could not go on at the cap, so nothing comes off either.
    m[PL] = 1; m[PL + WEAPON] = 1; m[PL + SPD] = SPD_MAX
    open_kit(pb)
    seen = []
    for _ in range(3):
        tap(pb, "left"); seen.append((m[PL + SPD], m[PL + SOLMAR] & SPD_CAPPED))
        tap(pb, "right"); seen.append((m[PL + SPD], m[PL + SOLMAR] & SPD_CAPPED))
    check(seen == [(SPD_MAX, 8), (SPD_MAX, 0)] * 3, f"at the cap: {seen}")
    m[PL + SPD] = 5
    tap(pb, "left"); leave(pb)


def mid_max(pb):
    m = pb.memory
    floor, bodies = range(5), (1, 2, 3)
    for hero in range(5):
        for step in range(1, 5):
            court(pb)
            m[LOCK] = 0
            want = colours(pb, BG, floor), colours(pb, OBJ, bodies)
            m[PL + 49] = 4
            arm(pb)
            fired = press_max(pb)
            pb.tick(6)
            live = m[LIVE] or m[VORTEX] or m[WOLF_MODE]
            shown = f"{NAMES[hero]}'s MAX to {NAMES[(hero + step) % 5]}"
            open_kit(pb); tap(pb, "right", step); leave(pb)
            left = (m[LIVE], m[VORTEX], m[WOLF_MODE], len(carriers(pb)),
                    len(player_shots(pb)), m[SWAP_FROM])
            got = colours(pb, BG, floor), colours(pb, OBJ, bodies)
            check(fired and live and left == (0,) * 6, f"{shown}: nothing left {left}")
            check(m[LOCK] == 1, "  the recast lock stays")
            check(got[0] == want[0], "  the floor's colours are back")
            check(got[1][0] == want[1][0], "  and his own")
            # Home again, then on to the next hero.
            open_kit(pb); tap(pb, "left", step); leave(pb)
            m[LOCK] = 0
        open_kit(pb); tap(pb, "right"); leave(pb)


def ward(pb):
    m = pb.memory
    court(pb)
    m[PL + SOLMAR] = 0x80; m[PL + ITEM] = 10
    m[PL + MP] = m[PL + MP_MAX]
    m[addr("_magic_ward_cd")] = m[WARD] = 0
    pb.button_press("b"); pb.tick(34); pb.button_release("b"); pb.tick(4)
    kind, left = m[WARD_KIND], m[WARD]
    open_kit(pb); tap(pb, "right"); tap(pb, "down"); tap(pb, "right"); leave(pb)
    check(left and 0 < m[WARD] < left + 1 and m[WARD_KIND] == kind,
          f"a live ward runs on: {left} -> {m[WARD]}, kind {m[WARD_KIND]}")
    pb.tick(200)
    check(not m[WARD], "and ends")
    open_kit(pb); tap(pb, "left"); tap(pb, "down"); tap(pb, "left"); leave(pb)


def footing(pb):
    m = pb.memory

    def under(tile):
        for ty in range(7, 11):
            for tx in range(8, 13):
                m[TILEMAP + ty * 20 + tx] = tile
    m[PL + 44] = 0                       # no Waygear, no B tools
    for hero, tile, allowed, what in ((2, 5, None, "a pit"), (3, 97, None, "water"),
                                      (1, 100, None, "a boulder")):
        court(pb)
        m[PL], m[PL + WEAPON] = hero, hero
        open_kit(pb)
        under(tile)
        tap(pb, "right"); tap(pb, "left")
        got = m[PL]
        under(1)
        tap(pb, "right")
        check(got == hero and m[PL] == (hero + 1) % 5,
              f"{NAMES[hero]} on {what} keeps his attack; off it he swaps")
        leave(pb)
    m[PL], m[PL + WEAPON] = 0, 0


def save(pb):
    m = pb.memory
    caller = Caller(pb)
    saver, loader = addr("_sram_save_run"), addr("_sram_load_run")
    m[PL], m[PL + WEAPON], m[PL + SOLMAR], m[PL + ITEM] = 0, 0, 0x8A, 12
    m[PL + SPD] = SPD_MAX
    caller.call(saver)
    m[PL], m[PL + SOLMAR], m[PL + SPD] = 1, 0, 3
    ok = caller.call(loader)
    check(ok == 1 and (m[PL], m[PL + SOLMAR], m[PL + SPD]) == (0, 0x8A, SPD_MAX),
          f"the suspend save keeps the kit and the SPD bit ({ok}, "
          f"{m[PL + SOLMAR]:#x})")
    m[PL + SOLMAR] = 0x90
    caller.call(saver)
    m[PL + SOLMAR] = 0x80
    check(caller.call(loader) == 0, "a byte with a stray bit is still refused")
    m[PL], m[PL + SOLMAR], m[PL + SPD] = 0, 0x80, 6


def others():
    pb = hw.boot()
    try:
        hw.to_class_select(pb)
        hw.press(pb, "a")
        for _ in range(1200):
            if pb.memory[SCREEN] == ROOM:
                break
            pb.tick()
        pb.tick(90)
        tap(pb, "start"); pb.tick(10); tap(pb, "select", 2)
        check(not pb.memory[KIT_OPEN] and pb.memory[SCREEN] == PACK,
              "Wolfkin has no KIT page")
    finally:
        pb.stop(save=False)


def rush():
    from test_boss_rush import Emu, start_rush, BOSS, sym
    import quintra_rush_page as page
    os.environ.setdefault("QUINTRA_KEEP_VIGNETTES", "0")
    e = Emu()
    e.until(lambda: e.scr() == 1, 3000); e.tick(20)
    e.m[sym("_solmar_session_unlock") if "_solmar_session_unlock" in open(
        hw.ROM.with_suffix(".noi")).read() else 0] = 1
    e.tap("b")
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(10)
    page.pick_hero(e.pb, page.HERO_SOLMAR)
    e.tap("a")
    assert e.until(lambda: e.scr() == ROOM, 900) >= 0
    e.tick(300)
    pb, m = e.pb, e.m
    was = m[PL]
    check(m[PL + SOLMAR] & 0x80, "Solmar stands in a Boss Rush fight")
    open_kit(pb); tap(pb, "right"); leave(pb)
    check(m[PL] == (was + 1) % 5 and m[SCREEN] == ROOM and e.giant(),
          "and swaps his attack there, the boss still up")
    pb.stop(save=False)


def main() -> int:
    pb = tv.start_run(0)
    try:
        assert pb.memory[PL + SOLMAR] == 0x80 and pb.memory[PL] == 0
        for step in (walk_attack, walk_magic, speed, mid_max, ward, footing, save):
            print(f"[solmar swap] {step.__name__}")
            step(pb)
    finally:
        pb.stop(save=False)
    others()
    rush()
    if ts.FAILS:
        print(f"[solmar swap] FAIL {len(ts.FAILS)}: " + "; ".join(ts.FAILS))
        return 1
    print("[solmar swap] PASS Solmar trades either hero mid-run, cleanly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
