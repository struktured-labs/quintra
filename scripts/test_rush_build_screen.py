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
- the HERO row opens on RANDOM (#1734): rerolls there deal a new hero untagged.

  uv run --with pyboy python scripts/test_rush_build_screen.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quintra_rush_page as page  # noqa: E402
import test_boss_rush as tb  # noqa: E402
from test_boss_rush import BOSS, NOI, PL, ROOT, TITLE, Emu, check, sym  # noqa: E402
import gen_gear_art  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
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
    for x0, y0, x1, y1, pals, label in PANELS:
        top = e.row(y0, x0, x1 - x0 + 1)
        # The label breaks the top edge; its spaces are blanks.
        a, b = 2, 2 + len(label)
        ok = (top[0] == TL and top[-1] == TR and top[a:b] == font_tiles(label)
              and set(top[1:a] + top[b:-1]) == {HT}
              # The kit's bottom edge carries the reroll hint, the options'
              # the seed.
              and e.row(y1, x0, x1 - x0 + 1) == [BL] + ([HB] * (x1 - x0 - 1)
                  if label not in NOTES else
                  [HB] * 2 + font_tiles(note[label])
                  + [HB] * (16 - len(note[label]))) + [BR]
              and all(e.row(y, x0, 1) == [VL] and e.row(y, x1, 1) == [VR]
                      for y in range(y0 + 1, y1)))
        check(ok, f"{tag}: {label} frame is whole")
        seen = {attr(e, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
        check(seen <= pals, f"{tag}: {label} palettes {sorted(seen)} in {sorted(pals)}")
    check(e.row(0, 0, 3) == [RULE, RULE, GEM] and e.shows(0, 5, "BOSS  RUSH")
          and attr(e, 5, 0) == P_GOLD, f"{tag}: ruled gold title")
    changed = page.rush(e.m, page.R_PICKED) or page.rush(e.m, page.R_FIRST) or easy(e)
    check(e.shows(17, 1, "A FIGHT  B RESET  " if changed else "A FIGHT  PAD PICKS")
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


def main():
    longest = max(list(CARDS.values()) + STARTERS, key=len)
    check(len(CARDS) >= 20 and len(STARTERS) == 5 and len(longest) <= 13,
          f"every kit name fits the panel (longest {longest!r})")
    heroes, weapons = set(), set()
    for wait in (0, 1, 4, 5, 25):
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
        check(0 <= up <= 10, f"page up {up} frames after the switch (<= 10)")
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
    check(len(heroes) >= 4 and {"RIFT FLAIL", "ASTRAL SPEAR"} < weapons,
          f"the seeds covered heroes {sorted(heroes)} and weapons {sorted(weapons)}")
    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED")
        sys.exit(1)
    print("\nrush build screen: all checks passed")


if __name__ == "__main__":
    main()
