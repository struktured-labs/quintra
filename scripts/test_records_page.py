#!/usr/bin/env python3
"""Records and Boss Rush's records (#1824, src/game/title_records.c), read
from the glass.

- A new save, a rich one and the largest numbers: every value where it
  belongs, flush right, best score and fastest win in tall digits.
- Each hero's portrait bright under a crown once that hero has won, dark and
  bare before; at most ten sprites on a line.
- The Farfold Crown is not named before it is earned.
- Boss Rush's page: none yet, stopped by each Colossus with that one's face,
  by Hexa, cleared, every tag.
- Every way round: A through the help and back, RIGHT and LEFT between the two
  record pages, SELECT, B and START out, START to the intro and back, A into a
  rush. No blank frame between the record pages.
- Left, the title is the title again, on a real CGB too (cgb_palette_model),
  and no byte of cart RAM has changed.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy --with pillow python scripts/test_records_page.py
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
from test_hero_win_crowns import write_modern_meta  # noqa: E402
from test_rift_index import attr, page  # noqa: E402
from test_title_stage_warp import (BOSS, INTRO, NOI, ROM, ROOT, SCREEN, TITLE, press,  # noqa: E402
                                   symbol, ticks, until)

BOSSES = ("HARKSTONE", "BRIAR CROWN", "KILN KING", "RIMEWEAVER", "BOGHEART", "DUSKHARROW",
          "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER", "HEXA DRAGMAR")
HEROES = ("WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE", "SOLMAR")
FONT = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
COLON, ARROW = 106, 107
VEIL = symbol("palette_veil")
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def rush(k=0, tag=0, time=0, seed=0, tries=0, clears=0):
    b = [ord("R"), ord("B"), k, tag, *time.to_bytes(2, "little"), *seed.to_bytes(4, "little"),
         *tries.to_bytes(2, "little"), *clears.to_bytes(2, "little")]
    return bytes(b + [(0x5A + sum(b)) & 255])


def save(meta=None, rec=None):
    ram = bytearray(write_modern_meta(**meta) if meta else 32768)
    if rec:
        ram[0x6100:0x6100 + len(rec)] = rec
    return bytes(ram)


def title(ram, model=False):
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(ram))
    hw = PaletteModel(pb, NOI.read_text()) if model else None
    ticks(pb, 300)
    assert pb.memory[SCREEN] == TITLE
    return pb, hw


def opened(ram, right=False):
    pb, _ = title(ram)
    press(pb, "select", 60)
    if right:
        press(pb, "right", 20)
    return pb


def text(m, y, x=0, n=20):
    out = ""
    for i in range(n):
        t = m[0, 0x9800 + y * 32 + x + i]
        out += FONT[t] if t < 37 else ":" if t == COLON else ">" if t == ARROW else "#"
    return out


def tall(m, y, x):
    """The eight cells of a tall number, read from both of its rows."""
    out = ""
    for i in range(8):
        t, b = (m[0, 0x9800 + (y + k) * 32 + x + i] for k in (0, 1))
        assert attr(m, x + i, y) & 8 and b == t + (t < 22), f"cell {i}: {t}, {b}"
        out += "0123456789: "[t // 2]
        art = [m[1, 0x9000 + v * 16 + r] for v in ((t, b) if t < 22 else ()) for r in range(0, 32 // 2, 2)]
        if t < 20:
            font = [m[0, 0x9000 + (t // 2 + 1) * 16 + r] for r in range(0, 16, 2)]
            assert art == [v for v in font for _ in (0, 1)], f"digit {t // 2} is not the font's, doubled"
    return out


def sprites(m):
    return {i: tuple(m[0xFE00 + i * 4 + k] for k in range(4)) for i in range(40)
            if 0 < m[0xFE00 + i * 4] < 160}


def lines(m):
    return max(sum(s[0] <= r + 16 < s[0] + 8 for s in sprites(m).values()) for r in range(144))


def shot(pb, name):
    pb.screen.image.convert("RGB").save(ROOT / "tmp" / f"records-{name}.png")


CASES = {
    "new": (None, "       0", None, (0, 0, 0), None),
    "rich": (dict(best=12450, runs=87, wins=12, time=2834, hero_wins=[5, 0, 3, 4, 0],
                  hero_tiers=[2, 0, 1, 2, 0]), "   12450", "   47:14", (87, 12, 75), None),
    "most": (dict(best=65535, runs=65535, wins=65535, time=65534, flags=8, hero_wins=[255] * 5,
                  hero_tiers=[2] * 5), "   65535", " 1092:14", (65535, 65535, 0), None),
}


def values():
    for name, (meta, best, fast, counts, _) in CASES.items():
        pb = opened(save(meta))
        m = pb.memory
        got = tall(m, 8, 1)
        check(text(m, 0, 4, 12).strip() == "RECORDS" and got == best and text(m, 7, 1, 8) == "HI SCORE", f"{name}: best score {got!r}")
        if fast:
            got = tall(m, 8, 11)
            check(got == fast, f"{name}: fastest win {got!r}")
        else:
            check(text(m, 8, 11, 8) == "NONE YET" and text(m, 9, 11, 8).strip() == "",
                  f"{name}: no fastest win reads NONE YET")
        if meta:
            nums = text(m, 5, 1, 18).split()
            check(nums == [str(min(v, 99)) for v in meta["hero_wins"] if v], f"{name}: wins under the heroes {nums}")
        rows = [text(m, y, 1, 18) for y in (12, 13, 14)]
        want = [f"{w}{v:>{18 - len(w)}}" for w, v in zip(("RUNS", "WINS", "FALLEN"), counts)]
        check(rows == want, f"{name}: runs, wins, fallen flush right {rows}")
        crown = bool(meta and meta.get("flags"))
        said = any("FARFOLD" in text(m, y) for y in range(18))
        check(said == crown, f"{name}: the Farfold Crown is {'named' if said else 'not named'}")
        check(text(m, 16).strip() == "START  WATCH INTRO" and text(m, 17) == "A HELP B BACK  RUSH>",
              f"{name}: the footer says {text(m, 16).strip()!r}, {text(m, 17)!r}")
        check(lines(m) <= 10, f"{name}: {lines(m)} sprites on a line at most")
        shot(pb, name)
        pb.stop(save=False)


def crowns():
    bright = None
    shadow = symbol("palette_obj_shadow")
    colours = lambda m: [[m[shadow + (h + 1) * 8 + c] | m[shadow + (h + 1) * 8 + c + 1] << 8  # noqa: E731
                          for c in range(0, 8, 2)] for h in range(5)]
    for who in (None, 0, 1, 2, 3, 4, "all"):
        won = [who == "all" or who == h for h in range(5)]
        tiers = [(1 + h % 2) * w for h, w in enumerate(won)]
        pb = opened(save(dict(hero_wins=[(7 + 5 * h) * w for h, w in enumerate(won)], hero_tiers=tiers)))
        m, seen = pb.memory, sprites(pb.memory)
        pal = colours(m)
        if who == "all":
            bright = pal
        heads = [i - 20 for i in seen if i >= 20]
        ok = heads == [h for h in range(5) if won[h]] and all(
            seen[20 + h][2] == 20 + (tiers[h] == 2) and seen[20 + h][0] == 32 for h in heads)
        ok &= all(seen[h * 4 + i][:3] == (40 + i // 2 * 8, (h * 4 + 2 + i % 2) * 8, h * 4 + i)
                  for h in range(5) for i in range(4))
        nums = [text(m, 5, h * 4 + 1, 2) for h in range(5)]
        ok &= nums == [f"{(7 + 5 * h) or '':>2}" if won[h] else "  " for h in range(5)]
        lights = [max(sum(c >> s & 31 for s in (0, 5, 10)) for c in pal[h][1:]) for h in range(5)]
        ok &= all((lights[h] > 30) == won[h] for h in range(5))
        check(ok, f"crown for {who}: heads {heads}, wins {nums}, brightness {lights}")
        pb.stop(save=False)
    title_pal = symbol("obj_pal_cache")
    pb, _ = title(save())
    want = [[pb.memory[title_pal + (h + 1) * 8 + c] | pb.memory[title_pal + (h + 1) * 8 + c + 1] << 8
             for c in range(0, 8, 2)] for h in range(5)]
    pb.stop(save=False)
    check(bright == want, "a hero who has won wears the title's colours")


def rushes():
    pb = opened(save(), right=True)
    m = pb.memory
    check(text(m, 0, 4, 12).strip() == "BOSS RUSH" and "NO RUSH YET" in text(m, 5)
          and "TEN BOSSES WAIT" in text(m, 7), "no rush yet")
    check(text(m, 16).strip() == "A START A RUSH" and text(m, 17) == "> RECORDS    B BACK ",
          f"its footer says {text(m, 16).strip()!r}, {text(m, 17)!r}")
    check(attr(m, 0, 17) & 0x20, "the arrow to Records points left")
    shot(pb, "rush-new")
    pb.stop(save=False)
    faces, wrong = set(), []
    for k in range(11):
        tag = (k % 6) | (0x80 if k & 1 else 0) | (0x40 if k & 2 else 0) | (0x20 if k & 4 else 0)
        echo = k in (0, 3, 7, 10, 5, 8)          # WOLFKIN, PICSEAN, SAURAN, SOLMAR...
        tag |= 0x10 if echo else 0
        big = k == 10
        rec = rush(k, tag, 65535 if big else 61 * k + 5, 0xFEDC0000 + k, 65535 if big else k + 1,
                   65535 if big else k // 10)
        pb = opened(save(None, rec), right=True)
        m = pb.memory
        t = 65535 if big else 61 * k + 5
        want = {2: "CLEARED" if big else f"{k} OF 10", 6: f"TIME{t // 60:>11}:{t % 60:02}",
                7: f"HERO{HEROES[k % 6] + (' ECHO' if echo else ''):>14}", 9: f"SEED{0xFEDC0000 + k:>14X}",
                12: f"RUSHES{65535 if big else k + 1:>12}", 13: f"CLEARS{65535 if big else k // 10:>12}"}
        if not big:
            want[4] = BOSSES[k]
            # The name stands clear of the portrait and the frame (#1912).
            if (text(m, 4, 6, 1), text(m, 4, 7, 12).rstrip(), text(m, 4, 19, 1)) != (" ", BOSSES[k], "#"):
                wrong.append((k, "name", text(m, 4)))
        for y, s in want.items():
            if s not in text(m, y, 1, 18):
                wrong.append((k, y, text(m, y, 1, 18), s))
        tags = text(m, 8, 1, 18)
        if [w in tags for w in ("PICKED", "EASY", "REROLL")] != [bool(tag & b) for b in (0x80, 0x40, 0x20)]:
            wrong.append((k, tags))
        face = {i for i in sprites(m)}
        if k < 9:
            faces.add(bytes(m[0, 0x8280:0x8340]))
            if len(face) != 12:
                wrong.append((k, "face", face))
        elif face != ({0, 1, 2, 3} if k % 6 < 5 else set()) | ({4} if big else set()):
            wrong.append((k, "hero and crown", face))
        # Pictures keep to the panel's first lines, above TIME.
        low = max((s[0] - 16 + 8 for s in sprites(m).values()), default=0)
        if low > 48:
            wrong.append((k, "a sprite on the TIME line", low))
        if k in (4, 9, 10):
            shot(pb, f"rush-{k}")
        pb.stop(save=False)
    check(not wrong and len(faces) == 9, f"eleven rushes, nine faces, every tag {wrong[:3]}")


def old_records():
    """Records as saved before the Echo's mark (#1925): bytes written out by
    hand, not by rush(). Every hero and tag of then reads as it did."""
    wrong = []
    for hero, name in enumerate(HEROES):
        for tags in range(8):
            b = [0x52, 0x42, 7, hero | tags << 5, 0x2C, 0x01, 0x2B, 0x1A, 0xED, 0x5E, 9, 0, 1, 0]
            pb = opened(save(None, bytes(b + [(0x5A + sum(b)) & 255])), right=True)
            m = pb.memory
            said = text(m, 8, 1, 18)
            want = (f"HERO{name:>14}", [bool(tags >> n & 1) for n in (2, 1, 0)])
            got = (text(m, 7, 1, 18), [w in said for w in ("PICKED", "EASY", "REROLL")])
            page = "".join(text(m, y) for y in range(18))
            if got != want or "ECHO" in page or "7 OF 10" not in page or "5:00" not in page \
                    or "5EED1A2B" not in page or text(m, 12, 1, 18) != f"RUSHES{9:>12}":
                wrong.append((name, tags, got))
            pb.stop(save=False)
    check(not wrong, f"48 records from before the Echo's mark read as they did {wrong[:2]}")


def ways():
    ram = save(CASES["rich"][0], rush(4, 0x82, 777, 0x41F61829, 9, 1))
    pb, hw = title(ram, model=True)
    m = pb.memory
    cart = lambda: [bytes(m[b, 0xA000 + i] for i in range(0x400)) for b in (1, 2, 3)]  # noqa: E731
    before, want = cart(), page(m, hw)
    head = lambda: text(m, 0, 4, 12).strip()  # noqa: E731

    def back(what):
        got = page(m, hw)
        bad = [n for n, a, b in zip(("tiles", "attributes", "BG colours", "OBJ colours", "props",
                                     "parked sprites", "heroes", "steps", "font"), got, want) if a != b]
        lost = hw.lost(bg=range(1, 7), obj=range(1, 6))
        check(not bad and not lost and m[SCREEN] == TITLE, f"{what}: the title is back {bad or ''}{lost or ''}")

    for out in ("b", "select"):
        press(pb, "select", 60)
        check(head() == "RECORDS" and not hw.lost(bg=range(8), obj=range(1, 8)),
              f"SELECT opens Records, all its colours on a real CGB {hw.lost(bg=range(8), obj=range(1, 8)) or ''}")
        press(pb, out, 60)
        back(out.upper())
    press(pb, "select", 60)
    first = pb.screen.image.convert("RGB").tobytes()
    walk, words = [], []
    for _ in range(3):
        press(pb, "a", 30)
        walk.append(head())
        words.append((text(m, 5).strip(), text(m, 17).strip()))
    check(words[:2] == [("A       PRIMARY/MAX".replace("/", "#"), "A NEXT   B BACK"),
                        ("CLEAR THE COLOSSUS", "A RECORDS B BACK")], f"the help keeps its words {words[:2]}")
    check(not hw.lost(bg=range(8), obj=range(1, 8)), "Records after the help, on a real CGB")
    check(walk == ["CONTROLS", "JOURNEY", "RECORDS"], f"A goes round the help: {walk}")
    check(pb.screen.image.convert("RGB").tobytes() == first, "and Records is as it was")
    dark = 0
    for key, name in (("right", "BOSS RUSH"), ("left", "RECORDS")) * 2:
        pb.button(key)
        for _ in range(30):
            pb.tick()
            dark += m[VEIL] or sum(sum(p) > 90 for p in pb.screen.image.convert("RGB").getdata()) < 2500
        lost = hw.lost(bg=range(8), obj=(6,) if key == "right" else range(1, 8))
        check(head() == name and not lost, f"{key.upper()} turns to {name}, all its colours on a real CGB {lost or ''}")
    check(not dark, f"no blank frame between them ({dark})")
    check(pb.screen.image.convert("RGB").tobytes() == first, "and Records is as it was")
    for step in ("a", "right"):
        for out in ("b", "start", "select"):
            press(pb, step, 30)
            press(pb, out, 60)
            back(f"{step.upper()}, then {out.upper()}")
            press(pb, "select", 60)
    press(pb, "start", 4)
    until(pb, INTRO, 60)
    ticks(pb, 90)
    press(pb, "start", 4)
    until(pb, TITLE, 120)
    ticks(pb, 40)
    check(pb.screen.image.convert("RGB").tobytes() == first, "START, the intro, and Records again")
    press(pb, "b", 60)
    back("B after the intro")
    check(cart() == before, "not a byte of cart RAM changed")
    press(pb, "select", 60)
    press(pb, "right", 30)
    press(pb, "a", 4)
    until(pb, BOSS, 120)
    ticks(pb, 60)
    a = pb.screen.image.convert("RGB")
    check(not hw.lost(bg=range(8)) and sum(sum(p) > 90 for p in a.getdata()) > 4000,
          "A on it starts a rush, whose page has its own colours")
    pb.stop(save=False)


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    values()
    crowns()
    rushes()
    old_records()
    ways()
    print(f"[records-page] FAIL {len(FAILS)}" if FAILS else
          "[records-page] PASS new, rich and largest saves; crowns; rushes; every way round; clean title")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
