#!/usr/bin/env python3
"""Closing the Pack mid-fight never leaves a boss arena white (#1720).

A Boss Rush playtest saw the Rimeweaver (Frost Wyrm) arena go solid white
after the Pack closed and stay so for a while. The room refresh itself was
sound; three things around it were not, and each is pinned here:

  1. the resume: the Pack and the Compass, opened and closed in every act and
     under a Doom Strike omen, give back the act's own colours, the veil down
     and the LCD on, and a picture that is not blank;
  2. the Doom Strike's white flash ran down in the boss's own tick, so a Stop
     (or any status that holds the boss) on the opened head held a pure white
     floor for its whole length;
  3. Act III's whiteout kept "the room's colours" from the live palettes, so
     a Will MAX wash was saved as the room's and came back at Act IV (or the
     kill) for good. Harkstone's dark had the same save.

Also: the whiteout keeps the walls apart from the floor, so the room never
reads as one blank white screen.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_boss_menu_white.py
"""
import sys

from test_boss_identity import EN, PL, addr, enter_boss

SHADOW, VEIL = addr("_palette_bg_shadow"), addr("_palette_veil")
SCREEN, ACT = addr("_loop_current_screen"), addr("_boss_act")
DOOM = addr("_reach_queue") + 614            # SCRATCH_DOOM: state, ticks
DOOM_STATE, DOOM_T, DOOM_FLASH = DOOM, DOOM + 1, DOOM + 17
KIND, TICKS = addr("_enemy_status_kind"), addr("_enemy_status_ticks")
ACTIVE, HITSTOP = addr("_status_enemy_active"), addr("_g_hitstop")
WY_MODE, WY_OPEN, WY_T = addr("_wy_mode"), addr("_wy_open"), addr("_wy_t")
HK_DARK = addr("_hk_dark")
ROOM = 5
FLOOR, WALL, DOOR = 0, 1, 3
WM_IDLE, WM_DOOM = 0, 12
OMEN, RECOVER = 1, 2
STOP = 4
# will_maxfx.c's wash_eclipse: near white, floor then wall.
ECLIPSE = [r | g << 5 | b << 10 for r, g, b in (
    (10, 6, 18), (18, 12, 26), (26, 22, 31), (31, 31, 31),
    (6, 3, 12), (13, 8, 21), (21, 17, 28), (29, 28, 31))]
WHITE = 0x7FFF
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg)
    failures += not ok


def pal(pb, slot):
    a = SHADOW + slot * 8
    return [pb.memory[a + i * 2] | pb.memory[a + i * 2 + 1] << 8 for i in range(4)]


def poke_pal(pb, slot, colours):
    for i, c in enumerate(colours):
        pb.memory[SHADOW + slot * 8 + i * 2] = c & 0xFF
        pb.memory[SHADOW + slot * 8 + i * 2 + 1] = c >> 8


def room(pb):
    return [pal(pb, s) for s in (FLOOR, WALL, DOOR)]


def blank_share(pb):
    """The share of the arena picture (above the HUD row) in its commonest
    colour: a blown-out screen is one colour nearly everywhere."""
    px = pb.screen.image.convert("RGB").crop((0, 0, 160, 136))
    counts = px.getcolors(160 * 136)
    return max(n for n, _ in counts) / (160 * 136)


def white_share(pb):
    px = pb.screen.image.convert("RGB").crop((0, 0, 160, 136))
    return sum(n for n, c in px.getcolors(160 * 136) if min(c) >= 240) / (160 * 136)


def tick(pb, n=1):
    for _ in range(n):
        pb.memory[PL + 15] = 255             # i-frames: the probe must not die
        pb.memory[PL + 2] = max(pb.memory[PL + 2], 8)
        pb.tick()


def until(pb, pred, limit, what):
    for n in range(limit):
        if pred():
            return n
        tick(pb)
    raise AssertionError(f"timed out: {what}")


