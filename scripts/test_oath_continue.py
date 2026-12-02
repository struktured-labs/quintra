#!/usr/bin/env python3
"""Continue keeps the newest unlocked Oath Art selected (#320).

N beaten Colossi unlock arts 0..N (oath_arts.c unlocked_count()). The battery
load clamp used `active_oath >= bosses_beaten`, one short of that rule, so
Continue reset the newest art to Shard Wake.

The run is parked three Colossi deep, the newest art is picked in the real
Pack, the game writes its own room-entry suspend, and a fresh emulator
process Continues from that battery image. Out-of-range selections patched
into the same record must still fall back to Shard Wake.
"""
import io
import os
import re
from pathlib import Path

from pyboy import PyBoy
from quintra_topology import (
    dungeon_entry_room, dungeon_maze_neighbor, dungeon_size, STAGE_START,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM",
                          ROOT / "rom/working/quintra.gbc")).resolve()
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, EN, SCREEN, WORLD_WIDTH, WORLD_HEIGHT = map(
    addr, ("_run_state", "_player", "_entities", "_loop_current_screen",
           "_room_world_width", "_room_world_height")
)

SCREEN_ROOM = 5
SCREEN_PACK = 9
RS_ROOM, RS_SEED, RS_BOSSES = 1, 2, 11
PL_X, PL_Y, PL_OATH = 9, 11, 43
SRAM_SIZE = 32 * 1024
HDR = 5                 # 'Q' 'S' version len_rs len_pl
BOSSES = 3              # three Colossi down: arts 0..3 are legal
NEWEST = BOSSES         # Still Wave
BOSSES_TO_WIN = 9


def press(pb, button, held=4, released=6):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def open_pack(pb):
    pb.button_press("start")
    for _ in range(90):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_PACK:
            break
    pb.button_release("start")
    assert pb.memory[SCREEN] == SCREEN_PACK, (
        f"START did not open the Pack (screen {pb.memory[SCREEN]})")
    pb.tick(30)


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = value >> 8


def boot(battery=None):
    kwargs = {"ram_file": battery} if battery is not None else {}
    pb = PyBoy(str(ROM), window="null", cgb=True, **kwargs)
    pb.tick(240)
    return pb


def cont(pb):
    """Title CONTINUE; returns once the room loop owns the screen."""
    press(pb, "a")
    for _ in range(360):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
    pb.tick(30)
    return pb.memory[SCREEN]


def sram_image(pb):
    """Sealed copy of battery bank 0, or None while a save is mid-write."""
    pb.memory[0x0000] = 0x0A
    pb.memory[0x4000] = 0
    image = bytearray(pb.memory[0xA000:0xC000])
    pb.memory[0x0000] = 0
    return bytes(image) if record_sealed(image) else None


def record_sealed(image):
    if image[:2] != b"QS":
        return False
    n = image[3] + image[4]
    return image[HDR + n] == (sum(image[HDR:HDR + n]) & 0xFF)


def battery_of(image):
    return io.BytesIO(image + bytes(SRAM_SIZE - len(image)))


def patched(image, bosses=None, room=None, oath=None):
    """Rewrite run/player bytes of a suspend record and reseal its checksum."""
    out = bytearray(image)
    rs_len, pl_len = out[3], out[4]
    assert pl_len > PL_OATH, f"player record has no Oath byte (len {pl_len})"
    if bosses is not None:
        out[HDR + RS_BOSSES] = bosses
    if room is not None:
        out[HDR + RS_ROOM] = room
    if oath is not None:
        out[HDR + rs_len + PL_OATH] = oath
    n = rs_len + pl_len
    out[HDR + n] = sum(out[HDR:HDR + n]) & 0xFF
    return bytes(out)


def saved_oath(image):
    return image[HDR + image[3] + PL_OATH]


def fresh_suspend():
    """A real suspend record written by a brand-new run's first room."""
    pb = boot()
    press(pb, "start")
    pb.tick(30)
    press(pb, "a")
    image = None
    for _ in range(240):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            image = sram_image(pb)
            if image:
                break
    pb.stop(save=False)
    assert image, "new run never wrote a sealed suspend record"
    return image


