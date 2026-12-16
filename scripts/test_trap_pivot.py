#!/usr/bin/env python3
"""Pivot floors (#1378): a 4x4 turnstile section turns a quarter on a beat.

The four corners are fixed posts and the 2x2 centre is always floor. Two
opposite sides are closed by solid rails (bank-1 BG art), so the section is a
two-tile channel, west-east or north-south. It holds, warns in amber (the
rails and the cells about to close), then turns: the rails swap sides. It
sits in a box of plain floor away from doors, a walkway two tiles wide on one
axis and one or two on the other (6x8 or 8x6, #1421), so the turn changes
which way through it is open and never which doors connect. A hero inside
turns with it; a body on it holds the turn.

#1421's walkway case checks every site the rule accepts in seven real rooms,
not only the one placed: (a) every pair of doors a 2x2-tile body could
travel between, it still can with the section in either channel; (b) in
both turns, every hero spot the turn blocks has a clear hero-sized spot to
go to, the rotated one or one of pivot_eject's four (pivot_rule.py).

Rooms are real generated dungeon cells (seed 0xCAFE1234); the state lives in
a wall-trap slot at _reach_queue + 642 (src/game/trap_hazards.h), kind 0x80.
A capture (PNGs and an animated GIF) goes to builds/trap-pivot-<rom sha>/.
"""
import hashlib
import json
from collections import deque
from pathlib import Path

from pyboy import PyBoy

import pivot_rule
from test_stage_archetypes import ROM, generated_room
from test_stage_events import EN, PL, addr, clear_entities, put16, world_tile

BGT_FLOOR, BGT_DOOR, BGT_FLOOR2, BGT_FLOOR3 = 1, 3, 19, 20
BGT_PILLAR, RAIL_H, RAIL_V = 21, 109, 110
BGPAL_WALL, BGPAL_CRACK = 1, 4
TRAP = addr("_reach_queue") + 642
PIVOT_LIVE = addr("_trap_pivot_live")
SEED = 0xCAFE1234
KIND_MASK, KIND_PIVOT = 0xB0, 0x80
HOLD, WARN = 180, 48
# Pivot rooms are rare (#1416), and the hazards share sites (the Glare
# Sentry took Shadow Keep cell 8), so the fixture seed is its own,
# found by a scan of five seeds on the stacked build.
PIVOT_SEED = 0x1378BEEF
ROOM_A = (8, 5)     # Void Sanctum (stage index 8), cell 5
# A second pivot room, on its own seed: pit fields (#1379) took the open
# floor of PIVOT_SEED's cell 4.
ROOM_B = (8, 0x1379BEEF, 5)   # Void Sanctum, cell 5
ART = Path(__file__).resolve().parent.parent / "src" / "render" / "pivot_art.h"
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
WALKABLE = {BGT_FLOOR, BGT_DOOR, BGT_FLOOR2, BGT_FLOOR3}

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-pivot-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif = []


def get16(pb, address):
    value = pb.memory[address] | (pb.memory[address + 1] << 8)
    return value - 0x10000 if value & 0x8000 else value


def pivot(pb):
    n = pb.memory[TRAP + 5]
    found = [i for i in range(n)
             if pb.memory[TRAP + 14 + i] & KIND_MASK == KIND_PIVOT]
    assert len(found) == 1, [hex(pb.memory[TRAP + 14 + i]) for i in range(n)]
    i = found[0]
    s = pb.memory[TRAP + 14 + i]
    return dict(i=i, x=pb.memory[TRAP + 6 + i], y=pb.memory[TRAP + 10 + i],
                ch=(s >> 2) & 1, phase=s & 3, timer=pb.memory[TRAP + 18 + i])


def sides(x, y):
    """The eight side cells: north, south (closed in channel 0), west, east."""
    north = [(x + 1, y), (x + 2, y)]
    south = [(x + 1, y + 3), (x + 2, y + 3)]
    west = [(x, y + 1), (x, y + 2)]
    east = [(x + 3, y + 1), (x + 3, y + 2)]
    return north + south, west + east


def bg_attr(pb, x, y):
    mx = (pb.memory[ORIGIN_X] + x) & 31
    my = (pb.memory[ORIGIN_Y] + y) & 31
    return pb.memory[1, 0x9800 + my * 32 + mx]


def layout(pb, p):
    x, y = p["x"], p["y"]
    ns, we = sides(x, y)
    return dict(
        posts=[world_tile(pb, a, b) for a, b in
               ((x, y), (x + 3, y), (x, y + 3), (x + 3, y + 3))],
        centre=[world_tile(pb, x + a, y + b) for a in (1, 2) for b in (1, 2)],
        ns=[world_tile(pb, a, b) for a, b in ns],
        we=[world_tile(pb, a, b) for a, b in we])


