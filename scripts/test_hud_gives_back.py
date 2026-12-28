#!/usr/bin/env python3
"""A boss gives the HUD its colours back with his arena (#1972).

A big body borrows the HUD's palettes 5 and 6 (hud_lent.c). Only a full room
rebuild gave them back, so after a boss the magic digits stayed steel, and the
notices and the Will lane in their boss-room look, through the Riftwild and
into the next dungeon.

All ten bosses, killed for real. Then every way out: the walk through the door
(to the Riftwild gate), one more room, the Pack there, and CONTINUE on that
room's save. In each room without a boss body the HUD has its own two palettes
and its own cells again. In the arena the wreck keeps them; the Pack opened
over it (from a copy, as it is a full rebuild that hid the bug) may give them
back, but never half. The Unnamer and Hexa Dragmar end the run: they are
checked in their arenas only. Without the fix seven of nine fail.
"""
from __future__ import annotations

import io
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_hexa_dragmar as hexa  # noqa: E402
import test_kiln_king as kiln  # noqa: E402
from pyboy import PyBoy  # noqa: E402
from test_boss_identity import EN, PL, ROM, RS, SCREEN, addr, enter_boss, put16  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402
from quintra_sram import SUSPEND_BANK, sram_bank, sram_battery, suspend_complete  # noqa: E402

NAMES = ("Harkstone", "Briar Crown", "Kiln King", "Rimeweaver", "Bogheart", "Duskharrow",
         "Sun Golem", "Blood Hydra", "The Unnamer", "Hexa Dragmar")
ROOM_SCREEN, PACK, VICTORY = 5, 9, 12
LENT, SHADOW = addr("_hud_lent"), addr("_palette_bg_shadow")
SERIAL, VEIL = addr("_magic_room_serial"), addr("_palette_veil")
TM = addr("_room_tilemap")
NOTICE = addr("_hud_notice_ticks")
DOOR = 3


def alive(m):
    m[PL + 15] = 60
    m[PL + 2] = m[PL + 1]


def run(pb, n, until=None):
    for _ in range(n):
        alive(pb.memory)
        pb.tick()
        if until and until():
            return True
    return False


def colours(m, slot):
    a = SHADOW + slot * 8
    return [m[a + k] | m[a + k + 1] << 8 for k in range(0, 8, 2)]


def window(m, bank, col):
    return m[bank, (0x9C00 if m[0xFF40] & 0x40 else 0x9800) + col]


def faults(pb):
    """What of the HUD still has its boss-room look."""
    m, out = pb.memory, []
    if m[LENT]:
        out.append(f"hud_lent {m[LENT]}")
    if colours(m, 6)[:2] != [0, 10 | 14 << 5 | 20 << 10]:
        out.append(f"palette 6 {colours(m, 6)}")
    if colours(m, 5)[0]:
        out.append(f"palette 5 {colours(m, 5)}")
    if window(m, 1, 8) & 7 != 6 or not 9 <= window(m, 0, 8) <= 18:
        out.append(f"magic digit: tile {window(m, 0, 8)}, palette {window(m, 1, 8) & 7}")
    if not m[NOTICE] and any(window(m, 1, c) & 7 == 7 for c in range(12, 16)):
        out.append("Will lane on palette 7")
    return out


def pack(pb):
    m = pb.memory
    for _ in range(8):
        pb.button("start")
        if run(pb, 60, lambda: m[SCREEN] == PACK):
            break
    assert m[SCREEN] == PACK, f"START did not open the Pack (screen {m[SCREEN]})"
    run(pb, 20)
    for _ in range(10):
        pb.button("b")
        if run(pb, 40, lambda: m[SCREEN] == ROOM_SCREEN):
            break
    assert m[SCREEN] == ROOM_SCREEN, "the Pack did not close"
    run(pb, 90)


