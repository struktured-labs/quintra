#!/usr/bin/env python3
"""Boss Rush: SELECT swaps the B tool in the fight, never opens the map (#1758).

Live ROM, a real rush from the title into fight 1:
- each SELECT steps the Pack aim page's walk (the hero's power, then every
  tool owned, and round again) and the room never stops being the screen;
- the HUD's B box shows the new icon inverted, then settles on its art, and a
  swap clears the item's NEW mark;
- with no B tool owned the item stays, SFX_REFUSE sounds, a red X covers the
  icon and then the icon is back;
- a thrown Boomerang flies on and comes home through swaps; swapping with B
  held for a spell casts nothing, throws nothing and costs no magic; a live
  ward keeps its clock;
- two runs of the same fight from one state, one mashing SELECT, stay in step:
  at most 10 ticks apart after 125 swaps, the boss and
  hero the same on each tick, no palette of its own, Doom Strike included;
- outside a rush SELECT still opens the Compass, and swaps nothing.

  QUINTRA_SHOT_DIR=dir python scripts/test_rush_select_swap.py
"""
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_rush import (  # noqa: E402
    ENT, ENT_SIZE, FAIL, N_ENT, PL, ROM, ROOM, ROOT, RUSH_STATE, Emu, check, start_rush,
    sym,
)

MAP = 8                                     # SCREEN_MAP, screen.h
# player_t offsets
HP_MAX, HP, MP_MAX, MP, IFRAMES, ACTIVE_ITEM, ACTIVE_CHARGE = 1, 2, 3, 4, 15, 18, 19
BOOMERANG = 45
KEYS = (45, 46, 47, 48)
NOTICE, FRAME = sym("_hud_notice_ticks"), sym("_loop_frame_counter")
WARD = sym("_magic_ward_ticks")
ICON = 127
SHOT_DIR = os.environ.get("QUINTRA_SHOT_DIR")
CROSS = bytes((0, 0, 0xC6, 0xC6, 0x6C, 0x6C, 0x38, 0x38,
               0x38, 0x38, 0x6C, 0x6C, 0xC6, 0xC6, 0, 0))
WILL, OWNED, NEW, WILL_LEVEL = 42, 44, 45, 48


def sym_bank(name):
    full = int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)",
                         ROM.with_suffix(".noi").read_text())[1], 16)
    return full >> 16, full & 0xFFFF


def art(e, tile=ICON):
    return bytes(e.m[1, 0x9000 + tile * 16 + i] for i in range(16))


def inverted(tile):
    out = bytearray()
    for lo, hi in zip(tile[::2], tile[1::2]):
        out += bytes((0, ~(lo | hi) & 0xFF))
    return bytes(out)


def live(e, n=1):
    """Room frames with the hero kept standing."""
    for _ in range(n):
        e.m[PL + HP] = e.m[PL + HP_MAX]
        e.m[PL + IFRAMES] = 200
        e.m[PL + WILL] = e.m[PL + WILL_LEVEL] = 0    # no "A MAX" notice
        e.tick()


def select(e, gap=2):
    e.pb.button_press("select")
    live(e, 2)
    e.pb.button_release("select")
    live(e, gap)


def calm(e):
    """Past the kit's opening HUD cards: 60 frames with no notice."""
    quiet = 0
    for _ in range(1200):
        live(e)
        quiet = 0 if e.m[NOTICE] else quiet + 1
        if quiet >= 60:
            return
    raise AssertionError("the HUD notice lane never cleared")


def item(e):
    return e.m[PL + ACTIVE_ITEM]


def shot(e, name):
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        e.pb.screen.image.resize((640, 576), 0).save(
            os.path.join(SHOT_DIR, f"{name}.png"))


def into_fight():
    e = Emu()
    assert start_rush(e) is not False
    assert e.until(lambda: e.scr() == ROOM, 600) >= 0, "no fight"
    e.tick(300)                              # past the fight's title card
    calm(e)
    e.m[PL + ACTIVE_ITEM] = 10 + e.m[PL]
    e.m[PL + ACTIVE_CHARGE] = 0
    return e


def tools(e, *ids):
    e.m[PL + OWNED] = (e.m[PL + OWNED] & 0x0F) | sum(
        0x10 << (i - 45) for i in ids)


