#!/usr/bin/env python3
"""ROM contract: the Hero Clones power-up (#1743).

Collected from a real Capsule, 3 to 5 see-through copies of the hero hunt the
room's monsters for 20 to 30 seconds. Checks:

  1. every count from 3 to 5 turns up, for every hero, and the duration is
     20..30 s on Normal and Easy;
  2. a clone holds no entity slot, is drawn on every other build only, in the
     low-priority tier, and is a pale ghost of the hero: his own palette, his
     own art without its dark outline, for all five and Solmar, in the pixels
     on the screen (#1826), and again after the pack screen reloads the art;
  3. clones hurt monsters while the hero does nothing, and every shot carries
     the power-up copy flags the boss guard, wards and armour test;
  4. a nearly full entity table gets no clone shots, so spawns keep their slots;
  5. at most 10 OBJs on a line in a crowd with five clones;
  6. they poof out when the time is up and leave no sprite behind;
  7. walking out of the room ends them;
  8. against a Colossus in Boss Rush, with the hero idle, they land no more
     than the two copy hits a volley allows;
  9. a second long power-up on Easy adds time (the cap used to wrap a byte);
 10. they spread out: five stay apart with one monster, eight or none, and
     each keeps firing and hitting (#1826).

  uv run --with pyboy python scripts/test_hero_clones.py
"""
import collections
import itertools
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
import test_powerup_phase2 as p2  # noqa: E402
from quintra_topology import dungeon_maze_neighbor, dungeon_size, STAGE_START  # noqa: E402
from test_powerup_phase2 import addr  # noqa: E402

CLONES, WINGMATES = 9, 8
ENT_PROJECTILE, ENT_ENEMY, ENT_PICKUP, ENT_FX = 1, 2, 3, 4
COPY_FLAGS = 0x80 | 0x01                   # PROJ_FLAG_PU_COPY | CONVERGENCE
PL, EN, SCR, RS = map(addr, ("_player", "_entities", "_loop_current_screen", "_run_state"))
PU_ID, PU_TICKS = addr("_powerup_id"), addr("_powerup_ticks")
N, CX, CY = map(addr, ("_hero_clones_n", "_hero_clones_x", "_hero_clones_y"))
OAM, HIGH = addr("_shadow_OAM"), addr("_entity_oam_high")
ANIM = addr("_entity_anim_counter")
PAL1 = addr("_palette_obj_shadow") + 8
ROOM_SCR = 5
FAIL = []
# Monsters, most overlap %, fewest shots and hits a second: five clones, means
# over STARTS rooms. One room swings by 10 points of overlap with the clock.
# Measured (24 starts): overlap 11, 42, 22, 29%; shots -, 6.8, 6.9, 4.5; hits
# -, 4.9, 5.8, 3.6. Before #1826: 58, 90, 78, 65%; -, 4.5, 5.0, 4.3; -, 3.8,
# 4.3, 3.7. The limits are three to four standard errors off.
STARTS = 8
SPREAD = ((0, 25, 0, 0), (1, 62, 5.6, 3.3), (4, 40, 5.9, 5.0), (8, 48, 3.7, 2.9))


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def ent(i):
    return EN + i * 28


def active(m, i, kind=None):
    return bool(m[ent(i) + 1] & 1) and (kind is None or m[ent(i)] == kind)


def used(m):
    return sum(active(m, i) for i in range(32))


def body(m, slot, x, y, eid=3, hp=60):
    """A plain body at (x, y); eid 3 walks."""
    e = ent(slot)
    for k in range(28):
        m[e + k] = 0
    m[e + 3], m[e + 7] = x, y
    m[e + 12], m[e + 13], m[e + 14] = 64, 0, hp
    m[e + 17], m[e + 25] = eid, 0x77
    m[e + 1] = 0x07
    m[e] = ENT_ENEMY


