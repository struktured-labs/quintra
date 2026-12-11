#!/usr/bin/env python3
"""Continue keeps the newest unlocked Oath Art (#320).

After N Colossi the legal Oath selections are 0..N (Shard Wake plus one art
per Colossus). The battery load used to clamp with `>= bosses_beaten`, so
selecting the newest art, suspending and continuing reset it to Shard Wake.

Two cold power cycles through the real battery image:
  1. bosses_beaten = 3, active_oath = 3 (Still Wave, the newest) -> stays 3
  2. bosses_beaten = 3, active_oath = 4 (not unlocked yet)        -> 0
"""
import shutil
import tempfile
from pathlib import Path

from pyboy import PyBoy
from quintra_sram import SUSPEND_BANK, sram_byte, sram_read, sram_write
from quintra_topology import dungeon_entry_room, dungeon_maze_neighbor, dungeon_size
from test_suspend import EN, PL, RS, ROM, SCREEN, WORLD_HEIGHT, WORLD_WIDTH
from test_suspend import boot_fresh, press, put16

RS_BOSSES = 11
PL_OATH = 43


def walk(pb, walk_dir, want):
    width, height = pb.memory[WORLD_WIDTH], pb.memory[WORLD_HEIGHT]
    door = {0: (72, 0), 1: (width - 16, 60), 2: (72, height - 16),
            3: (0, 60)}[walk_dir]
    for i in range(32):
        if pb.memory[EN + i * 28] == 2:
            pb.memory[EN + i * 28] = pb.memory[EN + i * 28 + 1] = 0
    put16(pb, PL + 9, door[0])
    put16(pb, PL + 11, door[1])
    for _ in range(90):
        pb.tick()
        if pb.memory[RS + 1] == want:
            break
    assert pb.memory[RS + 1] == want, (
        f"could not walk dir {walk_dir} to room {want} (at {pb.memory[RS + 1]})")


def wait_sealed(pb, room, oath):
    for _ in range(240):
        pb.tick()
        rs_len = sram_byte(pb, SUSPEND_BANK, 0xA003)
        pl_len = sram_byte(pb, SUSPEND_BANK, 0xA004)
        run_off = 0xA005
        n = (rs_len + pl_len) & 0xFF
        payload = sram_read(pb, SUSPEND_BANK, run_off, n)
        sealed = (sram_read(pb, SUSPEND_BANK, 0xA000, 2) == b"QS"
                  and sram_byte(pb, SUSPEND_BANK, run_off + 1) == room
                  and sram_byte(pb, SUSPEND_BANK, run_off + rs_len + PL_OATH) == oath
                  and sram_byte(pb, SUSPEND_BANK, run_off + n) == (sum(payload) & 0xFF))
        if sealed:
            return
    raise AssertionError(f"room-entry suspend did not commit (room {room})")


def suspend_with(pb, bosses, oath):
    """Make a real room-entry suspend, then patch its Colossus count and Oath
    selection in the battery record (re-sealing the checksum). A live
    bosses_beaten change mid-stage seals the doors, so the record is the
    honest place to stage a "three Colossi beaten" save."""
    seed = int.from_bytes(bytes(pb.memory[RS + 2:RS + 6]), "little")
    foyer = dungeon_entry_room(0, seed)
    assert pb.memory[RS + 1] == foyer, "fresh run is not in the foyer"
    size = dungeon_size(0)
    for walk_dir in range(4):
        next_room = dungeon_maze_neighbor(foyer, size, walk_dir, seed, 0)
        if next_room is not None:
            break
    assert next_room is not None, f"foyer {foyer} has no maze neighbor"
    walk(pb, walk_dir, next_room)
    wait_sealed(pb, next_room, pb.memory[PL + PL_OATH])
    rs_len = sram_byte(pb, SUSPEND_BANK, 0xA003)
    pl_len = sram_byte(pb, SUSPEND_BANK, 0xA004)
    run_off = 0xA005
    n = (rs_len + pl_len) & 0xFF
    sram_write(pb, SUSPEND_BANK, run_off + RS_BOSSES, bosses)
    sram_write(pb, SUSPEND_BANK, run_off + rs_len + PL_OATH, oath)
    payload = sram_read(pb, SUSPEND_BANK, run_off, n)
    sram_write(pb, SUSPEND_BANK, run_off + n, sum(payload) & 0xFF)


def continue_oath(bosses, oath):
    with tempfile.TemporaryDirectory(prefix="quintra-oath-") as td:
        cart = Path(td) / "quintra.gbc"
        battery = Path(td) / "quintra.sav"
        shutil.copy2(ROM, cart)
        first = PyBoy(str(cart), window="null", cgb=True)
        boot_fresh(first)
        suspend_with(first, bosses, oath)
        with battery.open("w+b") as io:
            first.stop(save=True, ram_file=io)
            io.seek(0)
            second = PyBoy(str(cart), window="null", cgb=True, ram_file=io)
            for _ in range(240):
                second.tick()
            press(second, "a")          # title CONTINUE
            for _ in range(60):
                second.tick()
            assert second.memory[SCREEN] == 5, "Continue did not resume the room"
            got = (second.memory[RS + RS_BOSSES], second.memory[PL + PL_OATH])
            second.stop(save=False)
    return got


def main():
    bosses, oath = continue_oath(3, 3)
    assert bosses == 3, f"bosses_beaten drifted across Continue: {bosses}"
    assert oath == 3, f"newest Oath Art (3) reset to {oath} on Continue"
    bosses, oath = continue_oath(3, 4)
    assert oath == 0, f"locked Oath Art 4 survived Continue as {oath}"
    print("[oath-continue] PASS newest unlocked art survives Continue; "
          "a locked selection still resets to Shard Wake")


if __name__ == "__main__":
    main()
