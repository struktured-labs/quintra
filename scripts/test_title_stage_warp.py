#!/usr/bin/env python3
"""Exercise the hidden Rift Index entirely through controller input."""

import io
import re
from pathlib import Path

from pyboy import PyBoy


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi")
BLANK_SRAM = bytes(32 * 1024)
from quintra_topology import STAGE_START, dungeon_entry_room
CODE = ("up", "right", "down", "left", "right",
        "up", "left", "down", "b", "a")


def symbol(name):
    match = re.search(rf"DEF _{name} 0x([0-9A-Fa-f]+)", NOI.read_text())
    assert match, f"missing linker symbol {name}"
    return int(match.group(1), 16)


def press(pb, button, frames=4):
    pb.button(button)
    pb.tick(frames)


def enter_index(pb):
    for button in CODE:
        press(pb, button)
    # The cold renderer must own the actual LCD, not merely an internal flag.
    # RIFT begins at column 5 of "- RIFT INDEX -" in GBDK's compact font.
    rift = [28, 19, 16, 30]
    row = 0x9800 + 32
    assert list(pb.memory[row + 5:row + 9]) == rift, \
        "title code did not reveal the rendered Rift Index"


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True,
               ram_file=io.BytesIO(BLANK_SRAM))
    pb.tick(240)

    # Cancellation returns to the untouched title rather than starting a run
    # on the terminal A or leaving the champion tableau parked.
    enter_index(pb)
    press(pb, "b", 12)
    title_row = 0x9800 + 4 * 32
    assert any(pb.memory[title_row + col] for col in range(20)), \
        "closing Rift Index did not restore the title"

    # UP wraps Stage 1 to Stage 9. Confirm, choose Easy and Wolfkin, then let
    # the normal RUN_INIT -> ROOM path construct the selected dungeon.
    enter_index(pb)
    screenshot = ROOT / "tmp" / "title-rift-index.png"
    screenshot.parent.mkdir(exist_ok=True)
    pb.screen.image.save(screenshot)
    press(pb, "up")
    press(pb, "a", 20)
    press(pb, "select")
    press(pb, "a")
    screen = symbol("loop_current_screen")
    for _ in range(900):
        pb.tick()
        if pb.memory[screen] == 5:
            break
    else:
        raise AssertionError("Rift Index did not reach gameplay")

    rs = symbol("run_state")
    player = symbol("player")
    assert pb.memory[rs + 11] == 8, \
        f"Rift Index selected wrong stage: {pb.memory[rs + 11]}"
    seed = int.from_bytes(bytes(pb.memory[rs + 2:rs + 6]), "little")
    assert pb.memory[rs + 1] == dungeon_entry_room(8, seed), \
        f"Stage 9 opened in wrong room: {pb.memory[rs + 1]} " \
        f"expected {dungeon_entry_room(8, seed)} seed={seed:#x}"

    weapons, tools = set(), set()

    def check_build(stage):
        items = [pb.memory[player + 24 + i] for i in range(stage)]
        assert len(set(items)) == stage and all(21 <= i <= 29 for i in items), items
        count = 0 if not stage else 1 + (stage - 1) // 3
        supplies = [pb.memory[player + 24 + stage + i] for i in range(count)]
        assert len(set(supplies)) == count and set(supplies) <= {40, 41, 42}, supplies
        assert all(pb.memory[player + 24 + i] == 255 for i in range(stage + count, 16))
        primary, secondary = pb.memory[player + 21], pb.memory[player + 18]
        owned = pb.memory[player + 44] >> 4
        assert owned.bit_count() == count
        assert not (owned & (pb.memory[player + 45] >> 4)), "Pack diverted to B Items"
        if stage:
            assert primary in (0, 1, 2, 3, 4, 20, 21) and primary != pb.memory[player]
            assert 45 <= secondary <= 48 and owned & (1 << (secondary - 45))
            weapons.add(primary)
            tools.add(secondary)
        else:
            assert (primary, secondary) == (0, 10), "stage 1 lost Wolfkin's starter gear"
        assert pb.memory[player + 49] == (1, 2, 3, 3, 4, 4, 4, 4, 4)[stage]
        assert pb.memory[player + 50] == (0, 40, 25, 170, 0, 0, 0, 0, 0)[stage]
        assert pb.memory[player + 2] == pb.memory[player + 1]
        assert stage <= pb.memory[player + 5] <= 15
        return items, primary, secondary, owned, supplies

    easy = check_build(8)
    assert pb.memory[rs + 26] == 1, "Easy selection was lost during warp"

    pb.tick(100)
    for _ in range(5):
        press(pb, "start", 15)
        if pb.memory[screen] == 9:
            break
    assert pb.memory[screen] == 9, pb.memory[screen]
    for cancel in [True, False]:
        pb.tick(50)
        pb.button_press("up")
        pb.tick(3)
        press(pb, "start", 30)
        pb.button_release("up")
        pb.tick(5)
        assert pb.memory[screen] == 9, pb.memory[screen]
        row = 0x9800 + 32
        assert list(pb.memory[row + 5:row + 9]) == [28, 19, 16, 30]
        if cancel:
            press(pb, "b", 50)
            assert pb.memory[screen] == 9 and check_build(8) == easy
    press(pb, "up")
    press(pb, "a", 20)
    assert pb.memory[screen] == 2
    press(pb, "a")
    for _ in range(900):
        pb.tick()
        if pb.memory[screen] == 5:
            break
    assert pb.memory[screen] == 5 and pb.memory[rs + 11] == 8
    assert check_build(8) != easy
    pb.stop(save=False)

    # Exercise every remaining destination through the same public controller
    # path. This pins the complete selector mapping, not only its endpoints.
    for stage in range(8):
        pb = PyBoy(str(ROM), window="null", cgb=True,
                   ram_file=io.BytesIO(BLANK_SRAM))
        pb.tick(240)
        enter_index(pb)
        for _ in range(stage):
            press(pb, "down")
        press(pb, "a", 20)
        hero = stage % 5
        for _ in range(hero):
            press(pb, "down", 8)
        press(pb, "a")
        for _ in range(900):
            pb.tick()
            if pb.memory[screen] == 5:
                break
        else:
            raise AssertionError(f"Stage {stage + 1} did not reach gameplay")
        assert pb.memory[rs + 11] == stage, \
            f"selector destination {stage + 1} became {pb.memory[rs + 11] + 1}"
        seed = int.from_bytes(bytes(pb.memory[rs + 2:rs + 6]), "little")
        assert pb.memory[rs + 1] == dungeon_entry_room(stage, seed), \
            f"Stage {stage + 1} opened in room {pb.memory[rs + 1]} " \
            f"expected {dungeon_entry_room(stage, seed)} seed={seed:#x}"
        assert pb.memory[player] == hero
        check_build(stage)
        if stage == 1:
            # A single granted B tool cycles back to the class spell.
            pb.tick(100)
            press(pb, "start", 55)
            assert pb.memory[screen] == 9
            press(pb, "select", 40)
            press(pb, "left", 12)
            assert pb.memory[player + 18] == 10 + hero
        pb.stop(save=False)

    assert len(weapons) > 1 and len(tools) > 1, (weapons, tools)
    print("A weapons", sorted(weapons), "B tools", sorted(tools))
    print("[title-stage-warp] PASS code, cancel, all 9 stages, class/Easy flow, progression")


if __name__ == "__main__":
    main()
