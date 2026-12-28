#!/usr/bin/env python3
"""The Unnamer's floor of night sky (#1910).

Act II darkens the whole floor evenly and shows a few stars; Act III is full
night; Act IV drifts faster and breathes violet; at the kill the
floor comes back piece by piece before the victory card.

  1. No patches: on every frame of the change a plain cell and a sky cell
     have the same field, so no edge shows anywhere.
  2. No sky tile looks like a pit: its field is blue, never the pit's black,
     and no two of its lit pixels touch, so there is no lip and no line.
     Every edge tile of a real pit has a run of at least 4.
  3. No star looks like one of his bullets: single pixels, in greys darker
     than every bullet's brightest colour.
  4. The drift: Act IV at most a pixel in 4 frames, Act III slower.
  5. A Doom gets the solid floor (its bars march there) and the wards on its
     safe corner; then the sky returns. So it does where a patch was.
  6. The Pack redraws the room: the sky comes back over it.
  7. The room itself is untouched (the logical map): sky is walkable floor.
  8. The kill: the hero cannot be hurt, every cell is plain floor again in the
     room's own colours, and only then the card. Were the floor never to come
     back, the card still comes (SKY_HOLD).

  9. Nobody walks out of the ending: the doors are open while the floor comes
     back, and the hero stays; the win's clock has stopped.
 10. A second fight in the same session, after losing one in Act III: he is
     alive wherever his slot is (a companion moves it), the room starts as it
     is, and the sky comes again. Hexa Dragmar's sanctum after such a loss
     keeps its own floor.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_unnamer_sky.py
"""
import re
from pathlib import Path

from quintra_vram import vram
import quintra_rush_page as page
from test_boss_identity import EN, PL, RS, TM, addr, enter_boss, put16

SRC = Path(__file__).resolve().parent.parent / "src/game"
HEAD = (SRC / "unnamer_sky.h").read_text()
SKY = int(re.search(r"#define SKY_TILE +(\d+)", HEAD)[1])
HOLD = int(re.search(r"#define SKY_HOLD +(\d+)", HEAD)[1])
ACT, RF, ROOM, SK = addr("_boss_act"), addr("_rf_state"), addr("_sky_room"), addr("_sk_bytes")
SHADOW, SCREEN, FORCE = addr("_palette_bg_shadow"), addr("_loop_current_screen"), addr("_ub_force")
NEAR, NEAR_Y, LEFT = SK + 6, SK + 7, SK + 19
TIMER, WORLD = RS + 7, 17                 # run_state_t
FLOOR, WARD = (1, 19, 20), (36, 37)
CELLS = [(x, y) for y in range(1, 16) for x in range(1, 27)]
fails = 0


def check(ok, msg):
    global fails
    print(("ok   " if ok else "FAIL ") + msg)
    fails += not ok


def rgb(m, slot, k):
    a = SHADOW + slot * 8 + k * 2
    c = m[a] | m[a + 1] << 8
    return c & 31, c >> 5 & 31, c >> 10 & 31


def cell(pb, x, y):
    a = 0x9800 + y * 32 + x
    return vram(pb, 0, a), vram(pb, 1, a)


def kinds(pb):
    """How many cells are sky, plain floor, ward, anything else."""
    n = dict(sky=0, plain=0, ward=0, other=0)
    for x, y in CELLS:
        t, a = cell(pb, x, y)
        n["sky" if a == 8 and SKY <= t < SKY + 64 else "plain" if a == 0 and t in FLOOR
          else "ward" if a & 8 and t in WARD else "other"] += 1
    return n


def picture(pb):
    """The 64x64 of sky as colour numbers."""
    out = [[0] * 64 for _ in range(64)]
    for n in range(64):
        for r in range(8):
            a = 0x9000 + (SKY + n) * 16 + r * 2
            lo, hi = vram(pb, 1, a), vram(pb, 1, a + 1)
            for c in range(8):
                out[(n >> 3) * 8 + r][(n & 7) * 8 + c] = lo >> 7 - c & 1 | (hi >> 7 - c & 1) << 1
    return out


