#!/usr/bin/env python3
"""CONTINUE gives back the room the hero walked into (#1819).

The hero crosses a real door, the cartridge saves, the power goes off, and a
second machine continues from the battery. Both builds are caught at the same
point, as sram_save_run() begins: the room is built and nothing has moved. The
terrain, every enemy and pickup with its place and health, the encounter and
the return surprise must be equal. In all nine stages:

- first visits, with nothing done yet and with the Sigil held (CONTINUE used
  to start the Reaper hunt there, or empty a hard room);
- return legs: the hunt comes back as the hunt, and a smaller surprise as
  that surprise (CONTINUE used to drop it);
- the deep court (cell 15), where a first visit starts the hunt;
- rooms with a bombable wall, which stood only after a CONTINUE.

Quitting again and again changes nothing: five CONTINUEs in a row build the
same room, and a cleared room stays empty through all of them. A save from
before the record (its bits zero) still loads.

    uv run --with pyboy --with pillow python scripts/test_continue_same_room.py
"""
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402

from quintra_sram import SUSPEND_BANK, sram_battery, sram_bank, suspend_complete  # noqa: E402
from quintra_topology import STAGE_START  # noqa: E402
from test_stage_archetypes import (  # noqa: E402
    EN, NOI, PL, ROM, RS, TM, addr, archetype_sample_cell, generated_room,
)

SCREEN, VEIL = addr("_loop_current_screen"), addr("_palette_veil")
KIND, ECHO = addr("_room_encounter_kind"), addr("_room_return_echo_kind")
ROSTER = addr("_room_roster_kind")
RS_SIGILS, RS_PUZZLES, RS_VISITED, RS_CHART = 23, 27, 53, 93
RS_SIZE, PL_SIZE = 122, 53
CHART, CLEARED = 0x01, 0x80
TRIAL, HUNT_KIND = 0x01, 5
SEEDS = (0xCAFE1234, 0x51A70031, 0x0BADF00D, 0x7A11E5ED)
FAILS = []


def far(name):
    v = int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)[1], 16)
    return v >> 16, v & 0xFFFF


def built(pb):
    """The finished room, before its first tick."""
    m = pb.memory
    bodies = []
    for i in range(32):
        e = EN + i * 28
        if m[e] in (2, 3) and m[e + 1] & 1:
            # type, place, health, body, damage and the first AI bytes: what
            # it is, where it stands, and how strong it is.
            bodies.append((m[e], bytes(m[e + 2 + k] for k in range(8)).hex(),
                           m[e + 13], m[e + 14], m[e + 17], m[e + 25], m[e + 26]))
    return {"tiles": bytes(m[TM + i] & 0x7F for i in range(340)),
            "bodies": sorted(bodies), "encounter": m[KIND], "surprise": m[ECHO],
            "roster": m[ROSTER], "room": m[RS + 1]}


def watch(pb):
    """Note the room at every save the game makes."""
    seen = []
    pb.hook_register(*far("_sram_save_run"), lambda _c: seen.append(built(pb)), None)
    return seen


def saved(pb, seen):
    """Let the entry save land; return (room, battery)."""
    for _ in range(400):
        pb.memory[PL + 15] = 60
        if seen and suspend_complete(sram_bank(pb, SUSPEND_BANK)):
            pb.tick(3)
            return seen[-1], sram_battery(pb)
        pb.tick()
    raise AssertionError("the room was entered and never saved")


def resume(battery):
    """Power on and press CONTINUE."""
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(battery))
    seen = watch(pb)
    for _ in range(900):
        pb.tick()
        if pb.memory[SCREEN] == 1:
            break
    pb.tick(20)
    pb.button("a", 4)
    for _ in range(900):
        pb.tick()
        if seen and pb.memory[SCREEN] == 5 and pb.memory[VEIL] == 0:
            room, again = saved(pb, seen)
            return pb, room, again
    raise AssertionError(f"CONTINUE did not reach the room (screen {pb.memory[SCREEN]})")


