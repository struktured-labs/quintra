#!/usr/bin/env python3
"""Mini-bosses that cannot be cheesed (#1928): miniboss_net.c, live ROM.

In a real mini-boss room of every stage:

  walk   a hero who stands still, on screen, is reached: the body goes round what
         is between them (it used to shuttle behind any wall wider than itself);
  warp   walled in and being hurt, it marks a spot beside or behind the hero, for
         NET_WARN ticks, and lands there: floor under all of it, off the room's
         edge, at least NET_CLEAR px from the hero, with nothing between them. It
         does not attack for NET_GRACE ticks and does not warp again for NET_REST;
         walled in and unhurt it stays, and so it does when the hero stands
         close or has walked onto the mark;
  fire   a hero who stands and really fires, at the body's own full health: a ring
         by FIRE ticks, and again while they stay; and a body that their hits
         hold off, wall or no wall, warps (#1974);
  lob    a hero who keeps to one spot out of its reach is answered there, over
         the wall: LOB_WARN ticks of a ring that never moves, then a hit; one who
         takes 21 ticks to react and walks at the slowest hero's pace is not hit;
         one who moves about, fights close, is held or is in the Pack is left alone.

  uv run --with pyboy --with pillow python scripts/test_miniboss_net.py [stage ...]
"""
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import dungeon_size, mission_graph  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402
from test_stage_archetypes import addr, generated_room  # noqa: E402
from test_stage_events import PL, put16  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/miniboss_net.h").read_text()
EN = addr("_entities")
WARP_T, WARP_X, WARP_Y = (addr(f"_miniboss_warp_{k}") for k in "txy")
LOB_T, LOB_X, LOB_Y = (addr(f"_miniboss_lob_{k}") for k in "txy")
CLEAR, GRID, STATUS = addr("_room_player_position_clear"), addr("_enemy_grid_clear"), addr("_player_status_kind")
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")
SCREEN = addr("_loop_current_screen")
WALL = 2
PIT = int(re.search(r"#define HUD_HEART_HALF +(\d+)", (ROOT / "src/render/hud.h").read_text()
                    + (ROOT / "src/render/tiles.h").read_text())[1])
SEEDS = (0x5EED77, 0x1, 0xCAFE1234, 0xBEEF01)


def num(name):
    return int(re.search(rf"#define {name} +(\d+)", HDR)[1])


STUCK, WARN, REST, NEAR = num("NET_STUCK"), num("NET_WARN"), num("NET_REST"), num("NET_CLEAR")
# A hero who only stands is given CAMP ticks, one who fires FIRE.
GRACE, CAMP, FIRE, LOB = num("NET_GRACE"), num("CAMP_T") // 2, num("CAMP_T") // 5, num("LOB_WARN")
SHOT = num("NET_NEAR")


def g16(m, a):
    v = m[a] | m[a + 1] << 8
    return v - 65536 if v > 32767 else v


class Fight:
    def __init__(self, pb, stage):
        self.pb, self.m, self.stage, self.fails = pb, pb.memory, stage, []
        self.call = Caller(pb)
        for _ in range(60):
            self.m[PL + 15] = 60
            pb.tick()
        self.b = next(EN + i * 28 for i in range(32) if self.m[EN + i * 28] == 2
                      and self.m[EN + i * 28 + 1] & 1 and self.m[EN + i * 28 + 17] == 1)
        self.hp = self.m[self.b + 14]
        import io
        self.start = io.BytesIO()
        pb.save_state(self.start)

    def again(self):
        self.start.seek(0)
        self.pb.load_state(self.start)

    def check(self, ok, what):
        if not ok:
            self.fails.append(f"stage {self.stage + 1}: {what}")

    def boss(self):
        return g16(self.m, self.b + 3), g16(self.m, self.b + 7)

    def alone(self, shots=True):
        """Nobody else in the room, and no shot in the air but a landed lob."""
        m = self.m
        for i in range(32):
            e = EN + i * 28
            if m[e] == 2 and e != self.b or (shots and m[e] == 1 and (m[e + 10] or m[e + 11])):
                m[e] = m[e + 1] = 0

    def tick(self, hero=None, hurt=False, safe=True):
        m = self.m
        self.alone()
        if hero:
            put16(self.pb, PL + 9, int(hero[0]))
            put16(self.pb, PL + 11, int(hero[1]))
        if safe:
            m[PL + 15] = 60
        m[PL + 2] = m[PL + 1]
        if hurt:
            m[self.b + 14] -= 1
            if m[self.b + 14] < self.hp // 2 + 4:
                m[self.b + 14] = self.hp
        self.pb.tick()

    def spots(self, lo, hi):
        """Open ground lo to hi px from the body, on screen with it."""
        bx, by = self.boss()
        out = []
        for dx in range(-64, 65, 16):
            for dy in range(-64, 65, 16):
                d = max(abs(dx), abs(dy))
                x, y = bx + dx, by + dy
                if lo <= d <= hi and x > 24 and y > 24 and self.call.call(CLEAR, (x, 2), (y, 2)) & 0xFF:
                    out.append((x, y))
        return out


