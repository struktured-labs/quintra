#!/usr/bin/env python3
"""Boss Rush build screen (#1708): framed, coloured panels that tell the truth.

The page before fight 1 has four tinted panels from game/rush_gift.c (VESSEL
and STATS side by side, STARTING KIT, FIRST FOE), a ruled title and the
controls. Over several seeds this checks that:
- every panel's frame is whole, in its own BG palette, and the palettes and
  panel floors differ;
- the hero, weapon, B tool, relics, stats and seed on screen match the
  player struct and the live seed;
- the hero's 16x16 portrait and one icon per kit row and stat are up, each
  with its own art and colours (the relics' against their source tiles);
- every kit name fits its panel (from the source tables);
- every colour survives a real CGB's palette rules (PyBoy keeps writes that
  hardware drops), and the page is up within ten frames;
- the option rows (#1727) change hero and mode, and SELECT rerolls, in place:
  after each the page is as whole, and the dealt hero gets the dealt kit back;
- the HERO row opens on RANDOM (#1734): rerolls there deal a new hero untagged;
- B with no option changed goes back to the title (#1749): the same title, to
  the pixel and in a real CGB's palette RAM, with the save banks untouched. A
  B that resets never leaves too, and a held B does not act on the title.
  START, CONTINUE and a second rush then start as if no rush had been opened.

  uv run --with pyboy python scripts/test_rush_build_screen.py
"""
import io
import os
import re
import sys
from pathlib import Path

# These boots film the title frame by frame, and the shim sets its clock in the
# middle of that.
os.environ["QUINTRA_RAW_CLOCK"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quintra_rush_page as page  # noqa: E402
import test_boss_rush as tb  # noqa: E402
from test_boss_rush import (  # noqa: E402
    BOSS, NOI, PL, ROOM, ROOT, RS, RUSH_STATE, TITLE, Emu, check, sym)
import gen_gear_art  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
from quintra_sram import suspend_complete  # noqa: E402
from test_title_version import font_tiles  # noqa: E402

TL, TR, BL, BR, HT, HB, VL, VR, RULE, GEM, SKULL, ARROW = range(96, 108)
P_HERO, P_STATS, P_KIT, P_OPT, P_GOLD, P_SLOT, P_NAME = range(1, 8)
# x0, y0, x1, y1, palettes allowed inside, label
PANELS = [(0, 1, 9, 5, {P_HERO, P_NAME}, "VESSEL"),
          (10, 1, 19, 5, {P_STATS}, "STATS"),
          (0, 6, 19, 11, {P_KIT, P_SLOT}, "STARTING KIT"),
          (0, 12, 19, 16, {P_OPT, P_GOLD}, "OPTIONS")]
KIT_Y, KIT_X = 7, 5
PL_ATK, PL_DEF, PL_WEAPON, PL_INV, PL_WAYGEAR = 5, 6, 21, 24, 44
NOTES = ("STARTING KIT", "OPTIONS")
HEROES = ["WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE"]
SRC = (ROOT / "src/game/boss_rush.c").read_text()
CARDS = {int(i): n for i, n in re.findall(r'\{ (\d+), "([^"]+)",', SRC)}
STARTERS = re.findall(r'"([^"]+)"', re.search(
    r"rush_starter_name\[5\] = \{(.*?)\};", SRC, re.S).group(1))
ART = [[int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", re.search(
    rf"sprite_class_{h.lower()}\[64\] = \{{(.*?)\}}",
    (ROOT / "src/render/sprites_gen.c").read_text(), re.S).group(1))] for h in HEROES]
# The relics' 8x8 art, by the name the kit panel gives them (ids 20..29).
ICONS = dict(zip((CARDS[i] for i in range(20, 30)), (
    [int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", row)] for row in re.findall(
        r"^\s*\{((?:0x[0-9A-F]{2},?){16})\}", re.search(
            r"sprite_item_icons\[30\]\[16\] = \{(.*?)\n\};",
            (ROOT / "src/render/tiles_items.c").read_text(), re.S).group(1), re.M))))