def walk(e):
    tools(e, *KEYS)
    e.m[PL + NEW] |= 0xF0
    calm(e)
    power = item(e)
    seen, arts, screens = [], {}, set()
    for _ in range(5):
        select(e, 6)
        flash = art(e)
        shot(e, f"swap-{len(seen)}")
        live(e, 20)
        screens.add(e.scr())
        seen.append(item(e))
        arts[item(e)] = art(e)
        check(flash == inverted(arts[item(e)]),
              f"the B box flashes item {item(e)} and settles")
    check(seen == [*KEYS, power], f"SELECT walks the owned tools: {seen}")
    check(len(set(arts.values())) == 5, "each shows its own icon")
    check(screens == {ROOM}, f"the fight never leaves the room: {screens}")
    check(not e.m[PL + NEW] & 0xF0, "a swapped-in tool is no longer NEW")
    # Two fast presses land on the second tool, with its true art.
    select(e, 1)
    select(e, 1)
    live(e, 20)
    check(item(e) == KEYS[1] and art(e) == arts[KEYS[1]],
          "two quick presses settle on the second tool")


def refuse(e):
    tools(e)
    e.m[PL + ACTIVE_ITEM] = 10 + e.m[PL]
    played = []
    header = (ROOT / "src/audio/sfx.h").read_text()
    names = re.findall(r"^\s+(SFX_\w+)", header.split("enum {", 1)[1]
                       .split("};", 1)[0], re.M)
    at = sym("_sfx_play")
    e.pb.hook_register(0, at, lambda _: played.append(e.pb.register_file.A),
                       None)
    select(e, 6)
    x = art(e)
    shot(e, "refuse")
    live(e, 40)
    e.pb.hook_deregister(0, at)
    check(e.scr() == ROOM and item(e) == 10 + e.m[PL],
          "with no B tool SELECT changes nothing and opens nothing")
    check(names.index("SFX_REFUSE") in played, "and the refusal sounds")
    check(x == CROSS and art(e) != CROSS, "a red X covers the icon, then goes")


def shots(e):
    return [(i, e.m[ENT + i * ENT_SIZE + 17 + 6]) for i in range(N_ENT)
            if e.m[ENT + i * ENT_SIZE] == 1
            and e.m[ENT + i * ENT_SIZE + 1] & 0x11 == 0x11]


def mid_action(e):
    tools(e, *KEYS)
    e.m[PL + ACTIVE_ITEM] = BOOMERANG
    e.m[PL + ACTIVE_CHARGE] = 0
    live(e, 4)
    before = {s for s in shots(e)}
    e.pb.button_press("b")
    live(e, 3)
    e.pb.button_release("b")
    live(e, 2)
    thrown = [s for s in shots(e) if s not in before]
    check(len(thrown) == 1, f"the Boomerang is out: {thrown}")
    kept = 0
    for _ in range(3):
        select(e, 1)
        kept += thrown[0] in shots(e)
    check(kept == 3, "it flies on, the same shot, through three swaps")
    live(e, 200)
    check(thrown[0] not in shots(e), "and it comes home")

    # B held for a spell, then a swap to a tool.
    e.m[PL + ACTIVE_ITEM] = 10 + e.m[PL]
    e.m[PL + ACTIVE_CHARGE] = 0
    e.m[PL + MP] = 4
    live(e, 60)
    before = shots(e)
    e.pb.button_press("b")
    live(e, 10)
    select(e, 6)
    e.pb.button_release("b")
    live(e, 20)
    check(item(e) == BOOMERANG and e.m[PL + MP] == 4 and shots(e) == before,
          f"a held spell is dropped: MP {e.m[PL + MP]}, shots {shots(e)}")

    # A live ward.
    e.m[PL + ACTIVE_ITEM] = 10 + e.m[PL]
    e.m[PL + MP] = e.m[PL + MP_MAX]
    if e.m[PL] == 3:                         # Picsean's hold is Cure
        e.m[WARD] = 120
    else:
        e.pb.button_press("b")
        live(e, 34)
        e.pb.button_release("b")
        live(e, 4)
    t0 = e.m[WARD]
    select(e, 4)
    t1 = e.m[WARD]
    check(0 < t1 < t0, f"a live ward keeps its clock: {t0} -> {t1}")