def take(pb, pu, slot=31):
    """Collect a real Capsule of power-up pu, planted on the hero."""
    m = pb.memory
    e = ent(slot)
    for k in range(28):
        m[e + k] = 0
    m[e + 3], m[e + 7] = m[PL + 9] + 4, m[PL + 11] + 8
    m[e + 16], m[e + 17], m[e + 18], m[e + 25] = 255, 27, pu, 0x88
    m[e + 1] = 3
    m[e] = ENT_PICKUP
    for _ in range(12):
        pb.tick()
        if m[PU_ID] == pu and not active(m, slot, ENT_PICKUP):
            return True
    return False


def boot(cls=0):
    return p2.boot_class(cls, SCR, PL)


def seconds(beats):
    return beats * 8 / 60


def line_max(m):
    """OBJs on the fullest line, from hardware OAM: what the screen shows.
    Shadow OAM can be mid-build when a frame ends."""
    ys = [m[0xFE00 + c * 4] for c in range(40) if m[0xFE00 + c * 4 + 1]]
    return max(sum(1 for y in ys if y <= ln + 16 < y + 8) for ln in range(136))


def ghost_tiles(cls):
    """hero_clones_art.c: the two class slots of the idle and stride bands
    that no view of the active hero uses."""
    return {band + ((cls + 3 + b) % 5) * 4 + k
            for band in (0, 82, 160) for b in (0, 1) for k in range(4)}


def clone_cells(m, base=OAM):
    """The clones' cells: ghost tiles of the active hero, VRAM bank 0."""
    ghosts = ghost_tiles(m[PL])
    out = []
    for c in range(4, 40):
        y, x, tile, prop = (m[base + c * 4 + k] for k in range(4))
        if y and tile in ghosts and not prop & 0x08:
            out.append((c, tile, prop & 7, x, y, prop))
    return out