def differ(a, b):
    out = []
    for k in a:
        if a[k] == b[k]:
            continue
        if k == "tiles":
            out.append(f"{sum(x != y for x, y in zip(a[k], b[k]))} tiles")
        elif k == "bodies":
            out.append(f"{len(a[k])} bodies -> {len(b[k])}, "
                       f"kinds {sorted({x[4] for x in a[k]})} -> {sorted({x[4] for x in b[k]})}")
        else:
            out.append(f"{k} {a[k]} -> {b[k]}")
    return ", ".join(out)


def check(ok, what):
    if not ok:
        FAILS.append(what)
        print("FAIL " + what, flush=True)


def enter(stage, seed, cell, sigil=False, visited=False, trial=False, from_puzzle=False):
    seen = []

    def prepare(pb, _addrs):
        m = pb.memory
        if sigil:
            m[RS + RS_SIGILS + (stage >> 3)] |= 1 << (stage & 7)
        if from_puzzle:
            m[addr("_room_puzzle_kind")] = 1    # the room behind him, solved
        if trial:
            m[RS + RS_PUZZLES] |= TRIAL
        if visited:
            m[RS + RS_VISITED + cell // 8] |= 1 << (cell % 8)
        seen.append(watch(pb))

    pb = generated_room(stage, seed, local_room=cell, pre_cross=prepare, keep_running=True)
    room, battery = saved(pb, seen[0])
    return pb, room, battery


def round_trip(what, times=1, **kw):
    pb, room, battery = enter(**kw)
    pb.stop(save=False)
    for n in range(times):
        pb, again, battery = resume(battery)
        pb.stop(save=False)
        d = differ(room, again)
        check(not d, f"{what}, CONTINUE {n + 1}: {d}")
        if d:
            break
    return room


def record(pb):
    """The suspend sram_save_run() would write now (an ASK or a law altar
    saves in the middle of a room)."""
    run = bytes(pb.memory[RS + i] for i in range(RS_SIZE))
    hero = bytes(pb.memory[PL + i] for i in range(PL_SIZE))
    data = b"QS" + bytes((1, RS_SIZE, PL_SIZE)) + run + hero
    data += bytes((sum(run + hero) & 0xFF,))
    return data + bytes(32 * 1024 - len(data))


def cleared(what, **kw):
    """Fell the pack, save, and CONTINUE five times: nothing comes back."""
    pb, room, _ = enter(**kw)
    m = pb.memory
    for _ in range(900):
        m[PL + 2], m[PL + 15] = m[PL + 1], 60
        for i in range(32):
            e = EN + i * 28
            if m[e] == 2 and m[e + 1] & 1:
                m[e] = m[e + 1] = 0
        pb.tick()
        # The tags alone can be a frame early: the last kill is noted first, and a
        # record() taken between the two is a save the game never writes.
        if m[RS + RS_CHART] & CLEARED:
            break
    else:
        raise AssertionError(f"{what}: the room never counted as cleared")
    battery = record(pb)
    pb.stop(save=False)
    for n in range(5):
        pb, again, battery = resume(battery)
        pb.stop(save=False)
        foes = [b for b in again["bodies"] if b[0] == 2]
        check(not foes and again["encounter"] == 0 and again["surprise"] == 0,
              f"{what}, cleared, CONTINUE {n + 1}: {len(foes)} enemies, "
              f"encounter {again['encounter']}, surprise {again['surprise']}")
        if foes:
            break


def progress(what, **kw):
    """The Sigil is taken in the room itself, then a save: CONTINUE still
    gives this visit its own room, and leaves the hunt to the next leg."""
    pb, room, _ = enter(**kw)
    stage = kw["stage"]
    pb.memory[RS + RS_SIGILS + (stage >> 3)] |= 1 << (stage & 7)
    battery = record(pb)
    pb.stop(save=False)
    pb, again, _ = resume(battery)
    pb.stop(save=False)
    d = differ(room, again)
    check(not d, f"{what}: {d}")


def main():
    kinds, surprises, walls = set(), set(), 0
    bomb = int(re.search(
        r"#define BGT_WALL_BOMB\s+(\w+)",
        (ROM.parent.parent.parent / "src/render/tiles.h").read_text())[1], 0)
    for stage in range(9):
        seed = SEEDS[stage % len(SEEDS)] ^ (stage * 0x01010101)
        cells = list(dict.fromkeys(archetype_sample_cell(stage, seed, preferred=p)
                                   for p in (6, 9, 12)))
        for i, cell in enumerate(cells):
            room = round_trip(f"stage {stage + 1} cell {cell}, first visit", stage=stage,
                              seed=seed, cell=cell, times=5 if i == 0 else 1)
            kinds.add(room["encounter"])
            check(not room["surprise"], f"stage {stage + 1} cell {cell}: a first visit is no return leg")
            walls += bomb in room["tiles"]
        cell = cells[-1]
        room = round_trip(f"stage {stage + 1} cell {cell}, first visit, Sigil held",
                          stage=stage, seed=seed, cell=cell, sigil=True)
        check(room["surprise"] != HUNT_KIND, "a first visit started the hunt at the door")
        room = round_trip(f"stage {stage + 1} cell {cell}, return leg, Sigil held",
                          stage=stage, seed=seed, cell=cell, sigil=True, visited=True,
                          times=5 if stage == 4 else 1)
        check(room["surprise"] == HUNT_KIND, f"stage {stage + 1}: the return leg has no hunt")
        room = round_trip(f"stage {stage + 1} cell {cell}, return leg, Trial done",
                          stage=stage, seed=seed ^ (stage << 8), cell=cell, trial=True, visited=True)
        surprises.add(room["surprise"])
        print(f"[continue-room] stage {stage + 1} done", flush=True)
    room = round_trip("the deep court, first visit", stage=3, seed=SEEDS[0], cell=15, times=2)
    kinds.add(room["encounter"])
    cleared("stage 5, first visit", stage=4, seed=SEEDS[1],
            cell=archetype_sample_cell(4, SEEDS[1], preferred=6))
    cleared("stage 2, a return surprise", stage=1, seed=SEEDS[2], trial=True, visited=True,
            cell=archetype_sample_cell(1, SEEDS[2], preferred=6))
    # A Hue Mimic's room (kind 51), entered from a puzzle room: the build read
    # the puzzle of the room behind the hero, and a CONTINUE has none.
    seed = next(s for s in range(0xB0550000, 0xB0550100)
                if ((STAGE_START[5] + archetype_sample_cell(5, s, preferred=6)) * 7 + (s & 255)) & 3 == 0)
    room = round_trip("stage 6, a mimic's room from a puzzle room", stage=5, seed=seed,
                      cell=archetype_sample_cell(5, seed, preferred=6), from_puzzle=True)
    check(any(b[4] == 51 for b in room["bodies"]), "no Hue Mimic in its room")
    progress("stage 6, the Sigil taken on this visit", stage=5, seed=SEEDS[3],
             cell=archetype_sample_cell(5, SEEDS[3], preferred=6))
    # A save from before the record.
    pb, room, battery = enter(stage=2, seed=SEEDS[3],
                              cell=archetype_sample_cell(2, SEEDS[3], preferred=6))
    pb.stop(save=False)
    old = bytearray(battery)
    old[5 + RS_CHART] &= CHART
    old[5 + RS_SIZE + PL_SIZE] = sum(old[5:5 + RS_SIZE + PL_SIZE]) & 0xFF
    pb, again, _ = resume(bytes(old))
    check(again["room"] == room["room"] and pb.memory[SCREEN] == 5, "an older save does not load")
    pb.stop(save=False)
    print(f"encounters {sorted(kinds)}, surprises {sorted(surprises)}, bombable walls in {walls} rooms")
    check(len(kinds) >= 4 and len(surprises - {0}) >= 3, "the sample misses encounter kinds")
    if FAILS:
        print(f"[continue-room] FAIL {len(FAILS)}")
        return 1
    print("[continue-room] PASS CONTINUE rebuilds the room as the hero entered it, all nine stages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