def walk_out(pb):
    """Through any open door, on foot: a new room, or False."""
    m = pb.memory
    w, h = m[addr("_room_world_width")] // 8, m[addr("_room_world_height")] // 8
    before = m[SERIAL]
    for key, x, y in (("up", w // 2 * 8 - 8, 4), ("right", w * 8 - 18, 60),
                      ("down", w // 2 * 8 - 8, h * 8 - 18), ("left", 2, 60)):
        for nudge in (0, 8, -8, 16, -16):
            across = key in ("up", "down")
            put16(pb, PL + 9, x + nudge * across)
            put16(pb, PL + 11, y + nudge * (not across))
            pb.button_press(key)
            done = run(pb, 50, lambda: m[SERIAL] != before)
            pb.button_release(key)
            if done:
                run(pb, 400, lambda: m[SCREEN] == ROOM_SCREEN and not m[VEIL])
                run(pb, 90)
                return True
    return False


def battery(pb):
    run(pb, 400, lambda: suspend_complete(sram_bank(pb, SUSPEND_BANK)))
    return sram_battery(pb)


def resume(save):
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(save))
    m = pb.memory
    for _ in range(900):
        pb.tick()
        if m[SCREEN] == 1:
            break
    pb.tick(20)
    pb.button("a", 4)
    for _ in range(900):
        pb.tick()
        if m[SCREEN] == ROOM_SCREEN and not m[VEIL]:
            break
    assert m[SCREEN] == ROOM_SCREEN, "CONTINUE did not reach the room"
    run(pb, 90)
    return pb


def boss(stage):
    try:
        return one_boss(stage)
    except AssertionError as e:
        return NAMES[stage], None, [], [str(e)]


def one_boss(stage):
    bad, seen = [], []

    def look(where):
        seen.append(where)
        bad.extend(f"{where}: {f}" for f in faults(pb))

    if stage == 9:
        pb = hexa.qualified_sanctum()
        core = EN + pb.memory[addr("_hexa_core_entity")] * 28
    else:
        pb, core = enter_boss(stage, keep_open=True)
        if stage == 2:
            kiln.fuse(pb, core, (16, 112))
    m = pb.memory
    run(pb, 200)
    lent = m[LENT]
    slot = (core - EN) // 28
    m[core + 14] = 1
    Caller(pb).call(addr("_combat_defeat_enemy"), (slot, 1), ((slot + 1) % 32, 1), (0, 1))
    if stage == 9:                       # her fall ends the run: no way out
        pb.stop(save=False)
        return NAMES[stage], lent, seen, bad
    if stage == 8:                       # the ninth: on to VICTORY, no room after
        won = run(pb, 900, lambda: m[SCREEN] == VICTORY)
        pb.stop(save=False)
        return NAMES[stage], lent, seen, bad + ([] if won else [f"no VICTORY (screen {m[SCREEN]})"])
    run(pb, 300)
    wreck = m[LENT]
    if lent and not wreck:
        bad.append("arena: the wreck lost its colours")
    # The Pack in the arena is a full rebuild: it gave the colours back even
    # before #1972, and hid the bug from the walk out. Look, then go back.
    fallen = io.BytesIO()
    pb.save_state(fallen)
    pack(pb)
    # The Pack's rebuild draws the wreck on other palettes: the HUD may take
    # its own back here, or keep them lent, but never half of each.
    if not m[LENT]:
        bad.extend(f"arena after the Pack: {f}" for f in faults(pb))
    fallen.seek(0)
    pb.load_state(fallen)
    if not walk_out(pb):
        return NAMES[stage], lent, seen, bad + ["no way out of the arena"]
    look("Riftwild" if m[RS + 17] else "next room")
    save = battery(pb)
    if walk_out(pb):
        look("the room after")
    pack(pb)
    look("after the Pack")
    pb.stop(save=False)
    pb = resume(save)
    m = pb.memory
    look("CONTINUE")
    pb.stop(save=False)
    return NAMES[stage], lent, seen, bad


def main():
    stages = [int(a) for a in sys.argv[1:]] or list(range(10))
    fails = 0
    with ProcessPoolExecutor(3) as pool:
        for name, lent, seen, bad in pool.map(boss, stages):
            fails += bool(bad)
            print(f"{'FAIL' if bad else 'ok  '} {name}: lent {lent} in the arena; "
                  f"looked at {', '.join(seen) or 'nothing: the run ends here'}", flush=True)
            for b in bad:
                print("      ", b)
    if fails:
        sys.exit(f"[hud-gives-back] FAIL {fails} of {len(stages)} bosses")
    print("[hud-gives-back] PASS the HUD has its colours back in every room after a boss")


if __name__ == "__main__":
    main()
