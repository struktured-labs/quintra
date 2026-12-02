#!/usr/bin/env python3
"""Live-ROM contract: attacks, hostile fire, and terrain share world rules."""

import re
from pathlib import Path

from pyboy import PyBoy
from make_stage_states import cross_graph_edge, normalize_compact_source
from quintra_topology import STAGE_START, dungeon_predecessor, dungeon_size

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(name)
    return int(m.group(1), 16)


PLAYER, ENTITIES, SCREEN, TILEMAP, RUN, PUZZLE, PHASE_BIT = map(addr, (
    "_player", "_entities", "_loop_current_screen", "_room_tilemap",
    "_run_state", "_room_puzzle_kind", "_room_puzzle_phase_bit"))
ROW_LEN, ROW_PHRASE, ROW_PROGRESS, ECHO_MODE, RUNE_X, RUNE_Y = map(addr, (
    "_room_row_len", "_room_row_phrase", "_room_row_progress",
    "_room_echo_mode", "_room_rune_x", "_room_rune_y"))
RS_DEEP_SWITCH = 44  # run_state.mission_deep_switch_cell


def press(pb, button, held=5, released=6):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def boot():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    pb.tick(240)
    press(pb, "start")
    pb.tick(30)
    press(pb, "a")
    pb.tick(90)
    assert pb.memory[SCREEN] == 5
    return pb


def put16(pb, at, value):
    pb.memory[at] = value & 0xFF
    pb.memory[at + 1] = (value >> 8) & 0xFF


def clear_entities(pb):
    for i in range(32 * 28):
        pb.memory[ENTITIES + i] = 0


def projectile(pb, slot, player_owned, x, y, damage=2, element=0, physical=0):
    e = ENTITIES + slot * 28
    pb.memory[e] = 1
    pb.memory[e + 1] = 0x13 if player_owned else 0x03
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 10] = 0
    pb.memory[e + 11] = 0
    pb.memory[e + 12] = 28
    pb.memory[e + 14] = 2
    pb.memory[e + 16] = 30
    pb.memory[e + 18] = element
    pb.memory[e + 19] = physical
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = damage
    return e


def enter_deep_switch(pb):
    """Cross the real maze edge into this run's deep-switch rune room."""
    seed = sum(pb.memory[RUN + 2 + i] << (8 * i) for i in range(4))
    target = pb.memory[RUN + RS_DEEP_SWITCH]
    source, direction = dungeon_predecessor(target, dungeon_size(0), seed, 0)
    clear_entities(pb)
    pb.memory[addr("_room_combat_sealed")] = 0
    pb.memory[addr("_room_puzzle_locked")] = 0
    pb.memory[RUN + 1] = STAGE_START[0] + source
    normalize_compact_source(pb, {name: addr(name) for name in (
        "_procgen_current_room_is_large", "_room_world_width",
        "_room_world_height", "_room_camera_x", "_room_camera_y")})
    name = ("up", "right", "down", "left")[direction]
    cross_graph_edge(pb, PLAYER, TILEMAP, name)
    for _ in range(180):
        pb.memory[PLAYER + 15] = 120
        pb.tick()
        if pb.memory[RUN + 1] == STAGE_START[0] + target:
            break
    pb.button_release(name)
    assert pb.memory[RUN + 1] == STAGE_START[0] + target, (
        f"could not enter deep switch {target} from {source}")
    pb.tick(60)
    assert pb.memory[PUZZLE] == 3, (
        f"deep switch room has puzzle kind {pb.memory[PUZZLE]}")


def zap_plate(pb, note):
    """One player lightning bolt resting on rune plate ``note``."""
    clear_entities(pb)
    pb.memory[PLAYER + 15] = 60
    projectile(pb, 0, True, pb.memory[RUNE_X + note] * 8,
               pb.memory[RUNE_Y + note] * 8, element=4)
    pb.tick(10)


