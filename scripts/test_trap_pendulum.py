#!/usr/bin/env python3
"""Pendulum blades (#1375): a 2x2 steel blade on a chain swings from an iron
pivot across a lane, on a fixed 120-frame beat, 24 px either side of the
pivot. It flashes at each end of its swing, the floor cells at its reach
glow amber, a touch costs one heart and knocks the hero along the swing,
and a hero who waits for the blade to reach the far end walks past unhurt.

Rooms are real generated dungeon cells (seed 0xCAFE1234); the state lives
in a wall-trap slot at _reach_queue + 642 (src/game/trap_hazards.h), kind
0x30, with its slot + 1 in trap_pend_live. A capture (PNGs and an animated GIF)
goes to builds/trap-pendulum-<rom sha>/.
"""
import hashlib
import json
import re
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import PL, addr, clear_entities, put16, world_tile

BGT_DOOR, BGT_FLOOR2 = 3, 19
PHOENIX_THREAD = 33
INV = PL + 24
TRAP = addr("_reach_queue") + 642
PEND_SLOT = addr("_trap_pend_live")
ENTITY_OAM_CAP = addr("_entity_oam_cap")
NEW_MONSTERS = addr("_new_monsters_in_room")
SCREEN = addr("_loop_current_screen")
SEED = 0xCAFE1234
KIND_MASK, KIND_PEND = 0x30, 0x30
PERIOD, AMP = 120, 24
OAM_LO = 34
Y_ROOM = (4, 9)     # stage 5 (index 4), cell 9: swings along y
X_ROOM = (5, 6)     # stage 6 (index 5), cell 6: swings along x
ART = Path(__file__).resolve().parent.parent / "src" / "render" / "pendulum_art.h"
TILE = int(re.search(r"#define PEND_TILE +(\d+)", (
    ART.parent.parent / "game" / "trap_pendulum.c").read_text())[1])

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-pendulum-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif = []


def get16(pb, address):
    value = pb.memory[address] | (pb.memory[address + 1] << 8)
    return value - 0x10000 if value & 0x8000 else value


def pendulum(pb):
    n = pb.memory[TRAP + 5]
    found = [i for i in range(n)
             if pb.memory[TRAP + 14 + i] & KIND_MASK == KIND_PEND]
    assert len(found) == 1, [hex(pb.memory[TRAP + 14 + i]) for i in range(n)]
    i = found[0]
    return dict(i=i, x=pb.memory[TRAP + 6 + i], y=pb.memory[TRAP + 10 + i],
                axis=(pb.memory[TRAP + 14 + i] >> 2) & 1)


def beat(pb, p):
    return pb.memory[TRAP + 18 + p["i"]]


def oam(pb, n):
    base = 0xFE00 + 4 * n
    return [pb.memory[base + k] for k in range(4)]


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


def hero(pb):
    return get16(pb, PL + 9), get16(pb, PL + 11)


def wait_beat(pb, p, want, limit=2 * PERIOD + 4, hold=None):
    for _ in range(limit):
        if beat(pb, p) == want:
            return True
        if hold:
            hold()
        pb.tick()
        clear_entities(pb)
    return False


def art_bytes():
    text = ART.read_text()
    body = text[text.index("{") + 1:text.index("};")]
    return [int(v, 16) for v in body.replace(",", " ").split()]


def frame(pb, every=2):
    if pb.frame_count % every == 0:
        gif.append(pb.screen.image.copy())


