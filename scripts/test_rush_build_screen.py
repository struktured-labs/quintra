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
  with its own art and colours;
- every kit name fits its panel (from the source tables);
- every colour survives a real CGB's palette rules (PyBoy keeps writes that
  hardware drops), and the page is up within ten frames;
- SELECT leaves nothing behind: class select shows only its own sprites, and
  the picked hero's page is as whole.

  uv run --with pyboy python scripts/test_rush_build_screen.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
from test_boss_rush import BOSS, NOI, PL, ROOT, TITLE, Emu, check, sym  # noqa: E402
import gen_gear_art  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
from test_title_version import font_tiles  # noqa: E402

TL, TR, BL, BR, HT, HB, VL, VR, RULE, GEM, SKULL = range(96, 107)
P_HERO, P_STATS, P_KIT, P_FOE, P_GOLD, P_SLOT, P_NAME = range(1, 8)
# x0, y0, x1, y1, palettes allowed inside, label
PANELS = [(0, 1, 9, 5, {P_HERO, P_NAME}, "VESSEL"),
          (10, 1, 19, 5, {P_STATS}, "STATS"),
          (0, 6, 19, 11, {P_KIT, P_SLOT}, "STARTING KIT"),
          (0, 12, 19, 15, {P_FOE}, "FIRST FOE")]
KIT_Y, KIT_X = 7, 5
PL_ATK, PL_DEF, PL_WEAPON, PL_INV, PL_WAYGEAR = 5, 6, 21, 24, 44
CLASS_SELECT = 2
HEROES = ["WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE"]
SRC = (ROOT / "src/game/boss_rush.c").read_text()
CARDS = {int(i): n for i, n in re.findall(r'\{ (\d+), "([^"]+)",', SRC)}
STARTERS = re.findall(r'"([^"]+)"', re.search(
    r"rush_starter_name\[5\] = \{(.*?)\};", SRC, re.S).group(1))
ART = [[int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", re.search(
    rf"sprite_class_{h.lower()}\[64\] = \{{(.*?)\}}",
    (ROOT / "src/render/sprites_gen.c").read_text(), re.S).group(1))] for h in HEROES]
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


def attr(e, x, y):
    return e.m[1, 0x9800 + y * 32 + x] & 7


def oam(e, i):
    return tuple(e.m[0xFE00 + i * 4 + k] for k in range(4))


def colours(e, base, slot):
    return tuple(e.m[base + slot * 8 + k] for k in range(8))


