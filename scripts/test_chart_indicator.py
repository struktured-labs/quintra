#!/usr/bin/env python3
"""The Compass says when a Cartographer's Chart is in effect (#283).

A village Chart reveals the whole next dungeon. Nothing on screen said so,
so a stage that began fully mapped looked like a bug. The map screen now
shows a five-tile "CHART" tag: gold while the current dungeon's map came
from a Chart, dim while a full Chart is queued for the next dungeon.

Checked here on the real ROM:
- no tag without a Chart (dungeon and village);
- buy the Chart in the village by walking into its shelf: dim tag;
- enter the dungeon through the north gate: run_state.chart_flags is set,
  the gold tag shows, and closing the map restores the HUD and VRAM;
- the flag is written to the suspend save;
- leaving the defeated boss clears the flag and the tag;
- a suspend save from before the flag (93-byte run_state) still loads, with
  its fully seen map and no tag, and is rewritten in the current format.

Pass --capture DIR to also save 4x PNGs of each map page.
"""
import io
import re
import sys
from pathlib import Path

from pyboy import PyBoy
from make_stage_states import normalize_compact_source, symbol_addresses
from quintra_sram import SUSPEND_BANK, sram_byte, sram_read
from quintra_vram import vram
from quintra_topology import (
    STAGE_BOSS_ROOM, VILLAGE_ROOM, dungeon_entry_room,
)


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

SCREEN_ROOM = 5
SCREEN_MAP = 8
BGT_VOID = 0
# "CHART": the C is uploaded into Compass-only slot 100.
TAG = (100, 101, 84, 91, 93)
TAG_Y = 0
TAG_Y_WILD = 15
PAL_ACTIVE = 5
PAL_QUEUED = 6
CHART_C = bytes((0x3C, 0x3C, 0x42, 0x42, 0x40, 0x40, 0x40, 0x40,
                 0x40, 0x40, 0x42, 0x42, 0x3C, 0x3C, 0x00, 0x00))

RS_ROOM = 1
RS_BOSSES = 11
RS_WORLD_MODE = 17
RS_WORLD_SCREEN = 18
RS_RETURN_SCREEN = 19
RS_SEEN = (20, 29, 31, 33)
RS_QUEUED = (25, 30, 32, 34)
FULL = (0xFF, 0xFF, 0xFF, 0x3F)
OLD_RUN_SIZE = 93          # run_state before chart_flags
RS_CHART_FLAGS = 93        # appended byte; bit 0 (the rest: #1819)
CURRENT_RUN_SIZE = 98      # + village_dusk (#1535)
PRE_DUSK_RUN_SIZE = 97
RS_VILLAGE_DUSK = 97
PLAYER_SIZE = 49
SRAM_SIZE = 32 * 1024
ROOM_W, ROOM_H = 20, 17
BGT_DOOR = 3


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, ENT, SCREEN, TILEMAP = map(addr, (
    "_run_state", "_player", "_entities", "_loop_current_screen",
    "_room_tilemap"))


def tick(pb, count):
    for _ in range(count):
        pb.tick()


def place(pb, x, y):
    for offset, value in ((9, x), (10, 0), (11, y), (12, 0)):
        pb.memory[PL + offset] = value


def clear_hostiles(pb):
    for index in range(32):
        entity = ENT + index * 28
        if pb.memory[entity] == 2:
            pb.memory[entity] = pb.memory[entity + 1] = 0


def open_compass(pb):
    pb.button_press("select")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_MAP:
                tick(pb, 90)
                return
    finally:
        pb.button_release("select")
    raise AssertionError("SELECT did not open the map")


def close_compass(pb):
    pb.button_press("b")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        else:
            raise AssertionError("B did not close the map")
    finally:
        pb.button_release("b")
    for _ in range(90):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 60
        pb.tick()


def bg_row(pb, y, vbk):
    return tuple(vram(pb, vbk, 0x9800 + y * 32, 0x9800 + y * 32 + 5))


