#!/usr/bin/env python3
"""Floors with holes (#1379): pit fields, crumble cells and trapdoor panels.

On real generated dungeon cells:
  fields    every pit field is 2-4 whole 2x2 cells, with a two-tile ring of
            plain floor round its bounding box at entry (so a lane always
            runs past it, open cells and all), no door within four tiles
            and the hero's arrival more than six tiles away
  crumble   the hero's feet crack it; it falls away no sooner than 30
            frames later, and a hero who keeps moving is never hurt; once
            the hero is off it re-forms. Standing still on it is a fall.
  hatch     shut -> warning (>= 30 frames, hatch_warn art) -> open (a pit)
            -> shut, on the beat. Standing on it when it opens is a fall;
            Corvin stays up. It waits while an enemy stands on it.
  none      Frost Vault, the post-win descent's Frost Vault, Verdant Hollow.

State: _trap_holes (src/game/trap_holes.h): cell[4], state[4], timer[4],
count. A cell byte is x/2 | (y/2) << 4; a state byte is kind << 4 | phase.
"""
import hashlib
import json
from pathlib import Path

from test_stage_archetypes import ROM, RS, generated_room
from test_stage_events import PL, EN, addr, clear_entities, put16, world_tile
from quintra_vram import vram

BGT_FLOOR, BGT_DOOR, BGT_PIT = 1, 3, 5
BGT_FLOOR2, BGT_FLOOR3 = 19, 20
BGT_CRUMBLE, BGT_CRACKING, BGT_HATCH, BGT_HATCH_WARN = 41, 42, 43, 44
HOLE_TILES = {BGT_PIT, BGT_CRUMBLE, BGT_CRACKING, BGT_HATCH, BGT_HATCH_WARN}
PLAIN = {BGT_FLOOR, BGT_FLOOR2, BGT_FLOOR3}
CRUMBLE, HATCH = 0, 1
SHUT, WARN, OPEN = 0, 1, 2
TH = addr("_trap_holes")
TRAP = addr("_reach_queue") + 642
ENT_ENEMY = 2
QSTATUS_STOP = 4
STATUS_KIND = addr("_player_status_kind")
STATUS_TICKS = addr("_player_status_ticks")
# (stage = bosses beaten, seed, local cell) from a sweep of 380 rooms
# (find_hole_rooms.py in the lane's artifacts, #1379).
FIELD_ROOMS = [(2, 0x1379BEEF, 4),    # Ember Depths: plain fields
               (2, 0x1379BEEF, 14),
               (4, 0x1374BEEF, 11),   # Toxic Mire: a field with crumble
               (6, 0x1374BEEF, 17),   # Golden Temple: two fields
               (7, 0x1379BEEF, 16),   # Bloodmoon: a hatch, crumble, walls
               (8, 0x1379BEEF, 4)]    # Void Sanctum: two fields
FIELD_COUNTS = {(6, 0x1374BEEF, 17): 2, (8, 0x1379BEEF, 4): 2}
CRUMBLE_ROOM = (4, 0xCAFE1234, 5)
HATCH_ROOM = (5, 0x1379BEEF, 2)
# Rooms that pass the trap rules and whose field roll (trap_hash(14)) would
# lay a field anywhere but the Frost Vault.
FROST_ROOMS = [(3, 0x1374BEEF, 2)]
DESCENT_FROST = (8, 0xCAFE1234, 8, 12)   # bosses_beaten 12: the descent's
VERDANT = (1, 0xCAFE1234)

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-pit-fields-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []


def trap_hash(seed, bosses_beaten, local, salt):
    """trap_hazards.c's trap_hash, for the positive controls below."""
    h = (seed & 0xFFFF) ^ ((seed >> 16) & 0xFFFF)
    h ^= (bosses_beaten << 11) & 0xFFFF
    h ^= (local * 0x9E37) & 0xFFFF
    h ^= (salt << 5) & 0xFFFF
    h ^= (h << 7) & 0xFFFF
    h ^= h >> 9
    h ^= (h << 8) & 0xFFFF
    return (h ^ (h >> 8)) & 0xFF


def field_roll_fires(seed, bosses_beaten, local):
    stage = min(bosses_beaten, 8)
    return stage >= 2 and (trap_hash(seed, bosses_beaten, local, 14) & 15) < min(stage, 6)


def get16(pb, address):
    value = pb.memory[address] | (pb.memory[address + 1] << 8)
    return value - 0x10000 if value & 0x8000 else value


