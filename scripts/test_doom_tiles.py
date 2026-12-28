#!/usr/bin/env python3
"""The Doom Strike's squares move, and nobody's face is on them (#1906).

Each of the nine Colossi runs its own omen, and what is on the glass is read:
  * the arena's floor is one flat tile before it (doom_tiles.c puts that back);
  * every safe cell shows the ward, or a picture the boss put there, never the
    floor's own tile; the ward has four different frames;
  * the danger floor's tile marches (eight frames) and, on the screen, its
    brightest moment is at least half as bright again as its darkest, in every
    half second of the omen; the safe cells swing as far, slower;
  * after it the floor's tile is flat and the cells are clear of the ward and
    its blue.
  * from the omen's first frame to the end of the recovery, the strike's white
    included, the picture flares at most three times in any second, for
    players sensitive to flashing; Hexa's sanctum is held to that too.
Then, at Duskharrow and the two bosses with no picture of their own to redraw
(the Blood Hydra, The Unnamer), the Pack opened in the omen; an act change in
Duskharrow's; the Hydra killed in one; and Duskharrow, the Sun Golem and the
Hydra killed under the strike's white (a win over The Unnamer leaves for the
ending at once).

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_doom_tiles.py
"""
import sys

import numpy as np

import test_briar_bar as briar
import test_hexa_breath as hexa
from test_boss_identity import EN, PL, RS, addr, enter_boss
from test_boss_menu_white import DOOM, DOOM_STATE, OMEN, menu, pal, tick
from test_huge_hydra import head

WARD, FLOOR, FLOORS = 36, 1, (1, 19, 20)
FLAT = bytes([0, 255] * 8)
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def alive(pb, n=1):
    for _ in range(n):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 120
        tick(pb)


def art(pb, bank, tile):
    return bytes(pb.memory[bank, 0x9000 + tile * 16:0x9010 + tile * 16])


def cell(pb, x, y):
    a = 0x9800 + (y & 31) * 32 + (x & 31)
    return pb.memory[0, a], pb.memory[1, a]


def rects(pb):
    n = pb.memory[DOOM + 3]
    return [tuple(pb.memory[DOOM + 4 + i * 4 + k] for k in range(4)) for i in range(n)]


def safe_cells(pb):
    return [(x + i, y + j) for x, y, w, h in rects(pb) for j in range(h) for i in range(w)]


def light(pb, tile, slot):
    """Mean brightness of a tile as palette RAM's shadow colours it."""
    c = [(v & 31) * 3 + (v >> 5 & 31) * 6 + (v >> 10 & 31) for v in pal(pb, slot)]
    return sum(c[(lo >> b & 1) | (hi >> b & 1) << 1]
               for lo, hi in zip(tile[::2], tile[1::2]) for b in range(8)) / 64


def omen(stage, shares=(3 / 4, 1 / 2, 1 / 4)):
    """The arena with its own omen just begun."""
    if stage == 1:                            # hers ends a constrict
        f = briar.Fight()
        f.hero = (40, 100)
        hp = f.set_act(1)
        f.full_growth(hp)
        f.hero = None
        briar.hero_at_tile(f.pb, 4, 13)
        briar.erupt(f, hp)
        return f.pb, f.boss
    pb, boss = enter_boss(stage, keep_open=True)
    alive(pb, 90)
    check(art(pb, 0, FLOOR) == FLAT, f"boss {stage + 1}: the floor is the flat tile")
    hp = pb.memory[boss + 23]
    for share in shares:
        if pb.memory[boss + 14] >= hp * share:
            pb.memory[boss + 14] = int(hp * share) - 1
        for _ in range(1500):
            alive(pb)
            if pb.memory[DOOM_STATE] == OMEN:
                return pb, boss
    raise AssertionError(f"boss {stage + 1}: no omen")


def glow(pb):
    """The picture's relative luminance, a pixel each, 0..1 (WCAG's formula)."""
    c = np.asarray(pb.screen.image.convert("RGB"), dtype=np.float32) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array((0.2126, 0.7152, 0.0722), dtype=np.float32)


def flares(glows, step=0.1, area=0.25, span=4):
    """The frames a flare begins: a quarter of the picture brightens together,
    within `span` frames, by a tenth of full white (WCAG 2.3.1's step and its
    area). Bars that slide light an eighth of the floor a step, and a boss's
    own hit blink is a tenth of the picture: neither is a flare."""
    up = [n >= span and (glows[n] - glows[n - span] >= step).mean() >= area
          for n in range(len(glows))]
    return [n for n in range(1, len(up)) if up[n] and not up[n - 1]]