def channel_ok(lay, ch):
    rails = lay["ns"] if ch == 0 else lay["we"]
    opens = lay["we"] if ch == 0 else lay["ns"]
    want = RAIL_H if ch == 0 else RAIL_V
    return (lay["posts"] == [BGT_PILLAR] * 4 and lay["centre"] == [BGT_FLOOR2] * 4
            and rails == [want] * 4 and opens == [BGT_FLOOR2] * 4)


def doors_connected(pb):
    """Every doorway reachable from the first, over walkable tiles."""
    h = pb.memory[addr("_room_world_height")] // 8   # u8 pixels
    w = pb.memory[addr("_room_world_width")] // 8
    tiles = {(x, y): world_tile(pb, x, y) for y in range(h) for x in range(w)}
    doors = sorted(c for c, t in tiles.items() if t == BGT_DOOR)
    if not doors:
        return 0, 0
    seen, q = {doors[0]}, deque([doors[0]])
    while q:
        x, y = q.popleft()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in seen and tiles.get(n) in WALKABLE:
                seen.add(n)
                q.append(n)
    return len(doors), sum(d in seen for d in doors)


def art_bytes():
    text = ART.read_text()
    body = text[text.index("{") + 1:text.index("};")]
    return [int(v, 16) for v in body.replace(",", " ").split()]


def ready_hero(pb, x, y):
    clear_entities(pb)
    pb.memory[PL] = 0
    pb.memory[PL + 1] = 20
    pb.memory[PL + 2] = 20
    pb.memory[PL + 15] = 0
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)


def hero(pb):
    return get16(pb, PL + 9), get16(pb, PL + 11)


def hero_tiles_solid(pb):
    """Tiles under the hero's collision body (x+2..x+13, y+4..y+15)."""
    hx, hy = hero(pb)
    cells = {((hx + dx) >> 3, (hy + dy) >> 3)
             for dx in (2, 13) for dy in (4, 15)}
    return [c for c in cells if world_tile(pb, *c) not in WALKABLE]


def wait_turn(pb, p, hold=None, limit=HOLD + WARN + 80, frames=None):
    ch0 = pivot(pb)["ch"]
    for f in range(limit):
        if hold:
            hold()
        pb.tick()
        if frames is not None and f % 2 == 0:
            frames.append(pb.screen.image.copy())
        if pivot(pb)["ch"] != ch0:
            return f + 1
    return None