def tile_bytes(pb, tile):
    return bytes(vram(pb, 0, 0x9000 + tile * 16, 0x9000 + tile * 16 + 16))


def assert_no_tag(pb, where):
    for y in (TAG_Y, TAG_Y_WILD):
        row = bg_row(pb, y, 0)
        assert row != TAG, f"{where}: CHART tag shown without a Chart"
    assert bg_row(pb, TAG_Y, 0) == (BGT_VOID,) * 5, \
        f"{where}: map corner is not blank ({bg_row(pb, TAG_Y, 0)})"


def assert_tag(pb, y, pal, where):
    assert bg_row(pb, y, 0) == TAG, \
        f"{where}: CHART tag tiles missing ({bg_row(pb, y, 0)})"
    attrs = tuple(a & 0x0F for a in bg_row(pb, y, 1))
    assert attrs == (pal,) * 5, \
        f"{where}: CHART tag palette {attrs}, expected {pal}"
    assert tile_bytes(pb, TAG[0]) == CHART_C, \
        f"{where}: the C glyph was not loaded"
    # The tag must be visible, not five tiles of background colour.
    image = pb.screen.image.convert("RGB")
    colours = {image.getpixel((x, y * 8 + py))
               for x in range(40) for py in range(8)}
    assert len(colours) >= 2, f"{where}: CHART tag draws no pixels"


def capture(pb, shots, name):
    if shots is None:
        return
    image = pb.screen.image.convert("RGB")
    image = image.resize((image.width * 4, image.height * 4), 0)
    image.save(shots / name)


def boot_new_run():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    tick(pb, 240)
    pb.button("start"); tick(pb, 30)
    pb.button("down"); tick(pb, 8)
    pb.button("a"); tick(pb, 60)
    assert pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[PL] == 1
    return pb


def enter_village(pb):
    """Stage-3 Riftwild gate into the village, as the Chartwright test does."""
    town_room = VILLAGE_ROOM[3]
    pb.memory[RS + RS_ROOM] = STAGE_BOSS_ROOM[2]
    pb.memory[RS + RS_BOSSES] = 3
    pb.memory[RS + RS_WORLD_MODE] = 1
    pb.memory[RS + RS_WORLD_SCREEN] = 34
    pb.memory[RS + RS_RETURN_SCREEN] = 0
    clear_hostiles(pb)
    pb.memory[TILEMAP + 8 * 20 + 10] = 34
    place(pb, 72, 52)
    ware = None
    for _ in range(240):
        tick(pb, 1)
        if pb.memory[RS + RS_ROOM] != town_room:
            continue
        for index in range(32):
            entity = ENT + index * 28
            if (pb.memory[entity] == 3 and pb.memory[entity + 17] == 4
                    and pb.memory[entity + 18] == 7):
                ware = entity
                break
        if ware is not None:
            break
    assert pb.memory[RS + RS_ROOM] == town_room, "did not reach the village"
    assert ware is not None, "arrival square lacks the Chart shelf"
    tick(pb, 60)
    return ware


def buy_chart(pb, ware):
    pb.memory[PL + 16], pb.memory[PL + 17] = 15, 0
    place(pb, pb.memory[ware + 3], (pb.memory[ware + 7] - 8) & 0xFF)
    for _ in range(60):
        tick(pb, 1)
        if pb.memory[ware] == 0:
            break
    queued = tuple(pb.memory[RS + off] for off in RS_QUEUED)
    assert queued == FULL, f"Chart was not bought (queued {queued})"
    tick(pb, 30)


def enter_dungeon(pb):
    seed = int.from_bytes(bytes(pb.memory[RS + 2:RS + 6]), "little")
    expected = dungeon_entry_room(3, seed)
    place(pb, 72, 0)
    for _ in range(240):
        tick(pb, 1)
        if pb.memory[RS + RS_ROOM] == expected:
            break
    assert pb.memory[RS + RS_ROOM] == expected, "north gate did not enter stage 4"
    tick(pb, 150)
    clear_hostiles(pb)
    return expected


