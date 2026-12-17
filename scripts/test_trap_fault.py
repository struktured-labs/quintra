#!/usr/bin/env python3
"""Fault lines (#1382): a crack crawls across one lane, then erupts.

A fault picks a lane, two tile rows wall to wall, centred on the hero, and
commits to it. An amber crack crawls across the lane's floor for at least 48
frames; then a 2x2 band of shards races along it, reverting behind its head.
Touching the band costs one heart, once per event, and knocks the hero out
of the lane. The crack and the shards are written to the BG map only: the
room's tile store, and so collision and every door, never changes.

Rooms are real generated dungeon cells (seed 0xCAFE1234); the state lives in
a wall-trap slot at _reach_queue + 642 (src/game/trap_hazards.h), kind 0x90.
A capture (PNGs and an animated GIF) goes to builds/trap-fault-<rom sha>/.
"""
import hashlib
import json
import re
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import EN, PL, addr, clear_entities, put16, world_tile

BGT_FLOOR, BGT_FLOOR2, BGT_FLOOR3, BGT_SPIKES = 1, 19, 20, 31
BGPAL_FLOOR, BGPAL_CRACK = 0, 4
TRAP = addr("_reach_queue") + 642
RS = addr("_run_state")
RS_BOSSES = 11
SEED = 0xCAFE1234
KIND_MASK, KIND_FAULT = 0xB0, 0x90
WARN_MIN = 64      # the code's floor; the design asks for 48
ROOM_A = (6, 5)     # stage index 6 (Golden Temple), cell 5
ROOM_B = (6, 11)    # stage index 6, cell 11 (with wall spikes)
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
WORLD_W, WORLD_H = addr("_room_world_width"), addr("_room_world_height")
# BGT_FLOOR2 is also a press plate, an ice bridge and a pivot centre, with
# their own colours: the fault leaves it alone.
PLAIN = {BGT_FLOOR, BGT_FLOOR3}
SCREEN = addr("_loop_current_screen")
SCREEN_ROOM, SCREEN_INVENTORY = 5, 9

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-fault-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif = []


def get16(pb, address):
    value = pb.memory[address] | (pb.memory[address + 1] << 8)
    return value - 0x10000 if value & 0x8000 else value


def fault(pb):
    n = pb.memory[TRAP + 5]
    found = [i for i in range(n)
             if pb.memory[TRAP + 14 + i] & KIND_MASK == KIND_FAULT]
    assert len(found) == 1, [hex(pb.memory[TRAP + 14 + i]) for i in range(n)]
    i = found[0]
    s = pb.memory[TRAP + 14 + i]
    return dict(i=i, row=pb.memory[TRAP + 6 + i], head=pb.memory[TRAP + 10 + i],
                phase=s & 3, west=bool(s & 4), hit=bool(s & 8),
                timer=pb.memory[TRAP + 18 + i], kinds=[
                    pb.memory[TRAP + 14 + k] & KIND_MASK for k in range(n)])


def dims(pb):
    return pb.memory[WORLD_W] // 8, pb.memory[WORLD_H] // 8


BGT_THORN_POD, BGT_THORN = 99, 107   # a thorn bloom's own store cells


def store(pb):
    w, h = dims(pb)
    return [world_tile(pb, x, y) for y in range(h) for x in range(w)]


def same_store(a, b):
    """The fault writes the BG map only. A thorn bloom (#1383) may share the
    room, and it does write the store, so its cells are left out."""
    thorn = (BGT_THORN_POD, BGT_THORN)
    return all(x == y for x, y in zip(a, b) if x not in thorn and y not in thorn)


def vram(pb, x, y):
    mx = (pb.memory[ORIGIN_X] + x) & 31
    my = (pb.memory[ORIGIN_Y] + y) & 31
    a = 0x9800 + my * 32 + mx
    return pb.memory[0, a], pb.memory[1, a]


def lane_cells(pb, row):
    w, _ = dims(pb)
    return [(x, y) for y in (row, row + 1) for x in range(w)
            if world_tile(pb, x, y) in PLAIN]


def hero(pb):
    return get16(pb, PL + 9), get16(pb, PL + 11)


def ready_hero(pb, x, y):
    clear_entities(pb)
    pb.memory[PL] = 0
    pb.memory[PL + 1] = 20
    pb.memory[PL + 2] = 20
    pb.memory[PL + 15] = 0
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)