class Fight:
    def __init__(self):
        self.pb, self.b = enter_boss(8, keep_open=True)
        self.m = self.pb.memory
        self.full = self.m[self.b + 23] or self.m[self.b + 14]
        self.hero = (88, 104)

    def tick(self, hp=None, n=1):
        m = self.m
        for _ in range(n):
            m[PL + 2], m[PL + 15] = m[PL + 1], 60
            if self.hero:
                put16(self.pb, PL + 9, self.hero[0])
                put16(self.pb, PL + 11, self.hero[1])
            if hp:
                m[self.b + 14] = hp
            m[RF] = 0                       # the ring has its own test
            self.pb.tick()

    def to(self, act):
        self.hp = self.full * (4 - act) // 4 - 3
        for _ in range(200):
            self.tick(self.hp)
            if self.m[ACT] == act:
                return
        raise AssertionError(f"act {act} never came")

    def until(self, test, n):
        for k in range(n):
            if test():
                return k
            self.tick(self.hp)
        return None


def stars(pb, m, name):
    pic = picture(pb)
    lit = {(x, y) for y in range(64) for x in range(64) if pic[y][x] != 2}
    touch = [(x, y) for x, y in lit for dx in (-1, 0, 1) for dy in (-1, 0, 1)
             if (dx or dy) and ((x + dx) % 64, (y + dy) % 64) in lit]
    field = rgb(m, 0, 2)
    check(not touch, f"{name}: every star is one pixel, no two touch ({len(lit)} stars)")
    check(field[2] >= 4 and field[2] > max(field[:2]), f"{name}: the field is blue, not a pit's black {field}")
    return lit


def pits_have_lips():
    src = (SRC / "trap_fall.c").read_text()
    block = src[src.index("edge[PIT_ART_TILES][16]"):]
    for row in re.findall(r"\{ ((?:0x[0-9A-F]{2},?\s*){16})\}", block[:block.index("};")])[:5]:
        v = [int(x, 16) for x in re.findall(r"0x\w\w", row)]
        px = [[(v[r * 2] | v[r * 2 + 1]) >> 7 - c & 1 for c in range(8)] for r in range(8)]
        lines = ["".join(map(str, l)) for l in px] + ["".join(str(px[r][c]) for r in range(8)) for c in range(8)]
        if not any("1111" in l for l in lines):
            return False
    return True


def bullets(pb, m):
    """The brightest channel of each of his live bullets' palettes."""
    pal, out = addr("_palette_obj_shadow"), {}
    for i in range(32):
        e = EN + i * 28
        if m[e] == 1 and m[e + 1] & 1 and m[e + 23] == 0xD1:
            p = m[e + 13] & 7
            c = [m[pal + p * 8 + k * 2] | m[pal + p * 8 + k * 2 + 1] << 8 for k in (1, 2, 3)]
            out[p] = max(max(v & 31, v >> 5 & 31, v >> 10 & 31) for v in c)
    return out


def speed(f, frames=240):
    """Pixels the near stars fell over `frames`."""
    y = f.m[NEAR_Y] * 15 + f.m[NEAR]
    f.tick(f.hp, frames)
    return ((f.m[NEAR_Y] * 15 + f.m[NEAR] - y) % (256 * 15)) / 15 / frames


