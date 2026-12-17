#!/usr/bin/env python3
"""Timed room hazards (#1371): crusher presses (#1372) and door shears (#1373).

Presses: a 2x2 plate warns in amber (phase 1), slams down as a solid block
(phase 2) and lifts (phase 0). Feet under it at the slam lose one heart and
the hero is shoved clear, never left inside the block; with one heart left
it kills, unless a Phoenix Thread answers.

Shears: a solid 2x2 housing beside a doorway's lane. Stepping into the lane
sets them off once: the housing warns, a 2x2 bed of spikes runs across the
lane, holds on the far side, creeps back and rests. Standing in the lane as
it passes hurts; a hero who stays in the lane after it returns does not set
it off again.

Rooms are real generated dungeon cells (seed 0xCAFE1234); the state lives
in the wall-trap slots at _reach_queue + 642 (src/game/trap_hazards.h).
"""
import hashlib
import json
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import PL, addr, clear_entities, put16, world_tile

BGT_FLOOR, BGT_FLOOR2, BGT_PILLAR, BGT_SPIKES, BGT_ARROW_TRAP = 1, 19, 21, 31, 125
PHOENIX_THREAD = 33
INV = PL + 24
TRAP = addr("_reach_queue") + 642
SEED = 0xCAFE1234
KIND_PRESS, KIND_SHEARS = 0x10, 0x20
PRESS_ROOM = (6, 13)    # two presses, nothing else
SHEARS_ROOM = (6, 8)    # shears on the west door, two presses, two pits

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-press-shears-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []


def get16(pb, address):
    value = pb.memory[address] | (pb.memory[address + 1] << 8)
    return value - 0x10000 if value & 0x8000 else value


def slots(pb):
    n = pb.memory[TRAP + 5]
    return [dict(i=i, x=pb.memory[TRAP + 6 + i], y=pb.memory[TRAP + 10 + i],
                 state=pb.memory[TRAP + 14 + i]) for i in range(n)]


def state(pb, i):
    return pb.memory[TRAP + 14 + i]


def phase(pb, i):
    return state(pb, i) & 3


def hero(pb):
    return get16(pb, PL + 9), get16(pb, PL + 11)


def ready_hero(pb, hp=20, phoenix=False):
    clear_entities(pb)
    pb.memory[PL] = 0
    pb.memory[PL + 1] = 20
    pb.memory[PL + 2] = hp
    pb.memory[PL + 15] = 0
    for i in range(16):
        pb.memory[INV + i] = 0xFF
    if phoenix:
        pb.memory[INV] = PHOENIX_THREAD


def wait_phase(pb, i, want, limit=400, hold=None):
    for _ in range(limit):
        if phase(pb, i) == want:
            return True
        if hold:
            hold()
        pb.tick()
        clear_entities(pb)
    return False


def press_tiles(pb, s):
    return [world_tile(pb, s["x"] + dx, s["y"] + dy)
            for dy in (0, 1) for dx in (0, 1)]


def press_cycle():
    def probe(pb, _tiles):
        presses = [s for s in slots(pb) if s["state"] & 0x30 == KIND_PRESS]
        assert len(presses) >= 2, slots(pb)
        s = presses[0]
        i = s["i"]
        assert press_tiles(pb, s) == [BGT_FLOOR2] * 4, press_tiles(pb, s)
        # Watch one full beat from a resting press; the hero stands clear.
        ready_hero(pb)
        put16(pb, PL + 9, (s["x"] + 5) * 8)
        put16(pb, PL + 11, (s["y"] + 4) * 8)
        assert wait_phase(pb, i, 0)
        seen, warn = [0], 0
        down_tiles = up_tiles = None
        for _ in range(400):
            pb.tick()
            clear_entities(pb)
            p = phase(pb, i)
            warn += p == 1
            if p != seen[-1]:
                seen.append(p)
                if p == 2:
                    down_tiles = press_tiles(pb, s)
                    pb.tick(4)
                    pb.screen.image.save(str(out / "press-down.png"))
                if p == 0:
                    up_tiles = press_tiles(pb, s)
                    break
            if p == 1 and warn == 20:
                pb.screen.image.save(str(out / "press-warning.png"))
        record = dict(case="press-cycle", site=(s["x"], s["y"]), phases=seen,
                      warn_frames=warn, down=down_tiles, up=up_tiles)
        records.append(record)
        assert seen == [0, 1, 2, 0], record
        assert warn >= 40, record
        assert down_tiles == [BGT_PILLAR] * 4, record
        assert up_tiles == [BGT_FLOOR2] * 4, record

        # Crushed: feet on the plate when it lands.
        for case, hp, phoenix in (("press-crush", 20, False),
                                  ("press-phoenix", 2, True),
                                  ("press-kill", 2, False)):
            assert wait_phase(pb, i, 1, limit=600)
            ready_hero(pb, hp=hp, phoenix=phoenix)
            bx, by = s["x"] * 8, s["y"] * 8
            put16(pb, PL + 9, bx)
            put16(pb, PL + 11, by + 2)

            def stay():
                put16(pb, PL + 9, bx)
                put16(pb, PL + 11, by + 2)
                pb.memory[PL + 15] = 0
            assert wait_phase(pb, i, 2, hold=stay)
            pb.tick(2)
            hx, hy = hero(pb)
            inside = (hx + 13 >= bx and hx + 2 < bx + 16
                      and hy + 15 >= by and hy < by + 16)
            record = dict(case=case, hp=pb.memory[PL + 2], hero=(hx, hy),
                          block=(bx, by), inside=inside,
                          phoenix_slot=pb.memory[INV])
            records.append(record)
            if case == "press-crush":
                pb.screen.image.save(str(out / "press-crushed.png"))
                assert record["hp"] == 18 and not inside, record
            elif case == "press-phoenix":
                assert record["hp"] == 10 and not inside, record
                assert record["phoenix_slot"] == 0xFF, record
            else:
                assert record["hp"] == 0, record
                break
    generated_room(PRESS_ROOM[0], seed=SEED, local_room=PRESS_ROOM[1],
                   probe=probe)