def holes(pb):
    m = pb.memory
    return [dict(x=(m[TH + i] & 15) * 2, y=(m[TH + i] >> 4) * 2,
                 kind=m[TH + 4 + i] >> 4, phase=m[TH + 4 + i] & 15,
                 timer=m[TH + 8 + i]) for i in range(m[TH + 12])]


def cell_tiles(pb, x, y):
    return [world_tile(pb, x + a, y + b) for b in (0, 1) for a in (0, 1)]


def room_size(pb):
    return pb.memory[TRAP + 22], pb.memory[TRAP + 23]


def components(pb):
    w, h = room_size(pb)
    tiles = {(x, y) for y in range(h) for x in range(w)
             if world_tile(pb, x, y) in HOLE_TILES}
    seen, comps = set(), []
    for start in sorted(tiles):
        if start in seen:
            continue
        stack, comp = [start], set()
        while stack:
            x, y = stack.pop()
            if (x, y) in seen:
                continue
            seen.add((x, y))
            comp.add((x, y))
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if (nx, ny) in tiles:
                    stack.append((nx, ny))
        comps.append(comp)
    return comps


def hero_tile(pb):
    return ((get16(pb, PL + 9) + 8) >> 3, (get16(pb, PL + 11) + 12) >> 3)


def check_hole_attrs(pb, label):
    """Every hole quarter in the room's BG map (0x9800; the HUD's offer icons
    with the same ids live on the window map) reads from VRAM bank 1 in the
    floor palette, and each cell's four quarters carry the four flips."""
    tiles = vram(pb, 0, 0x9800, 0x9C00)
    attrs = vram(pb, 1, 0x9800, 0x9C00)
    found = [(t, attrs[i]) for i, t in enumerate(tiles)
             if BGT_CRUMBLE <= t <= BGT_HATCH_WARN]
    n = len(holes(pb))
    assert len(found) == 4 * n, (label, "hole quarters in the BG map", len(found), n)
    bad = [(t, a) for t, a in found if (a & 0x0F) != 0x08]
    assert not bad, (label, "hole quarter attrs (want floor palette, bank 1)", bad)
    flips = sorted(a & 0x60 for _, a in found)
    assert flips == sorted([0x00, 0x20, 0x40, 0x60] * n), (label, flips)


def check_fields(pb, label):
    w, h = room_size(pb)
    hx, hy = hero_tile(pb)
    fields = []
    for comp in components(pb):
        xs, ys = [x for x, _ in comp], [y for _, y in comp]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        cells = {(x - x % 2, y - y % 2) for x, y in comp}
        for cx, cy in cells:
            block = {(cx, cy), (cx + 1, cy), (cx, cy + 1), (cx + 1, cy + 1)}
            assert block <= comp, (label, "not whole 2x2 cells", sorted(comp))
        assert len(cells) * 4 == len(comp), (label, sorted(comp))
        assert 1 <= len(cells) <= 4, (label, cells)
        if len(cells) == 1:
            continue
        fields.append((x0, y0, x1, y1, len(cells)))
        ring = [(x, y) for y in range(y0 - 2, y1 + 3)
                for x in range(x0 - 2, x1 + 3)
                if not (x0 <= x <= x1 and y0 <= y <= y1)]
        bad = [(x, y, world_tile(pb, x, y)) for x, y in ring
               if world_tile(pb, x, y) not in PLAIN]
        assert not bad, (label, "field ring not plain floor", (x0, y0), bad)
        doors = [(x, y) for y in range(max(0, y0 - 4), min(h, y1 + 5))
                 for x in range(max(0, x0 - 4), min(w, x1 + 5))
                 if world_tile(pb, x, y) == BGT_DOOR]
        assert not doors, (label, "door near a field", (x0, y0), doors)
        assert not (x0 - 6 <= hx <= x1 + 6 and y0 - 6 <= hy <= y1 + 6), \
            (label, "field by the arrival", (x0, y0), (hx, hy))
        # Off the door-to-door cross lanes.
        assert not (x0 <= 10 and x1 >= 9) and not (y0 <= 9 and y1 >= 8), \
            (label, "field on a cross lane", (x0, y0, x1, y1))
    for hole in holes(pb):
        assert any(f[0] <= hole["x"] <= f[2] and f[1] <= hole["y"] <= f[3]
                   for f in fields), (label, "moving cell outside a field", hole)
        want = BGT_HATCH if hole["kind"] == HATCH else BGT_CRUMBLE
        assert cell_tiles(pb, hole["x"], hole["y"]) == [want] * 4, (label, hole)
    return fields