def walk_to_next_room(pb, stage):
    """Cross one real maze edge so the game writes a room-entry suspend."""
    seed = int.from_bytes(bytes(pb.memory[RS + RS_SEED:RS + RS_SEED + 4]),
                          "little")
    here = pb.memory[RS + RS_ROOM]
    local = here - STAGE_START[stage]
    size = dungeon_size(stage)
    width = pb.memory[WORLD_WIDTH]
    height = pb.memory[WORLD_HEIGHT]
    doors = {
        0: (72, 0),
        1: (width - 16, 60),
        2: (72, height - 16),
        3: (0, 60),
    }
    for direction in range(4):
        neighbor = dungeon_maze_neighbor(local, size, direction, seed, stage)
        if neighbor is None:
            continue
        want = STAGE_START[stage] + neighbor
        for i in range(32):
            ep = EN + i * 28
            if pb.memory[ep] == 2:
                pb.memory[ep] = pb.memory[ep + 1] = 0
        put16(pb, PL + PL_X, doors[direction][0])
        put16(pb, PL + PL_Y, doors[direction][1])
        for _ in range(90):
            pb.tick()
            if pb.memory[RS + RS_ROOM] != here:
                break
        if pb.memory[RS + RS_ROOM] == want:
            return want
        assert pb.memory[RS + RS_ROOM] == here, (
            f"left room {here} for {pb.memory[RS + RS_ROOM]}, expected {want}")
    raise AssertionError(f"no walkable maze edge out of room {here}")


def main():
    base = fresh_suspend()
    assert saved_oath(base) == 0, "a new run must start on Shard Wake"

    # Park the run at the fourth dungeon's entry with three Colossi beaten.
    seed = int.from_bytes(base[HDR + RS_SEED:HDR + RS_SEED + 4], "little")
    entry = dungeon_entry_room(BOSSES, seed)
    parked = patched(base, bosses=BOSSES, room=entry, oath=0)

    first = boot(battery_of(parked))
    assert cont(first) == SCREEN_ROOM, "parked run did not resume a room"
    assert first.memory[RS + RS_BOSSES] == BOSSES
    assert first.memory[RS + RS_ROOM] == entry
    assert first.memory[PL + PL_OATH] == 0

    # Pack: Up from Shard Wake wraps to the newest unlocked art.
    open_pack(first)
    press(first, "up")
    assert first.memory[PL + PL_OATH] == NEWEST, (
        f"Pack Up selected art {first.memory[PL + PL_OATH]}, "
        f"expected the newest ({NEWEST})")
    press(first, "start")
    for _ in range(120):
        first.tick()
        if first.memory[SCREEN] == SCREEN_ROOM:
            break
    assert first.memory[SCREEN] == SCREEN_ROOM, "Pack did not close"
    first.tick(20)

    # The game's own room-entry suspend, not a synthesized record.
    next_room = walk_to_next_room(first, BOSSES)
    saved = None
    for _ in range(360):
        first.tick()
        image = sram_image(first)
        if (image and image[HDR + RS_ROOM] == next_room
                and saved_oath(image) == NEWEST):
            saved = image
            break
    assert saved, (
        f"room-entry suspend for room {next_room} never committed the "
        f"selected art")
    assert saved[HDR + RS_BOSSES] == BOSSES
    first.stop(save=False)

    # Power cycle + Continue: the newest art must still be selected.
    second = boot(battery_of(saved))
    assert cont(second) == SCREEN_ROOM, "Continue did not resume a room"
    assert second.memory[RS + RS_ROOM] == next_room
    assert second.memory[RS + RS_BOSSES] == BOSSES
    got = second.memory[PL + PL_OATH]
    assert got == NEWEST, (
        f"Continue reset the newest Oath Art: active_oath={got}, "
        f"expected {NEWEST} with {BOSSES} Colossi beaten")
    # The Pack agrees: opening it must not sanitize the selection away.
    open_pack(second)
    assert second.memory[PL + PL_OATH] == NEWEST
    second.stop(save=False)

    # Out-of-range selections still fall back to Shard Wake on load; every
    # in-range one survives.
    cases = (
        (BOSSES, BOSSES - 1, BOSSES - 1),   # older art stays
        (BOSSES, BOSSES + 1, 0),            # one past the newest
        (BOSSES, BOSSES_TO_WIN, 0),         # past the last art
        (BOSSES, 0xFF, 0),                  # garbage
    )
    for bosses, oath, expected in cases:
        pb = boot(battery_of(patched(saved, bosses=bosses, oath=oath)))
        assert cont(pb) == SCREEN_ROOM, (
            f"bosses={bosses} oath={oath} did not resume a room")
        got = pb.memory[PL + PL_OATH]
        pb.stop(save=False)
        assert got == expected, (
            f"load clamp: bosses={bosses} saved oath={oath} loaded as "
            f"{got}, expected {expected}")

    print("[oath-continue] PASS newest Oath Art survives suspend/Continue; "
          "out-of-range selections reset to Shard Wake")


if __name__ == "__main__":
    main()
