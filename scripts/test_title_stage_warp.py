#!/usr/bin/env python3
"""Exercise the hidden Rift Index entirely through controller input.

It opens on the ten-button code, or on UP and B held for two seconds on the
main title (#1817). B alone starts Boss Rush. START starts a run on the press;
one held over from Records, the intro, a death or a Boss Rush result does not."""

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


def both(pb, frames, first="up", gap=0):
    """UP and B, `gap` frames apart, then `frames` with both down."""
    pb.button_press(first)
    ticks(pb, gap)
    pb.button_press("b" if first == "up" else "up")
    ticks(pb, frames)


def let_go(pb, *keys):
    for key in keys or ("up", "b"):
        pb.button_release(key)


def watch(pb, frames):
    """The screens and pages of the next frames."""
    seen = set()
    for _ in range(frames):
        pb.tick()
        seen.add("index" if index_up(pb) else pb.memory[SCREEN])
    return seen


def test_hold():
    """UP and B for 120 frames (#1817), whichever goes down first."""
    for first in ("up", "b"):
        for gap in (0, 1, 4, 8):
            for frames, opens in ((119, False), (120, True)):
                pb = boot()
                clean = title_page(pb)
                both(pb, frames, first, gap)
                let_go(pb)
                seen = watch(pb, 90)
                want = {TITLE, "index"} if opens else {TITLE}
                assert seen == want, \
                    f"{first} first, {gap} frames apart, {frames} held: {seen}, want {want}"
                if not opens:
                    assert title_page(pb) == clean, "a dropped hold left something on the title"
                    enter_index(pb)             # and nothing of the code
                pb.stop(save=False)

    # Words and a tick from half a second; they go when either button does.
    for drop in ("up", "b"):
        pb = boot()
        clean, cues = title_page(pb), []
        at = symbol("sfx_play_cue")
        pb.hook_register(at >> 16, at & 0xFFFF, lambda _: cues.append(pb.frame_count), None)
        began = pb.frame_count
        both(pb, 24)
        assert title_page(pb) == clean and not cues, "the hold's cue came before half a second"
        ticks(pb, 76)
        words = [0 if c == " " else ord(c) - 54 for c in "KEEP HOLDING"]
        assert list(pb.memory[0x9800 + 14 * 32 + 4:0x9800 + 14 * 32 + 16]) == words, \
            "no KEEP HOLDING on the screen while the buttons are held"
        gaps = [f - began for f in cues]
        assert len(gaps) == 3 and all(abs(g - 30 * (n + 1)) <= 3 for n, g in enumerate(gaps)), \
            f"ticks at {gaps}, want one each half second"
        if drop == "up":
            pb.screen.image.save(ROOT / "tmp" / "title-hold.png")
        let_go(pb, drop)
        assert watch(pb, 300) == {TITLE}, f"letting {drop.upper()} go early did something"
        assert title_page(pb) == clean, "KEEP HOLDING stayed"
        let_go(pb)
        assert watch(pb, 60) == {TITLE}
        press(pb, "start", 8)
        until(pb, CLASS_SELECT, 30)
        assert pb.memory[symbol("title_stage_warp")] == 0xFF
        pb.stop(save=False)

    # The buttons still down when it opens neither move nor close it.
    pb = boot()
    clean = title_page(pb)
    both(pb, 400)
    assert index_up(pb), "UP and B held on acted on the index"
    assert spirits(pb) == 36, "want the index's three sprite portraits, no title spirits"
    let_go(pb)
    ticks(pb, 30)
    assert index_up(pb), "letting go acted on the index"
    press(pb, "b", 45)
    assert title_page(pb) == clean and spirits(pb) == 20, "B left a changed title"
    both(pb, 180)
    assert index_up(pb), "the hold does not work a second time"
    let_go(pb)
    ticks(pb, 8)
    press(pb, "right", 8)
    press(pb, "right", 8)
    press(pb, "start", 20)
    until(pb, CLASS_SELECT, 60)
    assert pb.memory[symbol("title_stage_warp")] == 2, "START did not choose stage 3"
    pb.stop(save=False)
    # The attract timer: 40 frames short of a demo, a hold keeps the title.
    limit = int(re.search(r"define ATTRACT_TITLE_IDLE\s+(\d+)", "".join(
        p.read_text() for p in (ROOT / "src/game").glob("*.h")))[1])
    for held in (True, False):
        pb = boot()
        mute, demo = symbol("attract_mute"), symbol("attract_demo")
        press(pb, "left", 1)                    # starts the count again
        began = False
        for n in range(limit + 60):
            if held and n == limit - 40:
                pb.button_press("up")
                pb.button_press("b")
            pb.memory[mute] = 0
            pb.tick()
            began |= pb.memory[demo] != 0 or pb.memory[SCREEN] != TITLE
        assert began != held, f"held {held}: demo {began}"
        pb.stop(save=False)
    print("[title-stage-warp] hold: both orders, 0 to 8 frames apart, 119 no, 120 yes, dropped, again")