def fresh_hero(pb, hero=0):
    clear_entities(pb)
    pb.memory[RS + 26] = 0          # Normal
    pb.memory[PL] = hero
    pb.memory[PL + 44] = 0          # no Waygear (no Rift Hook)
    pb.memory[PL + 1] = 20
    pb.memory[PL + 2] = 20
    for i in range(16):
        pb.memory[PL + 24 + i] = 0xFF   # no Phoenix Thread
    pb.memory[PL + 15] = 0          # no i-frames


def place_hero(pb, tx, ty):
    """Feet centre on tile (tx, ty)."""
    put16(pb, PL + 9, tx * 8 - 8 + 4)
    put16(pb, PL + 11, ty * 8 - 12 + 4)


def field_layouts():
    for stage, seed, cell in FIELD_ROOMS:
        def probe(pb, _tiles, key=(stage, seed, cell)):
            fields = check_fields(pb, key)
            records.append(dict(case="field", room=key, fields=fields,
                                holes=holes(pb)))
            assert fields, (key, "no field in the sample room")
            if key[0] >= 4:
                assert holes(pb), (key, "no moving cell from Toxic Mire on")
                check_hole_attrs(pb, key)
            want = FIELD_COUNTS.get(key, 1)
            assert len(fields) >= want, (key, fields, want)
            pb.screen.image.save(str(out / f"field-{stage}-{cell}.png"))
        generated_room(stage, seed=seed, local_room=cell, probe=probe)


def crumble_case():
    stage, seed, cell = CRUMBLE_ROOM

    def probe(pb, _tiles):
        check_fields(pb, "crumble")
        idx = next(i for i, c in enumerate(holes(pb)) if c["kind"] == CRUMBLE)
        c = holes(pb)[idx]
        cx, cy = c["x"], c["y"]
        fresh_hero(pb)
        # Run across: step onto the cell from the solid side and keep going
        # back the way the hero came the moment it cracks.
        side = -1 if world_tile(pb, cx - 1, cy) in PLAIN else 1
        start = cx - 3 if side < 0 else cx + 4
        place_hero(pb, start, cy)
        pb.tick(4)
        clear_entities(pb)
        towards, away = ("right", "left") if side < 0 else ("left", "right")
        pb.button_press(towards)
        cracked_at = None
        for f in range(90):
            pb.tick()
            clear_entities(pb)
            if holes(pb)[idx]["phase"] == WARN:
                cracked_at = f
                break
        pb.button_release(towards)
        assert cracked_at is not None, ("crumble never cracked", holes(pb))
        assert cell_tiles(pb, cx, cy) == [BGT_CRACKING] * 4
        pb.screen.image.save(str(out / "crumble-cracking.png"))
        pb.button_press(away)
        crack_frames = 1   # the frame it cracked on shows the cracking art
        for _ in range(120):
            pb.tick()
            clear_entities(pb)
            if holes(pb)[idx]["phase"] != WARN:
                break
            crack_frames += 1
        pb.button_release(away)
        assert holes(pb)[idx]["phase"] == OPEN, holes(pb)
        pb.tick(2)
        assert cell_tiles(pb, cx, cy) == [BGT_PIT] * 4
        pb.screen.image.save(str(out / "crumble-open.png"))
        hp_after_run = pb.memory[PL + 2]
        reform = 0
        for _ in range(400):
            pb.tick()
            clear_entities(pb)
            reform += 1
            if holes(pb)[idx]["phase"] == SHUT:
                break
        pb.tick(2)
        reformed = cell_tiles(pb, cx, cy)
        # Standing still on it is a fall.
        fresh_hero(pb)
        place_hero(pb, cx, cy)
        stood = 0
        for _ in range(120):
            pb.tick()
            clear_entities(pb)
            stood += 1
            if pb.memory[PL + 2] < 20:
                break
        rec = dict(case="crumble", cell=(cx, cy), cracked_at=cracked_at,
                   crack_frames=crack_frames, hp_after_run=hp_after_run,
                   reform_frames=reform, reformed=reformed,
                   stood_frames=stood, stood_hp=pb.memory[PL + 2])
        records.append(rec)
        assert crack_frames >= 30, rec
        assert hp_after_run == 20, rec
        assert reformed == [BGT_CRUMBLE] * 4, rec
        assert rec["stood_hp"] == 0 and stood >= 30, rec
    generated_room(stage, seed=seed, local_room=cell, probe=probe)


