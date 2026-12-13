#!/usr/bin/env python3
"""#1059: a Rift Ooze split never leaves a fragment inside a solid tile.

The split seeded both Blue Crawler fragments on the Ooze's top-left tile. An
Ooze killed with that tile inside a hedge row (stage-4 court, seed 0xFACEB00C)
left one fragment embedded: it could not move or be shot, and it held the
court's seal for the rest of the run.

  wall     the Ooze dies with its top-left tile in a pillar row: both
           fragments must land on legal ground and then move
  boxed    pillars everywhere within three tiles: no fragment is spawned
  backstop a live fragment put inside a pillar dissolves (does not hold the
           seal); the same fragment on open floor lives on (control)

  uv run --with "pyboy==2.7.0" python scripts/test_ooze_split_clear.py
"""
import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

FLOOR, PILLAR = 1, 21          # BGT_FLOOR, BGT_PILLAR (the court's hedge)
ENT, ENEMY, SHOT = 28, 2, 1    # entity size, ENT_ENEMY, ENT_PROJECTILE
RIFT_OOZE, BLUE_CRAWLER, OOZE_FRAGMENT = 15, 0, 0x4F
W, H = 20, 17


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


EN, TM, PL, HITSTOP, LFC = map(addr, (
    "_entities", "_room_tilemap", "_player", "_g_hitstop", "_loop_frame_counter"))
LARGE, WORLD_W, WORLD_H, CAM_X, CAM_Y = map(addr, (
    "_procgen_current_room_is_large", "_room_world_width", "_room_world_height",
    "_room_camera_x", "_room_camera_y"))


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def pos(pb, e):
    return (pb.memory[e + 3] | pb.memory[e + 4] << 8,
            pb.memory[e + 7] | pb.memory[e + 8] << 8)


def boot():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start")
    for _ in range(30):
        pb.tick()
    pb.button("a")
    for _ in range(240):
        pb.tick()
    return pb


def flat_room(pb, solid=()):
    """An empty floor room (plus `solid` tiles), the hero parked far away.
    Published twice, as test_ooze_cycle does, so a frame still holding the
    old room cannot overwrite it."""
    for _ in range(2):
        # The boot room can be a wide court, whose tile reads do not come
        # from _room_tilemap: make it one compact 20x17 screen.
        pb.memory[LARGE] = 0
        pb.memory[WORLD_W], pb.memory[WORLD_H] = 160, 136
        pb.memory[CAM_X] = pb.memory[CAM_Y] = 0
        pb.memory[0xFF43] = pb.memory[0xFF42] = 0
        for i in range(ENT * 32):
            pb.memory[EN + i] = 0
        for i in range(W * H):
            pb.memory[TM + i] = FLOOR
        for tx, ty in solid:
            pb.memory[TM + ty * W + tx] = PILLAR
        pb.memory[PL + 2] = 20
        pb.memory[PL + 15] = 255
        put16(pb, PL + 9, 16)
        put16(pb, PL + 11, 112)
        for _ in range(4):
            pb.tick()


def kill_ooze(pb, x, y):
    """An Ooze at pixel (x, y) and a lethal shot on it, as test_ooze_cycle."""
    ooze, shot = EN, EN + ENT
    pb.memory[ooze] = ENEMY
    pb.memory[ooze + 1] = 7
    put_fix8(pb, ooze + 2, x)
    put_fix8(pb, ooze + 6, y)
    pb.memory[ooze + 14] = 1
    pb.memory[ooze + 16] = 30
    pb.memory[ooze + 17] = RIFT_OOZE
    pb.memory[ooze + 25] = 0x66
    pb.memory[ooze + 27] = 1
    pb.memory[shot] = SHOT
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, x)
    put_fix8(pb, shot + 6, y)
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 10
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 27] = 1
    pb.memory[HITSTOP] = 0
    # The fragment search can outlast a frame (up to 49 poses, each the full
    # collision predicate): read the result only once the main loop has
    # moved on twice, never mid-search.
    start = pb.memory[LFC]
    for _ in range(30):
        pb.tick()
        pb.memory[HITSTOP] = 0
        if (pb.memory[LFC] - start) & 0xFF >= 2:
            return
    raise AssertionError("the main loop did not move on after the kill")


