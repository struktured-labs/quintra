#!/usr/bin/env python3
"""Monsters never stand on the hero-only floor (#1415).

Tiles 4..6 (a magma swell's glow, a trap pit, molten lava) are floor to the
hero's pose test, room_player_position_clear, because the hero may step in
and burn or fall. Monsters that settle, blink or walk with that test (ids
from Facet Ram on, the casters) used to accept them too: in Bloodmoon cell
8 of seed 0x1374BEEF a Veil Magus (id 35, a caster) blinked onto a live
swell and stood 40 of 900 frames on glow and molten tiles.

Cases, all in real generated rooms:
  natural   the swell room plays 900 frames with the hero's HP held: no
            active enemy's collision box (enemy_try_step's) covers 4..6,
            while a pose-test monster is present and a swell turns molten;
  lava      a walker is parked beside a molten swell with the hero across
            it: it reaches the lip and stops or goes round, never in;
  pit       the same beside a trap pit;
  walk-off  a walker put on molten lava (as a Cinder Hopper landing on a
            crust that glows, or a Vault Hand snap, can) is free to move.
"""
import json
from pathlib import Path

from test_stage_archetypes import generated_room
from test_stage_events import PL, EN, addr, put16, world_tile

ENTITY_SIZE, ENT_ENEMY, EF_ACTIVE = 28, 2, 0x01
HERO_ONLY = {4, 5, 6}
BGT_PIT = 5
FACET_RAM = 33
# Pose-test ids that do not simply walk: casters blink (Veil Magus, Rune
# Weaver), the Vault Hand snaps, the Cinder Hopper leaps, the Leybeam and
# Basilisks take their own body rule.
NOT_WALKERS = {35, 37, 40, 42, 43, 45, 50}
MOLTEN_PH = 2
Q = addr("_reach_queue")
MS, COUNT = Q + 608, Q + 667
SWELL_ROOM = (7, 0x1374BEEF, 8)   # Bloodmoon: two swells, Veil Magus, Hue Mimic
PIT_ROOM = (5, 0x1374BEEF, 8)     # Shadow Keep: two trap pits, Hue Mimic
GROUND = {0, 2, 3, 13, 32}        # enemy_ai.c ground_navigation_enemy, plus >= 33
FRAMES = 900