def crumble_cross():
    """Run straight over a crumble cell: it cracks behind the hero, unhurt."""
    stage, seed, cell = CRUMBLE_ROOM

    def probe(pb, _tiles):
        idx = next(i for i, c in enumerate(holes(pb)) if c["kind"] == CRUMBLE)
        cx, cy = holes(pb)[idx]["x"], holes(pb)[idx]["y"]
        fresh_hero(pb)
        if (world_tile(pb, cx, cy - 1) in PLAIN
                and world_tile(pb, cx, cy + 2) in PLAIN):
            place_hero(pb, cx, cy - 4)
            key, axis, goal = "down", 11, (cy + 4) * 8 - 12
        else:
            assert (world_tile(pb, cx - 1, cy) in PLAIN
                    and world_tile(pb, cx + 2, cy) in PLAIN), ("no lane across", cx, cy)
            place_hero(pb, cx - 4, cy)
            key, axis, goal = "right", 9, (cx + 4) * 8 - 8
        pb.tick(4)
        clear_entities(pb)
        pb.button_press(key)
        frames = 0
        while get16(pb, PL + axis) < goal and frames < 120:
            pb.tick()
            clear_entities(pb)
            frames += 1
        pb.button_release(key)
        pb.tick(40)
        clear_entities(pb)
        rec = dict(case="crumble-cross", cell=(cx, cy), key=key, frames=frames,
                   hp=pb.memory[PL + 2], phase=holes(pb)[idx]["phase"])
        records.append(rec)
        assert frames < 120 and rec["hp"] == 20, rec
        assert rec["phase"] in (WARN, OPEN), (rec, "the cell never cracked")
    generated_room(stage, seed=seed, local_room=cell, probe=probe)


def watch_hatch(pb, idx, frames):
    """Phase runs [(phase, frames)] and the tiles seen in each phase."""
    runs, tiles_seen = [], {}
    for _ in range(frames):
        pb.tick()
        clear_entities(pb)
        c = holes(pb)[idx]
        if not runs or runs[-1][0] != c["phase"]:
            runs.append([c["phase"], 0])
        runs[-1][1] += 1
        if runs[-1][1] == 4:   # past the repaint
            tiles_seen.setdefault(c["phase"], cell_tiles(pb, c["x"], c["y"]))
    return runs, tiles_seen