def room_a():
    def probe(pb, _tiles):
        p = pivot(pb)
        x, y = p["x"], p["y"]
        bx, by = x * 8, y * 8
        lay = layout(pb, p)
        # The walkway: two tiles on one axis, one or two on the other (#1421).
        def ring(ax, ay):
            return [world_tile(pb, i, j) for j in range(y - ay, y + 4 + ay)
                    for i in range(x - ax, x + 4 + ax)
                    if not (x <= i <= x + 3 and y <= j <= y + 3)]
        boxes = [(ax, ay) for ax, ay in ((1, 2), (2, 1))
                 if all(t in (BGT_FLOOR, BGT_FLOOR2, BGT_FLOOR3) for t in ring(ax, ay))]
        ax, ay = boxes[0] if boxes else (2, 2)
        doors = [(i, j) for j in range(y - ay - 3, y + 7 + ay)
                 for i in range(x - ax - 3, x + 7 + ax)
                 if world_tile(pb, i, j) == BGT_DOOR]
        # BG tiles 109..110: the $8000 block, or $9000 when LCDC bit 4 is clear.
        lcdc = pb.memory[0xFF40]
        base = 0x8000 if lcdc & 0x10 else 0x9000
        vram = [pb.memory[1, base + RAIL_H * 16 + k] for k in range(32)]
        record = dict(case="placement", site=(x, y), channel=p["ch"], layout=lay,
                      walkway_plain=bool(boxes), walkway=(ax, ay),
                      doors_near=doors, live=pb.memory[PIVOT_LIVE],
                      vram_ok=vram == art_bytes())
        records.append(record)
        assert channel_ok(lay, p["ch"]), record
        assert record["walkway_plain"] and not doors, record
        assert record["live"] == p["i"] + 1, record
        assert record["vram_ok"], record

        # Watch a beat from the walkway beside it, on a two-tile side: above
        # a tall (6x8) walkway, left of a wide (8x6) one.
        if ay == 2:
            ready_hero(pb, bx + 8, by - 16)
        else:
            ready_hero(pb, bx - 16, by + 8)
        for _ in range(60):
            pb.tick()
            clear_entities(pb)
        before = doors_connected(pb)
        # Into the warning: its first frame, so the hold must be seen first
        # (the settle above can end inside a warning, and timing one from
        # its middle comes up short).
        warned = None
        held = pivot(pb)["phase"] == 0
        for f in range(HOLD + WARN + 20):
            pb.tick()
            clear_entities(pb)
            if f % 2 == 0:
                gif.append(pb.screen.image.copy())
            if pivot(pb)["phase"] == 0:
                held = True
            elif held:
                warned = f
                break
        assert warned is not None, pivot(pb)
        ch0 = pivot(pb)["ch"]
        pb.tick(10)
        ns, we = sides(x, y)
        rails, closing = (ns, we) if ch0 == 0 else (we, ns)
        warn_attr = dict(rails=[bg_attr(pb, a, b) for a, b in rails],
                         closing=[bg_attr(pb, a, b) for a, b in closing])
        pb.screen.image.save(str(out / "pivot-warning.png"))
        frames_to_turn = wait_turn(pb, p, frames=gif) + 10
        pb.tick(4)
        pb.screen.image.save(str(out / "pivot-turned.png"))
        lay2 = layout(pb, p)
        after = doors_connected(pb)
        turned_attr = [bg_attr(pb, a, b) for a, b in closing]
        record = dict(case="beat", warn_frames=frames_to_turn,
                      warn_attr=warn_attr, turned_attr=turned_attr,
                      channel=(ch0, pivot(pb)["ch"]), layout=lay2,
                      doors=(before, after))
        records.append(record)
        assert WARN <= frames_to_turn <= WARN + 2, record
        assert all(a & 7 == BGPAL_CRACK and a & 8 for a in warn_attr["rails"]), record
        assert all(a & 7 == BGPAL_CRACK for a in warn_attr["closing"]), record
        assert all(a & 7 == BGPAL_WALL and a & 8 for a in turned_attr), record
        assert channel_ok(lay2, 1 - ch0), record
        assert before == after and before[0] >= 2 and before[0] == before[1], record
        for _ in range(60):
            pb.tick()
            clear_entities(pb)
            if pb.frame_count % 2 == 0:
                gif.append(pb.screen.image.copy())

        # A hero standing in the channel turns with it.
        ch = pivot(pb)["ch"]
        # In the channel, one cell in from an open side. In channel 1 the
        # spot is (bx+8, by+4), whose turn lands on (bx+10, by+6): from
        # (bx+8, by+1) it would land on (bx+13, by+6), the body probe at
        # x+13 on the north-east post, and the hero (clear where it stood,
        # a rail at head height) would stay put. #1421's fixture is the
        # first to reach this branch.
        hx, hy = (bx + 2, by + 6) if ch == 0 else (bx + 8, by + 4)
        ready_hero(pb, hx, hy)

        def stay():
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
            clear_entities(pb)
        wait_turn(pb, p, hold=stay, frames=gif)
        pb.tick(1)
        new = hero(pb)
        ox, oy = bx + 16, by + 16
        cx, cy = hx + 8, hy + 10
        want = (ox - (cy - oy) - 8, oy + (cx - ox) - 10)
        record = dict(case="hero-turns", before=(hx, hy), after=new, want=want,
                      solid=hero_tiles_solid(pb), hp=pb.memory[PL + 2])
        records.append(record)
        pb.screen.image.save(str(out / "pivot-hero-turned.png"))
        assert new == want, record
        assert not record["solid"] and record["hp"] == 20, record

        # A hero half on a cell about to close, half on the walkway, is put
        # clear (never inside a rail).
        for _ in range(30):
            pb.tick()
            clear_entities(pb)
        ch = pivot(pb)["ch"]
        # Straddle the closing side's outer edge: channel 0 closes west/east.
        if ch == 0:
            hx, hy = bx - 8, by + 8       # west side, half outside
        else:
            hx, hy = bx + 8, by - 10      # north side, half outside
        ready_hero(pb, hx, hy)
        wait_turn(pb, p, hold=stay)
        pb.tick(1)
        record = dict(case="hero-edge", before=(hx, hy), after=hero(pb),
                      solid=hero_tiles_solid(pb))
        records.append(record)
        assert not record["solid"], record

        # A body on the section holds the turn; the beat is given up.
        for _ in range(30):
            pb.tick()
            clear_entities(pb)
        ready_hero(pb, bx - 60, by)
        e = EN    # slot 0: an inert pickup on the centre
        hold_ch = pivot(pb)["ch"]

        def body():
            put16(pb, PL + 9, bx - 60)
            put16(pb, PL + 11, by)
            pb.memory[e] = 3            # ENT_PICKUP
            pb.memory[e + 1] = 1        # EF_ACTIVE
            pb.memory[e + 16] = 200     # state_timer: a live pickup
            pb.memory[e + 25] = 0x88    # hitbox
            put16(pb, e + 3, bx + 8)
            put16(pb, e + 7, by + 8)
        turned = wait_turn(pb, p, hold=body, limit=HOLD + WARN + 70)
        record = dict(case="body-holds", turned=turned,
                      channel=(hold_ch, pivot(pb)["ch"]), phase=pivot(pb)["phase"])
        records.append(record)
        clear_entities(pb)
        assert turned is None and pivot(pb)["phase"] == 0, record
        assert channel_ok(layout(pb, p), hold_ch), record

        # A Vault Hand grab warps to the foyer, a build that skips
        # trap_prepare_room: the pivot must not keep turning there.
        armed = []
        warp, fresh = addr("_pending_foyer_warp"), addr("_new_monsters_in_room")

        def grab(_ctx):
            if not armed:
                pb.memory[fresh] = 1
                pb.memory[warp] = 1
                armed.append(1)
        full = int(__import__("re").search(
            r"DEF _room_tick 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text()
        ).group(1), 16)
        pb.hook_register(full >> 16, full & 0xFFFF, grab, None)
        for _ in range(60):
            pb.tick()
            if armed and pb.memory[warp] == 0:
                break
        pb.hook_deregister(full >> 16, full & 0xFFFF)
        pb.tick(30)
        box = [(i, j) for j in range(y, y + 4) for i in range(x, x + 4)]
        before = [world_tile(pb, i, j) for i, j in box]
        for _ in range(HOLD + WARN + 80):
            pb.tick()
            clear_entities(pb)
        after = [world_tile(pb, i, j) for i, j in box]
        record = dict(case="foyer-warp", warped=bool(armed) and pb.memory[warp] == 0,
                      walls=pb.memory[TRAP + 5], live=pb.memory[PIVOT_LIVE],
                      unchanged=before == after,
                      rails=sum(t in (RAIL_H, RAIL_V) for t in after))
        records.append(record)
        assert record["warped"] and record["walls"] == 0 and record["live"] == 0, record
        assert record["unchanged"] and record["rails"] == 0, record
    generated_room(ROOM_A[0], seed=PIVOT_SEED, local_room=ROOM_A[1], probe=probe)