def leave_defeated_boss(pb):
    """Walk out of the stage-4 boss room after its boss is down."""
    pb.memory[RS + RS_ROOM] = STAGE_BOSS_ROOM[3]
    pb.memory[RS + RS_BOSSES] = 4
    pb.memory[RS + 6] = 0xFF
    pb.memory[RS + 10] = 0
    pb.memory[RS + 12] = pb.memory[RS + 13] = 0
    normalize_compact_source(pb, symbol_addresses(ROM))
    clear_hostiles(pb)
    for ty, tx in ((ROOM_H - 1, 9), (ROOM_H - 1, 10)):
        pb.memory[TILEMAP + ty * ROOM_W + tx] = BGT_DOOR
    place(pb, 72, ROOM_H * 8 - 16)
    pb.button_press("down")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[RS + RS_WORLD_MODE]:
                break
    finally:
        pb.button_release("down")
    assert pb.memory[RS + RS_WORLD_MODE] == 1, \
        "leaving the defeated boss did not reach the Riftwild"
    for _ in range(240):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 60
        pb.tick()
    clear_hostiles(pb)


def saved_run(pb):
    """(run_state size, run_state bytes) of the suspend save in SRAM."""
    size = sram_byte(pb, SUSPEND_BANK, 0xA003)
    data = sram_read(pb, SUSPEND_BANK, 0xA005, size)
    magic = sram_read(pb, SUSPEND_BANK, 0xA000, 2)
    assert magic == b"QS", "no suspend save was written"
    return size, data


def chart_flow(shots):
    pb = boot_new_run()
    try:
        # No Chart: nothing in the corner of the dungeon map.
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 0
        open_compass(pb)
        assert_no_tag(pb, "new run")
        close_compass(pb)

        ware = enter_village(pb)
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 0
        open_compass(pb)
        assert_no_tag(pb, "village before buying")
        capture(pb, shots, "after-village-no-chart.png")
        close_compass(pb)

        buy_chart(pb, ware)
        open_compass(pb)
        assert_tag(pb, TAG_Y, PAL_QUEUED, "village after buying")
        capture(pb, shots, "after-village-chart-queued.png")
        close_compass(pb)

        enter_dungeon(pb)
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 1, \
            "entering the charted dungeon did not set chart_flags"
        assert tuple(pb.memory[RS + off] for off in RS_SEEN) == FULL
        assert tuple(pb.memory[RS + off] for off in RS_QUEUED) == (0,) * 4
        size, data = saved_run(pb)
        assert size == CURRENT_RUN_SIZE, f"suspend run size {size}"
        assert data[RS_CHART_FLAGS] & 1 == 1, "chart_flags missing from the save"

        tick(pb, 60)
        hud_before = pb.screen.image.convert("RGB").crop((0, 0, 160, 16))
        slot_before = tile_bytes(pb, TAG[0])
        open_compass(pb)
        assert_tag(pb, TAG_Y, PAL_ACTIVE, "charted dungeon")
        capture(pb, shots, "after-dungeon-chart-active.png")
        close_compass(pb)
        hud_after = pb.screen.image.convert("RGB").crop((0, 0, 160, 16))
        assert tile_bytes(pb, TAG[0]) == slot_before, \
            "closing the map did not restore tile slot 100"
        assert list(hud_before.getdata()) == list(hud_after.getdata()), \
            "closing the map left the HUD changed"

        # The dungeon ends: the flag and the tag go with it.
        leave_defeated_boss(pb)
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 0, \
            "chart_flags survived the end of the dungeon"
        open_compass(pb)
        assert_no_tag(pb, "Riftwild after the dungeon")
        capture(pb, shots, "after-riftwild-no-chart.png")
        close_compass(pb)

        # A Wild Chart queues the same full route from the Riftwild.
        for off, value in zip(RS_QUEUED, FULL):
            pb.memory[RS + off] = value
        open_compass(pb)
        assert_tag(pb, TAG_Y_WILD, PAL_QUEUED, "Riftwild with a queued Chart")
        assert bg_row(pb, TAG_Y, 0) != TAG
        capture(pb, shots, "after-riftwild-chart-queued.png")
        close_compass(pb)
    finally:
        pb.stop(save=False)
    print("[chart-indicator] PASS no tag without a Chart; queued tag in the "
          "village; active tag in the dungeon; cleared when the dungeon ends")