def tiles(f, on):
    """A ring of wall round the body (its 14 px box stays free), or back."""
    m, tm = f.m, addr("_room_tilemap")
    bx, by = f.boss()
    if on:
        f.old = {}
        x0, y0, x1, y1 = (bx + 1) // 8 - 1, (by + 1) // 8 - 1, (bx + 14) // 8 + 1, (by + 14) // 8 + 1
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if x in (x0, x1) or y in (y0, y1):
                    if 0 <= x < 20 and 0 <= y < 17:
                        f.old[tm + y * 20 + x] = m[tm + y * 20 + x]
                        m[tm + y * 20 + x] = WALL
    else:
        for a, v in f.old.items():
            m[a] = v


ART = [int(x, 16) for x in re.findall(r"0x(\w\w)", re.search(
    r"net_art\[64\] = \{(.*?)\};", (ROOT / "src/game/miniboss_net.c").read_text(), re.S)[1])]
MARK, BALL, SHADOW, AIM = (num(f"NET_TILE_{k}") for k in ("MARK", "BALL", "SHADOW", "AIM"))


def shown(f, tile):
    """How many objects on screen wear one of the net's tiles, as drawn in C."""
    m = f.m
    at = [m[0xFE00 + i * 4:0xFE04 + i * 4] for i in range(40)]
    n = sum(t == tile and p & 15 == 13 and 8 < y < 160 and 0 < x < 168 for y, x, t, p in at)
    k = (tile - MARK) * 16
    f.check(not n or m[1, 0x8000 + tile * 16:0x8010 + tile * 16] == ART[k:k + 16],
            f"tile {tile} is not the net's art")
    return n


def light(rgb):
    v = [(c / 255) ** 2.2 for c in rgb]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2] + 0.05


def stands_out(f, x, y):
    """The mark's fill and its edge, off the glass, against the floor round it."""
    im = f.pb.screen.image.convert("RGB")
    sx, sy = x - f.m[CAM_X], y - f.m[CAM_Y]
    if not (8 <= sx < 152 and 8 <= sy < 120):
        return False
    px = lambda a, b: light(im.getpixel((int(a), int(b))))
    fill, edge = px(sx, sy), px(sx - 4, sy)
    floor = sorted(px(sx + a, sy + b) for a in range(-8, 8) for b in (-7, -6, 5, 6))[32]
    f.check(fill / edge > 2.5 or edge / fill > 2.5, "the mark has no dark edge")
    # On pale ice the edge carries it, elsewhere the fill.
    best = max(max(v, floor) / min(v, floor) for v in (fill, edge))
    f.contrast = min(best, getattr(f, "contrast", 99))
    f.check(best > 2, f"the mark hardly shows: {best:.1f}")
    return True