def main():
    f = Fight()
    pb, m = f.pb, f.m
    f.hp = f.full - 3
    f.tick(f.hp, 100)
    room = bytes(m[TM:TM + 340])
    day = rgb(m, 0, 2)
    check(kinds(pb)["sky"] == 0, "Act I: the room as it is")
    m[FORCE] = 0
    f.to(1)
    torn, mixed, light = [], 0, [day]
    for k in range(240):
        f.tick(f.hp)
        if m[addr("_reach_queue") + DOOM] == 0 and rgb(m, 0, 2) != light[-1]:
            light.append(rgb(m, 0, 2))
        if k % 6 == 0:
            n = kinds(pb)
            mixed += n["sky"] > 0 and n["plain"] > 0
            if n["sky"]:
                pic = picture(pb)
                if sum(v == 2 for r in pic for v in r) < 64 * 64 - 34:
                    torn.append(k)
    check(mixed and not torn, f"Act II: plain and sky cells always share one field ({mixed} mixed samples)")
    jumps = [max(abs(x - y) for x, y in zip(a, b)) for a, b in zip(light, light[1:])]
    check(len(jumps) >= 3 and max(jumps) == 1, f"Act II: it darkens in even steps {light}")
    calm = lambda: m[addr("_reach_queue") + DOOM] == 0 and kinds(pb)["ward"] == 0
    settle = lambda: (f.until(calm, 900), f.tick(f.hp, 60), f.until(calm, 900))
    settle()
    n = kinds(pb)
    check(n["sky"] >= 300 and n["plain"] <= 40, f"Act II: the whole floor, no patches ({n})")
    few, dusk = stars(pb, m, "Act II"), rgb(m, 0, 2)
    check(3 <= len(few) <= 8, f"Act II: the first few stars ({len(few)})")

    f.to(2)
    f.tick(f.hp, 330)
    settle()
    night = rgb(m, 0, 2)
    grey = max(max(rgb(m, 0, 0)), max(rgb(m, 0, 3)))
    all_ = stars(pb, m, "Act III")
    check(len(all_) == 34, f"Act III: the full sky ({len(all_)} stars)")
    check(day == (6, 7, 10) and all(a > b > c for a, b, c in zip(day, dusk, night)), f"darker act by act: {day} {dusk} {night}")
    check(pits_have_lips(), "a real pit's edges all have a line of 4 or more")
    seen = {}
    for _ in range(900):
        f.tick(f.hp)
        seen.update(bullets(pb, m))
        if len(seen) >= 2:
            break
    check(seen and grey <= 16 and all(v >= 1.9 * grey for v in seen.values()),
          f"the stars are dull (at most {grey} of 31), his bullets bright {seen}")

    settle()
    slow = speed(f, 90)
    settle()
    hot = lambda: [c for c in CELLS if cell(pb, *c)[1] & 7 == 4]
    f.until(hot, 1500)
    spot = hot()[0]
    sky = lambda: cell(pb, *spot)[1] == 8 and SKY <= cell(pb, *spot)[0] < SKY + 64
    check(f.until(sky, 900) is not None, f"after a patch closes its floor is sky again {spot}")

    m[FORCE] = 1
    check(f.until(lambda: kinds(pb)["ward"] >= 20, 2500) is not None, "a Doom: the wards lie on its safe corner")
    f.tick(f.hp, 45)
    n = kinds(pb)
    check(n["sky"] == 0 and n["plain"] >= 300, f"a Doom: solid floor for its bars ({n})")
    check(f.until(lambda: kinds(pb)["sky"] >= 370, 600) is not None, "after the Doom the sky is back")

    settle()
    away = 0
    for key, screen in (("start", 9), ("b", 5)):
        pb.button_press(key)
        for _ in range(200):
            m[PL + 2], m[PL + 15] = m[PL + 1], 60
            pb.tick()
            if m[SCREEN] == screen:
                away += 1
                break
        pb.button_release(key)
        pb.tick(8)
    back = f.until(lambda: kinds(pb)["sky"] >= 370 and rgb(m, 0, 2) == night, 400)
    check(away == 2 and back is not None, f"the Pack opened and closed: the sky is back ({back} frames)")
    check(len(stars(pb, m, "after the Pack")) == 34, "after the Pack: the same stars")

    f.to(3)
    f.tick(f.hp, 100)
    settle()
    fast = speed(f, 90)
    check(0 < slow < fast <= 0.25 and 1.5 <= fast / slow <= 4,
          f"the drift: a pixel in {1 / slow:.0f} frames, then in {1 / fast:.1f}")
    check(bytes(m[TM:TM + 340]) == room, "the room's own map never changed")
    kill(f, "the kill")
    pb.stop(save=False)

    f = Fight()
    f.to(2)
    f.tick(f.hp, 300)
    kill(f, "were it never to end", stuck=True)
    f.pb.stop(save=False)
    again()
    print(f"[unnamer-sky] {'PASS' if not fails else f'FAIL ({fails})'}")
    return 1 if fails else 0


