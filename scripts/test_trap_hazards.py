#!/usr/bin/env python3
"""Room traps: pits kill unless you carry a second chance; wall spikes warn,
poke out of the wall, hurt, and pull back in.

Pits: walking into one on Normal with no Phoenix Thread is death. With a
Phoenix Thread it is used up, the hero wakes on solid ground with half
hearts. Corvin (flight) and Rift Hook holders cross. Easy loses one heart
and climbs out.

Wall spikes: a wall face warns (phase 1) before spikes jut out over the two
floor tiles beside it (phase 2), then the floor comes back (phase 0). A hero
standing there while the spikes are out takes damage.

Rooms are real generated dungeon cells (seed 0xCAFE1234); the trap state
lives at _reach_queue + 642 (src/game/trap_hazards.h).
"""
import hashlib
import json
from pathlib import Path

from test_stage_archetypes import ROM, RS, generated_room
from test_stage_events import PL, addr, clear_entities, put16, world_tile

BGT_FLOOR, BGT_SPIKES, BGT_PIT, BGT_ARROW_TRAP = 1, 31, 5, 125
BGT_FLOOR2, BGT_FLOOR3 = 19, 20  # cracked and pebbled floor
PHOENIX_THREAD = 33
INV = PL + 24
TRAP = addr("_reach_queue") + 642
SEED = 0xCAFE1234
# (bosses beaten, local cell) of rooms this seed fills with traps.
PIT_ROOM = (4, 8)      # two pits
WALL_ROOM = (4, 2)     # three wall traps
BOTH_ROOM = (6, 9)     # pits and wall traps together (Shadow Keep on)

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-hazards-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []


def get16(pb, address):
    value = pb.memory[address] | (pb.memory[address + 1] << 8)
    return value - 0x10000 if value & 0x8000 else value


def pit_tiles(pb):
    w, h = pb.memory[TRAP + 22], pb.memory[TRAP + 23]
    return [(x, y) for y in range(h) for x in range(w)
            if world_tile(pb, x, y) == BGT_PIT]


def pit_origins(tiles):
    found = set(tiles)
    origins = [(x, y) for x, y in tiles
               if (x - 1, y) not in found and (x, y - 1) not in found]
    for x, y in origins:
        block = {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)}
        assert block <= found, f"pit at {(x, y)} is not a whole 2x2 hole"
    assert len(origins) * 4 == len(tiles), f"stray pit tiles: {tiles}"
    return sorted(origins)


def feet_tile(pb):
    return world_tile(pb, (get16(pb, PL + 9) + 8) >> 3,
                      (get16(pb, PL + 11) + 12) >> 3)


def walk_into_pit(label, hero=0, gear=0, easy=0, phoenix=False):
    def probe(pb, _tiles):
        pits = pit_origins(pit_tiles(pb))
        assert pb.memory[TRAP + 4] == len(pits) >= 1, (label, pits)
        px, py = pits[0]
        clear_entities(pb)
        pb.memory[RS + 26] = easy
        pb.memory[PL] = hero
        pb.memory[PL + 44] = gear
        pb.memory[PL + 1] = 20
        pb.memory[PL + 2] = 20
        for i in range(16):
            pb.memory[INV + i] = 0xFF
        if phoenix:
            pb.memory[INV] = PHOENIX_THREAD
        # Stand three tiles left of the hole with feet on its upper row.
        put16(pb, PL + 9, (px - 3) * 8)
        put16(pb, PL + 11, py * 8 - 8)
        pb.memory[PL + 15] = 0
        for _ in range(8):
            pb.tick()
        pb.screen.image.save(str(out / f"{label}-before.png"))
        fell = crossed = False
        pb.button_press("right")
        for _ in range(120):
            pb.tick()
            clear_entities(pb)
            if pb.memory[PL + 2] < 20:
                fell = True
                break
            if get16(pb, PL + 9) >= (px + 2) * 8:
                crossed = True
                break
        pb.button_release("right")
        pb.tick(10)
        hp = pb.memory[PL + 2]
        record = dict(case=label, pit=(px, py), fell=fell, crossed=crossed,
                      hp=hp, phoenix_slot=pb.memory[INV],
                      feet_tile=feet_tile(pb),
                      hero=(get16(pb, PL + 9), get16(pb, PL + 11)))
        records.append(record)
        pb.screen.image.save(str(out / f"{label}-after.png"))
        if hero == 2 or gear:
            assert crossed and not fell and hp == 20, record
        elif phoenix:
            assert fell and hp == 10, record
            assert pb.memory[INV] == 0xFF, record
            assert record["feet_tile"] != BGT_PIT, record
        elif easy:
            assert fell and hp == 18 and record["feet_tile"] != BGT_PIT, record
        if (easy or phoenix) and hero != 2 and not gear:
            # Back on the side they came from, never across (#1929).
            assert record["hero"][0] + 8 < px * 8, record
        if not (hero == 2 or gear or phoenix or easy):
            assert fell and hp == 0, record
    generated_room(PIT_ROOM[0], seed=SEED, local_room=PIT_ROOM[1],
                   probe=probe)


