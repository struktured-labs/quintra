#!/usr/bin/env python3
"""Bogheart's root web (#1905, bog_roots.c).

Laid from every place a hero can stand, in all four acts:
- the hero's own strand is under their feet, so standing still is a hit;
- to one side at least (both, in the open) a clear place to stand is one short
  walk away, and that walk plus an average reaction (21 ticks) fits in the
  warning for the slowest hero (0.8 px a tick) with ticks to spare;
- from Act II the web reaches both sides of the arena, and it grows by act.

In a fight:
- a hero who stands is hit by every web, for 1 HP in Acts I-II and 2 in III-IV
  (1 on Easy); one who steps aside is not;
- the cracks and the sap hurt nobody, and last 40 + 32 ticks (Easy 60 + 48);
- the hero's strand stays, so walking back onto it is a hit, then it wilts;
- no curtain, spore, water or flood starts under a web;
- a real CGB shows the web's colours within two frames;
- the floor and the palettes come back as they were, also when the kill, an act
  change or the Swallow cuts a web short, and the Pack does not lose it.

  PYTHONPATH=scripts/quintra_sitecustomize \\
  uv run --with pyboy python scripts/test_bogheart_roots.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cgb_palette_model import PaletteModel  # noqa: E402
from test_boss_identity import PL, ROM, addr, enter_boss  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402

STAGE, LEFT, N = addr("_br_stage"), addr("_web_t"), addr("_br_n")
WEB_X, WEB_YK, ACT = addr("_web_x"), addr("_web_yk"), addr("_boss_act")
CAST, CLEAR = addr("_bog_roots_cast"), addr("_bog_roots_clear")
HURTS, SHADOW = addr("_bog_hurts") + 5, addr("_palette_bg_shadow")
DUE, WATER, DOOM = addr("_bog_roots_due"), addr("_bog_water_t"), addr("_bog_doom")
FIRE, PAINT = addr("_cinder_fire_ttl"), addr("_bf_painted")
CRACKS, FILLS, ROOTS, LIMPS, STAYS = 1, 2, 3, 4, 5
HP, IFRAMES, SHIELD = PL + 2, PL + 15, PL + 20
WARN, REACT, SLOWEST = 72, 21, 0.8
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def web(m, mine=False):
    return {(m[WEB_X + i] & 31, m[WEB_YK + i] & 15) for i in range(m[N])
            if not mine or m[WEB_X + i] & 128}


def on(cells, x, y):
    """bog_roots.c touch."""
    return any((a, b) in cells for a in ((x + 5) >> 3, (x + 10) >> 3)
               for b in ((y + 10) >> 3, (y + 13) >> 3))


def stands(x, y):
    """The arena's floor, 28 x 17 tiles, clear of the heart's box."""
    if not (6 <= x <= 202 and 0 <= y <= 112):
        return False
    return not (x + 13 >= 72 and x + 2 < 152 and y + 15 >= 16 and y + 8 < 72)


def place(m, x, y):
    put16_m(m, PL + 9, x)
    put16_m(m, PL + 11, y)


def put16_m(m, at, v):
    m[at], m[at + 1] = v & 255, v >> 8


def way_out(cells, x, y, dx, dy):
    """px to walk that way until the hero stands clear with 2 px of berth."""
    for k in range(1, 48):
        a, b = x + k * dx, y + k * dy
        if not stands(a, b):
            return None
        if not on(cells, a, b) and not on(cells, a + 2 * dx, b + 2 * dy):
            return k
    return None


def everywhere():
    pb, core = enter_boss(4, keep_open=True)
    m, call = pb.memory, Caller(pb)
    spots = [(x, y) for x in range(8, 201, 12) for y in range(4, 113, 9) if stands(x, y)]
    sizes = []
    for act in range(4):
        missed, stuck, single, slow, narrow, most = [], [], 0, 0, [], 0
        for x, y in spots:
            m[STAGE] = 0
            place(m, x, y)
            # The call waits for a poll; the hero must not have moved.
            call.call(CAST, (act, 1))
            x, y = m[PL + 9], m[PL + 11]
            cells = web(m)
            most = max(most, len(cells))
            if not on(web(m, True), x, y):
                missed.append((x, y))
            ways = [w for w in (way_out(cells, x, y, dx, dy) for dx, dy in (
                (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)))
                if w is not None]
            if not ways:
                stuck.append((x, y))
            else:
                slow = max(slow, min(ways))
                single += len(ways) == 1
            if act and not (any(a < 7 for a, _ in cells) and any(a > 20 for a, _ in cells)):
                narrow.append((x, y))
        need = REACT + slow / SLOWEST
        tag = f"act {act + 1}, {len(spots)} spots"
        check(not missed, f"{tag}: the web comes up under the hero {missed[:4]}")
        check(not stuck, f"{tag}: there is a way out {stuck[:4]}")
        check(need <= WARN - 20, f"{tag}: the longest is {slow} px, {need:.0f} of {WARN} ticks"
              f" ({single} spots have just one)")
        check(not narrow, f"{tag}: it reaches both sides of the arena {narrow[:4]}")
        check(most < 128, f"{tag}: at most {most} tiles (room for 128)")
        sizes.append(most)
    check(sizes[0] < sizes[1] < sizes[2] <= sizes[3], f"the web grows by act: {sizes}")
    pb.stop(save=False)


def bare(m):
    """Plain floor cells: the heart draws its own veins and bladders again."""
    return [m[1, 0x9800 + y * 32 + x] & 8 == 0 and not 55 <= m[0, 0x9800 + y * 32 + x] <= 63
            for _ in (0, 1) for y in range(1, 16) for x in range(1, 27)
            if not (9 <= x <= 18 and 2 <= y <= 8)]


def screen(m):
    return [m[b, 0x9800 + y * 32 + x] for b in (0, 1) for y in range(1, 16)
            for x in range(1, 27) if not (9 <= x <= 18 and 2 <= y <= 8)]


each = {}


def fight(act, easy=False):
    """Two webs with a hero who stands, two with one who steps aside."""
    pb, core = enter_boss(4, keep_open=True, easy=easy)
    m = pb.memory
    model = PaletteModel(pb, ROM.with_suffix(".noi").read_text())
    tag = f"{'Easy ' if easy else ''}act {act + 1}"
    hp = max(1, m[core + 23] * (100, 70, 45, 20)[act] // 100)
    dark = worst = 0
    for aside in (False, True):
        lost, hits, early, back = [], 0, 0, 0
        prev = webs = clash = 0
        was_live = False
        x, y = 104, 94
        for _ in range(9000):
            m[core + 14], m[HP], m[SHIELD] = hp, 10, 0
            st = m[STAGE]
            step = aside and st and not (st == STAYS and m[LEFT] < 40)
            place(m, x + (20 if step else 0), y)
            # Only the roots may land: everything else meets i-frames.
            live = st in (ROOTS, LIMPS, STAYS)
            if not live:
                m[IFRAMES] = 120
            elif not was_live or (st == STAYS and aside and not step):
                m[IFRAMES] = 0       # from here the cart's own 50 frames count
            was_live = live
            h = m[HURTS]
            pb.tick()
            dark = dark + 1 if m[STAGE] and model.lost(bg=[4]) else 0
            worst = max(worst, dark)
            if m[ACT] != act or m[DOOM]:
                prev = m[STAGE]
                continue
            now = m[STAGE]
            if m[HURTS] != h:
                hits += 1
                early += st in (CRACKS, FILLS)
                back += st == STAYS and aside
                lost.append(10 - m[HP])
            if now and now != STAYS:
                clash += (m[WATER] > 0) + any(m[FIRE + i] for i in range(8)) * (act == 2)
            if now == CRACKS and prev == 0:
                webs += 1
            if webs == 2 and prev == STAYS and now == 0:
                break
            prev = now
        else:
            check(False, f"{tag}: two webs in 9000 frames ({webs})")
            break
        if aside:
            check(hits == back and back >= 1, f"{tag}: aside is safe, walking back is a hit "
                  f"({hits} hits, {back} on the strand that stays)")
        else:
            # The hero's share of the act's damage (fight_relief.c) rounds a
            # hit up or down: the sum tells 1 from 2.
            check(hits >= webs * (1 if easy else 2), f"{tag}: standing is a hit ({hits} hits in {webs} webs)")
            each[act, easy] = sum(lost) / hits if hits else 0
            check(not early, f"{tag}: the warning hurts nobody")
        check(not clash, f"{tag}: no water or flood under it ({clash})")
    check(4 in model.asked[0x69] and worst <= 2,
          f"{tag}: a real CGB shows the web's colours at most {worst} frames late")
    pb.stop(save=False)


def lengths(easy):
    pb, core = enter_boss(4, keep_open=True, easy=easy)
    m = pb.memory
    top = m[core + 14]
    first = {}
    for _ in range(4000):
        m[core + 14], m[HP], m[IFRAMES] = top, 10, 120
        place(m, 104, 94)
        pb.tick()
        st = m[STAGE]
        if st:
            first.setdefault(st, m[LEFT])
        if len(first) == 5:
            break
    want = (60, 48, 24, 16) if easy else (40, 32, 24, 16)
    got = [first.get(k, -9) for k in (CRACKS, FILLS, ROOTS, LIMPS)]
    check(all(w - 2 <= g <= w for g, w in zip(got, want)), f"{'Easy' if easy else 'Normal'}: "
          f"cracks, sap, roots, limp last {got}, want {want}")
    pb.stop(save=False)


def comes_back():
    """The floor and the crack palette after a whole web, a cut one, the Pack
    and the kill. The fight's own clock is held off with `busy`-free calls."""
    pb, core = enter_boss(4, keep_open=True)
    m, call = pb.memory, Caller(pb)
    top = m[core + 14]

    def still(n=1):
        for _ in range(n):
            m[core + 14], m[HP], m[IFRAMES] = top, 10, 120
            m[addr("_bog_beats")] = 1        # no web of his own meanwhile
            m[addr("_bog_t")] = 1
            m[DUE] = 0
            place(m, 104, 94)
            pb.tick()
    still(60)
    floor, plain, pal = screen(m), bare(m), [m[SHADOW + 32 + i] for i in range(8)]
    call.call(CAST, (2, 1))
    still(200)
    seen = m[STAGE]
    shown = screen(m)
    for _ in range(400):
        still()
        if not m[STAGE]:
            break
    still(4)
    check(seen and shown != floor and screen(m) == floor, "a whole web leaves the floor as it was")
    check([m[SHADOW + 32 + i] for i in range(8)] == pal, "and the crack colours")
    call.call(CAST, (3, 1))
    still(60)
    mid = m[STAGE]
    call.call(CLEAR)
    still(4)
    cut = [a for a, b, p in zip(floor, screen(m), plain) if p and a != b]
    check(mid == FILLS and not m[STAGE] and not cut, f"so does one cut short (stage {mid})")
    call.call(CAST, (1, 1))
    still(80)
    drawn = web(m)
    st = m[STAGE]
    pb.button("start")
    pb.tick(60)
    left, opened = m[LEFT], m[addr("_loop_current_screen")] != 5
    pb.button("start")
    for _ in range(200):                 # until the fight runs again
        m[IFRAMES] = 120
        pb.tick()
        if m[LEFT] != left:
            break
    show = {(x, y) for x, y in web(m) if m[1, 0x9800 + y * 32 + x] & 8}
    check(st == ROOTS and opened and m[STAGE] == ROOTS and show == drawn,
          f"the Pack gives the web back ({len(show)} of {len(drawn)} tiles, stage {m[STAGE]})")
    pb.stop(save=False)


def main():
    import gen_bog_roots as art
    check(art.OUT.read_text() == art.header(), "the tiles are scripts/gen_bog_roots.py's")
    everywhere()
    for easy in (False, True):
        lengths(easy)
    for act in range(4):
        fight(act)
    fight(2, easy=True)
    check(each[2, False] > 1.5 * each[0, False] and each[2, True] < each[2, False],
          f"a root costs twice as much in Acts III and IV, less on Easy: {each}")
    comes_back()
    if FAILS:
        print(f"[bogheart-roots] FAIL {len(FAILS)}")
        return 1
    print("[bogheart-roots] PASS standing still is a hit, a step aside is not, and the floor comes back")
    return 0


if __name__ == "__main__":
    sys.exit(main())
