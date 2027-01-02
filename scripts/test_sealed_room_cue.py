#!/usr/bin/env python3
"""#2077: a combat-sealed room says why its doors stay shut.

Carmelo (beta261, stage 1, Vespine) could not find a way to the "!" room. The
route was there; his wide 31x31 room was combat-sealed with 17 hostiles left,
most of them Flutterbats frozen off camera in far pockets (a scrolling room
only runs the bodies near its view), and pushing into the barred door only
thudded.

This replays his layout (stage 1, local cell 1, run seed 7b08e7a2, from the
repro state unreachable-bang-room-2210.ss9), kills every hostile in view at a
forward door so only the frozen ones remain, and pushes into that door:
  * the door still holds (no skip) and the room stays sealed,
  * the HUD shows FOES with the hostiles left,
  * four frozen bodies are roused into the view, each on floor the hero can
    walk to, on its own spot, 32 px or more from the hero, and none is lost.
"""
import os
import re
from pathlib import Path

from quintra_topology import dungeon_predecessor, dungeon_size
from test_stage_archetypes import EN, PL, ROM, RS, TM, generated_room, put16

ROOT = Path(__file__).resolve().parent.parent
NOI = ROM.with_suffix(".noi").read_text()
SEED, STAGE, CELL = 0x7B08E7A2, 0, 1
ROOM_W, ROOM_H, WIDE = 20, 17, 31
VIEW_W, VIEW_H = 160, 136
ENT, ENT_ENEMY = 28, 2
EF_ACTIVE, EF_ALIVE, EF_ON_SCREEN = 0x01, 0x02, 0x04
BGT_DOOR = 3
# Floor a body may stand on (test_dungeon_districts.PASSABLE, less the door).
FLOOR = {1, 19, 20, 23, 31, 33, 34, 105, 106}
# F O E S in the HUD room-safe glyphs (render/tiles.h).
FOES = (78, 89, 86, 93)
SHOTS = Path(os.environ.get("SEALED_CUE_SHOTS", ROOT / "tmp"))


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(name)
    return int(match.group(1), 16)


SEALED, TICKS, WORLD_W, WORLD_H, CAM_X, CAM_Y, EXT, BOTTOM = map(addr, (
    "_room_combat_sealed", "_hud_notice_ticks",
    "_room_world_width", "_room_world_height",
    "_room_camera_x", "_room_camera_y",
    "_room_world_extension", "_room_world_bottom"))
LOOP = addr("_loop_frame_counter")   # ++ once per finished game loop
HUD_DIGIT_0 = 9    # render/tiles.h: tiles 9..18 are 0..9


def get16(pb, at):
    value = pb.memory[at] | pb.memory[at + 1] << 8
    return value - 0x10000 if value & 0x8000 else value


def field(pb):
    rows = []
    for y in range(WIDE):
        row = []
        for x in range(WIDE):
            if y < ROOM_H and x < ROOM_W:
                v = pb.memory[TM + y * ROOM_W + x]
            elif y < ROOM_H:
                v = pb.memory[EXT + y * (WIDE - ROOM_W) + x - ROOM_W]
            else:
                v = pb.memory[BOTTOM + (y - ROOM_H) * WIDE + x]
            row.append(v & 0x7F)
        rows.append(row)
    return rows


def hostiles(pb):
    out = []
    for slot in range(32):
        base = EN + slot * ENT
        flags = pb.memory[base + 1]
        if (pb.memory[base] == ENT_ENEMY
                and flags & (EF_ACTIVE | EF_ALIVE) == EF_ACTIVE | EF_ALIVE):
            out.append((slot, get16(pb, base + 3), get16(pb, base + 7),
                        bool(flags & EF_ON_SCREEN)))
    return out


