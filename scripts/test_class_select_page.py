#!/usr/bin/env python3
"""CHOOSE YOUR VESSEL (#1748): framed, coloured panels that tell the truth.

The page shares the Boss Rush build screen's frames (render/page_panel.c):
the hero list with the mode on its edge, the portrait over five stats with
icons, and a kit panel in the hero's own colour. For each hero this checks:
- the three frames are whole, each in its own BG palettes, and the kit
  panel's colours are the hero's body colour, dimmed;
- the list marks the lit hero; stats, kit lines, epithet and vow match the
  content tables, and every line fits;
- the portrait, and one icon per stat, each with its own art and palette;
- at most ten sprites on a scanline.
Also Easy on and off, Solmar with his kit picks, and win counts up to three
digits. Every colour must survive a real CGB's palette rules (PyBoy keeps
writes hardware drops). The page comes out of the black veil whole, and a
cursor move does not shift loop_frame_counter, which seeds the run.

  uv run --with pyboy python scripts/test_class_select_page.py
"""
import re
import sys
from pathlib import Path

import test_hero_win_crowns as hw
import test_solmar as ts
from cgb_palette_model import PaletteModel
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
NOI, addr, press = hw.NOI, hw.addr, hw.press
TL, TR, BL, BR, HT, HB, VL, VR, _, GEM, _, ARROW = range(96, 108)
BODY, GOLD, ACCENT, LAV, ROYAL, STATS, KIT, KIT_GOLD = range(8)
HEROES = ["WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE"]
ROWS = (ROOT / "src/game/class_select_rows.c").read_text()
LORE = (ROOT / "src/game/lore_text.c").read_text()
CLASSES = (ROOT / "content/src/classes.rs").read_text()
CS_BG, OBJ_CACHE = addr("_reach_queue"), addr("_obj_pal_cache")
STEPS, VEIL = addr("_class_select_pal_steps"), addr("_palette_veil")
COUNTER = addr("_loop_frame_counter")
FAILS = []


def check(ok, what):
    if not ok:
        print(f"  FAIL {what}")
        FAILS.append(what)


def table(src, name):
    body = re.search(rf"{name}\[[^\]]*\] = \{{(.*?)\}};", src, re.S).group(1)
    return re.findall(r'"([^"]*)"', body)


ROLE, ATK, MAG, PERK, IMMUNE = (table(ROWS, n) for n in (
    "role_tips", "primary_tips", "signature_tips", "trait_tips", "immune_tips"))
EPITHET, VOW = table(LORE, "cs_epithets"), table(LORE, "cs_vows")
BASE = [[int(v) for v in m] for m in re.findall(
    r"hp_max:\s*(\d+),.*?mp_max:\s*(\d+),.*?atk:\s*(\d+),.*?def:\s*(\d+),.*?spd:\s*(\d+)",
    CLASSES, re.S)]


def tiles(text):
    return [40 if c == "+" else 0 if c == " " else ord(c) - 47 if c.isdigit()
            else ord(c) - 54 for c in text]


def row(pb, y, x=0, n=20, bank=0):
    at = 0x9800 + y * 32 + x
    return [v & (7 if bank else 255) for v in vram(pb, bank, at, at + n)]


def pal(pb, base, slot):
    return [pb.memory[base + slot * 8 + i * 2] | pb.memory[base + slot * 8 + i * 2 + 1] << 8
            for i in range(4)]


def half(c):
    return (c >> 1) & 0x3DEF


def line(text, edge, centred):
    at = (18 - len(text)) // 2 if centred else 1
    return [edge] * at + tiles(text) + [edge] * (18 - at - len(text))


def frame(pb, x0, y0, x1, y1, pals, tag):
    top, bottom = row(pb, y0, x0, x1 - x0 + 1), row(pb, y1, x0, x1 - x0 + 1)
    ok = (top[0], top[-1], bottom[0], bottom[-1]) == (TL, TR, BL, BR)
    ok &= all(row(pb, y, x0, 1) == [VL] and row(pb, y, x1, 1) == [VR]
              for y in range(y0 + 1, y1))
    check(ok, f"{tag}: the frame at {x0},{y0} is whole")
    seen = {a for y in range(y0, y1 + 1) for a in row(pb, y, x0, x1 - x0 + 1, 1)}
    check(seen <= pals, f"{tag}: palettes {sorted(seen)} in the frame at {x0},{y0}")


