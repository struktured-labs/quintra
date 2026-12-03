#!/usr/bin/env python3
"""Leaving the village or entering a stage asks first (#282).

A playtest left the village by accident: walking toward the north-gate NPC
crossed straight into Frost Vault. Walking onto the village's north gate or a
Riftwild dungeon arch now shows a destination prompt and commits only after
two A presses. Any other press, or stepping off, keeps the hero where they are.

Checks, on a real post-stage-3 village built through the cartridge:
  * the north-gate Waykeeper can be talked to on the way to the gate;
  * walking onto the gate shows "LEAVE VILLAGE / ENTER FROST VAULT";
  * one A arms the prompt but does not leave;
  * A then A leaves into Frost Vault;
  * A then B, and A then walking away, both stay in the village, and the
    prompt returns after stepping off and back on;
then the post-stage-6 village names Golden Temple, and a post-stage-4
Riftwild arch prompts "LEAVE RIFTWILD / ENTER TOXIC MIRE" with the same rules.

Set QUINTRA_EXIT_CAPTURES=<dir> to save 3x PNGs of the village prompt
(unarmed, armed), the Riftwild arch prompt, and the Waykeeper's dialogue.
"""
import io
import os
import re
import sys
from pathlib import Path

import make_stage_states as mss
from quintra_exit_confirm import WY, WY_HUD, WY_PROMPT, press_a
from quintra_topology import STAGE_START, VILLAGE_ROOM

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
CAPTURES = os.environ.get("QUINTRA_EXIT_CAPTURES")

PICKUP_WAYKEEPER = 15
SCREEN_ROOM, SCREEN_DIALOG = 5, 10
BGT_PORTAL = 34
WIN_MAP = 0x9C00


