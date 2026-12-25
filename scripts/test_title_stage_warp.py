#!/usr/bin/env python3
"""Exercise the hidden Rift Index entirely through controller input.

It opens on the ten-button code, or on START held for five seconds on the main
title (#1750). START starts a run when it is let go sooner. A START held over
from Records, the intro, a death or a Boss Rush result does neither."""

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
    # The cold renderer must own the actual LCD, not merely an internal flag:
    # its heading, in GBDK's compact font, and the veil it draws behind down.
    for _ in range(90):
        if index_up(pb):
            break
        pb.tick()
    else:
        raise AssertionError("title code did not reveal the rendered Rift Index")
    ticks(pb, 4)


TITLE, CLASS_SELECT, INTRO, ROOM, BOSS, GAMEOVER = 1, 2, 4, 5, 7, 11
SCREEN = symbol("loop_current_screen")
RIFT = [28, 19, 16, 30]         # at column 5 of the title row
HOLD = 300                      # frames of START that open the index


def boot(ram=BLANK_SRAM):
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(ram))
    pb.tick(240)
    assert pb.memory[SCREEN] == TITLE
    return pb


def ticks(pb, n):
    """n frames one by one, so the boot shim's mute stays written."""
    for _ in range(n):
        pb.tick()


def until(pb, screen, limit=900):
    for _ in range(limit):
        if pb.memory[SCREEN] == screen:
            return
        pb.tick()
    raise AssertionError(f"screen {screen} never came (on {pb.memory[SCREEN]})")


def hold(pb, frames, button="start"):
    pb.button_press(button)
    ticks(pb, frames)
    pb.button_release(button)


def index_up(pb):
    return pb.memory[SCREEN] == TITLE and \
        [pb.memory[0x9800 + 5 + i] for i in range(4)] == RIFT and \
        not pb.memory[symbol("palette_veil")]


def title_page(pb):
    """The title's tiles, but for the two lore rows that change by themselves."""
    return [pb.memory[0x9800 + y * 32 + x] for y in range(18) if y not in (8, 9)
            for x in range(20)]


def spirits(pb):
    return sum(0 < pb.memory[0xFE00 + i * 4] < 160 for i in range(40))


def test_hold():
    pb = boot()
    clean = title_page(pb)
    # A press does nothing yet; letting go starts the run.
    pb.button_press("start")
    ticks(pb, 6)
    assert pb.memory[SCREEN] == TITLE, "START acted on the press"
    pb.button_release("start")
    until(pb, CLASS_SELECT, 30)
    assert pb.memory[symbol("title_stage_warp")] == 0xFF
    pb.stop(save=False)

    # Four seconds: a line and a tick from the first one, then a run.
    pb = boot()
    cues = []
    at = symbol("sfx_play_cue")
    pb.hook_register(at >> 16, at & 0xFFFF, lambda _: cues.append(pb.frame_count), None)
    began = pb.frame_count
    pb.button_press("start")
    ticks(pb, 50)
    assert title_page(pb) == clean and not cues, "the hold's cue came before a second"
    ticks(pb, 190)
    assert pb.memory[SCREEN] == TITLE and not index_up(pb)
    assert title_page(pb) != clean, "no sign on the screen that START is held"
    gaps = [f - began for f in cues]
    assert len(gaps) >= 3 and all(abs(g - 60 * (i + 1)) <= 6 for i, g in enumerate(gaps)), \
        f"ticks at {gaps}, want one a second"
    pb.screen.image.save(ROOT / "tmp" / "title-start-held.png")
    pb.button_release("start")
    until(pb, CLASS_SELECT, 30)
    pb.stop(save=False)

    # Five seconds open the index. The START still down neither picks a stage
    # nor closes it, and nor does letting go; pressed again it chooses.
    pb = boot()
    clean = title_page(pb)
    pb.button_press("start")
    opened = next((n for n in range(1, 400) if pb.tick() is not None and index_up(pb)), None)
    assert opened and 0 <= opened - HOLD <= 45, f"the index opened after {opened} frames"
    assert spirits(pb) == 36, "want the index's three sprite portraits, no title spirits"
    ticks(pb, 400)
    assert index_up(pb), "START held on from the title acted on the index"
    pb.button_release("start")
    ticks(pb, 30)
    assert index_up(pb), "letting START go acted on the index"
    # Closed, the title is clean, also with a START held all the while.
    press(pb, "b", 45)
    assert title_page(pb) == clean and spirits(pb) == 20, "B left a changed title"
    pb.button_press("start")
    ticks(pb, 350)
    assert index_up(pb), "the hold does not work a second time"
    pb.button("b")
    ticks(pb, 360)
    assert title_page(pb) == clean, "a START held through B opened the index again"
    pb.button_release("start")
    ticks(pb, 60)
    assert title_page(pb) == clean, "a START held through B started a run"
    enter_index(pb)                         # the old code still works after it
    press(pb, "b", 45)
    hold(pb, 350)
    ticks(pb, 40)
    press(pb, "right", 8)
    press(pb, "right", 8)
    press(pb, "start", 20)
    until(pb, CLASS_SELECT, 60)
    assert pb.memory[symbol("title_stage_warp")] == 2, "START did not choose stage 3"
    pb.stop(save=False)
    print("[title-stage-warp] hold: tap, 4 s, 5 s, still held, closed, again")