def page(pb, model, cursor, easy=False, wins=(0,) * 6, tiers=(0,) * 6, focus=0, kit=(0, 0)):
    """The whole page for `cursor` (5 is Solmar)."""
    sol = cursor == 5
    tag = ("SOLMAR" if sol else HEROES[cursor]) + (" easy" if easy else "") + (f" focus {focus}" if focus else "")
    pb.tick(80)
    check(pb.memory[STEPS] == 0, f"{tag}: the palette commit ends")
    check(row(pb, 0, 1, 18) == tiles("CHOOSE YOUR VESSEL") and set(row(pb, 0, 0, 20, 1)) == {GOLD},
          f"{tag}: gold title")
    frame(pb, 0, 1, 12, 9, {BODY, GOLD, ACCENT, LAV, ROYAL}, tag)
    frame(pb, 13, 1, 19, 9, {STATS}, tag)
    frame(pb, 0, 10, 19, 16, {KIT, KIT_GOLD}, tag)
    # ---- the list ----
    names = HEROES + ["SOLMAR"]
    for i, name in enumerate(names):
        y = 2 if i == 5 else 3 + i
        if i == 5 and not pb.memory[ts.addr("_solmar_visible")]:
            check(row(pb, y, 1, 11) == [0] * 11, f"{tag}: a locked Solmar leaves no trace")
            continue
        lit = i == cursor
        count = str(wins[i]) if wins[i] else ""
        want = [GEM if lit else 0] + tiles(name.ljust(7) + count.rjust(3))
        check(row(pb, y, 1, 11) == want, f"{tag}: list row {name} {count}")
        attr = row(pb, y, 1, 11, 1)
        check(attr[0] == GOLD and set(attr[1:8]) == {ACCENT if lit else LAV},
              f"{tag}: {name} colours {attr}")
        if count:
            check(set(attr[11 - len(count):]) == {ROYAL if tiers[i] >= 2 else GOLD},
                  f"{tag}: {name}'s count colour")
    check(row(pb, 9, 2, 10) == tiles("SEL " + ("EASY  " if easy else "NORMAL"))
          and row(pb, 9, 2, 3, 1) == [GOLD] * 3
          and set(row(pb, 9, 6, 6, 1)) == {GOLD if easy else LAV}, f"{tag}: the mode")
    # ---- the stats ----
    stats = [8, 6, 2, 1, 5] if sol else BASE[cursor]
    for i, (label, v) in enumerate(zip(("HP", "MP", "AT", "DF", "SP"), stats)):
        check(row(pb, 4 + i, 14, 5) == [0] + tiles(label + f"{v:2d}"), f"{tag}: {label} {v}")
    # ---- the kit ----
    a, m = kit if sol else (cursor, cursor)
    lines = ["ROLE " + ("ANY HERO KIT" if sol else ROLE[cursor]), "A " + ATK[a], "B " + MAG[m],
             "PERK " + PERK[a], "IMMUNE " + IMMUNE[cursor]]
    for i, text in enumerate(lines):
        want = tiles(text.ljust(18))
        if focus == i and i:
            want[1] = ARROW
        check(len(text) <= 18 and row(pb, 11 + i, 1, 18) == want, f"{tag}: kit line {text!r}")
        w = text.index(" ")
        gold = set(range(18)) if focus == i and i else set(range(w))
        attr = row(pb, 11 + i, 1, 18, 1)
        check(all((attr[c] == KIT_GOLD) == (c in gold) for c in range(18) if want[c]),
              f"{tag}: {text.split()[0]} label gold, text white ({attr})")
    check(row(pb, 10, 1, 18) == line(EPITHET[cursor], HT, False), f"{tag}: epithet on the top edge")
    check(row(pb, 16, 1, 18) == line("MORE HP  FEWER HEX" if easy else VOW[cursor], HB, True),
          f"{tag}: vow, or what Easy does, on the bottom edge")
    check(row(pb, 17) == tiles((" LR HERO    A NEXT" if focus else " A CHOOSE   B BACK").ljust(20)),
          f"{tag}: controls")
    # ---- colour ----
    body = pal(pb, OBJ_CACHE, 1)[1]
    q = half(half(body))
    check(pal(pb, CS_BG, KIT)[:3] == [q, half(body), body]
          and pal(pb, CS_BG, KIT_GOLD)[:3] == [q, half(body), body],
          f"{tag}: the kit panel wears the hero's colour")
    slots = [tuple(pal(pb, CS_BG, s)) for s in range(8)]
    check(len(set(slots)) == 8 and len({s[0] for s in slots}) == 3,
          f"{tag}: eight BG palettes, three floors")
    for port, base, use in ((0x69, CS_BG, range(8)), (0x6B, OBJ_CACHE, range(8))):
        want = [pb.memory[base + i] for i in range(64)]
        lost = [s for s in use if model.ram[port][s * 8:s * 8 + 8] != want[s * 8:s * 8 + 8]
                and any(want[s * 8:s * 8 + 8])]
        check(not lost, f"{tag}: every colour reaches a real CGB (port {port:#x}, slots {lost})")
    # ---- sprites ----
    oam = [tuple(pb.memory[0xFE00 + i * 4 + k] for k in range(4)) for i in range(40)]
    base = 24 if sol else cursor * 4
    check(oam[:4] == [(32 + (i >> 1) * 8, 132 + (i & 1) * 8, base + i, 1) for i in range(4)],
          f"{tag}: portrait {oam[:4]}")
    icons = [oam[i] for i in (4, 6, 7, 8, 9)]
    check([o[:2] for o in icons] == [((4 + i) * 8 + 16, 118) for i in range(5)]
          and len({o[2] for o in icons}) == 5 and len({o[3] for o in icons} | {1, 3, 4}) == 8,
          f"{tag}: an icon a stat, each its own tile and palette {icons}")
    art = [bytes(vram(pb, 0, 0x8000 + o[2] * 16, 0x8000 + o[2] * 16 + 16)) for o in icons]
    check(len(set(art)) == 5 and all(any(x) for x in art), f"{tag}: five different icons")
    check(bool(oam[5][0]) == bool(wins[cursor]), f"{tag}: a crown only on a winner")
    up = [o for o in oam if 0 < o[0] < 160 and 0 < o[1] < 168]
    check(len(up) == 9 + bool(wins[cursor]), f"{tag}: {len(up)} sprites")
    peak = max(sum(o[0] - 16 <= y < o[0] - 8 for o in up) for y in range(144))
    check(peak <= 10, f"{tag}: {peak} sprites on a line")