def fragments(pb):
    return [EN + i * ENT for i in range(32)
            if pb.memory[EN + i * ENT] == ENEMY and pb.memory[EN + i * ENT + 1] & 1
            and pb.memory[EN + i * ENT + 17] == BLUE_CRAWLER]


def in_solid(pb, e):
    """Any of the fragment's four 8x8 body corners on a pillar tile."""
    x, y = pos(pb, e)
    for px, py in ((x + 1, y + 1), (x + 6, y + 1), (x + 1, y + 6), (x + 6, y + 6)):
        tx, ty = px >> 3, py >> 3
        if tx < W and ty < H and pb.memory[TM + ty * W + tx] == PILLAR:
            return True
    return False


def wall_arm(pb):
    # Row 4 (y 32-39) is a pillar row; the Ooze at y=38 has its top-left
    # tile (10, 4) inside it, its body below, as in the stage-4 court.
    flat_room(pb, solid=[(tx, 4) for tx in range(W)])
    kill_ooze(pb, 80, 38)
    frags = fragments(pb)
    assert len(frags) == 2, f"wall: the Ooze split into {len(frags)} fragments, want 2"
    start = {e: pos(pb, e) for e in frags}
    for f in range(120):
        pb.memory[HITSTOP] = 0
        pb.tick()
        for e in fragments(pb):
            assert not in_solid(pb, e), (
                f"wall: fragment slot {(e - EN) // ENT} inside the pillar row at"
                f" {pos(pb, e)} (frame {f})")
    moved = [e for e in frags if pos(pb, e) != start[e]]
    assert moved, f"wall: no fragment moved in 120 frames: {start}"
    print(f"  wall: both fragments landed clear of the pillar row"
          f" ({sorted(start.values())}) and moved")


def boxed_arm(pb):
    # Pillars on every tile within three of the Ooze's tile (10, 6) except
    # that tile: no legal pose exists, so the split must not place a body.
    solid = [(tx, ty) for tx in range(6, 15) for ty in range(2, 11) if (tx, ty) != (10, 6)]
    flat_room(pb, solid=solid)
    # Phase the loop counter so the embedded-fragment backstop (slot ^ frame
    # low nibble == 0) cannot run in the next frames: this arm is about the
    # split's own placement, not the backstop.
    pb.memory[LFC] = 0x08
    kill_ooze(pb, 80, 48)
    frags = fragments(pb)
    assert not frags, (f"boxed: {len(frags)} fragment(s) spawned with no legal"
                       f" tile in reach: {[pos(pb, e) for e in frags]}")
    print("  boxed: no legal tile within three tiles, no fragment spawned")


def place_fragment(pb, slot, x, y):
    e = EN + slot * ENT
    pb.memory[e] = ENEMY
    pb.memory[e + 1] = 7
    put_fix8(pb, e + 2, x)
    put_fix8(pb, e + 6, y)
    pb.memory[e + 14] = 2
    pb.memory[e + 17] = BLUE_CRAWLER
    pb.memory[e + 18] = 0
    pb.memory[e + 19] = OOZE_FRAGMENT
    pb.memory[e + 25] = 0x66
    pb.memory[e + 27] = 1
    return e


def backstop_arm(pb):
    flat_room(pb, solid=[(tx, ty) for tx in range(12, 16) for ty in range(4, 8)])
    stuck = place_fragment(pb, 3, 104, 40)   # inside the pillar block
    free = place_fragment(pb, 5, 40, 88)     # open floor, the control
    for _ in range(40):
        pb.memory[HITSTOP] = 0
        pb.tick()
    alive = fragments(pb)
    assert stuck not in alive, "backstop: a fragment inside a pillar still lives (holds the seal)"
    assert free in alive, "backstop: a fragment on open floor was dissolved too"
    print("  backstop: an embedded fragment dissolves within 40 frames;"
          " one on open floor lives")


def main():
    pb = boot()
    try:
        wall_arm(pb)
        boxed_arm(pb)
        backstop_arm(pb)
    finally:
        pb.stop(save=False)
    print("[ooze-split] PASS fragments land on legal tiles or not at all;"
          " an embedded one dissolves")
    return 0


if __name__ == "__main__":
    sys.exit(main())