def on_glass(pb, cells):
    """Every clone pixel on the screen against the hero's palette: (seen as
    the pale body or accent, seen as the dark outline colour, others). cells:
    the clones in hardware OAM before the frame, which is what it drew."""
    m = pb.memory
    pal = [m[PAL1 + k * 2] | m[PAL1 + k * 2 + 1] << 8 for k in range(4)]
    rgb = [tuple(((c >> s) & 31) * 255 // 31 for s in (0, 5, 10)) for c in pal]
    img = pb.screen.image.convert("RGB")
    pale = dark = other = 0
    for _, tile, _, x, y, prop in cells:
        for row in range(8):
            lo, hi = m[0, 0x8000 + tile * 16 + row * 2], m[0, 0x8000 + tile * 16 + row * 2 + 1]
            for col in range(8):
                bit = col if prop & 0x20 else 7 - col
                v = (lo >> bit & 1) | (hi >> bit & 1) << 1
                px, py = x - 8 + col, y - 16 + row
                if not v or not (0 <= px < 160 and 0 <= py < 136):
                    continue
                got = img.getpixel((px, py))
                near = [max(abs(a - b) for a, b in zip(got, c)) < 10 for c in rgb]
                if v == 2:
                    dark += 1
                elif near[v]:
                    pale += 1
                else:
                    other += 1
    return pale, dark, other


def counts_and_look():
    for cls in range(5):
        pb = boot(cls)
        m = pb.memory
        p2.clear_entities(pb, EN)
        seen, held, cells, pals, odd = set(), 0, 0, set(), 0
        for r in range(14):
            m[N] = m[PU_ID] = m[PU_TICKS] = 0
            for _ in range(r % 5 + 1):
                pb.tick()
            assert take(pb, CLONES), "the Capsule was not taken"
            seen.add(m[N])
            if r == 0:
                check(20 <= seconds(m[PU_TICKS]) <= 30,
                      f"hero {cls}: {seconds(m[PU_TICKS]):.0f} s on Normal")
        # Alone in the room: every clone is drawn on every other build.
        p2.clear_entities(pb, EN)
        by_build = {}
        for _ in range(40):
            pb.tick()
            got = clone_cells(m)
            cells = max(cells, len(got))
            pals |= {c[2] for c in got}
            held = max(held, sum(active(m, i) and m[ent(i)] not in (ENT_PROJECTILE, ENT_FX)
                                 for i in range(32)))
            by_build.setdefault(m[ANIM] & 1, []).append(len(got))
        n = m[N]
        check(seen == {3, 4, 5}, f"hero {cls}: 3, 4 and 5 clones all turn up (saw {sorted(seen)})")
        check(held == 0, f"hero {cls}: clones hold no entity slot")
        check(0 < cells <= 4 * ((n + 1) // 2) and all(any(v) for v in by_build.values()),
              f"hero {cls}: half of {n} clones a build (most {cells} cells)")
        check(pals == {1}, f"hero {cls}: the hero's own palette (saw {sorted(pals)})")
        look(pb, f"hero {cls}")
        # The pack screen loads every hero's art over the ghosts' tiles.
        check(pack_trip(pb), f"hero {cls}: the pack opens and closes")
        look(pb, f"hero {cls} after the pack")
        pb.stop(save=False)


def pack_trip(pb):
    m = pb.memory
    ok = True
    for want in (False, True):
        pb.button("start")
        for _ in range(200):
            pb.tick()
            if (m[SCR] == ROOM_SCR) == want:
                break
        ok &= (m[SCR] == ROOM_SCR) == want
        for _ in range(60):
            pb.tick()
    return ok


def gear_and_solmar():
    """Six beaten bosses: the last gear tier's colours and tops. Solmar: his
    own art and palette over Wolfkin's slot. The pack trip loads either."""
    for who, cls, at, value in (("Sauran, gear 3", 1, RS + 11, 6),
                                ("Picsean, gear 3", 3, RS + 11, 6),
                                ("Solmar", 0, PL + 52, 0x83)):
        pb = boot(cls)
        m = pb.memory
        plain = [m[PAL1 + k] for k in range(8)]
        p2.clear_entities(pb, EN)
        m[at] = value
        assert take(pb, CLONES)
        check(pack_trip(pb) and [m[PAL1 + k] for k in range(8)] != plain,
              f"{who}: other colours than the plain hero's")
        look(pb, who)
        pb.stop(save=False)


def look(pb, who):
    m = pb.memory
    p2.clear_entities(pb, EN)
    pale = dark = other = 0
    for _ in range(60):
        m[PU_TICKS] = 100
        m[PL + 2] = m[PL + 1]
        cells = clone_cells(m, 0xFE00)
        pb.tick()
        a, b, c = on_glass(pb, cells)
        pale, dark, other = pale + a, dark + b, other + c
    # A clone behind the hero, or a frame caught between two builds.
    check(pale > 2000 and dark == 0 and other * 10 < pale,
          f"{who}: a pale ghost in his own colours ({pale} px, {dark} dark, {other} off)")


def open_spots(m, n):
    """n places in view with plain floor all round, far apart and off the hero."""
    w = m[addr("_room_world_width")] // 8
    tm = addr("_room_tilemap")
    count = collections.Counter(m[tm + y * w + x] for x in range(1, 18) for y in range(1, 15))
    floor = {t for t, _ in count.most_common(2)}
    ok = [(x * 8, y * 8) for x in range(2, 17) for y in range(2, 14)
          if all(m[tm + (y + j) * w + x + i] in floor
                 for i in range(-1, 3) for j in range(-1, 3))]
    got = [(m[PL + 9], m[PL + 11])]
    while len(got) <= n:
        got.append(max(ok, key=lambda p: min(
            max(abs(p[0] - q[0]), abs(p[1] - q[1])) for q in got)))
    return got[1:]


def spread_run(mon, start):
    """12 s in one room, the hero still, five clones, tanky bodies: overlap %
    (some two clones within 12 px), shots and hits a second."""
    pb = p2.boot_class(3, SCR, PL, wait=start * 13)
    m = pb.memory
    p2.clear_entities(pb, EN)
    for _ in range(120):
        m[N] = m[PU_ID] = m[PU_TICKS] = 0
        pb.tick()
        assert take(pb, CLONES)
        if m[N] == 5:
            break
    assert m[N] == 5
    p2.clear_entities(pb, EN)
    spots = open_spots(m, mon)
    for s in range(mon):
        body(m, s, *spots[s], hp=250)
    hp, live, shots, hits, piled = [250] * mon, set(), 0, 0, 0
    for f in range(720):
        m[PL + 2] = m[PL + 1]
        m[PU_TICKS] = max(m[PU_TICKS], 60)
        pb.tick()
        if f >= 60:
            piled += min(max(abs(m[CX + a] - m[CX + b]), abs(m[CY + a] - m[CY + b]))
                         for a, b in itertools.combinations(range(5), 2)) < 12
        now = {i for i in range(32)
               if active(m, i, ENT_PROJECTILE) and m[ent(i) + 20] & 0x80}
        shots += len(now - live)
        live = now
        for s in range(mon):
            v = m[ent(s) + 14]
            hits += v < hp[s]
            hp[s] = v
            if v < 60:
                body(m, s, *spots[s], hp=250)
                hp[s] = 250
    pb.stop(save=False)
    return piled / 6.6, shots / 12, hits / 12


def spread_and_fire():
    for mon, apart, shots_min, hits_min in SPREAD:
        piled, shots, hits = zip(*(spread_run(mon, k) for k in range(STARTS)))
        mean = statistics.mean
        check(mean(piled) <= apart,
              f"{mon} monsters: two clones overlap {mean(piled):.0f}% of the time over "
              f"{STARTS} rooms (at most {apart}; {' '.join(f'{v:.0f}' for v in piled)})")
        if mon:
            check(mean(shots) >= shots_min and mean(hits) >= hits_min,
                  f"{mon} monsters: {mean(shots):.1f} shots and {mean(hits):.1f} hits a second "
                  f"(at least {shots_min} and {hits_min}; hits {' '.join(f'{v:.1f}' for v in hits)})")


def hunt_and_expire():
    pb = boot(1)
    m = pb.memory
    p2.clear_entities(pb, EN)
    spots = [(40, 32), (112, 40), (120, 96)]
    for s, (x, y) in enumerate(spots):
        body(m, s, x, y)
    assert take(pb, CLONES)
    hp0 = sum(m[ent(s) + 14] for s in range(3))
    flags, shots, worst, frames = set(), 0, 0, 0
    while m[PU_ID] == CLONES and frames < 2400:
        pb.tick()
        frames += 1
        m[PL + 2] = m[PL + 1]                          # keep the hero up
        for i in range(32):
            if active(m, i, ENT_PROJECTILE) and m[ent(i) + 1] & 0x10:
                shots += 1
                flags.add(m[ent(i) + 20] & COPY_FLAGS)
        worst = max(worst, line_max(m))
    hp1 = sum(m[ent(s) + 14] for s in range(3) if active(m, s, ENT_ENEMY))
    check(hp1 < hp0, f"clones hurt monsters by themselves ({hp0} -> {hp1} HP)")
    check(shots and flags == {COPY_FLAGS}, f"every clone shot is a power-up copy ({shots}, {flags})")
    check(1200 <= frames <= 1900, f"they last {frames / 60:.0f} s of play")
    check(m[N] == 0, "none left when the time is up")
    for _ in range(30):
        pb.tick()
    check(not clone_cells(m), "no clone sprite is left behind")
    pb.stop(save=False)


def crowd():
    pb = boot(1)
    m = pb.memory
    p2.clear_entities(pb, EN)
    # 24 bodies: 8 slots free, under the shot floor.
    for s in range(24):
        body(m, s, 16 + (s % 8) * 16, 40 + (s // 8) * 4, hp=250)
    assert take(pb, CLONES)
    check(m[N] == 3, f"a crowded room gets three clones ({m[N]})")
    shots = worst = 0
    for _ in range(300):
        m[PL + 2] = m[PL + 1]
        pb.tick()
        shots += sum(active(m, i, ENT_PROJECTILE) and m[ent(i) + 20] & 0x80 != 0
                     for i in range(32))
        worst = max(worst, line_max(m))
    check(shots == 0, f"a busy table: no clone shot takes a slot ({shots})")
    check(worst <= 10, f"a busy table: at most 10 OBJs on a line ({worst})")
    pb.stop(save=False)


def leave_room():
    pb = boot(0)
    m = pb.memory
    p2.clear_entities(pb, EN)
    for _ in range(200):
        pb.tick()
    seed = sum(m[RS + 2 + i] << (i * 8) for i in range(4))
    cell, size = m[RS + 1] - STAGE_START[0], dungeon_size(0)
    way = next(d for d in range(4)
               if dungeon_maze_neighbor(cell, size, d, seed, 0) is not None)
    p2.clear_entities(pb, EN)
    m[addr("_room_combat_sealed")] = 0
    assert take(pb, CLONES)
    n = m[N]
    w, h = m[addr("_room_world_width")], m[addr("_room_world_height")]
    x, y = {0: (72, 0), 1: (w - 16, 60), 2: (72, h - 16), 3: (0, 60)}[way]
    tm = addr("_room_tilemap")
    if way in (0, 3):
        for tx, ty in {0: ((9, 0), (10, 0)), 3: ((0, 8), (0, 9))}[way]:
            m[tm + ty * 20 + tx] = 3
    room = m[RS + 1]
    m[PL + 9], m[PL + 10], m[PL + 11], m[PL + 12] = x, 0, y, 0
    pb.button_press(("up", "right", "down", "left")[way])
    left = False
    for _ in range(400):
        pb.tick()
        if m[RS + 1] != room:
            left = True
            break
    pb.button_release(("up", "right", "down", "left")[way])
    # The old room's last picture stays up while the next one is generated:
    # look from the first build on.
    stray, build = 0, m[ANIM]
    for _ in range(300):
        pb.tick()
        if m[ANIM] != build:
            stray = max(stray, len(clone_cells(m)))
    assert m[ANIM] != build, "the next room never drew"
    check(left and n >= 3, f"the hero walked out with {n} clones up")
    check(m[N] == 0 and m[PU_ID] == 0, "leaving the room ends them")
    check(stray == 0, f"none is drawn in the next room ({stray} cells)")
    pb.stop(save=False)


def colossus():
    e = tb.Emu()
    assert tb.start_rush(e) is not False
    e.until(lambda: e.scr() == tb.ROOM and e.m[tb.IS_BOSS] == 1, 900)
    e.tick(60)
    m = e.m
    big = next(i for i in range(32) if active(m, i, ENT_ENEMY) and m[ent(i) + 20] & 1)
    hp0 = m[ent(big) + 14]
    assert take(e.pb, CLONES), "no Capsule taken in the arena"
    low, fired = hp0, 0
    check(seconds(m[PU_TICKS]) <= 12, f"boss rooms clip it ({seconds(m[PU_TICKS]):.0f} s)")
    for _ in range(600):
        m[PL + 2] = m[PL + 1]
        m[PL + 15] = 30                                # i-frames: stay in the fight
        e.tick()
        fired += any(active(m, i, ENT_PROJECTILE) and m[ent(i) + 20] & 0x80 for i in range(32))
        if active(m, big, ENT_ENEMY):
            low = min(low, m[ent(big) + 14])
    check(fired > 0, "clones shoot in the arena")
    check(hp0 - low <= 8, f"an idle hero's clones land at most two capped hits ({hp0} -> {low} HP)")
    e.pb.stop(save=False)


def easy_refresh():
    pb = boot(0)
    m = pb.memory
    m[RS + 26] = 1
    for pu, name in ((WINGMATES, "Wingmates"), (CLONES, "Clones")):
        p2.clear_entities(pb, EN)
        m[PU_ID] = 0
        assert take(pb, pu)
        one = m[PU_TICKS]
        if pu == CLONES:
            check(20 <= seconds(one) <= 30, f"Clones last {seconds(one):.0f} s on Easy")
        assert take(pb, pu)
        for _ in range(4):
            pb.tick()
        check(m[PU_TICKS] > one, f"{name} twice on Easy adds time ({one} -> {m[PU_TICKS]} beats)")
    pb.stop(save=False)


def main():
    counts_and_look()
    gear_and_solmar()
    spread_and_fire()
    hunt_and_expire()
    crowd()
    leave_room()
    colossus()
    easy_refresh()
    if FAIL:
        print(f"\n{len(FAIL)} FAILED: " + " | ".join(FAIL)[:600])
        sys.exit(1)
    print("\nhero clones: all checks passed")


if __name__ == "__main__":
    main()
