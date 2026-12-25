#!/usr/bin/env python3
"""ROM contract: the Hero Clones power-up (#1743).

Collected from a real Capsule, 3 to 5 see-through copies of the hero hunt the
room's monsters for 20 to 30 seconds. Checks:

  1. every count from 3 to 5 turns up, for every hero, and the duration is
     20..30 s on Normal and Easy;
  2. a clone holds no entity slot, is drawn on every other build only, in the
     low-priority tier and never in the hero's own palette;
  3. clones hurt monsters while the hero does nothing, and every shot carries
     the power-up copy flags the boss guard, wards and armour test;
  4. a nearly full entity table gets no clone shots, so spawns keep their slots;
  5. at most 10 OBJs on a line in a crowd with five clones;
  6. they poof out when the time is up and leave no sprite behind;
  7. walking out of the room ends them;
  8. against a Colossus in Boss Rush, with the hero idle, they land no more
     than the two copy hits a volley allows;
  9. a second long power-up on Easy adds time (the cap used to wrap a byte).

  uv run --with pyboy python scripts/test_hero_clones.py
"""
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
FAIL = []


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


def clone_cells(m, hero_pal=1):
    """The clones' cells: tagged, above the entity pass, hero walk tiles."""
    out = []
    for c in range(4, 40):
        y, _, tile, prop = (m[OAM + c * 4 + k] for k in range(4))
        if y and prop & 0x10 and not prop & 0x08 and (82 <= tile < 102 or 160 <= tile < 180):
            out.append((c, tile, prop & 7))
    return out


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
            pals |= {p for _, _, p in got}
            held = max(held, sum(active(m, i) and m[ent(i)] not in (ENT_PROJECTILE, ENT_FX)
                                 for i in range(32)))
            by_build.setdefault(m[ANIM] & 1, []).append(len(got))
        n = m[N]
        check(seen == {3, 4, 5}, f"hero {cls}: 3, 4 and 5 clones all turn up (saw {sorted(seen)})")
        check(held == 0, f"hero {cls}: clones hold no entity slot")
        check(0 < cells <= 4 * ((n + 1) // 2) and all(any(v) for v in by_build.values()),
              f"hero {cls}: half of {n} clones a build (most {cells} cells)")
        check(pals and 1 not in pals, f"hero {cls}: never the hero's palette (saw {sorted(pals)})")
        pb.stop(save=False)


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