def hatch_case():
    stage, seed, cell = HATCH_ROOM

    def wait_phase(pb, idx, phase):
        for _ in range(600):
            if holes(pb)[idx]["phase"] == phase:
                # paint() waits for VBlank mid-pass, so the frame can end
                # inside the room pass: let it finish before the test pokes
                # the hero (the pass still holds the feet tile it read).
                pb.tick(2)
                clear_entities(pb)
                return
            pb.tick()
            clear_entities(pb)
        raise AssertionError(("hatch never reached", phase, holes(pb)))

    def probe(pb, _tiles):
        check_fields(pb, "hatch")
        idx = next(i for i, c in enumerate(holes(pb)) if c["kind"] == HATCH)
        c = holes(pb)[idx]
        cx, cy = c["x"], c["y"]
        fresh_hero(pb)
        runs, tiles_seen = watch_hatch(pb, idx, 700)
        whole = [r for r in runs[1:-1]]
        rec = dict(case="hatch-beat", cell=(cx, cy), runs=runs,
                   tiles={str(k): v for k, v in tiles_seen.items()})
        records.append(rec)
        order = [r[0] for r in runs]
        for a, b in zip(order, order[1:]):
            assert (a, b) in ((SHUT, WARN), (WARN, OPEN), (OPEN, SHUT)), rec
        warns = [n for p, n in whole if p == WARN]
        assert warns and min(warns) >= 30, rec
        assert tiles_seen.get(SHUT) == [BGT_HATCH] * 4, rec
        assert tiles_seen.get(WARN) == [BGT_HATCH_WARN] * 4, rec
        assert tiles_seen.get(OPEN) == [BGT_PIT] * 4, rec
        # Pictures: the warning and the open panel, the hero beside it.
        place_hero(pb, cx - 3, cy)
        for name, phase in (("hatch-warning", WARN), ("hatch-open", OPEN)):
            wait_phase(pb, idx, phase)
            pb.tick(6)
            pb.screen.image.save(str(out / f"{name}.png"))
        # A body on the panel holds it shut: pin an enemy there.
        fresh_hero(pb)
        place_hero(pb, cx - 6, cy)
        wait_phase(pb, idx, WARN)
        held = 0
        for _ in range(150):
            pb.memory[EN] = ENT_ENEMY
            pb.memory[EN + 1] = 1
            put16(pb, EN + 3, cx * 8)
            put16(pb, EN + 7, cy * 8)
            pb.tick()
            if holes(pb)[idx]["phase"] == OPEN:
                break
            held += 1
        rec = dict(case="hatch-held", held=held, phase=holes(pb)[idx]["phase"])
        records.append(rec)
        clear_entities(pb)
        assert rec["phase"] == WARN and held == 150, rec
        # A hero held by Stop on the panel holds it shut too: the warning is
        # only fair to a hero who can step off.
        fresh_hero(pb)
        place_hero(pb, cx, cy)
        wait_phase(pb, idx, WARN)
        stopped = 0
        for _ in range(150):
            pb.memory[STATUS_KIND] = QSTATUS_STOP
            pb.memory[STATUS_TICKS] = 4
            pb.tick()
            clear_entities(pb)
            if holes(pb)[idx]["phase"] == OPEN or pb.memory[PL + 2] < 20:
                break
            stopped += 1
        rec = dict(case="hatch-stop", held=stopped, phase=holes(pb)[idx]["phase"],
                   hp=pb.memory[PL + 2])
        records.append(rec)
        pb.memory[STATUS_KIND] = 0
        pb.memory[STATUS_TICKS] = 0
        assert rec["phase"] == WARN and stopped == 150 and rec["hp"] == 20, rec
        place_hero(pb, cx - 6, cy)
        pb.tick(2)
        # A hero standing on it when it opens falls; Corvin stays up. The
        # fall ends the run, so it goes last.
        for hero, label in ((2, "corvin"), (0, "wolfkin")):
            wait_phase(pb, idx, SHUT)
            fresh_hero(pb, hero)
            place_hero(pb, cx, cy)
            wait_phase(pb, idx, OPEN)
            pb.tick(8 if hero else 60)       # past the teeter (#1929)
            clear_entities(pb)
            rec = dict(case=f"hatch-{label}", hp=pb.memory[PL + 2],
                       feet=world_tile(pb, *hero_tile(pb)))
            records.append(rec)
            if hero:
                assert rec["hp"] == 20 and rec["feet"] == BGT_PIT, rec
            else:
                assert rec["hp"] == 0, rec
    generated_room(stage, seed=seed, local_room=cell, probe=probe)


def none_case():
    def empty(label, control=False):
        def probe(pb, _tiles):
            rec = dict(case=f"none-{label}", holes=pb.memory[TH + 12],
                       fields=[len(c) for c in components(pb) if len(c) > 4],
                       pits=pb.memory[TRAP + 4], walls=pb.memory[TRAP + 5])
            records.append(rec)
            assert rec["holes"] == 0 and not rec["fields"], rec
            if control:
                # The room passed the trap rules (it has #1152 traps), so
                # only the Frost gate kept the field out.
                assert rec["pits"] or rec["walls"], (rec, "control room has no traps")
        return probe
    for stage, seed, cell in FROST_ROOMS:
        assert field_roll_fires(seed, stage, cell), ("not a control", stage, cell)
        generated_room(stage, seed=seed, local_room=cell,
                       probe=empty(f"frost-{cell}", True))
    stage, seed, cell, bb = DESCENT_FROST
    assert field_roll_fires(seed, bb, cell), ("not a control", DESCENT_FROST)

    def descent(pb, addrs):
        pb.memory[addrs["_run_state"] + 11] = bb
    generated_room(stage, seed=seed, local_room=cell, probe=empty("descent", True),
                   pre_cross=descent)
    # Verdant is gated before any placement runs (stage < 2): a smoke check.
    for cell in range(2, 6):
        generated_room(VERDANT[0], seed=VERDANT[1], local_room=cell,
                       probe=empty(f"verdant-{cell}"))


try:
    field_layouts()
    crumble_cross()
    crumble_case()
    hatch_case()
    none_case()
    print("[trap-pit-fields] PASS fields of 2-4 cells keep a two-tile lane, "
          "clear of doors and the arrival; crumble cracks, falls after 30+ "
          "frames, re-forms; trapdoors warn 30+ frames, open, hold for a "
          "body; Corvin crosses; none in Frost Vault (descent too) or Verdant")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