def kill(f, name, stuck=False):
    pb, m = f.pb, f.m
    f.hero = None
    for k in range(1500):
        if m[RS + 11] == 9:
            break
        put16(pb, PL + 9, min(200, m[f.b + 3] + 4))
        put16(pb, PL + 11, min(112, m[f.b + 7] + 34))
        (pb.button_press if k % 8 < 4 else pb.button_release)("up")
        (pb.button_press if k % 16 < 8 else pb.button_release)("a")
        f.tick(1)
    assert m[RS + 11] == 9, "he did not fall"
    pb.button_release("a")
    pb.button_release("up")
    hp, seen, last, frames, unsafe, wall = m[PL + 2], [], None, 0, 0, None
    clock = m[TIMER] | m[TIMER + 1] << 8
    while m[SCREEN] == 5 and frames < 900:
        # He runs for a door: the north one, then the west one.
        key = "up" if frames < 100 else "left"
        if not stuck and frames in (0, 100):
            pb.button_release("up")
            put16(pb, PL + 9, 72 if key == "up" else 10)
            put16(pb, PL + 11, 10 if key == "up" else 64)
            pb.button_press(key)
        pb.tick()
        frames += 1
        if stuck:
            m[LEFT], m[LEFT + 1] = 0xFF, 1
        unsafe += frames > 40 and m[SCREEN] == 5 and m[PL + 15] == 0
        if m[SCREEN] == 5 and frames % 2 == 0:
            last = kinds(pb)
            # Lit: a plain cell in the room's own light, not the night's.
            # A Will art's wash (colour 2 is neither) says nothing.
            if rgb(m, 0, 2) == (6, 7, 10):
                seen.append(last["plain"])
            elif rgb(m, 0, 2) == rgb(m, 0, 1):
                seen.append(0)
    if stuck:
        check(60 < frames <= HOLD * 2 + 90, f"{name}: the card still comes ({frames} frames)")
        return
    pb.button_release("left")
    check(m[SCREEN] == 12 and not m[RS + WORLD], f"{name}: running for a door leads nowhere (screen {m[SCREEN]})")
    check((m[TIMER] | m[TIMER + 1] << 8) - clock <= 1, f"{name}: the win's clock has stopped")
    steps = [b - a for a, b in zip(seen, seen[1:]) if b > a]
    check(len(steps) >= 30 and max(steps) <= 30, f"{name}: the floor comes back in {len(steps)} steps, at most {max(steps)} cells each")
    check(last["sky"] == 0, f"{name}: no sky is left when the card comes ({last}, {frames} frames)")
    foes = [i for i in range(32) if m[EN + i * 28 + 1] & 1 and (m[EN + i * 28] == 2
            or m[EN + i * 28] == 1 and not m[EN + i * 28 + 1] & 16)]
    check(not foes, f"{name}: his creatures and their shots went with him {foes}")
    check(not unsafe and m[PL + 2] >= hp, f"{name}: the hero cannot be hurt meanwhile")
    check(m[ROOM] == 0xFF, f"{name}: the sky is over")


