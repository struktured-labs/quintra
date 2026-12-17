#!/usr/bin/env python3
"""Boss Rush escalation (src/game/rush_escalate.c), in real rush fights.

Pins, for the Storm Serpent (fight 2), the Sun Golem (fight 7) and The
Unnamer (fight 9):
  * rallies fire at 2/3 and 1/3 HP, ward the boss (HP floor, shot gate),
    raise warned minions, and drop the ward when the minions fall or after
    480 frames;
  * every arena closer warns for at least 60 frames before it burns, a hero
    standing in the burn is hurt and a hero standing in the safe area is not;
  * the Serpent's Fang Strike lane locks at its warning: a hero who stays in
    the lane is hit, a hero who steps off it is not;
  * the campaign (no rush) never rallies.

  uv run --with pyboy==2.7.0 python scripts/test_rush_escalation.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_vram import vram  # noqa: E402
from test_boss_rush import (  # noqa: E402
    Emu, start_rush, kill_boss, sym, ENT, ENT_SIZE, N_ENT, PL, IS_BOSS,
    ROOM, BOSS, ROOT,
)

# The state is borrowed scratch (rush_escalate.h, spawn_reach.h): bytes
# 614.. of the BFS queue, [0] ward, [7] attack timeline, [10] zone stage.
RUSH_ESC = sym("_reach_queue") + 614
WARD = RUSH_ESC + 0
ATK_T = RUSH_ESC + 7
ZONE_STAGE = RUSH_ESC + 10
ROPE, SUNWHEEL, VOID_HALO = 9, 24, 31
PL_HP_MAX, PL_HP, PL_X, PL_Y, PL_IFRAMES = 1, 2, 9, 11, 14
ENT_PROJECTILE, ENT_ENEMY = 1, 2
BGT_SPIKES, BGPAL_DOOR, BGPAL_CRACK = 31, 3, 4
SHOTS = os.environ.get("RUSH_SHOTS")
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def reach_fight(k):
    e = Emu()
    if start_rush(e) is False:
        raise RuntimeError("rush did not start")
    for i in range(k + 1):
        if e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900) < 0:
            raise RuntimeError(f"fight {i} never loaded")
        e.tick(30)
        if i == k:
            # The giant latches its max HP (ai_data[6]) on its first tick.
            _, b = giant(e)
            if e.until(lambda: e.m[b + 23] and e.m[b + 2], 900) < 0:
                raise RuntimeError(f"fight {i}: the giant never ticked")
            # Full damage (FIGHT_SOAK_OFF, fight_relief.h): Normal cuts
            # Colossus hits to a fraction, which hides whether one landed.
            e.m[sym("_colossus_soak_carry")] = 0xFF
            return e
        kill_boss(e)
        e.until(lambda: e.scr() == BOSS, 400)
        e.tick(10)
        e.tap("down")
        e.tap("a")
        e.until(lambda: e.scr() == ROOM, 300)


def giant(e):
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] == ENT_ENEMY and (e.m[b + 1] & 1) and (e.m[b + 20] & 1):
            return i, b
    raise AssertionError("no giant in the arena")


def s16(lo, hi):
    v = lo | (hi << 8)
    return v - 0x10000 if v & 0x8000 else v


def pos(e, b):
    return s16(e.m[b + 3], e.m[b + 4]), s16(e.m[b + 7], e.m[b + 8])


def put_hero(e, x, y):
    e.m[PL + PL_X], e.m[PL + PL_X + 1] = x & 0xFF, (x >> 8) & 0xFF
    e.m[PL + PL_Y], e.m[PL + PL_Y + 1] = y & 0xFF, (y >> 8) & 0xFF


def heal(e):
    e.m[PL + PL_HP] = e.m[PL + PL_HP_MAX]
    e.m[PL + PL_IFRAMES] = 0


def minions(e, kind):
    out = []
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] == ENT_ENEMY and (e.m[b + 1] & 1) and e.m[b + 17] == kind:
            out.append(i)
    return out


GOLEM_SCRATCH = sym("_reach_queue") + int(re.search(
    r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)",
    (ROOT / "src/game/spawn_reach.h").read_text()).group(1))


def calm(e, kind=None):
    """Remove enemy shots (and, given a kind, those minions) so only the
    mechanic under test can hurt the hero. In the Golem fight its two huge
    fists (golem_huge.c) are also held at rest."""
    if kind == SUNWHEEL:
        for f in range(2):
            e.m[GOLEM_SCRATCH + f * 5 + 3] = 0   # GH_FS = GH_REST
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] == ENT_PROJECTILE and not (e.m[b + 1] & 0x10):
            e.m[b] = 0
        elif kind is not None and e.m[b] == ENT_ENEMY and e.m[b + 17] == kind:
            e.m[b] = 0


def bg_cells(e):
    """{(tx, ty): (tile, attr)} for the 28x17 arena (origin 0,0)."""
    ox, oy = e.m[sym("_room_bg_origin_x")], e.m[sym("_room_bg_origin_y")]
    tiles = vram(e.pb, 0, 0x9800, 0x9C00)
    attrs = vram(e.pb, 1, 0x9800, 0x9C00)
    out = {}
    for y in range(17):
        for x in range(28):
            a = ((oy + y) & 31) * 32 + ((ox + x) & 31)
            out[(x, y)] = (tiles[a], attrs[a])
    return out


def warned(cells):
    return {k for k, (t, a) in cells.items() if a == BGPAL_DOOR and t == BGT_SPIKES}


def burning(cells):
    return {k for k, (t, a) in cells.items() if a == BGPAL_CRACK and t == BGT_SPIKES}


def shot(e, name):
    if SHOTS:
        e.pb.screen.image.save(ROOT / f"tmp/rush_esc_{name}.png")


def rally(e, slot, b, kind, frac, label, kill_minions):
    """Drop the boss under `frac` of its max and walk a rally through."""
    hmax = e.m[b + 23]
    target = hmax - hmax // 3 if frac == 1 else hmax // 3
    put_hero(e, 104, 64)
    e.m[b + 14] = target
    e.tick(2)
    check(e.m[WARD] == slot + 1, f"{label}: rally {frac} wards the boss (ward={e.m[WARD]})")
    ward_hp = e.m[b + 14]
    e.m[b + 14] = 1
    e.tick(2)
    check(e.m[b + 14] == ward_hp, f"{label}: ward holds HP at {ward_hp} (got {e.m[b + 14]})")
    x0 = pos(e, b)
    e.tick(20)
    check(pos(e, b) == x0 and not minions(e, kind),
          f"{label}: boss holds still for the roar, minions not yet up")
    shot(e, f"{label}_roar{frac}")
    e.tick(30)
    born = minions(e, kind)
    check(2 <= len(born) <= 3, f"{label}: rally {frac} raised {len(born)} minions (2..3)")
    shot(e, f"{label}_minions{frac}")
    if kill_minions:
        calm(e, kind)
        e.tick(6)
        check(e.m[WARD] == 0, f"{label}: ward drops once the minions fall")
    else:
        n = -1
        for f in range(900):
            heal(e)   # the minions and strikes keep coming meanwhile
            if e.m[WARD] == 0:
                n = f
                break
            e.tick()
        check(n >= 0, f"{label}: ward times out without the minions ({n} f)")
        calm(e, kind)
    return born


def zone_dodge(e, b, kind, label, stay_hot):
    """Wait for a floor closer; stand the hero in a warned cell or in a cell
    it never warns; report (warn frames, hurt)."""
    calm(e, kind)
    first_warn = None
    for f in range(900):
        calm(e, kind)
        heal(e)
        e.tick()
        if warned(bg_cells(e)):
            first_warn = f
            break
    check(first_warn is not None, f"{label}: closer warns")
    if first_warn is None:
        return
    # The warning creeps one row per game tick; wait until it stops growing.
    warn_frames, n, still = 0, 0, 0
    while still < 12 and warn_frames < 200:
        calm(e, kind)
        heal(e)
        e.tick()
        warn_frames += 1
        cells = bg_cells(e)
        if burning(cells):
            break
        m = len(warned(cells))
        still = still + 1 if m == n else 0
        n = m
    hot = warned(cells)
    bx, by = pos(e, b)
    floor = {k for k, (t, a) in cells.items() if t in (1, 19, 20) and a == 0}
    pool = sorted(hot if stay_hot else floor - hot,
                  key=lambda c: -((c[0] * 8 - bx - 12) ** 2 + (c[1] * 8 - by - 12) ** 2))
    tx, ty = pool[0]
    hx, hy = tx * 8 + 4 - 8, ty * 8 + 4 - 12
    shot(e, f"{label}_warn")
    hurt, burnt = False, False
    for f in range(400):
        calm(e, kind)
        put_hero(e, hx, hy)
        hp = e.m[PL + PL_HP]
        e.tick()
        if e.m[PL + PL_HP] < hp:
            hurt = True
        cells = bg_cells(e)
        if burning(cells):
            if not burnt:
                shot(e, f"{label}_burn")
            burnt = True
        elif not burnt:
            warn_frames += 1
        if burnt and not warned(cells) and not burning(cells):
            break
    check(burnt, f"{label}: closer burns")
    check(warn_frames >= 60, f"{label}: warned {warn_frames} frames before burning (>= 60)")
    return hurt


def serpent():
    e = reach_fight(1)
    slot, b = giant(e)
    check(e.m[b + 19] == 1, "fight 2 is the Storm Serpent")
    rally(e, slot, b, ROPE, 1, "serpent", kill_minions=True)
    # Fang Strike: stand still in the lane, then step off it.
    for dodge in (False, True):
        heal(e)
        put_hero(e, 40 if dodge else 160, 100)
        e.until(lambda: e.m[ATK_T] == 0, 300)
        n = e.until(lambda: 0 < e.m[ATK_T] <= 2, 600)
        check(n >= 0, f"serpent: Fang Strike starts ({n} f)")
        bx, by = pos(e, b)
        shot(e, f"serpent_lane_{int(dodge)}")
        hit, moved, still, path = False, 0, True, []
        start = pos(e, b)
        hx, hy = e.m[PL + PL_X] | (e.m[PL + PL_X + 1] << 8), e.m[PL + PL_Y]
        if dodge:
            # Step 40 px across the lane while it warns.
            cx, cy = hx + 8 - (bx + 12), hy + 12 - (by + 12)
            if abs(cx) >= abs(cy):
                hy = hy + 40 if hy < 60 else hy - 40
            else:
                hx = hx + 48 if hx < 100 else hx - 48
        for f in range(90):
            calm(e, ROPE)
            put_hero(e, hx, hy)
            hp = e.m[PL + PL_HP]
            before = pos(e, b)
            e.tick()
            after = pos(e, b)
            path.append(after)
            step = max(abs(after[0] - before[0]), abs(after[1] - before[1]))
            if f < 30 and step:
                still = False
            moved = max(moved, step)
            if e.m[PL + PL_HP] < hp:
                hit = True
            if e.m[ATK_T] == 0:
                break
        check(still, "serpent: head holds still while the lane warns")
        check(moved >= 4, f"serpent: the lunge is fast ({moved} px/frame)")
        if dodge:
            check(not hit, "serpent: a hero who steps off the lane is not hit")
        else:
            check(hit, f"serpent: a hero who stays in the lane is hit (hero {hx},{hy}, head {path[::6]})")
    rally(e, slot, b, ROPE, 2, "serpent", kill_minions=False)
    e.pb.stop(save=False)


def golem():
    e = reach_fight(6)
    slot, b = giant(e)
    check(e.m[b + 19] == 6, "fight 7 is the Sun Golem")
    before = bg_cells(e)
    rally(e, slot, b, SUNWHEEL, 1, "golem", kill_minions=True)
    hurt = zone_dodge(e, b, SUNWHEEL, "golem grid hot", stay_hot=True)
    check(hurt, "golem: a hero on a warned square is burned")
    hurt = zone_dodge(e, b, SUNWHEEL, "golem grid safe", stay_hot=False)
    check(not hurt, "golem: a hero on an unwarned square is not burned")
    e.tick(20)
    check(bg_cells(e) == before, "golem: the floor is restored after the grid")
    e.pb.stop(save=False)


def unnamer():
    e = reach_fight(8)
    slot, b = giant(e)
    check(e.m[b + 19] == 8, "fight 9 is The Unnamer")
    rally(e, slot, b, VOID_HALO, 1, "unnamer", kill_minions=True)
    for safe in (False, True):
        calm(e, VOID_HALO)
        n = -1
        for f in range(900):
            calm(e, VOID_HALO)
            heal(e)
            e.tick()
            if e.m[b + 21] == 1 and e.m[ZONE_STAGE] == 1:
                n = f
                break
        check(n >= 0, "unnamer: Unmaking warns with World Collapse")
        e.tick(18)
        pocket = e.m[b + 22] & 3
        sx, sy = (20, 188)[pocket & 1], (20, 100)[pocket >> 1]
        shot(e, f"unnamer_warn_{int(safe)}")
        if safe:
            hx, hy = sx, sy
        else:  # the quadrant diagonal from the pocket
            hx, hy = (188, 20)[pocket & 1], (100, 20)[pocket >> 1]
        hurt_at, warn_frames = None, 18
        for f in range(200):
            calm(e, VOID_HALO)
            put_hero(e, hx, hy)
            hp = e.m[PL + PL_HP]
            charging = e.m[b + 21] == 1
            e.tick()
            if burning(bg_cells(e)) == set():
                warn_frames += 1
            if e.m[PL + PL_HP] < hp and hurt_at is None:
                hurt_at = (f, charging)
            if e.m[b + 21] != 1:
                break
        if safe:
            check(hurt_at is None, f"unnamer: the pocket is safe through the burn and blast ({hurt_at})")
        else:
            check(hurt_at is not None and hurt_at[1],
                  f"unnamer: the diagonal quadrant burns before the blast ({hurt_at})")
            check(warn_frames >= 30, f"unnamer: {warn_frames} frames of warning before the first burn")
    e.tick(30)
    check(not warned(bg_cells(e)) and not burning(bg_cells(e)), "unnamer: floor clears after the blast")
    e.pb.stop(save=False)


def campaign():
    """No rush: the same HP drop never rallies or wards."""
    from test_boss_identity import enter_boss
    for stage in (1, 8):
        pb, b = enter_boss(stage, keep_open=True)
        for _ in range(120):
            pb.tick()
        hmax = pb.memory[b + 23]
        pb.memory[b + 14] = hmax - hmax // 3
        seen = 0
        for _ in range(120):
            pb.tick()
            seen |= pb.memory[WARD]
        check(hmax and not seen, f"campaign stage {stage}: no rally outside a rush")
        pb.stop(save=False)


def main():
    which = sys.argv[1:] or ["serpent", "golem", "unnamer", "campaign"]
    for name in which:
        print(f"[rush-escalation] {name}", flush=True)
        globals()[name]()
    if FAIL:
        print(f"[rush-escalation] FAIL ({len(FAIL)})")
        sys.exit(1)
    print("[rush-escalation] PASS")


if __name__ == "__main__":
    main()
