#!/usr/bin/env python3
"""What kills looks like nothing else on the floor (#1929).

In a real pit room of every stage that has pits:
  * every pit tile shows one of trap_fall.c's tiles on the HUD's palette, and
    no other cell of the map does;
  * its inside is pure black, and its red lip and the black both stand well
    off that stage's floor (WCAG contrast);
  * neighbouring pits are one hole: a lip only where the floor begins;
  * the specks fall (the inside's art changes);
  * coming near one shows LETHAL on the HUD, once a run; Easy says nothing.
In the Shadow Keep's collapsing floor: a plate about to go wears the red lip,
then shows the hole; a hero on it can walk off, and falls if they stay. And a hero
who falls is drawn smaller, then not at all.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_pit_look.py
"""
import sys

from test_stage_archetypes import RS, generated_room
from test_stage_events import EN, PHASE, PL, addr, clear_entities, put16, world_tile
from quintra_vram import vram

PIT, VOID = 5, 0
ART, PLATE, WARN = 14, 19, 20
TILES = {PIT, *range(ART, ART + 7)}
PAL = addr("_palette_bg_shadow")
ROOMS = {2: (0xCAFE1234, 2), 3: (0xCAFE1234, 6), 4: (0xCAFE1234, 5), 5: (0x1379BEEF, 2),
         6: (0xCAFE1234, 5), 7: (0x1379BEEF, 2), 8: (0xCAFE1234, 2)}
NOTICE = addr("_hud_notice_ticks")
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def shown(pb, x, y):
    """Tile and attribute on the map at logical tile x, y."""
    ox, oy = pb.memory[addr("_room_bg_origin_x")], pb.memory[addr("_room_bg_origin_y")]
    a = 0x9800 + ((y + oy) & 31) * 32 + ((x + ox) & 31)
    return vram(pb, 0, a), vram(pb, 1, a)


def light(colour):
    c = [(colour >> s & 31) / 31 for s in (0, 5, 10)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = sorted((light(a), light(b)))
    return (b + 0.05) / (a + 0.05)


def colour(pb, slot, k):
    return pb.memory[PAL + slot * 8 + k * 2] | pb.memory[PAL + slot * 8 + k * 2 + 1] << 8


def hero(pb, x, y, easy=0):
    m = pb.memory
    m[PL] = m[PL + 44] = 0
    m[PL + 1] = m[PL + 2] = 20
    m[RS + 26] = easy
    for i in range(16):
        m[PL + 24 + i] = 0xFF
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)


def word(pb):
    """The notice's cells, columns 10..15 of the HUD row."""
    return [pb.memory[0, 0x9C00 + x] for x in range(10, 16)]


LETHAL = [81, 86, 79, 92, 84, 81]              # L E T H A L (BGT_AREA_*)


def stage(s):
    name = f"stage {s + 1}"

    def probe(pb, _tiles):
        w, h = pb.memory[addr("_room_world_width")] >> 3, pb.memory[addr("_room_world_height")] >> 3
        w, h = w or 32, h or 32
        w, h = min(w, 31), min(h, 31)
        pits = {(x, y) for x in range(w) for y in range(h) if world_tile(pb, x, y) == PIT}
        got = {(x, y): shown(pb, x, y) for x in range(w) for y in range(h)}
        bad = [c for c in pits if got[c][0] not in TILES or got[c][1] & 0x0F != 0x0F]
        other = [c for c in got if c not in pits and got[c][1] & 0x0F == 0x0F]
        check(pits and not bad and not other,
              f"{name}: {len(pits)} pit tiles look like pits, nothing else does {bad[:3]}{other[:3]}")
        hero(pb, 72, 60)
        for _ in range(60):                        # the light comes up
            clear_entities(pb)
            pb.memory[PL + 2] = 20
            pb.tick()
        black, red = colour(pb, 7, 0), colour(pb, 7, 3)
        floor = colour(pb, 0, 2)
        check(black == 0 and ratio(black, floor) >= 2.0 and ratio(red, black) >= 3,
              f"{name}: black on its floor {ratio(black, floor):.1f}, red on black {ratio(red, black):.1f}")
        wrong = []
        for x, y in pits:
            side = ((x + 1, y) if x & 1 else (x - 1, y)) not in pits
            end = ((x, y + 1) if y & 1 else (x, y - 1)) not in pits
            want = (ART + (3 if side else 4) if y & 1 else ART + (1 if side else 0)) if end \
                else ART + 2 if side else PIT
            if got[x, y][0] != want or bool(got[x, y][1] & 0x20) != bool(x & 1):
                wrong.append((x, y))
        check(not wrong, f"{name}: joined pits are one hole {wrong[:4]}")
        # Beside a pit, its edge within 16 px, on floor that stays put.
        stand = next((x * 8 - 4, y * 8 - 8) for x0, y0 in sorted(pits) for x, y in ((x0 - 2, y0), (x0 + 3, y0))
                     if all(world_tile(pb, x + i, y + j) in (1, 19, 20) for i in (-1, 0, 1) for j in (0, 1)))
        for easy in (1, 0):
            pb.memory[addr("_trap_pit_told")] = 0
            pb.memory[NOTICE] = 0
            hero(pb, stand[0], stand[1], easy)
            art, said = set(), False
            for _ in range(70):
                clear_entities(pb)
                pb.memory[PL + 2] = 20
                pb.tick()
                art.add(bytes(vram(pb, 1, 0x9000 + PIT * 16, 0x9010 + PIT * 16)))
                said |= word(pb) == LETHAL
            check(said != bool(easy), f"{name}: near it the HUD says LETHAL: {said} (Easy {easy})")
        check(len(art) >= 6, f"{name}: the specks fall ({len(art)} pictures)")
        for _ in range(400):
            if not pb.memory[NOTICE]:
                break
            pb.memory[PL + 2] = 20
            pb.tick()
        pb.tick(10)
        said = False
        for _ in range(60):
            pb.memory[PL + 2] = 20
            pb.tick()
            said |= word(pb) == LETHAL
        check(not said, f"{name}: once a run")
    generated_room(s, seed=ROOMS[s][0], local_room=ROOMS[s][1], probe=probe)