def frames(e, tag):
    for x0, y0, x1, y1, pals, label in PANELS:
        top = e.row(y0, x0, x1 - x0 + 1)
        # The label breaks the top edge; its spaces are blanks.
        a, b = 2, 2 + len(label)
        ok = (top[0] == TL and top[-1] == TR and top[a:b] == font_tiles(label)
              and set(top[1:a] + top[b:-1]) == {HT}
              # The foe panel's bottom edge carries the practice hint.
              and e.row(y1, x0, x1 - x0 + 1) == [BL] + ([HB] * (x1 - x0 - 1)
                  if label != "FIRST FOE" else
                  [HB] + font_tiles("LEFT RIGHT  BOSS") + [HB]) + [BR]
              and all(e.row(y, x0, 1) == [VL] and e.row(y, x1, 1) == [VR]
                      for y in range(y0 + 1, y1)))
        check(ok, f"{tag}: {label} frame is whole")
        seen = {attr(e, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
        check(seen <= pals, f"{tag}: {label} palettes {sorted(seen)} in {sorted(pals)}")
    check(e.row(0, 0, 3) == [RULE, RULE, GEM] and e.shows(0, 5, "BOSS  RUSH")
          and attr(e, 5, 0) == P_GOLD, f"{tag}: ruled gold title")
    check(e.shows(16, 1, "A FIGHT  10 BOSSES") and e.shows(17, 1, "SELECT  PICK HERO")
          and attr(e, 1, 16) == attr(e, 1, 17) == P_GOLD and attr(e, 3, 16) == 0,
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
    check(len(kit) == 4, f"{tag}: a rush kit is four rows ({kit})")
    for i, item in enumerate(kit[:4]):
        check(e.row(KIT_Y + i, KIT_X, 14) == font_tiles(item.ljust(14))
              and e.shows(KIT_Y + i, 1, "AB++"[i]) and attr(e, 1, KIT_Y + i) == P_SLOT,
              f"{tag}: kit row {i} reads {item}")
    check(e.shows(13, 3, "HARKSTONE") and e.row(13, 1, 1) == [SKULL]
          and e.shows(14, 3, f"SEED {e.live_seed():08X}"), f"{tag}: first foe and seed")
    return cls, kit


def sprites(e, cls, tag):
    got = [oam(e, i) for i in range(11)]
    want = [(32 + (i >> 1) * 8, 40 + (i & 1) * 8, cls * 4 + i, 1) for i in range(4)]
    check(got[:4] == want, f"{tag}: portrait {got[:4]}")
    # The page trusts the atlas the title or class select left behind.
    check([e.m[0, 0x8000 + cls * 64 + k] for k in range(64)] == portrait(e, cls),
          f"{tag}: the portrait is {HEROES[cls]}'s idle art at gear tier {e.m[GEAR_TIER]}")
    spots = [((KIT_Y + i) * 8 + 16, 32) for i in range(4)] + \
            [((2 + i) * 8 + 16, 93) for i in range(3)]
    check([o[:2] for o in got[4:]] == spots, f"{tag}: icons sit on their rows")
    check(sorted([1] + [o[3] for o in got[4:]]) == list(range(8)),
          f"{tag}: portrait and icons each have an OBJ palette")
    tiles = [o[2] for o in got]
    check(len(set(tiles)) == 11 and max(tiles) < 20
          and all(any(e.m[0, 0x8000 + t * 16 + k] for k in range(16)) for t in tiles),
          f"{tag}: eleven tiles of art, all in the class atlas ({tiles})")
    check(all(any(colours(e, OBJ_PAL, s)) for s in range(8)), f"{tag}: no black OBJ palette")
    check(all(oam(e, i)[0] in (0, 160) or oam(e, i)[0] > 160 for i in range(11, 40)),
          f"{tag}: no other sprites")


def used_obj(e):
    """OBJ palettes a sprite on screen uses."""
    return sorted({oam(e, i)[3] & 7 for i in range(40) if 0 < oam(e, i)[0] < 160})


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
        sprites(e, cls, tag)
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
            e.tap("select")
            check(e.until(lambda: e.scr() == CLASS_SELECT, 300) >= 0, "SELECT -> class select")
            e.tick(60)
            on = [i for i in range(5, 11) if 0 < oam(e, i)[0] < 160
                  and oam(e, i)[1] in (32, 93)]
            check(not on, f"class select keeps none of the page's icons ({on})")
            for _ in range(4):
                e.tap("down")
                e.tick(10)
            e.tap("a")
            check(e.until(lambda: e.scr() == BOSS, 600) >= 0, "PICK -> build screen")
            e.tick(40)
            frames(e, "picked")
            cls, kit = content(e, "picked")
            sprites(e, cls, "picked")
            lost = model.lost(range(8), used_obj(e))
            check(not lost, f"picked: every colour reaches a real CGB (lost {lost})")
            heroes.add(cls)
            weapons.add(kit[0])
            check(cls == 4, f"the picked hero is Vespine ({cls})")
        e.pb.stop(save=False)
    check(len(heroes) >= 4 and {"RIFT FLAIL", "ASTRAL SPEAR"} < weapons,
          f"the seeds covered heroes {sorted(heroes)} and weapons {sorted(weapons)}")
    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED")
        sys.exit(1)
    print("\nrush build screen: all checks passed")


if __name__ == "__main__":
    main()