def y_pendulum():
    def probe(pb, _tiles):
        p = pendulum(pb)
        x, y = p["x"], p["y"]
        cx, cy = (x + 1) * 8, (y + 1) * 8
        assert p["axis"] == 0, p
        assert pb.memory[PEND_SLOT] == p["i"] + 1, pb.memory[PEND_SLOT]
        # The reach is marked on the floor: two cells at each end.
        ends = [world_tile(pb, x + k, y - 3) for k in (0, 1)] \
            + [world_tile(pb, x + k, y + 4) for k in (0, 1)]
        # No doorway within reach of the band.
        doors = [(i, j) for j in range(y - 6, y + 8) for i in range(x - 4, x + 6)
                 if world_tile(pb, i, j) == BGT_DOOR]
        vram = [pb.memory[1, 0x8000 + TILE * 16 + k] for k in range(6 * 16)]
        ready_hero(pb)
        # Watch two beats from beside the band, out of its reach.
        put16(pb, PL + 9, (x + 4) * 8)
        put16(pb, PL + 11, (y - 1) * 8)
        for _ in range(60):        # let the camera scroll over to the hero
            pb.tick()
            clear_entities(pb)
        cam = (pb.memory[addr("_room_camera_x")], pb.memory[addr("_room_camera_y")])
        heads, flashes, beats, cap = [], 0, set(), []
        for f in range(2 * PERIOD):
            pb.tick()
            clear_entities(pb)
            frame(pb)
            o = oam(pb, OAM_LO + 1)
            heads.append(o[0])
            flashes += (o[3] & 7) == 3
            beats.add(beat(pb, p))
            cap.append(pb.memory[ENTITY_OAM_CAP])
            if f in (30, 60, 90):
                pb.screen.image.save(str(out / f"y-swing-{f}.png"))
        pivot, chain = oam(pb, OAM_LO), oam(pb, OAM_LO + 5)
        tiles = [oam(pb, OAM_LO + k)[2] for k in range(6)]
        props = [oam(pb, OAM_LO + k)[3] for k in range(6)]
        lit = [world_tile(pb, x, y - 3), world_tile(pb, x, y + 4)]
        record = dict(case="y-swing", site=(x, y), ends=ends, doors=doors,
                      head_y=(min(heads), max(heads)), flash_frames=flashes,
                      beats=len(beats), pivot=pivot, chain=chain, tiles=tiles,
                      props=props, entity_cap=sorted(set(cap)), camera=cam,
                      vram_ok=vram == art_bytes(), hp=pb.memory[PL + 2])
        records.append(record)
        assert ends == [BGT_FLOOR2] * 4, record
        assert not doors, record
        assert record["vram_ok"], record
        assert record["beats"] == PERIOD, record
        # The head (OAM 35) sweeps 2 * AMP px; the pivot sits at the centre.
        assert max(heads) - min(heads) == 2 * AMP, record
        assert pivot[0] == cy - cam[1] + 12, record
        assert tiles == [TILE + 4, TILE, TILE + 1, TILE + 2, TILE + 3, TILE + 5], record
        assert all(pr & 0x08 for pr in props), record     # VRAM bank 1
        # The ends flash: about 12 frames of each half beat.
        assert 30 <= flashes <= 70, record
        assert record["entity_cap"] == [OAM_LO], record
        assert record["hp"] == 20, record

        # A hit: stand on the swing's centre and wait for the blade.
        ready_hero(pb)
        hx, hy = cx - 8, cy - 10
        put16(pb, PL + 9, hx)
        put16(pb, PL + 11, hy)
        hit_at = None
        for f in range(PERIOD):
            pb.tick()
            frame(pb, 1)
            clear_entities(pb)
            if pb.memory[PL + 2] < 20:
                hit_at = beat(pb, p)
                pb.screen.image.save(str(out / "y-hit.png"))
                break
        after = hero(pb)
        record = dict(case="y-hit", hp=pb.memory[PL + 2], beat=hit_at,
                      before=(hx, hy), after=after, iframes=pb.memory[PL + 15])
        records.append(record)
        assert record["hp"] == 18, record
        # Knocked across the swing, out of the band, never along it.
        assert after[1] == hy and abs(after[0] - hx) == 12, record
        assert record["iframes"] >= 50, record
        # Standing where the knock left it, the hero is not hit again: two
        # full beats, long past the i-frames.
        for _ in range(2 * PERIOD):
            put16(pb, PL + 9, after[0])
            put16(pb, PL + 11, after[1])
            pb.tick()
            frame(pb)
            clear_entities(pb)
        record = dict(case="y-no-second-hit", hp=pb.memory[PL + 2])
        records.append(record)
        assert record["hp"] == 18, record

        # A safe crossing: walk the band's top rows while the blade is at
        # the bottom half of its beat. Head core vs body never meet.
        ready_hero(pb)
        hy = cy - 26
        hx = cx - 28

        def wait_clear():
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
        assert wait_beat(pb, p, 2, hold=wait_clear)
        ready_hero(pb)
        hurt = False
        for _ in range(48):
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
            pb.tick()
            frame(pb)
            clear_entities(pb)
            hurt |= pb.memory[PL + 2] < 20
            hx += 1
        record = dict(case="y-safe-crossing", hurt=hurt, end_x=hx)
        records.append(record)
        assert not hurt, record

        # Phoenix: a fatal hit is answered by the thread.
        for case, hp, phoenix in (("y-phoenix", 2, True), ("y-kill", 2, False)):
            ready_hero(pb, hp=hp, phoenix=phoenix)
            put16(pb, PL + 9, cx - 8)
            put16(pb, PL + 11, cy - 10)
            for _ in range(PERIOD):
                pb.tick()
                if pb.memory[PL + 2] != hp:
                    break
            pb.tick(3)
            record = dict(case=case, hp=pb.memory[PL + 2],
                          phoenix_slot=pb.memory[INV], screen=pb.memory[SCREEN])
            records.append(record)
            if phoenix:
                assert record["hp"] == 10 and record["phoenix_slot"] == 0xFF, record
            else:
                assert record["hp"] == 0, record
    generated_room(Y_ROOM[0], seed=SEED, local_room=Y_ROOM[1], probe=probe)