def floor_spot(pb, avoid=None):
    """A hero spot (x, y px) whose 2x2 body cells and its lane are floor,
    mid-room; with `avoid`, the nearest rows at least 4 from that lane."""
    w, h = dims(pb)
    best = None
    for ty in range(3, h - 4):
        if avoid is not None and abs(ty - avoid) < 4:
            continue
        for tx in range(w // 2 - 4, w // 2 + 5):
            cells = [(tx + a, ty + b) for a in (0, 1) for b in (0, 1, 2)]
            if all(world_tile(pb, *c) in PLAIN for c in cells):
                score = sum(world_tile(pb, x, ty + 1) in PLAIN for x in range(w))
                if avoid is not None:   # the nearest safe rows: the lane stays in view
                    score = -abs(ty - avoid)
                if best is None or score > best[0]:
                    best = (score, tx * 8, ty * 8 + 4)
    assert best, "no floor spot"
    return best[1], best[2]


def hold(pb, x, y):
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
    clear_entities(pb)


def trigger(pb):
    f = fault(pb)
    pb.memory[TRAP + 18 + f["i"]] = 0        # the idle countdown ends now


def room_a():
    def probe(pb, _tiles):
        f = fault(pb)
        record = dict(case="placement", fault=f, dims=dims(pb))
        records.append(record)
        assert f["kinds"].count(KIND_FAULT) == 1 and f["phase"] == 0, record
        assert 0 < f["timer"] <= 183, record   # counting down since entry
        before = store(pb)

        # 1. Aim, then sidestep: the crawl warns, the band passes, no harm.
        hx, hy = floor_spot(pb)
        ready_hero(pb, hx, hy)
        for _ in range(30):
            pb.tick()
            hold(pb, hx, hy)
        trigger(pb)
        pb.tick()
        hold(pb, hx, hy)
        f = fault(pb)
        row = f["row"]
        assert f["phase"] == 1 and row == (hy + 8) >> 3, f
        sx, sy = floor_spot(pb, avoid=row)
        ready_hero(pb, sx, sy)
        cells = lane_cells(pb, row)
        w, _ = dims(pb)
        others = [(x, y) for y in (row, row + 1) for x in range(w)
                  if world_tile(pb, x, y) not in PLAIN]
        others_before = [vram(pb, *c) for c in others]
        others_changed = set()
        crawl, amber_seen, erupt_at = 0, set(), None
        band, cols = [], []
        for frame in range(400):
            pb.tick()
            hold(pb, sx, sy)
            if frame % 2 == 0:
                gif.append(pb.screen.image.copy())
            f = fault(pb)
            for c, v in zip(others, others_before):
                if vram(pb, *c) != v:
                    others_changed.add(c)
            if f["phase"] == 1:
                crawl += 1
                for c in cells:
                    if vram(pb, *c)[1] & 7 == BGPAL_CRACK:
                        amber_seen.add(c)
                if crawl == 30:
                    pb.screen.image.save(str(out / "fault-crawl.png"))
            elif f["phase"] == 2 and erupt_at is None:
                erupt_at = frame
            if erupt_at is not None and f["phase"] == 2 and not band:
                # The band, sampled once it passes the hero's column (so it
                # is on screen for the capture).
                now = [c for c in cells if vram(pb, *c)[0] == BGT_SPIKES]
                if now and abs(now[0][0] - (sx >> 3)) <= 2:
                    band = now
                    cols = sorted({c[0] for c in band})
                    pb.screen.image.save(str(out / "fault-erupt.png"))
            if erupt_at is not None and f["phase"] == 0:
                break
        after_vram = [vram(pb, *c) for c in cells]
        record = dict(case="sidestep", row=row, crawl_frames=crawl + 1,
                      amber=len(amber_seen), cells=len(cells),
                      band_cols=cols, band_cells=len(band),
                      hp=pb.memory[PL + 2], store_same=same_store(store(pb), before),
                      reverted=all(v == (world_tile(pb, *c), BGPAL_FLOOR)
                                   for c, v in zip(cells, after_vram)),
                      phase=fault(pb)["phase"], other_cells=len(others),
                      others_changed=sorted(others_changed))
        records.append(record)
        assert record["crawl_frames"] >= WARN_MIN, record
        assert record["amber"] == record["cells"], record
        assert len(cols) == 2 and cols[1] - cols[0] == 1, record
        assert record["hp"] == 20 and record["store_same"], record
        assert record["reverted"] and record["phase"] == 0, record
        # Walls, props and BGT_FLOOR2 cells (press plates) keep their look.
        assert not record["others_changed"], record

        # 1b. The Pack screen mid-crawl: its redraw wipes the amber, so the
        # event goes back to idle rather than erupt unwarned.
        ready_hero(pb, hx, hy)
        for _ in range(10):
            pb.tick()
            hold(pb, hx, hy)
        trigger(pb)
        for _ in range(40):
            pb.tick()
            hold(pb, hx, hy)
        mid = fault(pb)
        pb.button_press("start"); pb.tick(8); pb.button_release("start")
        pb.tick(40)
        opened = pb.memory[SCREEN]
        pb.button_press("b"); pb.tick(8); pb.button_release("b")
        for _ in range(40):
            pb.tick()
            hold(pb, hx, hy)
        back = fault(pb)
        record = dict(case="pack-resume", mid=mid, opened=opened,
                      screen=pb.memory[SCREEN], back=back,
                      lane_clean=all(vram(pb, *c) == (world_tile(pb, *c), BGPAL_FLOOR)
                                     for c in lane_cells(pb, mid["row"])),
                      hp=pb.memory[PL + 2])
        records.append(record)
        assert mid["phase"] == 1 and opened == SCREEN_INVENTORY, record
        assert record["screen"] == SCREEN_ROOM and back["phase"] == 0, record
        assert back["timer"] > 60 and record["lane_clean"], record
        assert record["hp"] == 20, record

        # 2. Stand in the lane: one heart, knocked out, one hit per event.
        ready_hero(pb, hx, hy)
        for _ in range(10):
            pb.tick()
            hold(pb, hx, hy)
        trigger(pb)
        hits, hp_trace, pushed = 0, [], None
        for frame in range(400):
            pb.tick()
            clear_entities(pb)
            f = fault(pb)
            hp = pb.memory[PL + 2]
            if hp_trace and hp < hp_trace[-1]:
                hits += 1
                pushed = hero(pb)
                pb.screen.image.save(str(out / "fault-hit.png"))
                # Back into the band with no i-frames: the event has hit.
                pb.memory[PL + 15] = 0
                put16(pb, PL + 9, hx)
                put16(pb, PL + 11, hy)
            elif pushed is None:
                hold(pb, hx, hy)
            if frame % 2 == 0 and len(gif) < 400:
                gif.append(pb.screen.image.copy())
            hp_trace.append(hp)
            if pushed is not None and f["phase"] == 0:
                break
        lane_top, lane_bot = row * 8, row * 8 + 16
        record = dict(case="hit", hits=hits, hp=pb.memory[PL + 2],
                      pushed=pushed, lane=(lane_top, lane_bot),
                      store_same=same_store(store(pb), before))
        records.append(record)
        assert hits == 1 and record["hp"] == 18, record
        # Knocked across the lane, not along it.
        assert pushed[0] == hx and abs(pushed[1] - hy) >= 8, record
        assert record["store_same"], record
    generated_room(ROOM_A[0], seed=SEED, local_room=ROOM_A[1], probe=probe)


def revisit():
    seen = []

    def probe(pb, _tiles):
        f = fault(pb)
        seen.append((f["i"], f["timer"]))
    generated_room(ROOM_B[0], seed=SEED, local_room=ROOM_B[1], probe=probe)
    generated_room(ROOM_B[0], seed=SEED, local_room=ROOM_B[1], probe=probe)
    record = dict(case="revisit", seen=seen)
    records.append(record)
    assert seen[0] == seen[1], record


def none_where_barred():
    rooms = []

    def kinds(pb):
        n = pb.memory[TRAP + 5]
        return [pb.memory[TRAP + 14 + i] & KIND_MASK for i in range(n)]
    for stage, cell in ((1, 3), (2, 5), (3, 3), (3, 5), (3, 8), (3, 9)):
        def probe(pb, _t, stage=stage, cell=cell):
            rooms.append((stage, cell, None, KIND_FAULT in kinds(pb)))
        generated_room(stage, seed=SEED, local_room=cell, probe=probe)
    # The post-win descent repeats the themes as bosses_beaten % 9: 12 is
    # Frost Vault again, 13 Toxic Mire, both at stage 8. Force the count
    # from trap_prepare_room's entry, in stage-8 cells walked in as usual:
    # none at 12, some at 13.
    import re
    full = int(re.search(r"DEF _trap_prepare_room 0x([0-9A-Fa-f]+)",
                         ROM.with_suffix(".noi").read_text()).group(1), 16)
    descent = {12: 0, 13: 0}
    seen = {12: [0, 0], 13: [0, 0]}     # rooms entered, rooms with any trap
    # Descent rooms reuse stage 8's room range (campaign_stage clamps);
    # only the theme takes bosses_beaten % 9.
    for forced, stage in ((12, 8), (13, 8)):   # Frost, Toxic Mire themes
        for seed in (SEED, 0x13821382):
            for cell in range(2, 20):
                def pre(pb, _addrs, forced=forced):
                    def force(_ctx):
                        pb.memory[RS + RS_BOSSES] = forced
                    pb.hook_register(full >> 16, full & 0xFFFF, force, None)

                def probe(pb, _t, forced=forced):
                    k = kinds(pb)
                    seen[forced][0] += 1
                    seen[forced][1] += bool(k)
                    descent[forced] += KIND_FAULT in k
                try:
                    generated_room(stage, seed=seed, local_room=cell,
                                   probe=probe, pre_cross=pre)
                except AssertionError:
                    pass
    rooms.append(("descent seen", seen))
    rooms.append(("descent faults", descent))
    record = dict(case="barred", rooms=rooms)
    records.append(record)
    assert not any(len(r) == 4 and r[3] is True for r in rooms), record
    # Rooms with traps were really built at 12 (not every entry failing),
    # and the descent does roll fault lines (13). The two counts use
    # different trap_hash rolls, so the mutation run (theme test removed:
    # 4 fault lines at 12) is what shows the guard is the cause.
    assert seen[12][0] >= 12 and seen[12][1] >= 4, record
    assert descent[12] == 0 and descent[13] >= 1, record


def boss_pack():
    """A boss room never resumes a fault. Its trap bytes are the Colossus's
    parts (spawn_reach.h), so a trap_wall_count there is a part coordinate,
    and a resume walking it would rewrite live boss state (#1382 review)."""
    from test_boss_identity import enter_boss
    noi = ROM.with_suffix(".noi").read_text()
    def sym(name):
        return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi).group(1), 16)
    pb, _boss = enter_boss(7, keep_open=True)
    calls = {"piece": 0, "fault": 0}
    for name, key in (("_trap_set_piece_resume", "piece"),
                      ("_trap_fault_resume", "fault")):
        full = sym(name)
        pb.hook_register(full >> 16, full & 0xFFFF,
                         lambda _c, key=key: calls.__setitem__(key, calls[key] + 1),
                         None)
    pb.tick(30)
    # A fist's y, as the Golem/Hydra leaves byte 647 mid-fight.
    pb.memory[TRAP + 5] = 100
    pb.button_press("start"); pb.tick(8); pb.button_release("start")
    pb.tick(40)
    opened = pb.memory[SCREEN]
    pb.button_press("b"); pb.tick(8); pb.button_release("b")
    pb.tick(60)
    record = dict(case="boss-pack", opened=opened, screen=pb.memory[SCREEN],
                  calls=dict(calls))
    records.append(record)
    pb.stop(save=False)
    assert opened == SCREEN_INVENTORY and record["screen"] == SCREEN_ROOM, record
    assert calls["piece"] >= 1 and calls["fault"] == 0, record


try:
    room_a()
    boss_pack()
    revisit()
    none_where_barred()
    print("[trap-fault] PASS a crack crawls the hero's lane in amber for 48+"
          " frames, a 2x2 band of shards races along it and reverts, a"
          " sidestep is safe, standing in it costs one heart once, the tile"
          " store (doors, collision) never changes, none before Toxic Mire"
          " or in Frost Vault, never resumed in a boss room")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2, default=str))
    if gif:
        gif[0].save(out / "fault.gif", save_all=True, append_images=gif[1:],
                    duration=33, loop=0)