def i16(pb, a):
    v = pb.memory[a] | pb.memory[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def enemies(pb):
    out = []
    for slot in range(32):
        b = EN + slot * ENTITY_SIZE
        if pb.memory[b] == ENT_ENEMY and pb.memory[b + 1] & EF_ACTIVE:
            out.append((slot, pb.memory[b + 17], i16(pb, b + 3), i16(pb, b + 7),
                        pb.memory[b + 25]))
    return out


def swells(pb):
    m = pb.memory
    return [dict(x=m[MS + k], y=m[MS + 3 + k], w=m[MS + 6 + k], h=m[MS + 9 + k],
                 phase=m[MS + 12 + k]) for k in range(m[COUNT])]


def envelope(eid, hitbox, x, y):
    """The points enemy_try_step tests: the hero's feet box for ground
    navigation (ids 0, 2, 3, 13, 32 and from Facet Ram on), else the
    authored corner envelope, which room_tile_walkable keeps off 4..6."""
    if eid in GROUND or eid >= FACET_RAM:
        return ((x + 2, y + 8), (x + 13, y + 8), (x + 2, y + 15), (x + 13, y + 15))
    ex = 14 if hitbox >> 4 >= 10 else 6
    ey = 14 if hitbox & 0x0F >= 10 else 6
    return ((x + 1, y + 1), (x + ex, y + 1), (x + 1, y + ey), (x + ex, y + ey))


def on_hazard(pb, eid, hitbox, x, y):
    return [t for px, py in envelope(eid, hitbox, x, y)
            if px >= 0 and py >= 0
            and (t := world_tile(pb, px >> 3, py >> 3) & 0x7F) in HERO_ONLY]


def lone_walker(pb):
    """Keep one pose-test walker (enemy_try_step's ground rule), clear the
    rest so nothing else crowds the lane. Returns its entity base."""
    walkers = [e for e in enemies(pb)
               if e[1] >= FACET_RAM and e[1] not in NOT_WALKERS]
    assert walkers, ("no pose-test walker", enemies(pb))
    keep = walkers[0][0]
    for slot, *_ in enemies(pb):
        if slot != keep:
            for i in range(ENTITY_SIZE):
                pb.memory[EN + slot * ENTITY_SIZE + i] = 0
    return EN + keep * ENTITY_SIZE


def approach(pb, b, rec, x0, x1, row_y, frames=150):
    """Monster left of tiles x0..x1, hero right of them, both with feet on
    row_y. The monster chases straight across; return its path."""
    hp = pb.memory[PL + 2]
    mx, my = (x0 - 3) * 8, row_y * 8 - 12
    hx, hy = (x1 + 2) * 8 - 8, row_y * 8 - 12
    put16(pb, b + 3, mx)
    put16(pb, b + 7, my)
    rec["start"] = dict(monster=(mx, my), hero=(hx, hy), id=pb.memory[b + 17],
                        lip_px=x0 * 8)
    assert not on_hazard(pb, 33, 0, mx, my), rec
    hits, path = [], []
    for f in range(frames):
        put16(pb, PL + 9, hx)
        put16(pb, PL + 11, hy)
        pb.tick()
        pb.memory[PL + 2] = hp
        if pb.memory[b] != ENT_ENEMY:
            break
        x, y = i16(pb, b + 3), i16(pb, b + 7)
        path.append((x, y))
        t = on_hazard(pb, 33, 0, x, y)
        if t:
            hits.append((f, x, y, t))
    rec["reach_px"] = max(x + 13 for x, _ in path) if path else None
    rec["hits"] = hits[:8]
    # It got to the lip (within a tile), so the rule was what kept it out.
    assert rec["reach_px"] is not None and rec["reach_px"] >= x0 * 8 - 8, \
        ("the walker never reached the lip: vacuous", rec)
    assert not hits, rec


def natural(records):
    rec = dict(case="natural", room=SWELL_ROOM)
    records.append(rec)

    def probe(pb, _tiles):
        hp = pb.memory[PL + 2]
        assert 1 <= pb.memory[COUNT] <= 3, ("not a swell room", pb.memory[COUNT])
        rec["ids"] = sorted({e[1] for e in enemies(pb)})
        assert any(i >= FACET_RAM for i in rec["ids"]), ("no pose-test monster", rec)
        hits, molten = [], 0
        for f in range(FRAMES):
            pb.tick()
            pb.memory[PL + 2] = hp
            molten += any(s["phase"] == MOLTEN_PH for s in swells(pb))
            for slot, eid, x, y, hb in enemies(pb):
                t = on_hazard(pb, eid, hb, x, y)
                if t:
                    hits.append((f, slot, eid, x, y, t))
        rec["molten_frames"], rec["hit_frames"] = molten, len(hits)
        rec["hits"] = hits[:8]
        assert molten > 0, ("no swell turned molten", rec)
        assert not hits, rec

    generated_room(SWELL_ROOM[0], seed=SWELL_ROOM[1], local_room=SWELL_ROOM[2], probe=probe)


def wait_molten(pb):
    hp = pb.memory[PL + 2]
    for _ in range(900):
        live = [s for s in swells(pb) if s["phase"] == MOLTEN_PH]
        if live:
            return live[0]
        pb.tick()
        pb.memory[PL + 2] = hp
    raise AssertionError("no swell turned molten")


def lava_and_walk_off(records):
    rec = dict(case="lava", room=SWELL_ROOM)
    off = dict(case="walk-off", room=SWELL_ROOM)
    records += [rec, off]

    def probe(pb, _tiles):
        b = lone_walker(pb)
        s = wait_molten(pb)
        rec["swell"] = s
        approach(pb, b, rec, s["x"], s["x"] + s["w"] - 1, s["y"] + s["h"] // 2)

        # Walk-off: feet in the middle of molten lava, hero off to the right.
        # A swell that has just turned molten, so the lava lasts.
        hp = pb.memory[PL + 2]
        while any(q["phase"] == MOLTEN_PH for q in swells(pb)):
            pb.tick()
            pb.memory[PL + 2] = hp
        s = wait_molten(pb)
        off["swell"] = s
        mx, my = s["x"] * 8 + (s["w"] * 8 - 16) // 2, (s["y"] + s["h"] // 2) * 8 - 12
        put16(pb, b + 3, mx)
        put16(pb, b + 7, my)
        hx, hy = (s["x"] + s["w"] + 3) * 8, my
        assert on_hazard(pb, 33, 0, mx, my), ("not placed on lava", off)
        # Not frozen: it moves at least 4 px while the lava it stood on is
        # still there (a swell cooling under a frozen body proves nothing).
        # Its AI need not head straight out; under the old rule every 1 px
        # step from lava onto lava was refused and it never moved at all.
        moved = None
        for f in range(120):
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
            pb.tick()
            pb.memory[PL + 2] = hp
            if not on_hazard(pb, 33, 0, mx, my):
                off["end"] = ("cooled", f)
                break
            x, y = i16(pb, b + 3), i16(pb, b + 7)
            if abs(x - mx) + abs(y - my) >= 4:
                moved = (f, x, y)
                break
        off["start"], off["moved"] = (mx, my), moved
        assert moved is not None, ("frozen on lava", off)

    generated_room(SWELL_ROOM[0], seed=SWELL_ROOM[1], local_room=SWELL_ROOM[2], probe=probe)


def pit(records):
    rec = dict(case="pit", room=PIT_ROOM)
    records.append(rec)

    def probe(pb, _tiles):
        W = pb.memory[addr("_room_world_width")] >> 3
        H = pb.memory[addr("_room_world_height")] >> 3
        pits = [(x, y) for y in range(H - 1) for x in range(W - 1)
                if all(world_tile(pb, x + i, y + j) == BGT_PIT
                       for i in (0, 1) for j in (0, 1))]
        assert pits, ("no trap pit", rec)
        b = lone_walker(pb)
        x, y = pits[0]
        rec["pit"] = (x, y)
        approach(pb, b, rec, x, x + 1, y + 1)

    generated_room(PIT_ROOM[0], seed=PIT_ROOM[1], local_room=PIT_ROOM[2], probe=probe)


records = []
try:
    natural(records)
    lava_and_walk_off(records)
    pit(records)
    print("[trap-floor-bodies] PASS no monster stands on a pit, glow or molten "
          f"tile in {FRAMES} frames of a live swell room; walkers reach the lip "
          "of molten lava and of a pit and never step in; one put on lava is free to move")
finally:
    out = Path("builds") / "trap-floor-bodies"
    out.mkdir(parents=True, exist_ok=True)
    (out / "capture.json").write_text(json.dumps(records, indent=2, default=str))