def counter():
    """The counter itself: a square wave of the whole picture, and of a tenth."""
    def wave(period, part=1.0):
        out = []
        for n in range(240):
            g = np.full((144, 160), 0.1)
            g[:int(144 * part)] = 0.3 if n % period < period // 2 else 0.1
            out.append(g)
        at = flares(out)
        return max((sum(a <= b < a + 60 for b in at) for a in at), default=0)
    check((wave(32), wave(10), wave(10, 0.1)) == (2, 6, 0), "the counter sees fast flashing, not a small blink")


def gentle(name, glows):
    at = flares(glows)
    worst = max((sum(a <= b < a + 60 for b in at) for a in at), default=0)
    check(2 <= len(at) and worst <= 3,
          f"{name}: {len(at)} flares in {len(glows)} frames, at most {worst} in a second")


def swing(values, span):
    """The least of max / min over every `span` ticks."""
    return min(max(values[i:i + span]) / max(1, min(values[i:i + span]))
               for i in range(len(values) - span))


def stranded(pb, cells):
    """Safe cells still in the ward or its blue."""
    return [c for c in cells if cell(pb, *c)[0] in (WARD, WARD + 1) and cell(pb, *c)[1] & 8
            or cell(pb, *c)[0] in FLOORS and cell(pb, *c)[1] & 7 == 2]


def clean(pb, name, cells):
    left = stranded(pb, cells)
    check(art(pb, 0, FLOOR) == FLAT and not left, f"{name}: the floor is the room's again {left[:4]}")


def fight(stage):
    pb, _boss = omen(stage)
    name = f"boss {stage + 1}"
    cells = safe_cells(pb)
    glows = []
    for _ in range(24):                       # the cells are laid, 12 a tick
        alive(pb)
        glows.append(glow(pb))
    bare = [c for c in cells if cell(pb, *c)[0] in FLOORS and not cell(pb, *c)[1] & 8]
    wards = [c for c in cells if cell(pb, *c)[0] in (WARD, WARD + 1) and cell(pb, *c)[1] == 10]
    check(not bare, f"{name}: no floor tile in a safe cell {bare[:4]}")
    check(len(wards) * 3 >= len(cells), f"{name}: the ward lies on {len(wards)} of {len(cells)}")
    ward, floor, cool, hot = set(), set(), [], []
    while pb.memory[DOOM_STATE] == OMEN:
        ward.add(art(pb, 1, WARD))
        floor.add(art(pb, 0, FLOOR))
        cool.append(light(pb, art(pb, 1, WARD), 2))
        hot.append(light(pb, art(pb, 0, FLOOR), 0))
        alive(pb)
        glows.append(glow(pb))
    check(len(ward) >= 4, f"{name}: the ward has {len(ward)} frames")
    check(len(floor) >= 8, f"{name}: the danger floor has {len(floor)} frames")
    a, b = swing(hot, 40), swing(cool, 80)
    check(a >= 1.5 and b >= 1.5, f"{name}: it pulses, danger x{a:.2f}, safe x{b:.2f}")
    for _ in range(300):
        alive(pb)
        glows.append(glow(pb))
        if not pb.memory[DOOM_STATE]:
            break
    gentle(name, glows)
    alive(pb, 4)
    clean(pb, name, cells)
    pb.stop(save=False)


def pack(stage):
    name = f"boss {stage + 1}"
    pb, _ = omen(stage)
    cells = safe_cells(pb)
    alive(pb, 24)
    menu(pb)
    alive(pb, 24)
    check(pb.memory[DOOM_STATE] == OMEN, f"{name}: the omen outlives the Pack")
    bare = [c for c in cells if cell(pb, *c)[0] in FLOORS and not cell(pb, *c)[1] & 8]
    check(not bare and art(pb, 1, WARD) != bytes(16) and art(pb, 0, FLOOR) != FLAT,
          f"{name}: ward and bars are back after the Pack {bare[:4]}")
    pb.stop(save=False)


def act_change():
    pb, boss = omen(5)
    cells = safe_cells(pb)
    alive(pb, 40)
    pb.memory[boss + 14] = pb.memory[boss + 23] // 4 - 1
    for _ in range(60):
        alive(pb)
        if not pb.memory[DOOM_STATE]:
            break
    check(not pb.memory[DOOM_STATE], "an act change ends Duskharrow's omen")
    alive(pb, 4)
    clean(pb, "Duskharrow, a new act", cells)
    pb.stop(save=False)