def teeter():
    """#1929: the lip holds. A brush past a pit is safe however often, a slow
    push still falls, and nobody runs across."""
    def probe(pb, _tiles):
        px, py = pit_origins(pit_tiles(pb))[0]
        m = pb.memory

        def stand():
            clear_entities(pb)
            m[RS + 26] = m[PL] = m[PL + 44] = 0
            m[PL + 1] = m[PL + 2] = 20
            for i in range(16):
                m[INV + i] = 0xFF
            put16(pb, PL + 9, (px - 3) * 8)
            put16(pb, PL + 11, py * 8 - 8)
            pb.tick(100)                     # any teeter drains

        def push(limit):
            """Ticks from the first one at the lip to the fall, or None."""
            at = None
            for n in range(limit):
                clear_entities(pb)
                pb.tick()
                assert get16(pb, PL + 9) < (px + 1) * 8, "ran over the pit"
                if m[TRAP + 24] & 0x80 and at is None:
                    at = n
                if m[PL + 2] == 0:
                    return n - at
            return None

        for _ in range(4):
            stand()
            pb.button_press("right")
            while not m[TRAP + 24] & 0x80:
                clear_entities(pb)
                pb.tick()
            fell = push(12)
            pb.button_release("right")
            pb.button_press("left")
            pb.tick(20)
            pb.button_release("left")
            assert fell is None and m[PL + 2] == 20, "a brush past the pit was a fall"
            assert feet_tile(pb) != BGT_PIT
        stand()
        pb.button_press("right")
        n = push(200)
        pb.button_release("right")
        assert n is not None and 20 <= n <= 60, f"holding on fell after {n} ticks"
        records.append(dict(case="teeter", ticks=n))
    generated_room(PIT_ROOM[0], seed=SEED, local_room=PIT_ROOM[1], probe=probe)