def entry(pb):
    """Black behind the veil, then the whole page in its own colours."""
    hw.skip_to_title(pb)
    model = PaletteModel(pb, NOI)
    pb.button("start", 3)
    hw.wait_screen(pb, hw.SCREEN_CLASS_SELECT, 200)
    seen = False
    for _ in range(30):
        pb.tick()
        px = {tuple(c) for c in pb.screen.ndarray[::3, ::3, :3].reshape(-1, 3).tolist()}
        if pb.memory[VEIL]:
            seen = True
            check(px == {(0, 0, 0)}, f"the veil is black ({len(px)} colours)")
        elif seen:
            break
    check(seen, "class select enters behind the palette veil")
    pb.tick(1)
    first = pb.screen.ndarray[:, :, :3].copy()
    pb.tick(80)
    check((first == pb.screen.ndarray[:, :, :3]).all(), "the first frame shown is the finished page")
    return model


def timing(pb):
    """A move costs loop_frame_counter two frames, as it did before #1748."""
    count = lambda: pb.memory[COUNTER] | pb.memory[COUNTER + 1] << 8
    pb.tick(80)
    for key in ("down", "up", "select", "select"):
        at = count()
        pb.button(key, 3)
        pb.tick(20)
        check(count() - at == 18, f"{key}: {count() - at} loop frames in 20")


def main():
    check(len(BASE) == 5 and len(IMMUNE) == 6, "source tables read")
    check(max(map(len, EPITHET)) <= 17 and max(map(len, VOW)) <= 18, "lore lines fit their edges")
    pb = hw.boot()
    model = entry(pb)
    for hero in range(5):
        page(pb, model, hero)
        press(pb, "down")
    press(pb, "select")
    page(pb, model, 0, easy=True)
    press(pb, "select")
    timing(pb)
    ts.hold_select_code(pb, ts.CODE)
    page(pb, model, 5)
    press(pb, "a"); pb.tick(8)
    for _ in range(3):
        press(pb, "right"); pb.tick(8)
    page(pb, model, 5, focus=1, kit=(3, 0))
    press(pb, "a"); pb.tick(8)
    press(pb, "left"); pb.tick(8)
    page(pb, model, 5, focus=2, kit=(3, 4))
    pb.stop(save=False)

    wins, tiers = [3, 12, 0, 1, 104], [2, 1, 0, 1, 2]
    pb = hw.boot(hw.write_modern_meta(runs=9, wins=9, hero_wins=wins, hero_tiers=tiers))
    model = entry(pb)
    for hero in range(5):
        page(pb, model, hero, wins=wins + [0], tiers=tiers + [0])
        press(pb, "down")
    pb.stop(save=False)
    if FAILS:
        print(f"[class-select-page] FAIL {len(FAILS)}")
        return 1
    print("[class-select-page] PASS five heroes, Easy, Solmar and win counts: frames, "
          "text, icons and CGB colours; black entry; redraw timing kept")
    return 0


if __name__ == "__main__":
    sys.exit(main())