def sym(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


ADDRS = mss.symbol_addresses(ROM)
RS, PL = ADDRS["_run_state"], ADDRS["_player"]
TILEMAP, SCREEN = ADDRS["_room_tilemap"], ADDRS["_loop_current_screen"]
EXIT_CONFIRM = sym("_exit_confirm")
DIALOG_KIND = sym("_dialog_kind")


def glyph_table():
    """Window tile id -> letter, from the cartridge's own header values."""
    text = (ROOT / "src/render/tiles.h").read_text()
    table = {}
    for m in re.finditer(r"#define (BGT_AREA_|HUD_STATUS_)([A-Z]+)\s+(\d+)", text):
        if len(m.group(2)) == 1:
            table[int(m.group(3))] = m.group(2)
    blank = int(re.search(r"#define HUD_BLANK\s+(\d+)", text).group(1))
    table[blank] = " "
    return table


GLYPHS = glyph_table()

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def tick(pb, n=1):
    for _ in range(n):
        pb.tick()


def prompt_lines(pb):
    pb.memory[0xFF4F] = 0
    lines = []
    for row in (1, 2, 3):
        base = WIN_MAP + row * 32
        lines.append("".join(GLYPHS.get(pb.memory[base + i], "?")
                             for i in range(20)).strip())
    return lines


def capture(pb, name):
    if not CAPTURES:
        return
    out = Path(CAPTURES)
    out.mkdir(parents=True, exist_ok=True)
    pb.screen.image.resize((480, 432), 0).save(out / f"{name}.png")


def snapshot(pb):
    buf = io.BytesIO()
    pb.save_state(buf)
    return buf


def restore(pb, buf):
    buf.seek(0)
    pb.load_state(buf)


def hold(pb, button, frames):
    pb.button_press(button)
    tick(pb, frames)
    pb.button_release(button)


def place(pb, x, y):
    mss.put16(pb, PL + 9, x)
    mss.put16(pb, PL + 11, y)


def room(pb):
    return pb.memory[RS + 1]


def walk_to_north_gate(pb):
    """From the square's centre lane, walk up onto the north gate."""
    place(pb, 72, 30)
    hold(pb, "up", 45)
    tick(pb, 4)


def village_cases(pb, after_stage, name, captures):
    village = VILLAGE_ROOM[after_stage]
    next_stage = STAGE_START[after_stage]
    next_end = STAGE_START[after_stage + 1] if after_stage + 1 < len(STAGE_START) else 256
    label = f"village {after_stage // 3}"
    check(room(pb) == village and pb.memory[RS + 19] == 0,
          f"{label}: starts in the arrival square")
    start = snapshot(pb)

    # The north-gate Waykeeper stands between the square and the gate. Walk
    # up the centre lane toward it and talk before any prompt can appear.
    if captures:
        place(pb, 76, 60)
        hold(pb, "up", 16)          # stop just below the Waykeeper
        tick(pb, 2)
        check(pb.memory[WY] == WY_HUD and pb.memory[EXIT_CONFIRM] == 0,
              f"{label}: no prompt while approaching the Waykeeper")
        press_a(pb)
        tick(pb, 30)
        check(pb.memory[SCREEN] == SCREEN_DIALOG
              and pb.memory[DIALOG_KIND] == PICKUP_WAYKEEPER,
              f"{label}: the north-gate Waykeeper talks (screen "
              f"{pb.memory[SCREEN]}, speaker {pb.memory[DIALOG_KIND]})")
        check(room(pb) == village, f"{label}: talking did not leave the village")
        capture(pb, "waykeeper_talk")
        restore(pb, start)

    # Walking onto the gate shows the prompt and holds the hero there.
    walk_to_north_gate(pb)
    pb.button_press("up")           # keep pushing into the gate
    tick(pb, 60)
    pb.button_release("up")
    tick(pb, 2)
    lines = prompt_lines(pb)
    check(room(pb) == village and pb.memory[WY] == WY_PROMPT,
          f"{label}: walking onto the gate shows the prompt and stays "
          f"(room {room(pb)}, WY {pb.memory[WY]})")
    check(lines == ["LEAVE VILLAGE", f"ENTER {name}", "PRESS A TWICE"],
          f"{label}: unarmed prompt reads {lines}")
    if captures:
        capture(pb, "prompt_unarmed")
    on_gate = snapshot(pb)

    # One A arms but does not leave.
    press_a(pb)
    tick(pb, 120)
    lines = prompt_lines(pb)
    check(room(pb) == village and pb.memory[WY] == WY_PROMPT,
          f"{label}: a single A does not leave (room {room(pb)})")
    check(lines[2] == "PRESS A AGAIN", f"{label}: armed prompt reads {lines}")
    if captures:
        capture(pb, "prompt_armed")
    armed = snapshot(pb)

    # A then A leaves into the next stage.
    press_a(pb)
    for _ in range(240):
        tick(pb)
        if room(pb) != village and pb.memory[SCREEN] == SCREEN_ROOM:
            break
    check(next_stage <= room(pb) < next_end and not pb.memory[RS + 17],
          f"{label}: A then A enters {name} (room {room(pb)})")
    check(pb.memory[WY] == WY_HUD, f"{label}: the prompt closes on leaving")

    # A then B stays, even while still pushing into the gate.
    restore(pb, armed)
    hold(pb, "b", 3)
    pb.button_press("up")
    tick(pb, 90)
    pb.button_release("up")
    check(room(pb) == village and pb.memory[WY] == WY_HUD,
          f"{label}: A then B stays and hides the prompt "
          f"(room {room(pb)}, WY {pb.memory[WY]})")
    press_a(pb)
    press_a(pb)
    tick(pb, 60)
    check(room(pb) == village,
          f"{label}: after B, A presses at the gate do not leave")

    # A then walking away stays; stepping back on asks again from the top.
    restore(pb, armed)
    hold(pb, "down", 20)
    tick(pb, 30)
    check(room(pb) == village and pb.memory[WY] == WY_HUD
          and pb.memory[EXIT_CONFIRM] == 0 and pb.memory[PL + 11] > 0,
          f"{label}: A then walking away stays (room {room(pb)}, "
          f"y {pb.memory[PL + 11]})")
    hold(pb, "up", 40)
    tick(pb, 4)
    lines = prompt_lines(pb)
    check(room(pb) == village and pb.memory[WY] == WY_PROMPT
          and lines[2] == "PRESS A TWICE",
          f"{label}: stepping back on asks again, unarmed ({lines[2]})")
    press_a(pb)
    tick(pb, 30)
    check(room(pb) == village, f"{label}: re-asked prompt needs two A again")

    # A side step that leaves the gate also cancels.
    restore(pb, on_gate)
    hold(pb, "right", 24)
    tick(pb, 30)
    check(room(pb) == village and pb.memory[WY] == WY_HUD,
          f"{label}: stepping sideways off the gate stays")


def arch_case(pb, after_stage, name):
    """A waking Riftwild arch: the same prompt, from the Riftwild side."""
    label = f"Riftwild arch after stage {after_stage}"
    gate = mss.riftwild_gate_screen(after_stage)
    step = (after_stage - 1) % 3
    pb.memory[RS + 18] = gate
    pb.memory[RS + 47] |= 1 << (2 + step)     # its Warden is down
    for i in range(32):
        e = ADDRS["_entities"] + i * 28
        if pb.memory[e] == 2:
            pb.memory[e] = pb.memory[e + 1] = 0
    pb.memory[TILEMAP + 8 * mss.ROOM_W + 10] = BGT_PORTAL
    before = room(pb)
    place(pb, 72, 52)                          # feet on the arch tile
    tick(pb, 30)
    lines = prompt_lines(pb)
    check(pb.memory[RS + 17] == 1 and pb.memory[WY] == WY_PROMPT,
          f"{label}: stepping onto the arch shows the prompt and stays")
    check(lines == ["LEAVE RIFTWILD", f"ENTER {name}", "PRESS A TWICE"],
          f"{label}: prompt reads {lines}")
    capture(pb, "arch_prompt_unarmed")
    on_arch = snapshot(pb)

    press_a(pb)
    tick(pb, 60)
    check(pb.memory[RS + 17] == 1 and room(pb) == before,
          f"{label}: a single A does not enter")
    armed = snapshot(pb)
    press_a(pb)
    for _ in range(240):
        tick(pb)
        if not pb.memory[RS + 17]:
            break
    check(not pb.memory[RS + 17]
          and STAGE_START[after_stage] <= room(pb) < STAGE_START[after_stage + 1],
          f"{label}: A then A enters {name} (room {room(pb)})")

    restore(pb, armed)
    hold(pb, "b", 3)
    tick(pb, 60)
    check(pb.memory[RS + 17] == 1 and pb.memory[WY] == WY_HUD,
          f"{label}: A then B stays in the Riftwild")

    restore(pb, on_arch)
    press_a(pb)
    hold(pb, "left", 20)
    tick(pb, 30)
    check(pb.memory[RS + 17] == 1 and pb.memory[WY] == WY_HUD,
          f"{label}: A then walking away stays in the Riftwild")


def main():
    pb, _, _ = mss.boot_to_stage(ROM, ADDRS, 3, "normal", 0)
    mss.advance_to_village(pb, ADDRS, 3)
    village_cases(pb, 3, "FROST VAULT", captures=True)
    pb.stop(save=False)

    pb, _, _ = mss.boot_to_stage(ROM, ADDRS, 6, "normal", 0)
    mss.advance_to_village(pb, ADDRS, 6)
    village_cases(pb, 6, "GOLDEN TEMPLE", captures=False)
    pb.stop(save=False)

    pb, _, _ = mss.boot_to_stage(ROM, ADDRS, 4, "normal", 0)
    mss.advance_to_riftwild(pb, ADDRS, 4)
    arch_case(pb, 4, "TOXIC MIRE")
    pb.stop(save=False)

    if failures:
        print(f"\n{len(failures)} failure(s)")
        sys.exit(1)
    print("\nvillage exit confirm: all checks passed")


if __name__ == "__main__":
    main()