# Two top tiles per pose: hero, then tiers base / marked / crested, 18 a tier.
GEAR = [int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", gen_gear_art.build())]
GEAR_TIER = sym("_room_appearance_tier")


def portrait(e, cls):
    """The hero's idle art, its top half marked or crested from gear tier 2."""
    tier = e.m[GEAR_TIER]
    if tier < 2:
        return ART[cls]
    at = (cls * 3 + tier - 1) * 288
    return GEAR[at:at + 32] + ART[cls][32:]


BG_PAL = sym("_palette_bg_shadow")
OBJ_PAL = sym("_palette_obj_shadow")
VEIL = sym("_palette_veil")
EASY = sym("_class_select_easy_mode")
FOES = re.findall(r'"([^"]+)"', re.search(
    r"rush_boss_name\[RUSH_BOSSES\] = \{(.*?)\};", SRC, re.S).group(1))


def attr(e, x, y):
    return e.m[1, 0x9800 + y * 32 + x] & 7


def oam(e, i):
    return tuple(e.m[0xFE00 + i * 4 + k] for k in range(4))


def colours(e, base, slot):
    return tuple(e.m[base + slot * 8 + k] for k in range(8))


def easy(e):
    return e.m[EASY]


def options(e, tag):
    """Each row reads its value; the lit one alone has cursor and arrows."""
    lit = page.rush(e.m, page.R_CURSOR)
    hero = ((HEROES + ["SOLMAR"])[page.rush(e.m, page.R_HERO)]
            if page.rush(e.m, page.R_PICKED) else "RANDOM")
    k = page.rush(e.m, page.R_FIRST)
    rows = [("HERO", hero), ("BOSS", "DRAGMAR" if k == 9 else FOES[k]),
            ("MODE", "EASY" if easy(e) else "NORMAL")]
    for i, (name, value) in enumerate(rows):
        y, on = 13 + i, i == lit
        want = ([GEM if on else 0] + font_tiles(name) + [ARROW if on else 0]
                + font_tiles(value.ljust(11)) + [ARROW if on else 0])
        check(e.row(y, 1, 18) == want, f"{tag}: option row {name} {value}{' lit' if on else ''}")
        check(all(attr(e, x, y) == (P_GOLD if on else P_OPT) for x in range(1, 19))
              and bool(e.m[1, 0x9800 + y * 32 + 6] & 0x20) == on,
              f"{tag}: {name} colours, left arrow mirrored when lit")


def frames(e, tag):
    note = {"STARTING KIT": "SELECT  REROLL", "OPTIONS": f"SEED {e.live_seed():08X}"}
    # #1925: one seed in eight brings the Road Echo, and the panel says so.
    echo = (e.live_seed() >> 13) & 63 < int(re.search(r"RUSH_ECHO_IN_64 (\d+)u", SRC).group(1))
    check(e.m[RS + 51] == (0x80 if echo else 0), f"{tag}: the seed's Echo is {'here' if echo else 'not'}")
    for x0, y0, x1, y1, pals, name in PANELS:
        label = "KIT AND ECHO" if echo and name == "STARTING KIT" else name
        top = e.row(y0, x0, x1 - x0 + 1)
        # The label breaks the top edge; its spaces are blanks.
        a, b = 2, 2 + len(label)
        ok = (top[0] == TL and top[-1] == TR and top[a:b] == font_tiles(label)
              and set(top[1:a] + top[b:-1]) == {HT}
              # The kit's bottom edge carries the reroll hint, the options'
              # the seed.
              and e.row(y1, x0, x1 - x0 + 1) == [BL] + ([HB] * (x1 - x0 - 1)
                  if name not in NOTES else
                  [HB] * 2 + font_tiles(note[name])
                  + [HB] * (16 - len(note[name]))) + [BR]
              and all(e.row(y, x0, 1) == [VL] and e.row(y, x1, 1) == [VR]
                      for y in range(y0 + 1, y1)))
        check(ok, f"{tag}: {label} frame is whole")
        seen = {attr(e, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
        check(seen <= pals, f"{tag}: {label} palettes {sorted(seen)} in {sorted(pals)}")
    check(e.row(0, 0, 3) == [RULE, RULE, GEM] and e.shows(0, 5, "BOSS  RUSH")
          and attr(e, 5, 0) == P_GOLD, f"{tag}: ruled gold title")
    changed = page.rush(e.m, page.R_PICKED) or page.rush(e.m, page.R_FIRST) or easy(e)
    check(e.shows(17, 1, "A FIGHT  B RESET  " if changed else "A FIGHT  B BACK   ")
          and attr(e, 1, 17) == P_GOLD and attr(e, 3, 17) == 0
          and all(attr(e, x, 11) == P_SLOT for x in range(3, 9)),
          f"{tag}: controls, button names gold")


def content(e, tag):
    cls = e.m[PL]
    name = HEROES[cls]
    check(e.shows(4, 5 - len(name) // 2, name), f"{tag}: hero {name}")
    hp, hmax = e.m[PL + 2], e.m[PL + 1]
    check(e.shows(2, 12, f"HP{hp}/{hmax}") and e.shows(3, 12, f"ATK{e.m[PL + PL_ATK]:4d}")
          and e.shows(4, 12, f"DEF{e.m[PL + PL_DEF]:4d}"),
          f"{tag}: stats HP{hp}/{hmax} ATK{e.m[PL + PL_ATK]} DEF{e.m[PL + PL_DEF]}")
    weapon = e.m[PL + PL_WEAPON]
    kit = [{20: "RIFT FLAIL", 21: "ASTRAL SPEAR"}.get(weapon, STARTERS[cls])]
    kit += [CARDS[45 + i] for i in range(4) if e.m[PL + PL_WAYGEAR] & (0x10 << i)]
    kit += [CARDS[v] for v in (e.m[PL + PL_INV + i] for i in range(16)) if v != 0xFF]
    # Two of the same relic share one Pack slot, so one row.
    check(len(kit) in (3, 4), f"{tag}: a rush kit is four rows, three with a doubled relic ({kit})")
    for i, item in enumerate((kit + [""])[:4]):
        check(e.row(KIT_Y + i, KIT_X, 14) == font_tiles(item.ljust(14))
              and e.shows(KIT_Y + i, 1, "AB++"[i] if item else " ")
              and attr(e, 1, KIT_Y + i) == P_SLOT,
              f"{tag}: kit row {i} reads {item}")
    options(e, tag)
    return cls, kit


def sprites(e, cls, tag, kit):
    got = [oam(e, i) for i in range(11)]
    want = [(32 + (i >> 1) * 8, 40 + (i & 1) * 8, cls * 4 + i, 1) for i in range(4)]
    check(got[:4] == want, f"{tag}: portrait {got[:4]}")
    # The page trusts the atlas the title or class select left behind.
    check([e.m[0, 0x8000 + cls * 64 + k] for k in range(64)] == portrait(e, cls),
          f"{tag}: the portrait is {HEROES[cls]}'s idle art at gear tier {e.m[GEAR_TIER]}")
    names = (kit + [""])[:4] + ["IRON HEART", "POWERSTONE", "TOUGH SKIN"]
    spots = [((KIT_Y + i) * 8 + 16, 32) for i in range(4)] + \
            [((2 + i) * 8 + 16, 93) for i in range(3)]
    for o, spot, name in zip(got[4:], spots, names):
        if not name:
            check(o[:2] == (0, 0), f"{tag}: no icon on the empty row {o}")
            continue
        art = [e.m[0, 0x8000 + o[2] * 16 + k] for k in range(16)]
        check(o[:2] == spot and any(art) and art == ICONS.get(name, art),
              f"{tag}: {name}'s own icon sits on its row")
    up = [o for o in got if o[0]]
    check(len({o[3] for o in up}) == len(up) - 3,
          f"{tag}: portrait and icons each have an OBJ palette")
    tiles = [o[2] for o in up]
    check(len(set(tiles)) == len(up) and max(tiles) < 20,
          f"{tag}: every tile its own, all in the class atlas ({tiles})")
    check(all(any(colours(e, OBJ_PAL, o[3])) for o in up), f"{tag}: no black OBJ palette")
    check(all(oam(e, i)[0] in (0, 160) or oam(e, i)[0] > 160 for i in range(11, 40)),
          f"{tag}: no other sprites")


def used_obj(e):
    """OBJ palettes a sprite on screen uses."""
    return sorted({oam(e, i)[3] & 7 for i in range(40) if 0 < oam(e, i)[0] < 160})


def page_ok(e, tag, model):
    e.tick(20)
    frames(e, tag)
    cls, kit = content(e, tag)
    sprites(e, cls, tag, kit)
    lost = model.lost(range(8), used_obj(e))
    check(not lost, f"{tag}: every colour reaches a real CGB (lost {lost})")
    return cls, kit


def struct(e):
    return bytes(e.m[PL:PL + 60])


def tag_of(e):
    return page.rush(e.m, page.R_PICKED), page.rush(e.m, page.R_HERO), page.rush(e.m, page.R_DEALT)


def random_rolls(e, model):
    """#1734: the page opens on RANDOM, and SELECT deals a new hero there."""
    check(tag_of(e) == (0, e.m[PL], e.m[PL]), f"it opens on RANDOM, untagged {tag_of(e)}")
    heroes, seeds, kits = set(), {e.live_seed()}, set()
    for roll in range(14):
        page.tap(e.pb, "select")
        cls, kit = page_ok(e, f"random reroll {roll}", model)
        check(tag_of(e) == (0, cls, cls) and e.live_seed() not in seeds,
              f"random reroll {roll}: hero {cls}, a new seed, still untagged {tag_of(e)}")
        heroes.add(cls)
        seeds.add(e.live_seed())
        kits.add(tuple(kit))
    check(len(heroes) >= 4 and len(kits) >= 10,
          f"fourteen rerolls on RANDOM: heroes {sorted(heroes)}, {len(kits)} kits")


def in_place(e, model):
    """#1727: every hero, Easy, rerolls and reset without leaving the page."""
    random_rolls(e, model)
    seed, dealt, was = e.live_seed(), e.m[PL], struct(e)
    left = []
    # RANDOM, then the five heroes, then RANDOM again.
    for step, hero in enumerate([0, 1, 2, 3, 4, None], 1):
        page.tap(e.pb, "right")
        left.append(e.scr() != BOSS or e.m[VEIL])
        cls, _ = page_ok(e, f"hero {step}", model)
        check(cls == (dealt if hero is None else hero) and e.live_seed() == seed,
              f"RIGHT {step}: hero {cls} on the same seed")
        check(bool(page.rush(e.m, page.R_PICKED)) == (hero is not None),
              f"RIGHT {step}: PICKED on a named hero, the dealt one too, not on RANDOM")
        if hero == dealt:
            check(struct(e) == was, "naming the dealt hero changes nothing but the tag")
    check(not any(left), "the page never leaves or blacks out")
    check(struct(e) == was, "round the row and back: the run exactly as dealt")
    page.tap(e.pb, "left")
    check(tag_of(e)[:2] == (1, 4) and e.m[PL] == 4, "LEFT from RANDOM: the last hero")
    normal = e.m[PL + 1], e.m[PL + PL_ATK]
    page.toggle_mode(e.pb)
    page_ok(e, "easy", model)
    check(easy(e) and e.m[PL + 1] >= 16 and e.m[PL + PL_ATK] > normal[1],
          f"MODE EASY deals the Easy hero {normal} -> {e.m[PL + 1], e.m[PL + PL_ATK]}")
    seeds, kits = {seed}, set()
    for roll in range(12):
        hero = e.m[PL]
        page.tap(e.pb, "select")
        _, kit = page_ok(e, f"reroll {roll}", model)
        check(e.m[PL] == hero and easy(e) and e.live_seed() not in seeds,
              f"reroll {roll}: a new seed, the locked hero and mode")
        seeds.add(e.live_seed())
        kits.add(tuple(kit))
    check(e.m[PL] == 4 and tag_of(e)[0] == 1, "a named hero stays through every reroll")
    check(len(kits) >= 8, f"twelve rerolls gave {len(kits)} kits")
    check(page.rush(e.m, page.R_ROLLS) == 26, "the rerolls are counted for the record")
    # The seed on the page has its own hero: RANDOM shows that one.
    rolls = page.rush(e.m, page.R_ROLLS)
    page.random_hero(e.pb)
    cls, _ = page_ok(e, "random again", model)
    own = struct(e)
    check(tag_of(e) == (0, cls, cls) and easy(e), f"back to RANDOM: untagged {tag_of(e)}")
    page.tap(e.pb, "right")
    page.to_row(e.pb, page.OPT_BOSS)
    page.tap(e.pb, "right")
    page.tap(e.pb, "b")
    cls, _ = page_ok(e, "reset", model)
    check(tag_of(e) == (0, cls, cls) and not easy(e) and not page.rush(e.m, page.R_FIRST)
          and page.rush(e.m, page.R_ROLLS) == rolls and struct(e) != own,
          "B: RANDOM, the first boss and Normal; the reroll tag stays")


CLASS_SELECT = 2
TITLE_FRAMES = 120
CLOCK = sym("_loop_frame_counter")     # a new run's seed is this alone
_AT = int(re.search(r"DEF _run_init_enter 0x([0-9A-F]+)", NOI).group(1), 16)
RUN_INIT = _AT >> 16, _AT & 0xFFFF
RUN_STATE = 56                         # run_state through the mission cells


def picture(e):
    return e.pb.screen.image.convert("RGB").tobytes()


def saves(e):
    """All of SRAM banks 0 (the suspended run) and 1 (the records)."""
    return [e.sram_bytes(bank, 0x2000) for bank in (0, 1)]


def open_page(e):
    e.tap("b")
    ok = e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(30)
    return ok


def back(e, hold=3):
    """B until `hold` frames are over; the pictures from the title's entry."""
    e.pb.button_press("b")
    shots, left = [], hold
    for _ in range(TITLE_FRAMES + 30):
        e.tick()
        left -= 1
        if left == 0:
            e.pb.button_release("b")
        if e.scr() == TITLE:
            shots.append(picture(e))
    return shots


def same_title(fresh, shots):
    """Entry animates from its start, so frame n is frame n of a fresh title,
    give or take the frame the switch landed on."""
    return any(all(fresh[i] == shots[i + lag] for i in range(20, 100))
               for lag in (-2, -1, 0, 1, 2)) if len(shots) >= 102 else False


def steady(model):
    """(port, slot, colour) -> what a real CGB holds, but for the colour the
    title pulses (2 of BG 0 and 7)."""
    return {(port, i // 8, (i & 7) // 2, i & 1): v
            for port, ram in model.ram.items() for i, v in enumerate(ram)
            if not (port == 0x69 and i // 8 in (0, 7) and (i & 7) // 2 == 2)}


def back_out(suspended):
    """#1749: B leaves the page, and the title is as it was."""
    tag = "with a suspended run" if suspended else "no save"
    e = Emu()
    model = PaletteModel(e.pb, NOI)

    def same_seed(_):
        for i, b in enumerate((0x21, 0x43, 0, 0)):
            e.m[CLOCK + i] = b
    e.pb.hook_register(*RUN_INIT, same_seed, None)
    if suspended:
        # A real run's own save, then the reset chord back to the title.
        check(e.until(lambda: e.scr() == TITLE, 3000) >= 0, "title")
        e.tick(20)
        start_run(e)
        chord = ("start", "select", "a", "b")
        for key in chord:
            e.pb.button_press(key)
        e.tick(20)
        for key in chord:
            e.pb.button_release(key)
        check(suspend_complete(e.sram_bytes(0, 0x200)), "the run left a suspend save")
    check(e.until(lambda: e.scr() == TITLE, 3000) >= 0, f"{tag}: title")
    fresh = []
    for _ in range(TITLE_FRAMES):
        fresh.append(picture(e))
        e.tick()
    check(e.shows(11 if suspended else 12, 4, "A     CONTINUE" if suspended else "PRESS  START"),
          f"{tag}: the title's offer")
    before, hardware = saves(e), steady(model)
    start = io.BytesIO()
    e.pb.save_state(start)

    check(open_page(e) and e.m[RUSH_STATE], f"{tag}: the page is up, a rush is live")
    # One press never does both: the B that resets stays, however long.
    page.to_row(e.pb, page.OPT_BOSS)
    page.tap(e.pb, "right")
    check(page.rush(e.m, page.R_FIRST) == 1 and e.shows(17, 1, "A FIGHT  B RESET  "),
          f"{tag}: an option changed: B RESET")
    e.pb.button_press("b")
    e.tick(60)
    e.pb.button_release("b")
    e.tick(10)
    check(e.scr() == BOSS and page.rush(e.m, page.R_FIRST) == 0
          and e.shows(17, 1, "A FIGHT  B BACK   "),
          f"{tag}: the held B resets and stays, and now reads B BACK")
    for hold in (3, 60):
        shots = back(e, hold)
        check(e.scr() == TITLE and len(shots) > TITLE_FRAMES and not e.m[RUSH_STATE],
              f"{tag}: B ({hold} frames) leaves for the title and stays there, rush off "
              f"(screen {e.scr()}, {len(shots)} frames)")
        check(same_title(fresh, shots), f"{tag}: every frame of the title is a fresh one's")
        lost = sorted(k for k, v in steady(model).items() if v != hardware[k])
        check(not lost, f"{tag}: a real CGB's palette RAM is a fresh title's (not: {lost})")
        check(saves(e) == before, f"{tag}: SRAM banks 0 and 1 are byte-identical")
        if hold == 3:
            check(open_page(e) and e.m[RUSH_STATE], f"{tag}: a second Boss Rush opens")
            frames(e, f"{tag}, second")
            content(e, f"{tag}, second")
    after = io.BytesIO()
    e.pb.save_state(after)

    # The two ways on, from here and from the title no rush had touched.
    ways = [("START", start_run)] + ([("CONTINUE", resume)] if suspended else [])
    for name, go in ways:
        got = []
        for state in (start, after):
            state.seek(0)
            e.pb.load_state(state)
            got.append(go(e))
        check(got[0] == got[1], f"{tag}: {name} starts as it does without a rush")
    after.seek(0)
    e.pb.load_state(after)
    check(open_page(e), f"{tag}: a third Boss Rush opens")
    e.tap("a")
    check(e.until(lambda: e.scr() == ROOM and e.m[tb.IS_BOSS], 1200) >= 0 and e.m[RUSH_STATE],
          f"{tag}: and its first fight starts")
    e.pb.stop(save=False)


def in_room(e):
    """The run as it stands: the hero, and the run's whole state."""
    # Open for 30 frames running: the room can show for a moment before its veil.
    clear = [0]

    def settled():
        clear[0] = clear[0] + 1 if e.scr() == ROOM and not e.m[VEIL] else 0
        return clear[0] >= 30
    ok = e.until(settled, 1500) >= 0
    e.tick(30)
    return ok, e.m[RUSH_STATE], struct(e), bytes(e.m[RS:RS + RUN_STATE])


def start_run(e):
    e.tap("start")
    ok = e.until(lambda: e.scr() == CLASS_SELECT, 600) >= 0
    e.tick(40)
    e.tap("a")
    room = in_room(e)
    check(ok and room[0] and not room[1], "START -> class select -> a normal run")
    return room


def resume(e):
    e.tap("a")
    room = in_room(e)
    check(room[0] and not room[1], "CONTINUE -> the suspended run")
    return room


def main():
    back_out(False)
    back_out(True)
    longest = max(list(CARDS.values()) + STARTERS, key=len)
    check(len(CARDS) >= 20 and len(STARTERS) == 5 and len(longest) <= 13,
          f"every kit name fits the panel (longest {longest!r})")
    heroes, weapons, ups = set(), set(), []
    covered = lambda: len(heroes) >= 4 and {"RIFT FLAIL", "ASTRAL SPEAR"} < weapons
    # Which seeds these waits meet depends on the boot's length, so go on until
    # the pages seen cover enough: forty at most.
    for n, wait in enumerate((0, 1, 4, 5, 25, *range(6, 41))):
        if n >= 5 and covered():
            break
        e = Emu()
        if e.until(lambda: e.scr() == TITLE, 3000) < 0:
            check(False, "title")
            continue
        e.tick(20 + wait)
        model = PaletteModel(e.pb, NOI)
        e.tap("b")
        check(e.until(lambda: e.scr() == BOSS, 600) >= 0, "title B -> build screen")
        at = e.pb.frame_count
        # Drawn behind the palette veil: black until every colour is set.
        # Other rush tests read and press ten frames after the switch.
        check(e.until(lambda: e.m[VEIL], 5) >= 0, "the page is drawn behind the veil")
        up = e.pb.frame_count - at if e.until(lambda: not e.m[VEIL], 60) >= 0 else 99
        # A frame edge can fall between the last colour and the veil: one more
        # frame on one page, never on most (the median, below).
        ups.append(up)
        check(up <= 11, f"page up {up} frames after the switch (<= 11)")
        e.tick(40)
        tag = f"seed {e.live_seed():08X}"
        frames(e, tag)
        cls, kit = content(e, tag)
        sprites(e, cls, tag, kit)
        lost = model.lost(range(8), used_obj(e))
        check(model.sites >= 10 and not lost,
              f"{tag}: every colour reaches a real CGB (lost {lost})")
        heroes.add(cls)
        weapons.add(kit[0])
        if wait == 0:
            pals = [colours(e, BG_PAL, s) for s in range(1, 8)]
            check(len(set(pals)) == 7, "seven different BG palettes")
            check(len({p[:2] for p in pals[:5]}) == 5, "each panel has its own floor colour")
            check(all(p[:2] != p[6:] for p in pals), "text differs from the floor")
            if os.environ.get("RUSH_SHOTS"):
                (ROOT / "tmp").mkdir(exist_ok=True)
                e.pb.screen.image.save(ROOT / "tmp/rush_build.png")
            in_place(e, model)
        e.pb.stop(save=False)
    check(sorted(ups)[len(ups) // 2] <= 10, f"most pages are up within ten frames ({sorted(ups)})")
    check(covered(),
          f"the seeds covered heroes {sorted(heroes)} and weapons {sorted(weapons)}")
    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED")
        sys.exit(1)
    print("\nrush build screen: all checks passed")


if __name__ == "__main__":
    main()
