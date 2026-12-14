#!/usr/bin/env python3
"""Boss Rush: every fight opens with the hero clear of the boss.

A rush arena opens from the rush pages, not through a door, so
run_state.entered_from stays DIR_NONE. Procgen's door-less arrival is the
room centre (72, 60), and the Colossus spawns on that same centre cell, so
every rush fight 1-9 used to start with the hero standing inside the giant
and taking its contact damage on the first frame (owner report, Dec 13).
room_apply_world_arena now moves a rush arrival to (72, 96), facing north,
where hexa_sanctum_enter already puts the hero for fight 10.

For each of the ten fights this checks, on the arena's first frames:
  - the gap between the hero's 16x16 body and the boss's frame (32x32 for
    the large bosses, 16x16 otherwise; Hexa's core for fight 10) is at least
    MIN_GAP pixels on some axis;
  - the hero faces the boss (fights 1-9);
  - standing still for HOLD frames costs no HP;
  - the hero can walk from the arrival (holding west moves them within 1.5 s;
    a trace prints whenever the first step takes longer than 4 frames).
Kills are simulated as test_boss_rush.py does.

  uv run --with pyboy python scripts/test_rush_spawn_gap.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_rush import (  # noqa: E402
    BOSS, ENT, ENT_SIZE, HEXA_CORE, HEXA_ON, IS_BOSS, N_ENT, PL, PL_HP,
    ROOM, TITLE, Emu, kill_boss, sym,
)

LARGE_BOSS = sym("_large_boss_index")
PL_X, PL_Y, PL_FACING = 9, 11, 13      # player_state_t (src/game/player.h)
E_X, E_Y = 3, 7                        # entity_t integer x / y (i16)
FACE_N = 2
MIN_GAP = 8          # pixels of floor between the hero and the boss frame
HOLD = 24
WALK = 90
PL_IFRAMES = 15
PAUSED, HITSTOP = sym("_room_paused"), sym("_g_hitstop")
STATUS = sym("_player_status_kind")            # frames standing still; the bug hit on frame one
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def i16(e, addr):
    v = e.m[addr] | (e.m[addr + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def hero(e):
    return i16(e, PL + PL_X), i16(e, PL + PL_Y)


def boss_frame(e, k):
    """(x, y, size) of the boss body, or None."""
    if k == 9:
        idx = e.m[HEXA_CORE]
        if idx >= N_ENT:
            return None
        b = ENT + idx * ENT_SIZE
        return i16(e, b + E_X), i16(e, b + E_Y), 16
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] and (e.m[b + 17 + 3] & 1) and e.m[b + 14]:
            size = 32 if e.m[LARGE_BOSS] == i else 16
            return i16(e, b + E_X), i16(e, b + E_Y), size
    return None


def gap(hx, hy, bx, by, bs):
    """Largest separation on any axis; negative means the boxes overlap."""
    return max(bx - (hx + 16), hx - (bx + bs), by - (hy + 16), hy - (by + bs))


def main():
    e = Emu()
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        check(False, "title")
        sys.exit(1)
    e.tick(20)
    e.tap("b")
    if e.until(lambda: e.scr() == BOSS, 600) < 0:
        check(False, "title B -> rush reveal")
        sys.exit(1)
    e.tick(10)
    e.tap("a")
    rows = []
    for k in range(10):
        if k < 9:
            n = e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
        else:
            n = e.until(lambda: e.scr() == ROOM and e.m[HEXA_ON] == 1, 900)
        check(n >= 0, f"fight {k + 1}: arena loaded")
        if n < 0:
            break
        # The screen and the boss-room flag flip before room_enter has
        # spawned the boss: read the arrival on the first frame it exists.
        e.until(lambda: boss_frame(e, k) is not None, 240)
        hx, hy = hero(e)
        f = boss_frame(e, k)
        check(f is not None, f"fight {k + 1}: boss body found")
        if f is None:
            for i in range(N_ENT):
                b = ENT + i * ENT_SIZE
                if e.m[b]:
                    print(f"  slot {i}: type {e.m[b]} flags {e.m[b + 1]:#x} "
                          f"xy ({i16(e, b + E_X)}, {i16(e, b + E_Y)}) hp {e.m[b + 14]} "
                          f"ai {[e.m[b + 17 + j] for j in range(8)]}")
            print(f"  screen {e.scr()} is_boss {e.m[IS_BOSS]} hero {hero(e)}")
            break
        g = gap(hx, hy, *f)
        rows.append((k + 1, hx, hy, f, g))
        check(g >= MIN_GAP,
              f"fight {k + 1}: hero ({hx}, {hy}) is {g} px clear of the boss "
              f"frame at ({f[0]}, {f[1]}) size {f[2]} (want >= {MIN_GAP})")
        if k < 9:
            check(e.m[PL + PL_FACING] == FACE_N,
                  f"fight {k + 1}: hero faces the boss (facing {e.m[PL + PL_FACING]})")
        hp0 = e.m[PL + PL_HP]
        lost = 0
        for _ in range(HOLD):
            e.tick()
            lost = max(lost, hp0 - e.m[PL + PL_HP])
        check(lost <= 0, f"fight {k + 1}: no damage while standing still "
                         f"for {HOLD} frames (lost {lost})")
        # Walk west from the arrival. Hit-stop, a boss's opening beat or a
        # status can hold the hero for a few frames, so allow up to WALK
        # frames, trace every one, and only fail if the hero never moves.
        x0 = hero(e)[0]
        trace = []
        e.pb.button_press("left")
        took = -1
        for i in range(WALK):
            e.tick()
            trace.append((hero(e)[0], e.m[PL + PL_FACING], e.m[PAUSED],
                          e.m[HITSTOP], e.m[STATUS], e.m[PL + PL_IFRAMES]))
            if hero(e)[0] < x0:
                took = i + 1
                break
        e.pb.button_release("left")
        e.tick(2)
        check(took > 0, f"fight {k + 1}: hero walks from the arrival "
                        f"(x {x0} -> {hero(e)[0]}, moved after {took} frames)")
        if took < 0 or took > 4:
            print("  walk trace (x, facing, paused, hitstop, status, iframes):")
            for i in range(0, len(trace), 8):
                print("   ", trace[i:i + 8])
        kill_boss(e)
        if k < 9:
            n = e.until(lambda: e.scr() == BOSS, 400)
            check(n >= 0, f"fight {k + 1}: kill -> intermission")
            e.tick(10)
            e.tap("a")
    print("\nfight  hero        boss (x, y, size)   gap")
    for k, hx, hy, f, g in rows:
        print(f"{k:5}  ({hx:3}, {hy:3})  ({f[0]:3}, {f[1]:3}, {f[2]:2})       {g:4}")
    e.pb.stop(save=False)
    if FAIL:
        print(f"\n{len(FAIL)} FAILED")
        sys.exit(1)
    print("\nrush spawn gap: all checks passed")


if __name__ == "__main__":
    main()
