#!/usr/bin/env python3
"""A closed Law gate says what it is, and the Compass key earns its place.

#271: a closed Law Lock gate is a solid pillar pair in a doorway. Pushing
into it did nothing, so it read as a mystery door. The HUD now says LAW.
#266: the Compass printed a bare "LAW" in the corner whenever the dungeon
had a Law gate, even with nothing on the map in that colour. The key now
has a corridor swatch and appears only once a gated corridor (both rooms
known) or an altar is charted.

Replay: stage 3, seed 0xCAFE1234. Cell 7's west doorway is a gate that is
closed on arrival; it joins cells 7 and 8.
"""
from quintra_topology import STAGE_START
from test_compass_map import close_compass, map_tile, open_compass
from test_stage_archetypes import EN, PL, RS, TM, addr, generated_room, put16

SEED, STAGE, CELL, OTHER = 0xCAFE1234, 2, 7, 8
SCREEN = addr("_loop_current_screen")
CLOSED = addr("_law_lock_closed_dirs")
WIN = 0x9C00
BGT_PILLAR, HUD_BLANK = 21, 8
L, A, W, PATH_H = 81, 84, 80, 53
LAW_WORD = (HUD_BLANK, L, A, W, HUD_BLANK, HUD_BLANK)   # centred in the lane
LAW_KEY = [PATH_H, L, A, W]
DIR_W = 3
SEEN_LO, SEEN_HI = 20, 29


def notice(pb):
    return tuple(pb.memory[0, WIN + 10 + i] for i in range(6))


def hold(pb, x, y, button, frames):
    seen = False
    pb.button_press(button)
    for _ in range(frames):
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
        pb.memory[PL + 15] = 200
        pb.tick()
        seen = seen or notice(pb) == LAW_WORD
    pb.button_release(button)
    return seen


def key(pb):
    return [map_tile(pb, 15 + i, 16) for i in range(4)]


def key_attrs(pb):
    return {pb.memory[1, 0x9800 + 16 * 32 + 15 + i] & 7 for i in range(4)}


def main():
    pb = generated_room(STAGE, SEED, local_room=CELL, keep_running=True)
    for i in range(32):
        if pb.memory[EN + i * 28] == 2:
            pb.memory[EN + i * 28] = pb.memory[EN + i * 28 + 1] = 0
    for _ in range(20):
        pb.tick()
    assert pb.memory[CLOSED] & (1 << DIR_W), (
        f"replay room has no closed west gate: {pb.memory[CLOSED]:#x}")
    assert pb.memory[TM + 8 * 20] == pb.memory[TM + 9 * 20] == BGT_PILLAR

    # Pushing somewhere else in the room says nothing.
    assert not hold(pb, 80, 60, "left", 40), "LAW shown away from the gate"
    # Pushing into the closed gate names it, and the gate stays shut.
    assert hold(pb, 12, 60, "left", 60), (
        f"pushing into a closed Law gate did not say LAW: {notice(pb)}")
    assert pb.memory[RS + 1] == STAGE_START[STAGE] + CELL, "walked through it"
    assert pb.memory[TM + 8 * 20] == BGT_PILLAR
    for _ in range(200):                  # let the notice lane clear
        pb.memory[PL + 15] = 200
        pb.tick()

    # Compass: only this room known. Nothing wears a Law colour: no key.
    pb.memory[RS + SEEN_LO] = 1 << CELL
    pb.memory[RS + SEEN_HI] = 0
    open_compass(pb, SCREEN)
    assert key(pb) != LAW_KEY and L not in key(pb), (
        f"LAW key shown with no gate or altar on the map: {key(pb)}")
    close_compass(pb, SCREEN, PL)

    # Both rooms of the gated corridor known: the key appears, with its
    # swatch, on one Law palette.
    pb.memory[RS + SEEN_HI] = 1 << (OTHER - 8)
    open_compass(pb, SCREEN)
    assert key(pb) == LAW_KEY, f"LAW key missing or wrong: {key(pb)}"
    assert len(key_attrs(pb)) == 1 and key_attrs(pb) <= {3, 4}, key_attrs(pb)
    close_compass(pb, SCREEN, PL)
    pb.stop(save=False)
    print("[law-lock-readable] PASS closed gate says LAW when pushed (and "
          "only there); Compass key with swatch appears once the gated "
          "corridor is charted")


if __name__ == "__main__":
    main()