def practise(pb, m, boss, echo=None):
    """His fight (8) or Hexa's (9) from the practice page, which is up.
    `echo`: with or without the Road Echo, which takes an entity slot."""
    for _ in range(120):
        seed = sum(page.rush(m, page.R_SEED + k) << 8 * k for k in range(4))
        if echo is None or ((seed >> 13 & 63) < 8) == echo:
            break
        page.tap(pb, "select")
    else:
        raise AssertionError(f"no seed with echo {echo}")
    page.to_row(pb, page.OPT_BOSS)
    for _ in range(10):
        if page.rush(m, page.R_FIRST) == boss:
            break
        page.tap(pb, "left")
    assert page.rush(m, page.R_FIRST) == boss, page.rush(m, page.R_FIRST)
    page.tap(pb, "a")
    for _ in range(1500):
        pb.tick()
        if m[SCREEN] == 5:
            break
    assert m[SCREEN] == 5, m[SCREEN]


def him(m):
    return next((EN + i * 28 for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 1] & 1
                 and m[EN + i * 28 + 20] & 1 and m[EN + i * 28 + 19] == 8 and m[EN + i * 28 + 14]), None)


def spend(pb, m, frames, hp=None):
    """Frames with a safe hero; his health held at hp(full)."""
    for _ in range(frames):
        m[PL + 2], m[PL + 15] = m[PL + 1], 60
        m[RF] = 0
        b = him(m)
        if b and hp:
            m[b + 14] = hp(m[b + 23] or m[b + 14])
        pb.tick()


def again():
    from pyboy import PyBoy
    from test_boss_identity import ROM
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    m = pb.memory

    def to_page():
        """Over the results, by way of the title."""
        for n in range(6000):
            if m[SCREEN] == 1:
                break
            if n % 40 == 0:
                pb.button("b" if n % 80 else "a", 3)
            pb.tick()
        assert m[SCREEN] == 1, m[SCREEN]
        pb.tick(40)
        page.tap(pb, "b")
        for _ in range(600):
            if m[SCREEN] == 7:
                break
            pb.tick()
        assert m[SCREEN] == 7, m[SCREEN]
        pb.tick(40)

    def lose():
        spend(pb, m, 400)
        spend(pb, m, 500, lambda full: full // 2 - 2)
        ok = False
        for _ in range(40):                 # not in the middle of a Doom
            spend(pb, m, 30, lambda full: full // 2 - 2)
            ok = m[ACT] >= 2 and kinds(pb)["sky"] > 300
            if ok:
                break
        if not ok:
            print("  ", m[SCREEN], "act", m[ACT], kinds(pb), "sky room", m[ROOM], list(m[SK:SK + 22]))
        m[PL + 2], m[PL + 15] = 0, 0
        for _ in range(400):
            pb.tick()
            if m[SCREEN] != 5:
                break
        return ok

    slots = set()
    for turn in range(3):
        to_page()
        practise(pb, m, 8, echo=turn != 1)
        spend(pb, m, 90)
        b = him(m)
        slots.add(b and (b - EN) // 28)
        n = kinds(pb)
        check(b is not None and n["sky"] == 0, f"fight {turn + 1} of a session: he stands in the room as it is (slot {b and (b - EN) // 28})")
        check(lose(), f"fight {turn + 1} of a session: Act III has its sky")
    check(len(slots) == 2, f"a companion moved him between those fights: slots {slots}")
    to_page()
    practise(pb, m, 9)
    spend(pb, m, 60)
    art = lambda: [vram(pb, 1, 0x9000 + SKY * 16 + k) for k in range(64 * 16)]
    before = art()
    spend(pb, m, 120)
    changed = sum(a != b for a, b in zip(before, art()))
    check(changed == 0, f"Hexa Dragmar's art stays as it was ({changed} bytes changed)")
    check(m[ROOM] == 0xFF and m[addr("_hexa_boss_active")] == 1, "Hexa Dragmar's sanctum after a loss to him: no sky")
    pb.stop(save=False)


DOOM = int(re.search(r"SCRATCH_DOOM +\(\(u8 \*\)reach_queue \+ (\d+)\)",
                     (SRC / "spawn_reach.h").read_text())[1])

if __name__ == "__main__":
    raise SystemExit(main())