# Rooms whose every rule site gets (a) and (b): test_pivot_placement.py's
# placing fixtures, and two census rooms with many sites and two door
# openings (8:5 and 4:5 are dead ends: one opening, nothing to keep linked).
# 113 sites at the call, 75 of them only #1421's, 69 with a door pair;
# the no-walkway control turns 66 down.
SAFETY_ROOMS = [(0x1378BEEF, 8, 4), (0x1378BEEF, 8, 5), (0xCAFE1234, 4, 8),
                (0xCAFE1234, 8, 8), (0x1378BEEF, 4, 5), (0x1378BEEF, 4, 17),
                (0x12345678, 5, 4)]
PLACE = int(next(line.split()[2] for line in open(str(ROM)[:-4] + ".noi")
                 if line.startswith("DEF _trap_pivot_place ")), 16)


def walkway_safety():
    """(a) and (b) for every rule site at the call. The tiles are the call's
    (no pivot yet), plus the exits the room opens once it is cleared: at
    build time a room shows only the door it was entered by."""
    seen = []
    snaps = []
    init = PyBoy.__init__

    def hooked(self, *a, **k):
        init(self, *a, **k)

        def at_place(pb):
            w, h, t = pivot_rule.room_tiles(pb)
            snaps.append(dict(w=w, h=h, t=t, sites=pivot_rule.rule_sites(pb)))
        self.hook_register(PLACE >> 16, PLACE & 0xFFFF, at_place, self)

    def opened(pb, _tiles):
        for _ in range(90):
            pb.tick()
            clear_entities(pb)
        snap = snaps[-1]
        w, h = snap["w"], snap["h"]
        snap["exits"] = [(x, y) for y in range(h) for x in range(w)
                         if (x in (0, w - 1) or y in (0, h - 1))
                         and world_tile(pb, x, y) & 0x7F == BGT_DOOR]

    PyBoy.__init__ = hooked
    try:
        for seed, stage, cell in SAFETY_ROOMS:
            n = len(snaps)
            generated_room(stage, seed=seed, local_room=cell, probe=opened)
            # One placement per room: a room that never rolls one (or a
            # walk through another that does) would mislabel the snapshot.
            assert len(snaps) == n + 1, (hex(seed), stage, cell, len(snaps) - n)
            snap = snaps[-1]
            snap["room"] = f"{seed:#x} {stage}:{cell}"
    finally:
        PyBoy.__init__ = init
    for snap in snaps:
        w, h, t = snap["w"], snap["h"], [row[:] for row in snap["t"]]
        for x, y in snap["exits"]:
            t[y][x] = BGT_DOOR
        for x, y in snap["sites"]:
            before, cut = pivot_rule.doors_kept(t, w, h, x, y)
            seen.append(dict(room=snap["room"], site=(x, y),
                             relaxed=not pivot_rule.old_rule(snap["t"], x, y),
                             linked=len(before), cut=sorted(cut),
                             stuck=pivot_rule.eject_ok(t, w, h, x, y)))
    # The control: every 4x4 section of plain floor, no walkway at all. The
    # checks must turn some of those down, or they could pass anything.
    control = 0
    for snap in snaps:
        w, h, t = snap["w"], snap["h"], [row[:] for row in snap["t"]]
        for x, y in snap["exits"]:
            t[y][x] = BGT_DOOR
        for y in range(1, h - 4):
            for x in range(1, w - 4):
                if all(snap["t"][j][i] in pivot_rule.FLOOR
                       for j in range(y, y + 4) for i in range(x, x + 4)):
                    control += bool(pivot_rule.doors_kept(t, w, h, x, y)[1]
                                    or pivot_rule.eject_ok(t, w, h, x, y))
    bad = [s for s in seen if s["cut"] or s["stuck"]]
    record = dict(case="walkway-safety", sites=len(seen),
                  relaxed=sum(s["relaxed"] for s in seen),
                  with_door_pairs=sum(s["linked"] > 0 for s in seen),
                  rooms={s["room"]: dict(sites=len(s["sites"]), exits=len(s["exits"]),
                                         pairs=max((e["linked"] for e in seen
                                                    if e["room"] == s["room"]), default=0))
                         for s in snaps}, control_turned_down=control, bad=bad)
    records.append(record)
    # Not vacuous: the relaxed rule's own sites, in rooms with doors to keep
    # linked.
    assert record["relaxed"] >= 60 and record["with_door_pairs"] >= 50, record
    assert control > 0, record
    assert not bad, record