def wall_cycle():
    def probe(pb, _tiles):
        count = pb.memory[TRAP + 5]
        assert count >= 3, f"too few wall traps in the sample room ({count})"
        # Every trap keeps its direction once the room is drawn: the Golem
        # statue byte shares trap_wall_state[2] (spawn_reach.h), and a
        # non-boss room draw used to zero it.
        for i in range(count):
            x, y, d = (pb.memory[TRAP + 6 + i], pb.memory[TRAP + 10 + i],
                       pb.memory[TRAP + 14 + i] >> 2)
            faces = [(x, y), (x + 1, y)] if d < 2 else [(x, y), (x, y + 1)]
            step = ((0, 1), (0, -1), (1, 0), (-1, 0))[d]
            bed = [world_tile(pb, fx + step[0] * k, fy + step[1] * k)
                   for fx, fy in faces for k in (1, 2)]
            assert all(t in (BGT_FLOOR, BGT_FLOOR2, BGT_FLOOR3, BGT_SPIKES)
                       for t in bed), (
                f"wall trap {i} at {(x, y)} lost its direction "
                f"(state {pb.memory[TRAP + 14 + i]:#x}, bed {bed})")
        x, y, d = (pb.memory[TRAP + 6], pb.memory[TRAP + 10],
                   pb.memory[TRAP + 14] >> 2)
        faces = [(x, y), (x + 1, y)] if d < 2 else [(x, y), (x, y + 1)]
        assert all(world_tile(pb, fx, fy) == BGT_ARROW_TRAP
                   for fx, fy in faces), (x, y, d)
        step = ((0, 1), (0, -1), (1, 0), (-1, 0))[d]
        patch = [(fx + step[0] * k, fy + step[1] * k)
                 for fx, fy in faces for k in (1, 2)]
        assert all(world_tile(pb, px, py) == BGT_FLOOR for px, py in patch)
        # Start from a resting wall, then stand in the bed with feet on its
        # first tile and no grace frames.
        for want in (2, 0):
            for _ in range(300):
                if (pb.memory[TRAP + 14] & 3) == want:
                    break
                pb.tick()
                clear_entities(pb)
        pb.tick(2)
        fx, fy = patch[0]
        clear_entities(pb)
        pb.memory[PL] = 0
        pb.memory[PL + 1] = 20
        pb.memory[PL + 2] = 20
        put16(pb, PL + 9, fx * 8 - 4)
        put16(pb, PL + 11, fy * 8 - 8)
        phases, warn_frames, hurt = [], 0, False
        out_tiles = back_tiles = None
        for frame in range(400):
            pb.tick()
            clear_entities(pb)
            phase = pb.memory[TRAP + 14] & 3
            if not phases or phases[-1] != phase:
                phases.append(phase)
            warn_frames += phase == 1
            if phase == 2:
                out_tiles = [world_tile(pb, px, py) for px, py in patch]
                hurt |= pb.memory[PL + 2] < 20
            if phase == 0 and 2 in phases:
                # The repaint can straddle a frame boundary.
                pb.tick(2)
                back_tiles = [world_tile(pb, px, py) for px, py in patch]
                break
        # Pictures for review: the hero stands just clear of the bed.
        put16(pb, PL + 9, (fx + step[0] * 3) * 8 - 4)
        put16(pb, PL + 11, (fy + step[1] * 3) * 8 - 8)
        pb.memory[PL + 2] = 20
        for name, want in (("wall-warning", 1), ("wall-spikes-out", 2)):
            for _ in range(300):
                pb.tick()
                clear_entities(pb)
                if (pb.memory[TRAP + 14] & 3) == want:
                    break
            pb.tick(12)
            pb.screen.image.save(str(out / f"{name}.png"))
        record = dict(case="wall", site=(x, y, d), phases=phases,
                      warn_frames=warn_frames, hurt=hurt,
                      out_tiles=out_tiles, back_tiles=back_tiles)
        records.append(record)
        assert phases[0] == 0 and 1 in phases and 2 in phases, record
        assert phases.index(1) < phases.index(2), record
        assert warn_frames >= 30, record
        assert out_tiles == [BGT_SPIKES] * 4, record
        assert back_tiles == [BGT_FLOOR] * 4, record
        assert hurt, record
    generated_room(WALL_ROOM[0], seed=SEED, local_room=WALL_ROOM[1],
                   probe=probe)


def both():
    def probe(pb, _tiles):
        pits = pit_origins(pit_tiles(pb))
        record = dict(case="both", pits=pits, walls=pb.memory[TRAP + 5])
        records.append(record)
        assert len(pits) >= 1 and record["walls"] >= 2, record
        px, py = pits[0]
        clear_entities(pb)
        put16(pb, PL + 9, (px - 3) * 8)
        put16(pb, PL + 11, py * 8 - 8)
        pb.tick(20)
        pb.screen.image.save(str(out / "both.png"))
    generated_room(BOTH_ROOM[0], seed=SEED, local_room=BOTH_ROOM[1],
                   probe=probe)


try:
    walk_into_pit("normal")
    walk_into_pit("phoenix", phoenix=True)
    walk_into_pit("corvin", hero=2)
    walk_into_pit("rift-hook", gear=4)
    walk_into_pit("easy", easy=1)
    teeter()
    wall_cycle()
    both()
    print("[trap-hazards] PASS pits hold a moment, then kill, Phoenix saves, Corvin/Hook cross, "
          "Easy loses a heart; wall spikes warn, hurt and retract")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