def dead(pb, what):
    """The START now down came from another screen: held, then let go."""
    until(pb, TITLE, 300)
    ticks(pb, 380)
    assert pb.memory[SCREEN] == TITLE and not index_up(pb), \
        f"a START held over from {what} opened the index (screen {pb.memory[SCREEN]})"
    pb.button_release("start")
    ticks(pb, 60)
    assert pb.memory[SCREEN] == TITLE and not index_up(pb), \
        f"a START held over from {what} started a run"
    pb.button("start")
    ticks(pb, 6)
    until(pb, CLASS_SELECT, 30)
    print(f"[title-stage-warp] a START held over from {what} is dead, the next one is not")


def new_run(pb):
    press(pb, "start", 40)
    until(pb, CLASS_SELECT, 30)
    ticks(pb, 40)
    press(pb, "a")
    until(pb, ROOM)
    ticks(pb, 90)


def test_held_over():
    # Records closes on START; the page it was pressed on is not the title.
    pb = boot()
    press(pb, "select", 20)
    press(pb, "a", 20)
    pb.button_press("start")
    ticks(pb, 10)
    dead(pb, "Records")
    pb.stop(save=False)

    # A hold that opens Records is over, closed again or not.
    pb = boot()
    pb.button_press("start")
    ticks(pb, 100)
    press(pb, "select", 20)
    press(pb, "b", 45)
    dead(pb, "before Records")
    pb.stop(save=False)

    # The intro, watched from Records, hands back to that page.
    pb = boot()
    press(pb, "select", 20)
    press(pb, "start", 4)
    until(pb, INTRO, 60)
    ticks(pb, 60)
    pb.button_press("start")
    until(pb, TITLE, 60)
    ticks(pb, 30)
    press(pb, "b", 45)
    dead(pb, "the intro")
    pb.stop(save=False)

    pb = boot()
    new_run(pb)
    pb.memory[symbol("player") + 2] = 0
    until(pb, GAMEOVER)
    for _ in range(40):                     # the card may need more than one
        ticks(pb, 60)
        pb.button_press("start")
        ticks(pb, 20)
        if pb.memory[SCREEN] == TITLE:
            break
        pb.button_release("start")
    dead(pb, "a death")
    pb.stop(save=False)

    pb = boot()
    press(pb, "b", 40)
    until(pb, BOSS)
    ticks(pb, 40)
    press(pb, "a")
    until(pb, ROOM)
    ticks(pb, 90)
    pb.memory[symbol("player") + 2] = 0
    until(pb, BOSS)
    ticks(pb, 40)
    pb.button_press("start")
    dead(pb, "a Boss Rush result")
    pb.stop(save=False)


def test_continue():
    pb = boot()
    new_run(pb)
    want = bytes(pb.memory[symbol("run_state") + i] for i in range(2, 6))
    ram = bytearray()
    for bank in range(4):
        ram += bytes(pb.memory[bank, 0xA000 + i] for i in range(0x2000))
    pb.stop(save=False)
    for held in (False, True):
        pb = boot(bytes(ram))
        clean = title_page(pb)
        if held:
            hold(pb, 350)
            ticks(pb, 40)
            assert index_up(pb), "no index with a suspended run"
            press(pb, "b", 45)
            assert title_page(pb) == clean, "the CONTINUE title came back changed"
            pb.button_press("start")        # and with START down but not due
            ticks(pb, 100)
        press(pb, "a")
        until(pb, ROOM)
        got = bytes(pb.memory[symbol("run_state") + i] for i in range(2, 6))
        assert got == want, "A did not continue the suspended run"
        if held:
            ticks(pb, 60)
            pb.button_release("start")
            ticks(pb, 30)
            assert pb.memory[SCREEN] == ROOM, "the START let go in the room acted there"
        pb.stop(save=False)
    print("[title-stage-warp] CONTINUE: as before, after the index, and with START down")


def main():
    test_hold()
    test_held_over()
    test_continue()
    pb = PyBoy(str(ROM), window="null", cgb=True,
               ram_file=io.BytesIO(BLANK_SRAM))
    pb.tick(240)

    # Cancellation returns to the untouched title rather than starting a run
    # on the terminal A or leaving the champion tableau parked.
    enter_index(pb)
    press(pb, "b", 45)
    title_row = 0x9800 + 4 * 32
    assert any(pb.memory[title_row + col] for col in range(20)), \
        "closing Rift Index did not restore the title"

    # LEFT wraps Stage 1 to Stage 9. Confirm, choose Easy and Wolfkin, then let
    # the normal RUN_INIT -> ROOM path construct the selected dungeon.
    enter_index(pb)
    screenshot = ROOT / "tmp" / "title-rift-index.png"
    screenshot.parent.mkdir(exist_ok=True)
    pb.screen.image.save(screenshot)
    press(pb, "left", 8)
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
    assert list(pb.memory[player + 24:player + 32]) == \
        [22, 27, 29, 22, 27, 29, 22, 27], \
        "Stage 9 did not receive its deterministic prior-boss build"
    assert pb.memory[player + 2] == pb.memory[player + 1], \
        "warped champion did not begin at full health"
    assert pb.memory[rs + 26] == 1, "Easy selection was lost during warp"

    pb.stop(save=False)

    # Exercise every remaining destination through the same public controller
    # path. This pins the complete selector mapping, not only its endpoints.
    for stage in range(8):
        pb = PyBoy(str(ROM), window="null", cgb=True,
                   ram_file=io.BytesIO(BLANK_SRAM))
        pb.tick(240)
        enter_index(pb)
        for _ in range(stage):
            press(pb, "right", 8)
        press(pb, "a", 20)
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
        pb.stop(save=False)

    print("[title-stage-warp] PASS START hold, code, cancel, all 9 stages, class/Easy flow, progression")


if __name__ == "__main__":
    main()