def shears():
    def probe(pb, _tiles):
        found = [s for s in slots(pb) if s["state"] & 0x30 == KIND_SHEARS]
        assert found, slots(pb)
        s = found[0]
        i, ax, ay = s["i"], s["x"], s["y"]
        d = (s["state"] >> 2) & 3
        assert d == 0, s          # the fixture's housing runs down (+y)
        housing = [(ax, ay), (ax + 1, ay), (ax, ay + 1), (ax + 1, ay + 1)]
        assert all(world_tile(pb, x, y) == BGT_ARROW_TRAP for x, y in housing)
        # The west door's lane: rows ay+4.., the run's cells 4 and 5.
        lane_y = ay + 4
        ready_hero(pb)
        # Standing out of the lane: nothing happens.
        put16(pb, PL + 9, 9 * 8)
        put16(pb, PL + 11, lane_y * 8 - 4)
        pb.tick(30)
        clear_entities(pb)
        assert phase(pb, i) == 0, state(pb, i)
        # Step into the lane where the blade crosses and stand there.
        hx, hy = ax * 8, lane_y * 8 - 4

        def stand():
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
        stand()
        pb.tick(2)
        assert phase(pb, i) == 1, state(pb, i)
        pb.screen.image.save(str(out / "shears-warning.png"))
        warn = 0
        while phase(pb, i) == 1 and warn < 60:
            stand()
            pb.tick()
            clear_entities(pb)
            warn += 1
        hurt = False
        out_tiles = None
        for f in range(60):
            stand()
            pb.tick()
            clear_entities(pb)
            hurt |= pb.memory[PL + 2] < 20
            if f == 4:
                pb.screen.image.save(str(out / "shears-run.png"))
            if pb.memory[TRAP + 18 + i] >= 12 and phase(pb, i) == 2:
                out_tiles = [world_tile(pb, ax + k, ay + 8 + a)
                             for a in (0, 1) for k in (0, 1)]
                home = [world_tile(pb, x, y) for x, y in housing]
                break
        record = dict(case="shears-run", warn_frames=warn, hurt=hurt,
                      out_tiles=out_tiles, home=home)
        records.append(record)
        assert 10 <= warn <= 20, record
        assert hurt, record
        assert out_tiles == [BGT_SPIKES] * 4, record
        assert home == [BGT_FLOOR] * 4, record
        # It comes home and rests; the hero who stays in the lane is not hit
        # again by a second run.
        ready_hero(pb)
        hx, hy = (ax + 3) * 8, lane_y * 8 - 4   # beside the run, in the lane
        assert wait_phase(pb, i, 0, hold=stand)
        back = [world_tile(pb, x, y) for x, y in housing]
        path = [world_tile(pb, ax + k, ay + a) for a in range(2, 10)
                for k in (0, 1)]
        for _ in range(200):
            stand()
            pb.tick()
            clear_entities(pb)
            assert phase(pb, i) == 0, state(pb, i)
        # Walk out of the lane and back in: armed again after the rest.
        hx = 12 * 8
        stand()
        pb.tick(4)
        hx = (ax + 3) * 8
        stand()
        pb.tick(3)
        rearmed = phase(pb, i) == 1
        record = dict(case="shears-rest", back=back, path=path,
                      rearmed=rearmed)
        records.append(record)
        assert back == [BGT_ARROW_TRAP] * 4, record
        assert path == [BGT_FLOOR] * 16, record
        assert rearmed, record
    generated_room(SHEARS_ROOM[0], seed=SEED, local_room=SHEARS_ROOM[1],
                   probe=probe)


try:
    press_cycle()
    shears()
    print("[trap-press-shears] PASS presses warn, slam, hurt and shove clear;"
          " Phoenix saves; door shears warn, run, hurt, return and rest")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