def hero_reach(tiles, px, py):
    """Tile origins of every 16x16 body the hero can walk to (2x2 open
    tiles, doors included), flooded from the tiles under the hero."""
    walk = FLOOR | {BGT_DOOR}

    def ok(x, y):
        return (0 <= x < WIDE - 1 and 0 <= y < WIDE - 1
                and all(tiles[ty][tx] in walk
                        for tx, ty in ((x, y), (x + 1, y),
                                       (x, y + 1), (x + 1, y + 1))))

    todo = [(x, y) for x in range(px // 8 - 1, px // 8 + 3)
            for y in range(py // 8 - 1, py // 8 + 3) if ok(x, y)]
    seen = set(todo)
    while todo:
        x, y = todo.pop()
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if p not in seen and ok(*p):
                seen.add(p)
                todo.append(p)
    return seen


def settle(pb, frames, hold=None):
    for _ in range(frames):
        pb.memory[PL + 2] = pb.memory[PL + 1]   # HP topped up
        pb.memory[PL + 15] = 120                # invulnerable
        if hold:
            put16(pb, PL + 9, hold[0])
            put16(pb, PL + 11, hold[1])
        pb.tick()


def foes_notice(pb):
    """The digits after F O E S on either BG map, or None."""
    for base in (0x9800, 0x9C00):
        for row in range(32):
            line = [pb.memory[base + row * 32 + c] for c in range(32)]
            for c in range(27):
                if tuple(line[c:c + 4]) == FOES:
                    digits = [t - HUD_DIGIT_0 for t in line[c + 4:c + 6]
                              if HUD_DIGIT_0 <= t <= HUD_DIGIT_0 + 9]
                    return int("".join(map(str, digits))) if digits else -1
    return None


def forward_door(pb, back_dir):
    """(direction, hero x, hero y, button) just inside a door that is not
    the way back. Directions: 0 N, 1 E, 2 S, 3 W."""
    tiles = field(pb)
    w, h = pb.memory[WORLD_W] // 8, pb.memory[WORLD_H] // 8
    sides = {
        0: [(x, 0) for x in range(w)], 1: [(w - 1, y) for y in range(h)],
        2: [(x, h - 1) for x in range(w)], 3: [(0, y) for y in range(h)],
    }
    for direction in (1, 2, 0, 3):
        if direction == back_dir:
            continue
        doors = [p for p in sides[direction] if tiles[p[1]][p[0]] == BGT_DOOR]
        if len(doors) < 2:
            continue
        x0, y0 = doors[0]
        if direction == 1:
            return direction, w * 8 - 24, y0 * 8 - 8, "right"
        if direction == 3:
            return direction, 8, y0 * 8 - 8, "left"
        if direction == 0:
            return direction, x0 * 8, 8, "up"
        return direction, x0 * 8, h * 8 - 24, "down"
    raise AssertionError(f"no forward door besides {back_dir}")


def main():
    size = dungeon_size(STAGE)
    _source, entered = dungeon_predecessor(CELL, size, SEED, STAGE)
    back_dir = (entered + 2) & 3
    pb = generated_room(STAGE, seed=SEED, local_room=CELL, keep_running=True)
    try:
        settle(pb, 60)
        room = pb.memory[RS + 1]
        assert pb.memory[WORLD_W] == 248 and pb.memory[WORLD_H] == 248, (
            "the repro cell is no longer a wide room: "
            f"{pb.memory[WORLD_W]}x{pb.memory[WORLD_H]}")
        assert pb.memory[SEALED] == 1, "the repro room no longer seals"
        start = hostiles(pb)
        assert len(start) >= 6, f"only {len(start)} hostiles in the repro room"

        direction, hx, hy, button = forward_door(pb, back_dir)
        settle(pb, 90, hold=(hx, hy))    # camera follows, far bodies freeze
        # Everything the hero can see is dead; only the frozen ones are left.
        for slot, _x, _y, seen in hostiles(pb):
            if seen:
                base = EN + slot * ENT
                pb.memory[base] = pb.memory[base + 1] = 0
        settle(pb, 4, hold=(hx, hy))
        frozen = hostiles(pb)
        assert frozen and not any(s for *_, s in frozen), (
            f"setup: {frozen} should all be frozen off camera")
        left = len(frozen)
        assert pb.memory[SEALED] == 1

        pb.button_press(button)
        notice = snap = None
        for _ in range(40):
            settle(pb, 1)
            if notice is None and pb.memory[TICKS]:
                notice = foes_notice(pb)
            # Judge the rouse as soon as it lands, before the woken bats
            # flutter off. The push that rouses can run past a frame
            # boundary, so let that game loop finish before reading.
            if snap is None and any(h[3] for h in hostiles(pb)):
                loop0 = get16(pb, LOOP)
                for _ in range(8):
                    if get16(pb, LOOP) != loop0:
                        break
                    settle(pb, 1)
                snap = (hostiles(pb), pb.memory[CAM_X], pb.memory[CAM_Y],
                        get16(pb, PL + 9), get16(pb, PL + 11))
        pb.button_release(button)
        settle(pb, 2)
        SHOTS.mkdir(exist_ok=True)
        pb.screen.image.save(SHOTS / "sealed-room-cue.png")

        assert pb.memory[RS + 1] == room, "a sealed door let the hero out"
        assert pb.memory[SEALED] == 1, "pushing a door unsealed the room"
        assert notice == left, (
            f"barred door said {notice!r}, want FOES {left}")
        assert len(hostiles(pb)) == left, "rousing lost or added bodies"
        assert snap is not None, (
            f"no frozen body was roused: {hostiles(pb)}")
        now, cam_x, cam_y, px, py = snap
        tiles = field(pb)
        reached = hero_reach(tiles, px, py)
        roused = [h for h in now if h[3]]
        want = min(4, left)
        assert len(roused) == want, (
            f"roused {len(roused)} of {left} frozen bodies (want {want}): {now}")
        for slot, x, y, _seen in roused:
            assert (cam_x <= x <= cam_x + VIEW_W - 16
                    and cam_y <= y <= cam_y + VIEW_H - 16), (
                f"slot {slot} roused to ({x},{y}), outside the view "
                f"at ({cam_x},{cam_y})")
            assert max(abs(x - px), abs(y - py)) >= 32, (
                f"slot {slot} roused onto the hero at ({x},{y})")
            for cx, cy in ((x + 1, y + 1), (x + 14, y + 1),
                           (x + 1, y + 14), (x + 14, y + 14)):
                t = tiles[cy // 8][cx // 8]
                assert t in FLOOR, (
                    f"slot {slot} roused onto tile {t} at ({x},{y})")
            assert any((tx, ty) in reached
                       for tx in (x // 8, (x + 7) // 8)
                       for ty in (y // 8, (y + 7) // 8)), (
                f"slot {slot} roused to ({x},{y}), off the hero's floor")
        spots = {(x, y) for _s, x, y, _v in roused}
        assert len(spots) == len(roused), f"two bodies share a spot: {roused}"
        in_view = roused
        print(f"[sealed-room-cue] PASS seed {SEED:08x} stage 1 cell {CELL}: "
              f"door {direction} held, FOES {left}, {len(in_view)} roused "
              f"into view (of {len(start)} at entry)")
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    main()