def suspend_record(run_size, chart_flag):
    run = bytearray(run_size)
    run[6] = 0xFF
    for off, value in zip(RS_SEEN, FULL):
        run[off] = value
    if run_size > RS_CHART_FLAGS:
        run[RS_CHART_FLAGS] = chart_flag
    player = bytearray(PLAYER_SIZE)
    player[:9] = bytes((0, 8, 8, 6, 6, 4, 2, 5, 2))
    player[24:40] = bytes((0xFF,)) * 16
    player[44] = 7
    payload = bytes(run + player)
    record = b"QS" + bytes((1, run_size, PLAYER_SIZE)) + payload
    record += bytes((sum(payload) & 0xFF,))
    return io.BytesIO(record + bytes(SRAM_SIZE - len(record)))


def resume(run_size, chart_flag):
    pb = PyBoy(str(ROM), window="null", cgb=True,
               ram_file=suspend_record(run_size, chart_flag))
    tick(pb, 240)
    pb.button_press("a"); tick(pb, 4)
    pb.button_release("a"); tick(pb, 4)
    for _ in range(360):
        pb.memory[PL + 2] = 8
        pb.memory[PL + 15] = 120
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
    assert pb.memory[SCREEN] == SCREEN_ROOM, \
        f"{run_size}-byte suspend did not resume"
    tick(pb, 180)
    clear_hostiles(pb)
    return pb


def suspend_flow(shots):
    # Old format: one byte shorter, written before chart_flags existed.
    pb = resume(OLD_RUN_SIZE, 0)
    try:
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 0, \
            "old suspend loaded with a Chart flag it never had"
        assert tuple(pb.memory[RS + off] for off in RS_SEEN) == FULL, \
            "old suspend lost its seen map"
        size, data = saved_run(pb)
        assert size == CURRENT_RUN_SIZE and data[RS_CHART_FLAGS] & 1 == 0, \
            "old suspend was not rewritten in the current format"
        open_compass(pb)
        assert_no_tag(pb, "old suspend, fully seen map")
        capture(pb, shots, "after-old-save-full-map-no-chart.png")
    finally:
        pb.stop(save=False)
    # Current format: the flag comes back with the run.
    pb = resume(CURRENT_RUN_SIZE, 1)
    try:
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 1
        open_compass(pb)
        assert_tag(pb, TAG_Y, PAL_ACTIVE, "resumed charted dungeon")
    finally:
        pb.stop(save=False)
    # #1535: a 97-byte suspend (before the Duskwild byte) still resumes,
    # keeps its Chart flag, and is rewritten in the current format.
    pb = resume(PRE_DUSK_RUN_SIZE, 1)
    try:
        assert pb.memory[RS + RS_CHART_FLAGS] & 1 == 1
        assert pb.memory[RS + RS_VILLAGE_DUSK] == 0, \
            "a pre-Duskwild suspend loaded a Duskwild byte it never had"
        size, data = saved_run(pb)
        assert size == CURRENT_RUN_SIZE and data[RS_VILLAGE_DUSK] == 0, \
            "the 97-byte suspend was not rewritten in the current format"
    finally:
        pb.stop(save=False)
    print("[chart-indicator] PASS 93-byte suspend loads without the flag; "
          "current-size suspend keeps it; a 97-byte one still resumes")


def main():
    shots = None
    if "--capture" in sys.argv:
        shots = Path(sys.argv[sys.argv.index("--capture") + 1])
        shots.mkdir(parents=True, exist_ok=True)
    chart_flow(shots)
    suspend_flow(shots)


if __name__ == "__main__":
    main()