def in_step(e):
    """The same 1500 frames twice, one with SELECT mashed."""
    tools(e, *KEYS)
    # Low enough for Harkstone's Doom Strike.
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] and e.m[b + 20] & 1 and e.m[b + 14]:
            e.m[b + 14] = max(1, e.m[b + 14] // 4)
    dooms = []
    at = sym_bank("_boss_doom_begin_len")
    e.pb.hook_register(*at, lambda _: dooms.append(1), None)
    pal = [sym("_palette_bg_shadow"), sym("_palette_obj_shadow")]
    live(e, 60)
    state = io.BytesIO()
    e.pb.save_state(state)
    ends = []
    for mash in (False, True):
        state.seek(0)
        e.pb.load_state(state)
        start = e.m[FRAME] | e.m[FRAME + 1] << 8
        trail = {}
        for f in range(1500):
            if mash and f % 12 == 0:
                e.pb.button_press("select")
            if mash and f % 12 == 3:
                e.pb.button_release("select")
            live(e)
            tick = ((e.m[FRAME] | e.m[FRAME + 1] << 8) - start) & 0xFFFF
            trail.setdefault(tick, (
                e.giant(), bytes(e.m[PL + i] for i in (HP, 9, 10, 11, 12)),
                e.scr(), bytes(e.m[a + i] for a in pal for i in range(64))))
        e.pb.button_release("select")
        live(e, 30)
        ends.append(trail)
    check(len(dooms) >= 2, f"both runs met a Doom Strike ({len(dooms)})")
    a, b = ends
    late = max(a) - max(b)
    check(late <= 10, f"125 swaps in 1500 frames run {late} ticks behind")
    # A frame can end inside a tick, between a hit and live()'s refill, and
    # one snapshot is torn. A run that really parted never comes back.
    diff = [t for t in b if t in a and a[t][:3] != b[t][:3]]
    if len(diff) <= 2 and all(a[u][:3] == b[u][:3] for t in diff
                              for u in range(t + 1, t + 20) if u in a and u in b):
        diff = []
    check(not diff, f"the boss and the hero stay in step: {len(diff)} of "
          f"{len(b)} ticks differ")
    # The boss pulses its own colours mid-tick, so compare what each slot
    # ever showed, not when.
    # A snapshot can also land inside the copy of a slot (three colours new,
    # one old): only colours that hold for two ticks running count.
    shown = [{(k, run[t][3][k:k + 8]) for t in run if t - 1 in run
              for k in range(0, 128, 8)
              if run[t][3][k:k + 8] == run[t - 1][3][k:k + 8]} for run in ends]
    # What holds for two ticks in one run may show for one in the other.
    ever = {(k, v[3][k:k + 8]) for v in ends[0].values() for k in range(0, 128, 8)}
    check(not shown[1] - ever, "and no palette appears that the fight "
          f"does not make itself: {shown[1] - shown[0]}")


def campaign():
    from test_will_max import boot, press, PLAYER, SCREEN
    pb = boot(0)
    try:
        assert pb.memory[RUSH_STATE] == 0
        pb.memory[PLAYER + OWNED] |= 0xF0
        was = pb.memory[PLAYER + ACTIVE_ITEM]
        press(pb, "select")
        for _ in range(240):
            pb.tick()
            if pb.memory[SCREEN] == MAP:
                break
        check(pb.memory[SCREEN] == MAP
              and pb.memory[PLAYER + ACTIVE_ITEM] == was,
              "outside a rush SELECT opens the Compass and swaps nothing")
    finally:
        pb.stop(save=False)


def main():
    e = into_fight()
    walk(e)
    if FAIL:
        sys.exit(f"[rush-select] FAIL {FAIL}")
    refuse(e)
    mid_action(e)
    in_step(e)
    e.pb.stop(save=False)
    campaign()
    if FAIL:
        sys.exit(f"[rush-select] FAIL {FAIL}")
    print("[rush-select] PASS SELECT swaps the B tool in a rush and stays the "
          "Compass everywhere else")


if __name__ == "__main__":
    main()