def menu(pb, key="start"):
    """Open and close a menu; return once the room is shown again."""
    pb.button(key, 4)      # a 1-frame tap is lost when a busy tick overruns
    until(pb, lambda: pb.memory[SCREEN] != ROOM, 60, f"{key} did not open a menu")
    tick(pb, 40)
    pb.button(key, 4)
    until(pb, lambda: pb.memory[SCREEN] == ROOM, 60, "the menu did not close")
    until(pb, lambda: pb.memory[VEIL], 30, "the veil never went up")
    until(pb, lambda: not pb.memory[VEIL], 90, "the veil never came down")
    tick(pb, 2)                              # the revealed frame is on screen


def set_act(pb, boss, act):
    top = pb.memory[boss + 23]
    pb.memory[WY_OPEN] = 0
    pb.memory[boss + 14] = top * (4 - act) // 4 - 1
    until(pb, lambda: pb.memory[ACT] == act, 200, f"act {act}")
    tick(pb, 70)                             # the stagger and the sink


def rimeweaver_menus():
    pb, boss = enter_boss(3, keep_open=True)
    tick(pb, 60)
    own = room(pb)
    for act in range(4):
        if act:
            set_act(pb, boss, act)
        want = room(pb)
        check((want == own) == (act != 2), f"act {act + 1}: the room's light is the act's")
        for key in ("start", "select"):
            menu(pb, key)
            check(pb.memory[0xFF40] & 0x80 and room(pb) == want
                  and white_share(pb) < 0.25 and blank_share(pb) < 0.95,
                  f"act {act + 1}, {key}: the arena is back "
                  f"(white {white_share(pb):.2f}, one colour {blank_share(pb):.2f})")
        if act == 2:
            shades = {tuple(p) for p in want}
            f, w = want[0][0], want[1][0]    # the darkest: the walls' outline
            gap = sum(abs((f >> s & 31) - (w >> s & 31)) for s in (0, 5, 10))
            check(len(shades) == 3 and gap >= 10,
                  f"the whiteout keeps the walls apart from the floor (gap {gap})")
    pb.stop(save=False)
    return own


def doom_flash(own):
    """The omen, a menu in it, then the strike with a Stop on the open head."""
    pb, boss = enter_boss(3, keep_open=True)
    tick(pb, 60)
    set_act(pb, boss, 1)
    pb.memory[WY_MODE], pb.memory[WY_T] = WM_DOOM, 0
    until(pb, lambda: pb.memory[DOOM_STATE] == OMEN, 30, "no omen")
    tick(pb, 20)                             # its setup is a few long frames
    menu(pb)
    check(white_share(pb) < 0.25, f"a menu in the omen: white {white_share(pb):.2f}")
    until(pb, lambda: pb.memory[DOOM_STATE] == RECOVER, 400, "no strike")
    check(pal(pb, FLOOR) == [WHITE] * 4, "the strike flashes the floor white")
    until(pb, lambda: not pb.memory[HITSTOP], 30, "the hit-stop never ended")
    slot = (boss - EN) // 28
    pb.memory[KIND + slot], pb.memory[TICKS + slot] = STOP, 6
    pb.memory[ACTIVE] = 1
    left = pb.memory[DOOM_T]
    n = until(pb, lambda: pal(pb, FLOOR) != [WHITE] * 4, 120, "the flash never ended")
    check(pb.memory[KIND + slot] == STOP and left - pb.memory[DOOM_T] <= 1,
          "the Stop still held the boss as the flash ended")
    check(n <= 16, f"a stopped boss does not hold the flash ({n} frames)")
    until(pb, lambda: not pb.memory[KIND + slot], 120, "the Stop never ended")
    tick(pb, 8)
    check(room(pb) == own, "the floor is the room's own after the flash")
    pb.stop(save=False)