def terrain_probe(pb, tile, element, expected):
    # Direct WRAM construction can land while the cartridge still has the old
    # slot cached inside a nested update. Retire that frame, then republish the
    # clean table at an ordinary game-loop boundary before installing the
    # synthetic projectile fixture.
    clear_entities(pb)
    pb.tick(4)
    clear_entities(pb)
    tx, ty = 10, 8
    pb.memory[TILEMAP + ty * 20 + tx] = tile
    shot = projectile(pb, 0, True, tx * 8, ty * 8, element=element)
    pb.tick(10)
    assert pb.memory[TILEMAP + ty * 20 + tx] == expected, (
        f"element {element} left tile {tile} unchanged")


def main():
    pb = boot()
    # Fire burns solid trees to searchable rubble; ice bridges spikes.
    terrain_probe(pb, tile=39, element=1, expected=23)
    terrain_probe(pb, tile=31, element=2, expected=19)

    # Tile mutation waits for real VBlank.  Let the banked helper return and
    # retire its original slot before reusing slot zero for the next fixture.
    pb.tick(20)

    # Heavy hostile fire destroys its own cover rather than dying harmlessly.
    clear_entities(pb)
    pb.memory[PUZZLE] = 0
    pb.memory[TILEMAP + 8 * 20 + 10] = 32  # BGT_POT
    # Fixtures are injected asynchronously into a running ROM.  If this lands
    # between the room's update and combat phases, do not let the synthetic
    # stationary shot hit the champion before its next terrain update.
    pb.memory[PLAYER + 15] = 60  # player.iframes
    hostile = projectile(pb, 0, False, 80, 64, damage=2)
    pb.tick(10)
    assert pb.memory[TILEMAP + 8 * 20 + 10] == 1, "enemy fire did not break pot"
    assert not (pb.memory[hostile + 1] & 1), "cover-breaking shot stayed alive"

    # A physical A hitbox cuts an overlapping hostile bullet and retains one
    # pierce, giving melee a world-rule defense rather than a bespoke shield.
    clear_entities(pb)
    blade = projectile(pb, 0, True, 72, 64, damage=3, physical=1)
    shot = projectile(pb, 1, False, 72, 64, damage=2)
    pb.tick(8)
    assert not (pb.memory[shot + 1] & 1), "physical strike did not cut hostile shot"
    assert pb.memory[blade + 1] & 1, "two-pierce blade was wrongly consumed"
    assert pb.memory[blade + 14] == 1, "bullet cut did not spend one blade pierce"

    # Lightning throws a phase switch from range. The switch is now a rune
    # row (rune_row.c): while unsolved each bolt is one remote note press, so
    # striking the phrase in order opens the phase, and once earned a bolt is
    # the remote close/reopen tool. The phrase, its bit and the "earned"
    # latch are prepared only by a real deep-switch room, so enter one.
    # Last: this leaves the foyer, whose open floor the fixtures above use.
    enter_deep_switch(pb)
    bit = pb.memory[PHASE_BIT]
    assert bit and not pb.memory[RUN + 28] & bit, "deep switch began solved"
    for _ in range(600):  # the room first echoes its phrase; presses wait
        if pb.memory[ECHO_MODE] == 0:
            break
        pb.tick()
    assert pb.memory[ECHO_MODE] == 0, "rune phrase echo never finished"
    length = pb.memory[ROW_LEN]
    phrase = [pb.memory[ROW_PHRASE + i] for i in range(length)]
    for step, note in enumerate(phrase):
        zap_plate(pb, note)
        if step + 1 < length:
            assert pb.memory[ROW_PROGRESS] == step + 1, (
                f"lightning note {step} ({note}) of {phrase} was not pressed: "
                f"progress={pb.memory[ROW_PROGRESS]}")
    assert pb.memory[RUN + 28] & bit, (
        f"lightning phrase {phrase} did not open remote phase state")
    zap_plate(pb, phrase[0])
    assert not pb.memory[RUN + 28] & bit, (
        "lightning did not close the earned phase switch remotely")
    pb.stop(save=False)
    print("[world-interactions] PASS elements, destructive fire, bullet cutting, "
          f"and a {length}-note lightning phrase that opens and remotely "
          "closes the deep switch")


if __name__ == "__main__":
    main()