def revisit():
    sites = []

    def probe(pb, _tiles):
        p = pivot(pb)
        sites.append((p["x"], p["y"], p["ch"]))
    generated_room(ROOM_B[0], seed=ROOM_B[1], local_room=ROOM_B[2], probe=probe)
    generated_room(ROOM_B[0], seed=ROOM_B[1], local_room=ROOM_B[2], probe=probe)
    record = dict(case="revisit", sites=sites)
    records.append(record)
    assert sites[0] == sites[1], record


def early_stages():
    # None before Toxic Mire, never in Frost Vault (stage index 3).
    found = []
    for stage, cell in ((3, 5), (3, 9), (3, 11), (2, 5)):
        def probe(pb, _tiles):
            n = pb.memory[TRAP + 5]
            kinds = [pb.memory[TRAP + 14 + i] & KIND_MASK for i in range(n)]
            found.append((stage, cell, KIND_PIVOT in kinds, pb.memory[PIVOT_LIVE]))
        generated_room(stage, seed=SEED, local_room=cell, probe=probe)
    record = dict(case="early-stages", rooms=found)
    records.append(record)
    assert not any(f[2] or f[3] for f in found), record


try:
    room_a()
    walkway_safety()
    revisit()
    early_stages()
    print("[trap-pivot] PASS a 4x4 turnstile holds, warns in amber, turns a"
          " quarter without changing door connectivity, turns a hero with it,"
          " puts a straddling hero clear, waits for a body, stops on a foyer"
          " warp, keeps doors linked for a 2x2 body and a clear spot for a"
          " hero at every site of the relaxed walkway rule, rebuilds on a"
          " revisit, none before Toxic Mire")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2, default=str))
    if gif:
        gif[0].save(out / "pivot.gif", save_all=True, append_images=gif[1:],
                    duration=33, loop=0)
