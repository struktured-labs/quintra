#!/usr/bin/env python3
"""Records, Boss Rush records, Rift Index and Choose Your Vessel stay the same
page whichever way they are reached, and give the title back clean.

They share frames, palettes and tiles (page_panel.c, title_page.c), so what one
leaves behind shows on the next. The walk goes round all four and the rush build
page by every door between them; each time a page comes up, what is on the glass
(cells, attributes, the art of every tile shown and the colours used, as a real
CGB would hold them) must be what it was the first time.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_menu_family.py
"""
import sys

from test_records_page import CASES, VEIL, rush, save, title
from test_rift_index import page
from test_title_stage_warp import BOSS, CLASS_SELECT, CODE, INTRO, SCREEN, TITLE, press, ticks, until

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def glass(m, hw):
    """The BG on the glass and the colours it uses."""
    out, used = [], set()
    base = 0x9C00 if m[0xFF40] & 8 else 0x9800
    for y in range(18):
        for x in range(20):
            a = base + y * 32 + x
            t, at = m[0, a], m[1, a]
            v = 0x9000 + (t - 256 if t > 127 else t) * 16
            used.add(at & 7)
            out.append((at, bytes(m[at >> 3 & 1, v:v + 16])))
    ram = hw.ram[0x69]
    return out, {s: tuple(ram[s * 8:s * 8 + 8]) for s in used}


def differ(got, want):
    cells = [(i % 20, i // 20) for i, (a, b) in enumerate(zip(got[0], want[0])) if a != b]
    pals = [s for s in want[1] if got[1].get(s) != want[1][s]]
    return f"{len(cells)} cells {cells[:4]} palettes {pals}" if cells or pals else ""


def main():
    ram = save(CASES["rich"][0], rush(4, 0x82, 777, 0x41F61829, 9, 1))
    pb, hw = title(ram, model=True)
    m = pb.memory
    clean = page(m, hw)
    first, trail = {}, []

    def at(name, screen):
        for _ in range(180):
            if m[SCREEN] == screen and not m[VEIL]:
                break
            pb.tick()
        ticks(pb, 40)
        trail.append(name)
        check(m[SCREEN] == screen and not m[VEIL], f"{' > '.join(trail[-3:])}: it is up")
        lost = hw.lost(bg=range(8))
        got = glass(m, hw)
        bad = differ(got, first.setdefault(name, got))
        check(not bad and not lost, f"{' > '.join(trail[-3:])}: the page it always is {bad}{lost or ''}")

    def back():
        for _ in range(180):
            if m[SCREEN] == TITLE and not m[VEIL]:
                break
            pb.tick()
        ticks(pb, 60)
        got = page(m, hw)
        bad = [n for n, a, b in zip(("tiles", "attributes", "BG colours", "OBJ colours", "props",
                                     "parked sprites", "heroes", "steps", "font"), got, clean) if a != b]
        check(m[SCREEN] == TITLE and not bad, f"{' > '.join(trail[-2:])} > title: clean {bad or ''}")
        trail.append("title")

    records = lambda: (press(pb, "select", 4), at("Records", TITLE))         # noqa: E731
    vessel = lambda: (press(pb, "start", 4), at("Vessel", CLASS_SELECT))     # noqa: E731

    def index():
        for k in CODE:
            press(pb, k)
        at("Rift Index", TITLE)

    def leave():
        press(pb, "b", 4)
        back()

    def rushes():
        records()
        press(pb, "right", 4)
        at("Boss Rush", TITLE)

    # Each page once from the title, then each after each other one.
    doors = (records, rushes, index, vessel)
    for one in doors:
        for two in doors:
            one()
            leave()
            two()
            leave()
    # The doors between them.
    rushes()
    press(pb, "left", 4)
    at("Records", TITLE)
    press(pb, "start", 4)
    until(pb, INTRO, 60)
    ticks(pb, 90)
    press(pb, "start", 4)
    at("Records", TITLE)
    press(pb, "right", 4)
    at("Boss Rush", TITLE)
    press(pb, "a", 4)
    until(pb, BOSS, 120)
    ticks(pb, 60)
    trail.append("rush build")
    leave()
    for door in doors:
        door()
        leave()
    # Choosing on the index leads to the vessels, and B from there home.
    index()
    press(pb, "a", 4)
    for _ in range(60):
        if m[SCREEN] == CLASS_SELECT:
            break
        pb.tick()
    if m[SCREEN] == TITLE:
        press(pb, "start", 4)
    at("Vessel", CLASS_SELECT)
    leave()
    rushes()
    leave()
    pb.stop(save=False)
    print(f"[menu-family] FAIL {len(FAILS)}" if FAILS else
          "[menu-family] PASS four pages, every way round, the title clean each time")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