def x_pendulum():
    seen = {}

    def probe(pb, _tiles):
        p = pendulum(pb)
        seen.setdefault("sites", []).append((p["x"], p["y"], p["axis"]))
        assert p["axis"] == 1, p
        ready_hero(pb)
        put16(pb, PL + 9, (p["x"] - 1) * 8)
        put16(pb, PL + 11, (p["y"] + 4) * 8)
        pb.tick(60)
        xs = []
        for _ in range(PERIOD):
            pb.tick()
            clear_entities(pb)
            xs.append(oam(pb, OAM_LO + 1)[1])
        pb.screen.image.save(str(out / f"x-swing-{len(seen['sites'])}.png"))
        seen.setdefault("span", []).append(max(xs) - min(xs))
        seen.setdefault("hp", []).append(pb.memory[PL + 2])
        if len(seen["sites"]) == 2:
            # A wave brings a Basilisk in mid-room: its art takes the blade's
            # tiles, so the pendulum retires for good, even after it dies.
            pb.memory[NEW_MONSTERS] = 1
            pb.tick(2)
            seen["retired"] = pb.memory[PEND_SLOT]
            pb.memory[NEW_MONSTERS] = 0
            ready_hero(pb)
            put16(pb, PL + 9, p["x"] * 8)
            put16(pb, PL + 11, p["y"] * 8)
            for _ in range(PERIOD):
                pb.tick()
                clear_entities(pb)
            seen["after_retire"] = dict(live=pb.memory[PEND_SLOT],
                                        hp=pb.memory[PL + 2],
                                        cap=pb.memory[ENTITY_OAM_CAP],
                                        head_y=oam(pb, OAM_LO + 1)[0])
    # Twice: a revisit (a fresh boot of the same seed and cell) rebuilds the
    # same pendulum.
    generated_room(X_ROOM[0], seed=SEED, local_room=X_ROOM[1], probe=probe)
    generated_room(X_ROOM[0], seed=SEED, local_room=X_ROOM[1], probe=probe)
    record = dict(case="x-swing", **seen)
    records.append(record)
    assert seen["sites"][0] == seen["sites"][1], record
    assert seen["span"] == [2 * AMP, 2 * AMP], record
    assert seen["hp"] == [20, 20], record
    assert seen["retired"] == 0, record
    assert seen["after_retire"] == dict(live=0, hp=20, cap=40, head_y=0), record


def art_kept():
    # #1938: a room's own fight must not write over the blade. Its tiles were
    # 30..35 until the bullet kit's art (30..39) took them.
    kit, kept = [], []
    for stage, cell in ((4, 9), (5, 6), (6, 9), (7, 3), (8, 9)):
        def probe(pb, _tiles):
            m = pb.memory
            assert m[PEND_SLOT], f"no pendulum in stage {stage + 1}, room {cell}"
            for _ in range(700):
                m[PL + 15] = 60
                m[PL + 2] = m[PL + 1]
                pb.tick()
            assert m[PEND_SLOT], f"the pendulum of stage {stage + 1} retired: nothing to check"
            now = [m[1, 0x8000 + TILE * 16 + i] for i in range(96)]
            kept.append((stage + 1, now == art_bytes()))
            kit.append(any(m[1, 0x8000 + 36 * 16 + i] for i in range(64)))
        generated_room(stage, seed=SEED, local_room=cell, probe=probe)
    record = dict(case="art-kept", stages=kept, kit_loaded=kit)
    records.append(record)
    assert any(kit), record                # CONTROL: patterned volleys were fired
    assert all(ok for _, ok in kept), record


def early_stages():
    # Before Frost Vault (stage index 3) no room carries a pendulum.
    found = []
    for stage, cell in ((2, 6), (2, 9), (1, 6)):
        def probe(pb, _tiles):
            n = pb.memory[TRAP + 5]
            kinds = [pb.memory[TRAP + 14 + i] & KIND_MASK for i in range(n)]
            found.append((stage, cell, KIND_PEND in kinds, pb.memory[PEND_SLOT]))
        generated_room(stage, seed=SEED, local_room=cell, probe=probe)
    record = dict(case="early-stages", rooms=found)
    records.append(record)
    assert not any(f[2] or f[3] for f in found), record


try:
    y_pendulum()
    x_pendulum()
    art_kept()
    early_stages()
    print("[trap-pendulum] PASS swings 2x24 px on a 120-frame beat, flashes at"
          " its reach, hits for a heart with knockback, a timed crossing is"
          " safe, Phoenix saves, a revisit rebuilds it, new monsters retire it,"
          " none before Frost Vault, and a room's volleys leave its art alone")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2, default=str))
    if gif:
        gif[0].save(out / "pendulum.gif", save_all=True, append_images=gif[1:],
                    duration=33, loop=0)
