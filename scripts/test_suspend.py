#!/usr/bin/env python3
"""Battery-SRAM suspend survives a true emulator process restart.

A cold continue past room 0 of stage 0 must also reload that stage's OBJ
palette and miniboss tiles. stage_seen used to start at 0, which is Crystal
Caverns, so the upload was skipped and magic-palette monsters and pickups
rendered black.
"""
import re
import shutil
import tempfile
from pathlib import Path

from pyboy import PyBoy
from quintra_sram import SUSPEND_BANK, sram_byte, sram_read
from quintra_vram import vram
from quintra_topology import (
    dungeon_entry_room, dungeon_maze_neighbor, dungeon_size,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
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


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def boot_fresh(pb):
    for _ in range(240):
        pb.tick()
    press(pb, "start")
    for _ in range(30):
        pb.tick()
    press(pb, "a")
    for _ in range(60):
        pb.tick()


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = value >> 8


def bgr555(r, g, b):
    return ((b & 0x1F) << 10) | ((g & 0x1F) << 5) | (r & 0x1F)


def palette_bytes(colors):
    out = bytearray()
    for r, g, b in colors:
        value = bgr555(r, g, b)
        out.append(value & 0xFF)
        out.append((value >> 8) & 0xFF)
    return bytes(out)


# Crystal Caverns boss ramp from content/src/stages.rs. room_load_stage_obj_identity
# writes these four colors into OBJ palette 6.
CRYSTAL_BOSS_OBJ = palette_bytes([
    (0, 0, 0), (3, 10, 18), (4, 25, 31), (31, 31, 20),
])
SPR_BOSS = 24
VRAM_TILE = 0x8000


def obj_palette(pb, slot):
    result = []
    for index in range(8):
        pb.memory[0xFF6A] = slot * 8 + index
        result.append(pb.memory[0xFF6B])
    return bytes(result)


def obj_tiles(pb, slot, count):
    base = VRAM_TILE + slot * 16
    return bytes(vram(pb, 0, base, base + count * 16))


def sentinel_tiles():
    text = (ROOT / "src/render/sprites_gen.c").read_text()
    match = re.search(
        r"const u8 sprite_boss_sentinel\[64\] = \{([^}]+)\}", text)
    if not match:
        raise RuntimeError("sprite_boss_sentinel missing from sprites_gen.c")
    return bytes(int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]+)", match.group(1)))


def assert_stage0_obj_identity(pb):
    palette = obj_palette(pb, 6)
    assert palette == CRYSTAL_BOSS_OBJ, (
        "stage 0 OBJ palette 6 was not loaded on cold resume "
        f"(got {palette.hex()}, expected {CRYSTAL_BOSS_OBJ.hex()})"
    )
    tiles = obj_tiles(pb, SPR_BOSS, 4)
    expected = sentinel_tiles()
    assert len(expected) == 64, f"sentinel art length {len(expected)}"
    assert tiles == expected, (
        "Crystal Caverns miniboss tiles were not loaded on cold resume "
        f"(first tile {tiles[:16].hex()})"
    )