def flash_elsewhere():
    """The held flash on two Colossi with other bodies and tick paths."""
    for stage, name in ((2, "Kiln King"), (5, "Duskharrow")):
        pb, boss = enter_boss(stage, keep_open=True)
        tick(pb, 60)
        # A strike's recovery, as boss_doom_tick leaves it: flash 6, 60 ticks.
        own = pal(pb, FLOOR)
        for i, c in enumerate(own):
            pb.memory[DOOM + 18 + i * 2] = c & 0xFF
            pb.memory[DOOM + 19 + i * 2] = c >> 8
        poke_pal(pb, FLOOR, [WHITE] * 4)
        pb.memory[DOOM_FLASH], pb.memory[DOOM + 26] = 6, 1 | 3 << 3
        pb.memory[DOOM_T], pb.memory[DOOM_STATE] = 60, RECOVER
        slot = (boss - EN) // 28
        pb.memory[KIND + slot], pb.memory[TICKS + slot] = STOP, 6
        pb.memory[ACTIVE] = 1
        n = until(pb, lambda: pal(pb, FLOOR) != [WHITE] * 4, 120, "the flash never ended")
        check(n <= 16 and pb.memory[KIND + slot] == STOP and pal(pb, FLOOR) == own,
              f"{name}: a stopped boss does not hold the flash ({n} frames)")
        pb.stop(save=False)


def washed(own):
    """A Will wash is on the room when the whiteout re-saves its colours."""
    for end in ("Act IV", "the kill"):
        pb, boss = enter_boss(3, keep_open=True)
        tick(pb, 60)
        set_act(pb, boss, 2)
        poke_pal(pb, FLOOR, ECLIPSE[:4])
        poke_pal(pb, WALL, ECLIPSE[4:])
        until(pb, lambda: pal(pb, FLOOR) != ECLIPSE[:4], 40, "the wash was never re-whitened")
        # the wash is still what the save holds as the act turns
        if end == "Act IV":
            pb.memory[boss + 14] = pb.memory[boss + 23] // 4 - 1
            until(pb, lambda: pb.memory[ACT] == 3, 200, "Act IV")
            tick(pb, 60)
        else:
            fall = addr("_wy_dead")
            pb.memory[WY_MODE], pb.memory[addr("_wy_sunk")] = 4, 0
            pb.memory[boss + 14] = 1
            for _ in range(1200):
                if pb.memory[fall]:
                    break
                pb.memory[WY_OPEN], pb.memory[WY_MODE] = 60, 4
                pb.memory[WY_T] = 1
                pb.memory[PL + 9] = pb.memory[addr("_wy_tx")] * 8 + 32
                pb.memory[PL + 10] = 0
                pb.memory[PL + 11] = (pb.memory[addr("_wy_ty")] + 6) * 8 + 1
                pb.memory[PL + 12] = 0
                pb.memory[boss + 14] = min(pb.memory[boss + 14], 1)
                (pb.button_press if _ & 1 else pb.button_release)("a")
                pb.button_press("up")
                tick(pb)
            pb.button_release("a")
            pb.button_release("up")
            assert pb.memory[fall], "the wyrm never fell"
            tick(pb, 20)
        check(room(pb) == own, f"{end} gives back the room's own colours, not the wash "
              f"(floor {[hex(c) for c in pal(pb, FLOOR)]})")
        pb.stop(save=False)


def harkstone_washed():
    pb, boss = enter_boss(0, keep_open=True)
    tick(pb, 60)
    own = room(pb)
    top = pb.memory[boss + 23]
    pb.memory[boss + 14] = top // 4 - 1
    until(pb, lambda: pb.memory[HK_DARK], 900, "Harkstone's dark")
    dark = room(pb)
    menu(pb)
    check(room(pb) == dark and dark != own, "Harkstone: a menu in the dark keeps it dark")
    pb.stop(save=False)


if __name__ == "__main__":
    colours = rimeweaver_menus()
    doom_flash(colours)
    flash_elsewhere()
    washed(colours)
    harkstone_washed()
    print(f"{failures} failures")
    sys.exit(bool(failures))