def shoot(pb, boss, stage):
    """A hero's shot, heavy, on the core and on each of the Hydra's heads."""
    m = pb.memory
    d = 6 if stage == 5 else 12
    spots = [(m[boss + 3] + d, m[boss + 7] + d)]
    if stage == 7:
        spots = [(x + 4, y + 4) for x, y, _s, _t in (head(pb, i) for i in range(3))]
    slots = [EN + i * 28 for i in range(31, 15, -1)]
    free = [s for s in slots if not m[s + 1] & 1 or m[s] == 1 and m[s + 1] & 0x10]
    for s, (x, y) in zip(free, spots):
        for k in range(28):
            m[s + k] = 0
        for k, v in {0: 1, 1: 0x17, 3: x & 255, 7: y & 255, 14: 2, 16: 20, 25: 0xEE, 26: 40}.items():
            m[s + k] = v


def fell(pb, boss, stage, name, cells, live):
    """Shoot until it falls, `live` holding to the end; the room is whole after."""
    m = pb.memory
    during, white = live(), 0
    for _ in range(90):
        if m[RS + 11] > stage:                # run_state.bosses_beaten
            break
        during = live()
        m[boss + 14] = 1
        m[addr("_boss_link_active")] = 0      # Duskharrow's Soul Link, held off
        shoot(pb, boss, stage)
        alive(pb)
        white += white_floor(pb)
    check(m[RS + 11] == stage + 1 and during, f"{name}: it fell")
    for _ in range(60):
        alive(pb)
        white += white_floor(pb)
    check(white <= 30 and not m[DOOM_STATE], f"{name}: the floor is white for {white} frames")
    clean(pb, name, cells)
    pb.stop(save=False)


def white_floor(pb):
    return all(v == 0x7FFF for v in pal(pb, 0))


def killed_in_omen():
    """The Hydra shot dead in her omen by combat.c, too weak for it to break."""
    pb, boss = omen(7, (1 / 4,))              # the last act: no other cuts in
    m = pb.memory
    while m[DOOM_STATE]:
        alive(pb)
    m[boss + 14] = 20                         # under a tenth of her health
    m[addr("_hb_force")] = 1
    while m[DOOM_STATE] != OMEN:
        alive(pb)
    cells = safe_cells(pb)
    alive(pb, 40)
    fell(pb, boss, 7, "boss 8, killed in the omen", cells, lambda: m[DOOM_STATE] == OMEN)


def killed_in_strike(stage):
    """Under the strike's own white flash (#1902), the safe cells going back."""
    pb, boss = omen(stage, (1 / 4,))
    m = pb.memory
    cells = safe_cells(pb)
    while m[DOOM_STATE] == OMEN:
        alive(pb)
    assert m[DOOM + 17], "no flash"
    fell(pb, boss, stage, f"boss {stage + 1}, killed in the strike", cells,
         lambda: m[DOOM_STATE] not in (0, OMEN))


def sanctum():
    pb = hexa.h.qualified_sanctum()
    hexa.run(pb, 1000, hexa.OUTSIDE)
    pb.memory[hexa.FORCE] = 0xFF
    hexa.h.clear_to_phase(pb, 1)
    hexa.run(pb, 260, hexa.OUTSIDE)
    hexa.begin(pb, hexa.OUTSIDE)
    pb.memory[hexa.FORCE] = 0xFF
    glows = []
    for _ in range(500):
        hexa.run(pb, 1, hexa.IN_LOOP)
        glows.append(glow(pb))
        if not pb.memory[hexa.DOOM]:
            break
    check(not pb.memory[hexa.DOOM], "Hexa: the omen ran its course")
    gentle("Hexa", glows)
    pb.stop(save=False)


def main():
    counter()
    for stage in range(9):
        fight(stage)
    sanctum()
    for stage in (5, 7, 8):
        pack(stage)
    act_change()
    killed_in_omen()
    for stage in (5, 6, 7):
        killed_in_strike(stage)
    print(f"[doom-tiles] FAIL {len(FAILS)}" if FAILS else
          "[doom-tiles] PASS nine omens: a ward that ripples, a floor that burns, and the room's floor after; never over three flares a second")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