def plates():
    def probe(pb, _tiles):
        m = pb.memory
        x, y = 7 if world_tile(pb, 7, 7) == 19 else 12, 7
        hero(pb, 8 * 8, 60)

        def until(phase):
            for _ in range(900):
                clear_entities(pb)
                m[PL + 2], m[PL + 15] = 20, 0
                pb.tick()
                if m[PHASE] == phase:
                    return
            raise AssertionError(f"phase {phase} never came")
        until(2)
        check(shown(pb, x, y) == (WARN, 0x0F), f"a plate about to go wears the red lip {shown(pb, x, y)}")
        until(4)
        check(shown(pb, x, y) == (PLATE, 0x0F) and world_tile(pb, x, y) == VOID,
              f"a plate that went shows the hole {shown(pb, x, y)}")
        until(2)
        put16(pb, PL + 9, x * 8 - 4)
        put16(pb, PL + 11, y * 8 - 8)
        for _ in range(120):
            m[PL] = 2                          # Corvin
            clear_entities(pb)
            m[PL + 15] = 0
            pb.tick()
            if world_tile(pb, x, y) == VOID:
                break
        pb.tick(4)
        check(m[PL + 2] == 20 and m[PL + 11] == 56, f"Corvin is thrown clear of it (y {m[PL + 11]})")
        m[PL] = 0
        # Standing on it as it goes: walk off and nothing happens, stay and
        # it is a fall.
        for leave in (True, False):
            until(2)
            put16(pb, PL + 9, x * 8 - 4)
            put16(pb, PL + 11, y * 8 - 8)
            sizes = set()
            for n in range(300):
                clear_entities(pb)
                m[PL + 15] = 0
                pb.tick()
                if world_tile(pb, x, y) != VOID:
                    continue
                if leave:
                    pb.tick(8)
                    pb.button_press("down")
                    pb.tick(20)
                    pb.button_release("down")
                    at = m[PL + 11]
                    pb.button_press("right")
                    pb.tick(10)
                    pb.button_release("right")
                    check(at > y * 8 and m[PL + 9] > x * 8, f"they are on the lane, free to go ({m[PL + 9]}, {at})")
                    pb.tick(60)
                    break
                sizes.add(0 if not m[0xFE00] else (m[0xFE05] - m[0xFE01]) & 255)
                if m[PL + 2] == 0:
                    pb.tick(6)
                    sizes.add(0 if not m[0xFE00] else (m[0xFE05] - m[0xFE01]) & 255)
                    break
            check((m[PL + 2] == 20) == leave,
                  f"{'walking off' if leave else 'staying on'} a plate as it goes: {m[PL + 2]} health left")
        check(0 in sizes and {8, 4, 0} <= sizes, f"the hero shrinks into it, and is gone {sorted(sizes)}")
    generated_room(5, local_room=5, probe=probe)


def main():
    for s in ROOMS:
        stage(s)
    plates()
    print(f"[pit-look] FAIL {len(FAILS)}" if FAILS else
          "[pit-look] PASS seven stages and the collapsing floor: what kills looks like nothing else")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