def main():
    with tempfile.TemporaryDirectory(prefix="quintra-cart-") as td:
        cart = Path(td) / "quintra.gbc"
        battery = Path(td) / "quintra.sav"
        shutil.copy2(ROM, cart)

        first = PyBoy(str(cart), window="null", cgb=True)
        boot_fresh(first)
        seed = int.from_bytes(bytes(first.memory[RS + 2:RS + 6]), "little")
        foyer = dungeon_entry_room(0, seed)
        assert first.memory[RS + 1] == foyer, (
            f"fresh run settled in room {first.memory[RS + 1]}, expected foyer {foyer}"
        )
        put16(first, PL + 16, 321)       # distinctive persisted player value
        put16(first, RS + 14, 0x1234)   # distinctive persisted run value
        for i in range(32):
            ep = EN + i * 28
            if first.memory[ep] == 2:
                first.memory[ep] = first.memory[ep + 1] = 0
        # Walk one real maze edge from the seeded foyer so room-entry SRAM
        # is exercised even when the start cell is no longer upper-left.
        size = dungeon_size(0)
        next_room = None
        walk_dir = None
        for direction in range(4):
            neighbor = dungeon_maze_neighbor(foyer, size, direction, seed, 0)
            if neighbor is not None:
                next_room = neighbor
                walk_dir = direction
                break
        assert next_room is not None, f"foyer {foyer} has no maze neighbor"
        # These WRAM counters are byte widths in practice; the next byte is
        # not a high-order dimension and must not be folded into the edge.
        width = first.memory[WORLD_WIDTH]
        height = first.memory[WORLD_HEIGHT]
        door = {
            0: (72, 0),
            1: (width - 16, 60),
            2: (72, height - 16),
            3: (0, 60),
        }[walk_dir]
        put16(first, PL + 9, door[0])
        put16(first, PL + 11, door[1])
        for _ in range(90):
            first.tick()
            if first.memory[RS + 1] == next_room:
                break
        assert first.memory[RS + 1] == next_room, (
            f"could not create room-entry suspend (room={first.memory[RS + 1]}, "
            f"foyer={foyer}, want={next_room}, dir={walk_dir})")
        # The counter changes near the beginning of room_enter(). Wait on the
        # actual SRAM payload rather than a host-frame delay: reachability work
        # deliberately makes room-generation duration layout-dependent.
        saved = False
        for _ in range(240):
            first.tick()
            rs_len = sram_byte(first, SUSPEND_BANK, 0xA003)
            pl_len = sram_byte(first, SUSPEND_BANK, 0xA004)
            run_off = 0xA005
            player_off = run_off + rs_len
            n = (rs_len + pl_len) & 0xFF
            payload = sram_read(first, SUSPEND_BANK, run_off, n)
            csum = sram_byte(first, SUSPEND_BANK, run_off + n)
            # Room entry can be heavy enough that a host tick returns mid
            # sram_save_run (payload already written, checksum still stale).
            # Wait for a sealed transaction, not a torn mid-write snapshot.
            saved = (
                sram_read(first, SUSPEND_BANK, 0xA000, 2) == b"QS"
                and sram_byte(first, SUSPEND_BANK, run_off + 1) == next_room
                and sram_byte(first, SUSPEND_BANK, run_off + 14) == 0x34
                and sram_byte(first, SUSPEND_BANK, run_off + 15) == 0x12
                and sram_byte(first, SUSPEND_BANK, player_off + 16) == 0x41
                and sram_byte(first, SUSPEND_BANK, player_off + 17) == 0x01
                and csum == (sum(payload) & 0xFF)
            )
            if saved:
                break
        if not saved:
            rs_len = sram_byte(first, SUSPEND_BANK, 0xA003)
            run_off = 0xA005
            player_off = run_off + rs_len
            observed = (
                sram_read(first, SUSPEND_BANK, 0xA000, 2),
                rs_len,
                sram_byte(first, SUSPEND_BANK, run_off + 1),
                sram_byte(first, SUSPEND_BANK, run_off + 14),
                sram_byte(first, SUSPEND_BANK, run_off + 15),
                sram_byte(first, SUSPEND_BANK, player_off + 16),
                sram_byte(first, SUSPEND_BANK, player_off + 17),
                first.memory[RS + 14],
                first.memory[RS + 15],
                first.memory[PL + 16],
                first.memory[PL + 17],
            )
            raise AssertionError(
                f"room-entry SRAM transaction did not commit: {observed!r}"
            )
        assert first.memory[RS + 1] == next_room, "room advanced again during suspend setup"

        # Inspect the cartridge bytes, not merely the C globals.
        assert sram_read(first, SUSPEND_BANK, 0xA000, 2) == b"QS", "suspend magic missing"
        battery_io = battery.open("w+b")
        first.stop(save=True, ram_file=battery_io)
        battery_io.flush()
        assert battery.exists() and battery.stat().st_size >= 32 * 1024, \
            "emulator did not emit the 32 KiB battery image"
        battery_io.seek(0)
        assert battery_io.read(2) == b"QS", "battery image did not preserve suspend magic"

        # A new emulator instance is a power cycle. PyBoy reloads the copied
        # cartridge's battery file exactly as a flash cart/repro board would.
        battery_io.seek(0)
        second = PyBoy(str(cart), window="null", cgb=True, ram_file=battery_io)
        for _ in range(240):
            second.tick()
        press(second, "a")              # title's CONTINUE action
        for _ in range(60):
            second.tick()
        assert second.memory[SCREEN] == 5, "cold boot did not resume SCREEN_ROOM"
        coins = second.memory[PL + 16] | (second.memory[PL + 17] << 8)
        score = second.memory[RS + 14] | (second.memory[RS + 15] << 8)
        assert second.memory[RS + 1] == next_room, (
            f"room counter did not survive power cycle "
            f"(room={second.memory[RS + 1]}, expected {next_room}, "
            f"coins={coins}, score=0x{score:04X})"
        )
        assert coins == 321, f"player payload drifted across power cycle: {coins}"
        assert score == 0x1234, f"run payload drifted across power cycle: 0x{score:04X}"
        # Check the palette when the resumed room is first visible, not at a
        # fixed frame: room generation time depends on the seeded layout, and
        # the loader runs while the LCD is still off or veiled.
        # The rebuild runs behind the #1029 veil with the LCD on, so wait
        # for the veil to come down as well.
        veil = addr("_palette_veil")
        for _ in range(240):
            if second.memory[0xFF40] & 0x80 and not second.memory[veil]:
                break
            second.tick()
        assert second.memory[0xFF40] & 0x80 and not second.memory[veil], (
            "resumed room never came on screen")
        assert_stage0_obj_identity(second)
        second.stop(save=False)
        battery_io.close()
    print(
        "[suspend] PASS battery SRAM room/player payload survives cold boot; "
        "stage 0 OBJ palette and miniboss tiles reloaded"
    )


if __name__ == "__main__":
    main()