def walk(f):
    f.again()
    late = 0
    spots = f.spots(56, 64)[::3][:4]
    for spot in spots:
        f.again()
        for n in range(900):
            f.tick(spot)
            x, y = f.boss()
            if max(abs(x - spot[0]), abs(y - spot[1])) < 24:
                break
        else:
            late += 1
    f.check(late <= len(spots) // 3, f"{late} of {len(spots)} heroes were never reached")
    return f"reached {len(spots) - late}/{len(spots)}"


def warp(f):
    f.again()
    spots = f.spots(48, 64)
    if not spots:
        return "no spot"
    said, pits = [], [PIT]
    for spot in spots[:: max(1, len(spots) // 2)][:2]:
        f.again()
        tiles(f, True)
        # Unhurt it stays where it is.
        for n in range(STUCK * 3 + 60):
            f.tick((spot[0] + (n // 60 & 1) * 20, spot[1]))
            f.check(not f.m[WARP_T], "an unhurt body warped")
        began = None
        for n in range(STUCK + 120):
            f.tick((spot[0] + (n // 60 & 1) * 20, spot[1]), hurt=n % 40 == 0)
            if f.m[WARP_T]:
                began = n
                break
        if began is None:
            f.fails.append(f"stage {f.stage + 1}: walled in at {f.boss()} and hurt, hero {spot}, it never warped")
            continue
        hero = g16(f.m, PL + 9), g16(f.m, PL + 11)
        mark, was, n = (f.m[WARP_X], f.m[WARP_Y]), f.boss(), 0
        seen = 0
        while f.m[WARP_T] and n < 200:
            f.tick(hero)
            seen += shown(f, MARK) >= 3
            if n == 12:
                cx, cy = mark[0] + 8, mark[1] + 8
                got = [stands_out(f, cx + a, cy + b) for a, b in ((0, -12), (12, 0), (0, 12), (-12, 0))]
                f.check(any(got), "no mark was far enough in view to measure")
            f.check((f.m[WARP_X], f.m[WARP_Y]) == mark, "the mark moved")
            f.check(not f.m[WARP_T] or f.boss() == was, "it left before its time")
            n += 1
        f.check(seen >= WARN - 6, f"its mark was up for {seen} of {n} ticks")
        f.check(n >= WARN - 1, f"warned for {n} frames, want {WARN}")
        x, y = f.boss()
        f.check((x, y) == mark, f"landed at {(x, y)}, not on its mark {mark}")
        apart = max(abs(x - hero[0]), abs(y - hero[1]))
        f.check(NEAR <= apart <= 70, f"landed {apart} px from the hero")
        f.check(f.call.call(GRID, (x, 1), (y, 1), (14, 1), (14, 1)) & 0xFF and x >= 24 and y >= 24,
                f"landed in a wall or a doorway at {(x, y)}")
        before = f.m[f.b + 18] & 0x10
        shots = 0
        for k in range(GRACE - 6):
            f.m[PL + 15] = 60
            f.pb.tick()
            shots += any(f.m[EN + i * 28] == 1 and f.m[EN + i * 28 + 1] & 1
                         and not f.m[EN + i * 28 + 1] & 0x10 for i in range(32))
        f.check(not shots or before, "it shot on arrival")
        tiles(f, True)
        again = 0
        for k in range(REST - GRACE - 60):
            f.tick((hero[0] + (k // 60 & 1) * 20, hero[1]), hurt=k % 40 == 0)
            again += f.m[WARP_T] > 0
        f.check(not again, "it warped again too soon")
        said.append(apart)
        # The same again with a pit where it landed: it goes elsewhere or not at all.
        for pit in pits:
            f.again()
            tiles(f, True)
            tm, laid = addr("_room_tilemap"), 0
            for ty in range((mark[1] + 1) >> 3, ((mark[1] + 14) >> 3) + 1):
                for tx in range((mark[0] + 1) >> 3, ((mark[0] + 14) >> 3) + 1):
                    if tx < 20 and ty < 17:
                        f.m[tm + ty * 20 + tx] = pit
                        laid += 1
            if not laid:                      # the far part of a wide room is not on the map
                print(f"note stage {f.stage + 1}: no pit laid at {mark}", flush=True)
                continue
            f.check(not f.call.call(GRID, (mark[0], 1), (mark[1], 1), (14, 1), (14, 1)) & 0xFF,
                    f"the ground table lets a mini-boss stand in tile {pit}")
            for n in range(STUCK + 200):
                f.tick((spot[0] + (n // 60 & 1) * 20, spot[1]), hurt=n % 40 == 0)
                if f.m[WARP_T]:
                    x, y = f.m[WARP_X], f.m[WARP_Y]
                    under = {f.m[tm + ty * 20 + tx] & 0x7F for ty in ((y + 1) >> 3, (y + 14) >> 3)
                             for tx in ((x + 1) >> 3, (x + 14) >> 3) if tx < 20 and ty < 17}
                    f.check(pit not in under, f"it marked a pit at {(x, y)}")
                    f.pits = getattr(f, "pits", 0) + 1
                    break
    # The hero close by, or on the mark: no warp.
    f.again()
    tiles(f, True)
    bx, by = f.boss()
    for n in range(STUCK + 120):
        f.tick((bx + 20, by + 4), hurt=n % 40 == 0)
        f.check(not f.m[WARP_T], "a close fight made it warp")
    f.again()
    tiles(f, True)
    spot = spots[0]
    for n in range(STUCK + 200):
        f.tick((spot[0] + (n // 60 & 1) * 20, spot[1]), hurt=n % 40 == 0)
        if f.m[WARP_T]:
            mark, was = (f.m[WARP_X], f.m[WARP_Y]), f.boss()
            for _ in range(WARN * 3):         # it sleeps while the view moves off
                f.tick(mark)
            x, y = f.boss()                   # it may shuffle in its pen
            f.check(abs(x - was[0]) < 12 and abs(y - was[1]) < 12 or f.m[WARP_T],
                    "it landed on a hero who stood on the mark")
            break
    return f"warps {said} px off, {getattr(f, 'pits', 0)} round a pit, mark {getattr(f, 'contrast', 0):.1f}:1 on the floor"


def lob(f):
    f.again()
    spots = f.spots(56, 64)
    if not spots:
        return "no spot"
    # A spot where nothing else hurts: rooms have floor traps of their own.
    for spot in spots[len(spots) // 2:] + spots[:len(spots) // 2]:
        f.again()
        tiles(f, True)
        for _ in range(90):
            f.m[PL + 15] = 0
            f.tick(spot, safe=False)
            if f.m[PL + 15]:
                break
        else:
            break
    out = []
    for walker in (None, (1, 0), (0, -1)):
        f.again()
        tiles(f, True)
        hit, ringed, at, n = 0, None, list(map(float, spot)), 0
        aim, flew = 0, 0
        for n in range(CAMP + LOB + 80):
            m = f.m
            f.tick(at, safe=False)
            f.check(not m[WARP_T], "unhurt, it warped")
            if m[LOB_T]:
                aim += shown(f, AIM) >= 3
                flew += shown(f, BALL) == 1 and shown(f, SHADOW) == 1
                if ringed is None:
                    ringed = (n, m[LOB_X], m[LOB_Y])
                    m[PL + 15] = 0
                f.check((m[LOB_X], m[LOB_Y]) == ringed[1:], "the ring moved")
                if walker and n - ringed[0] >= 21:
                    x, y = at[0] + walker[0] * 0.8, at[1] + walker[1] * 0.8
                    if f.call.call(CLEAR, (int(x), 2), (int(y), 2)) & 0xFF:
                        at = [x, y]
            if ringed and n - ringed[0] < LOB - 6:
                m[PL + 15] = 0               # a bump of something else
            elif ringed and m[PL + 15]:
                hit = n - ringed[0]
                break
            if ringed and not m[LOB_T] and n - ringed[0] > LOB + 12:
                break
        if walker is None:
            f.check(ringed is not None, "a hero who camped was left alone")
            f.check(ringed is None or hit >= LOB - 2, f"a camper was hit after {hit} ticks, want {LOB}")
            f.check(aim >= LOB - 6, f"its ring was up for {aim} ticks")
            f.check(flew >= 18, f"the ball and its shadow showed for {flew} ticks")
            f.check(ringed is None or hit <= LOB + 8, f"the lob came {hit} ticks after its ring")
            out.append(f"ring at {ringed and ringed[0]}, hit {hit} later")
        elif abs(at[0] - spot[0]) + abs(at[1] - spot[1]) > 14:
            f.check(not hit, f"a hero who walked {walker} off the ring was hit")
    # Left alone: moving about, close, held.
    for what in ("moving", "close", "held"):
        f.again()
        tiles(f, True)
        bx, by = f.boss()
        for n in range(CAMP * 2 + 60):
            f.m[STATUS] = 4 if what == "held" else 0
            f.tick((bx + 22, by + 4) if what == "close" else
                   (spot[0] + (n // 40 % 3) * 16, spot[1]) if what == "moving" else spot)
            f.check(not f.m[LOB_T], f"a hero who is {what} got a lob")
        f.m[STATUS] = 0
    # The Pack open for twice as long as it takes: the clock stood still.
    f.again()
    tiles(f, True)
    for n in range(CAMP - 60):
        f.tick(spot)
    room = f.m[SCREEN]
    for want in (False, True):
        f.pb.button("start")
        for n in range(240):
            f.pb.tick()
            if (f.m[SCREEN] == room) == want:
                break
        f.check((f.m[SCREEN] == room) == want, "START did not open and close the Pack")
        if not want:
            for n in range(CAMP * 2):
                f.pb.tick()
                f.check(not f.m[LOB_T], "a lob came while the Pack was open")
    for n in range(20):
        f.tick(spot)
        f.check(not f.m[LOB_T], "the Pack's time counted as camping")
    return ", ".join(out)


KEYS = ("up", "right", "down", "left")


def fire(f):
    """Corvin's shot from one spot. The body's health is kept up, so that it lives
    to answer; on the cart of #1974 it died first."""
    f.again()
    m, out, warps, held = f.m, [], 0, 0
    spots = f.spots(52, 64)
    for spot in spots[:: max(1, len(spots) // 4)][:4]:
        f.again()
        m[PL], m[PL + 21] = 2, 2             # his class and his Featherbarb
        rings, first, was, down, at, best, still = 0, None, 0, (), -99, None, 0
        face = ()
        quiet, longest = 0, 0
        for n in range(540):
            bx, by = f.boss()
            dx, dy = bx - spot[0], by - spot[1]
            want = tuple(k for k, on in zip(KEYS, (dy * 2 < -abs(dx), dx * 2 > abs(dy),
                                                   dy * 2 > abs(dx), dx * 2 < -abs(dy))) if on)
            # Face it with a one-frame tap, at most every 16 frames (a quicker
            # change is a dash); a held pad would walk the hero off the spot.
            for k in down:
                f.pb.button_release(k)
            down = ()
            if want != face and n - at > 16:
                for k in want:
                    f.pb.button_press(k)
                down, face, at = want, want, n
            f.pb.button_press("a")
            f.tick(spot)
            if m[f.b + 14] < f.hp * 3 // 4:
                m[f.b + 14] = f.hp
            rings += m[LOB_T] > 0 and not was
            if m[LOB_T] and first is None:
                first = n
            was = m[LOB_T]
            warps += m[WARP_T] == WARN - 1
            bx, by = f.boss()
            # Out of its reach, and nothing coming: the time a camper had for free.
            if m[LOB_T] or m[WARP_T] or (abs(bx - spot[0]) < SHOT and abs(by - spot[1]) < SHOT):
                quiet = 0
            else:
                quiet += 1
                longest = max(longest, quiet)
            # The longest it was hit without coming nearer or warping.
            d = abs(bx - spot[0]) + abs(by - spot[1])
            if best is None or d < best - 6 or m[WARP_T] or d < 48:
                best, still = d, 0
            else:
                still += 1
            held = max(held, still)
        for k in down + ("a",):
            f.pb.button_release(k)
        out.append((first, rings, longest))
    rung = [a for a, _, _ in out if a is not None]
    f.check(rung, f"no hero who stood and fired got a ring: {out}")
    # Hit-stop holds the clock for a few frames a hit.
    f.check(rung and sorted(rung)[len(rung) // 2] <= FIRE * 2, f"the first ring came at {rung}")
    # Again while they stay: never long out of its reach with nothing coming.
    free = max(q for _, _, q in out)
    f.check(free <= FIRE * 2, f"out of its reach with nothing coming for {free} frames: {out}")
    f.check(held < REST + 180, f"their hits held it off for {held} frames")
    f.warps = warps
    return f"firing: rings from {rung}, {sum(n for _, n, _ in out)} in all, {warps} warps, free {free}, held {held}"


def run(stage):
    out, fails = [], []

    def probe(pb, _tiles):
        f = Fight(pb, stage)
        for part in (walk, warp, fire, lob):
            t = time.time()
            out.append(f"{part(f)} ({time.time() - t:.0f} s)")
            print(stage + 1, out[-1], file=sys.stderr, flush=True)
        fails.extend(f.fails)
    for seed in SEEDS:
        cell = mission_graph(dungeon_size(stage), seed, stage).get("warden")
        try:
            generated_room(stage, seed=seed, local_room=cell, probe=probe)
            break
        except (AssertionError, StopIteration) as e:
            last = e
    else:
        fails.append(f"stage {stage + 1}: no mini-boss room ({last})")
    return stage, out, fails


def main():
    stages = [int(a) - 1 for a in sys.argv[1:]] or list(range(9))
    bad = []
    with ProcessPoolExecutor(3) as pool:
        for stage, out, fails in pool.map(run, stages):
            print("ok  " if not fails else "FAIL", f"stage {stage + 1}: {'; '.join(out)}", flush=True)
            for f in sorted(set(fails))[:8]:
                print("    ", f, f"(x{fails.count(f)})")
            bad += fails
    assert not bad, f"{len(bad)} failures"
    print("PASS: no mini-boss is stuck for long, and no hero hides from one")


if __name__ == "__main__":
    main()