def test_b_alone():
    """Boss Rush: on a tap's release, or 8 frames into a longer press."""
    for down in (1, 3, 6, 40):
        pb = boot()
        pb.button_press("b")
        ticks(pb, down)
        pb.button_release("b")
        for n in range(40):
            if pb.memory[SCREEN] != TITLE:
                break
            pb.tick()
        assert n <= 5, f"B down {down} frames: still the title {n} frames after"
        until(pb, BOSS, 120)
        pb.stop(save=False)
    # Seen from the press: a long one has started by the 12th frame.
    pb = boot()
    pb.button_press("b")
    ticks(pb, 12)
    assert pb.memory[SCREEN] != TITLE, "a held B waits longer than its grace"
    until(pb, BOSS, 120)
    pb.stop(save=False)
    # Ten frames before UP is too long.
    pb = boot()
    both(pb, 130, "b", 10)
    assert not index_up(pb) and pb.memory[SCREEN] != TITLE, "a late UP took B's Boss Rush away"
    pb.stop(save=False)
    print("[title-stage-warp] B alone is still Boss Rush, at once for a tap")


def test_long_start():
    """START acts on the press, and holding it does nothing more (#1817)."""
    pb = boot()
    pb.button_press("start")
    until(pb, CLASS_SELECT, 12)
    assert watch(pb, 400) == {CLASS_SELECT}, "a long START did something"
    pb.button_release("start")
    assert watch(pb, 30) == {CLASS_SELECT}
    assert pb.memory[symbol("title_stage_warp")] == 0xFF
    pb.stop(save=False)

    # The way back to the title from anywhere (#1717) has B in it, not UP.
    pb = boot()
    new_run(pb)
    for key in ("start", "select", "a", "b"):
        pb.button_press(key)
    ticks(pb, 200)                          # it waits for all four to go up
    for key in ("start", "select", "a", "b"):
        pb.button_release(key)
        ticks(pb, 2)
    until(pb, TITLE, 120)
    assert watch(pb, 200) == {TITLE}, "START, SELECT, A and B acted on the title"
    pb.stop(save=False)
    print("[title-stage-warp] a long START is one START; the four-button reset stays on the title")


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
            both(pb, 170)
            let_go(pb)
            ticks(pb, 8)
            assert index_up(pb), "no index with a suspended run"
            press(pb, "b", 45)
            assert title_page(pb) == clean, "the CONTINUE title came back changed"
            both(pb, 60)                    # and after a hold let go
            let_go(pb)
            ticks(pb, 8)
        press(pb, "a")
        until(pb, ROOM)
        got = bytes(pb.memory[symbol("run_state") + i] for i in range(2, 6))
        assert got == want, "A did not continue the suspended run"
        if held:
            ticks(pb, 90)
            assert pb.memory[SCREEN] == ROOM
        pb.stop(save=False)
    print("[title-stage-warp] CONTINUE: as before, after the index, and after a dropped hold")


def main():
    test_hold()
    test_b_alone()
    test_long_start()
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

    print("[title-stage-warp] PASS UP and B hold, code, cancel, all 9 stages, class/Easy flow, progression")


if __name__ == "__main__":
    main()
