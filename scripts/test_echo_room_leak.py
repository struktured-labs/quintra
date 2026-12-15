#!/usr/bin/env python3
"""An Aether Lattice echo never follows the hero into another room.

#1248, QA sweep (stages 1-3, beta113): Easy Vespine, seed 0x1A2B3C4D, stage 3. The
hero left the deep-switch room (an Aether Lattice row at (4,7) (8,9) (12,7)
(16,9)) while its echo was still pending. room.c only ticks puzzles in a
puzzle room, so the echo froze through the plain rooms between and resumed
on entering the stage's Sun Lattice Trial (room 50). There it flashed and
painted its note plates into the new room's tilemap. The plate at (16,9)
sat on the beam between two vanes, so the lattice stayed dark with every
vane at its solved angle, and the room stayed locked for 3,000+ frames.

The test boots stage 3, plants that pending echo (the row, its phrase,
ECHO_REST) and crosses a real maze edge into the Trial. The echo must be
idle on arrival and, 300 frames on, no note plate may stand in the room.
"""

import test_puzzles as tp

ROW = ((4, 7), (8, 9), (12, 7), (16, 9))   # rune_row.c row_x / row_y
NOTE_TILES = range(111, 122)              # BGT_NOTE_0 .. BGT_NOTE_FLASH
ECHO_REST = 1


def sym(name):
    return tp.addr(name)


PLANTED = []


def plant_echo(pb):
    PLANTED.append(pb.memory[tp.RS + 1])
    m = pb.memory
    for i, (x, y) in enumerate(ROW):
        m[sym("_room_rune_x") + i] = x
        m[sym("_room_rune_y") + i] = y
        m[sym("_room_rune_pitch") + i] = i
    m[sym("_room_rune_count")] = 4
    for i, p in enumerate((0, 2, 1, 3)):
        m[sym("_room_row_phrase") + i] = p
    m[sym("_room_row_len")] = 4
    m[sym("_room_echo_mode")] = ECHO_REST


def main():
    pb = tp.enter_mission_cell(3, "trial", want_kind=tp.slh.PUZZLE_SUN_LATTICE,
                               before_cross=plant_echo)
    m = pb.memory
    assert PLANTED, "the Trial was the boot room: no edge crossed, nothing planted"
    assert m[tp.RS + 1] != PLANTED[0]
    assert m[tp.KIND] == tp.slh.PUZZLE_SUN_LATTICE, \
        f"stage 3 Trial is kind {m[tp.KIND]}, not Sun Lattice"
    assert m[tp.LOCKED] == 1
    tp.clear_hostiles(pb)
    echo = m[sym("_room_echo_mode")]
    for _ in range(300):
        pb.tick()
    tiles = tp.tilemap(pb)
    notes = [(i % 20, i // 20, t) for i, t in enumerate(tiles) if t in NOTE_TILES]
    pb.stop(save=False)
    assert not notes, (f"an echo from another room painted note plates into the Sun Lattice "
                       f"(echo mode {echo} on arrival): {notes}")
    assert echo == 0, f"the old room's echo was still live on arrival (mode {echo})"
    print("[echo-room-leak] PASS a pending Aether Lattice echo is cancelled on room entry; "
          "no note plate lands in the stage 3 Sun Lattice Trial")


if __name__ == "__main__":
    main()
