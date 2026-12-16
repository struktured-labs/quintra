#!/usr/bin/env python3
"""Magma swells (#1374): patches of crust that glow, surface into lava and
sink back, on a beat.

A swell is at least 2x2 tiles (4x2 or 2x4 bands; 4x4 pools from Shadow
Keep). It starts as the stage's cracked floor (BGT_FLOOR2), glows (the
warning, harmless) for most of a second, turns molten (costs a heart, then
the hero stumbles off), cools and crusts over again. It never sits within
four tiles of a door, on the hero's entry or on an enemy's spawn.

Rooms are real generated dungeon cells (seeds 0x1374BEEF and 0xCAFE1234). The swell state
lives at _reach_queue + 608, the count at + 667 (src/game/trap_magma.h).
Writes builds/trap-magma-<sha>/ with stills, capture.json and frames for
the capture GIF (--gif PATH assembles it).
"""
import argparse
import hashlib
import json
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import PL, addr, clear_entities, put16, world_tile

ap = argparse.ArgumentParser()
ap.add_argument("--gif", type=Path, help="also write the capture GIF here")
args = ap.parse_args()

BGT_DOOR, BGT_FLOOR2, GLOW, MOLTEN = 3, 19, 4, 6
CRUST, GLOWING, MOLTEN_PH, COOLING = 0, 1, 2, 3
Q = addr("_reach_queue")
MS, COUNT = Q + 608, Q + 667
SEED = 0xCAFE1234
# (stage, seed, cell) of real generated rooms.
EMBER_ROOM = (2, 0x1374BEEF, 2)   # Ember Depths: two swells
KEEP_ROOM = (5, 0x1374BEEF, 10)   # Shadow Keep: a 4x4 pool
FROST_ROOM = (3, SEED, 2)         # Frost Vault never has swells
# The post-win descent's Frost Vault (bosses_beaten 12) on a Void Sanctum
# layout. Before the theme check, this cell got two swells: the stage clamp
# reads 12 as 8.
DESCENT_FROST = (8, 0x1374BEEF, 11, 12)

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-magma-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif_frames = []
ART_H = Path("src/game/trap_magma_art.h").read_text()


def art_bytes(name):
    """The first 16-byte initialiser after `name` in trap_magma_art.h."""
    body = ART_H[ART_H.index(name):]
    nums = [int(t, 16) for t in body.replace(",", " ").split() if t.startswith("0x")]
    return nums[:16], nums[16:32]


def get16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def swells(pb):
    m = pb.memory
    return [dict(x=m[MS + k], y=m[MS + 3 + k], w=m[MS + 6 + k], h=m[MS + 9 + k],
                 phase=m[MS + 12 + k], timer=m[MS + 15 + k])
            for k in range(m[COUNT])]


def cells(s):
    return [(s["x"] + i, s["y"] + j) for j in range(s["h"]) for i in range(s["w"])]


def feet(pb):
    return ((get16(pb, PL + 9) + 8) >> 3, (get16(pb, PL + 11) + 12) >> 3)


def park_hero(pb, tx, ty):
    """Feet on tile (tx, ty)."""
    put16(pb, PL + 9, tx * 8 - 8 + 4)
    put16(pb, PL + 11, ty * 8 - 12 + 4)


def grab(pb):
    gif_frames.append(pb.screen.image.copy().convert("RGB"))


def step(pb, n=1, keep_clear=True, hold_hp=None):
    for _ in range(n):
        pb.tick()
        if keep_clear:
            clear_entities(pb)
        if hold_hp is not None:
            pb.memory[PL + 2] = hold_hp


def wait_phase(pb, k, want, limit=900, **kw):
    for _ in range(limit):
        if swells(pb)[k]["phase"] == want:
            return True
        step(pb, **kw)
    return False


def placement():
    def probe(pb, _tiles):
        ss = swells(pb)
        W = pb.memory[addr("_room_world_width")] >> 3
        H = pb.memory[addr("_room_world_height")] >> 3
        hero = feet(pb)
        rec = dict(case="placement", swells=ss, hero=hero)
        records.append(rec)
        assert len(ss) == 2, rec
        for s in ss:
            assert s["w"] >= 2 and s["h"] >= 2, rec
            assert all(world_tile(pb, x, y) == BGT_FLOOR2 for x, y in cells(s)), rec
            for y in range(max(0, s["y"] - 4), min(H, s["y"] + s["h"] + 4)):
                for x in range(max(0, s["x"] - 4), min(W, s["x"] + s["w"] + 4)):
                    assert world_tile(pb, x, y) != BGT_DOOR, (rec, "door", x, y)
            assert hero not in cells(s), rec
        pb.screen.image.save(str(out / "placed.png"))
    # The spawn check reads the enemies the room built, before any tick.
    generated_room(EMBER_ROOM[0], seed=EMBER_ROOM[1], local_room=EMBER_ROOM[2], probe=probe)


def beat_and_burn():
    def probe(pb, _tiles):
        s0 = swells(pb)[0]
        sx, sy = s0["x"], s0["y"]
        # Watch from two tiles left of the swell (clear of it and its ring).
        clear_entities(pb)
        pb.memory[PL + 2] = pb.memory[PL + 1] = 20
        park_hero(pb, sx - 2, sy)
        step(pb, 4)
        phases, frames_in = [], {}
        tiles_in = {}
        glow_art, _ = art_bytes("magma_glow_art")
        molten_a, molten_b = art_bytes("magma_molten_art")
        art_ok = {}
        for frame in range(1400):
            step(pb, hold_hp=20)
            park_hero(pb, sx - 2, sy)
            ph = swells(pb)[0]["phase"]
            frames_in[ph] = frames_in.get(ph, 0) + 1
            if not phases or phases[-1] != ph:
                phases.append(ph)
                step(pb, 2, hold_hp=20)   # the repaint is a VBlank later
                tiles_in.setdefault(ph, sorted({world_tile(pb, x, y)
                                                for x, y in cells(s0)}))
            if frame % 6 == 0:
                grab(pb)
            if ph == MOLTEN_PH and "glow" not in art_ok:
                base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
                vram = [pb.memory[1, base + 16 * GLOW + i] for i in range(16)]
                art_ok["glow"] = vram == glow_art
                mol = [pb.memory[1, base + 16 * MOLTEN + i] for i in range(16)]
                art_ok["molten"] = mol in (molten_a, molten_b)
                pb.screen.image.save(str(out / "molten.png"))
            if ph == GLOWING and "glow_png" not in art_ok:
                step(pb, 10, hold_hp=20)
                pb.screen.image.save(str(out / "glow.png"))
                art_ok["glow_png"] = True
            if len(phases) >= 6:
                break
        rec = dict(case="beat", swell=s0, phases=phases, frames_in=frames_in,
                   tiles_in={str(k): v for k, v in tiles_in.items()}, art=art_ok)
        records.append(rec)
        assert phases[:6] == [CRUST, GLOWING, MOLTEN_PH, COOLING, CRUST, GLOWING], rec
        assert tiles_in[CRUST] == [BGT_FLOOR2], rec
        assert tiles_in[GLOWING] == [GLOW] and tiles_in[COOLING] == [GLOW], rec
        assert tiles_in[MOLTEN_PH] == [MOLTEN], rec
        assert art_ok.get("glow") and art_ok.get("molten"), rec

        # The telegraph: a glow of at least 45 frames comes before each melt.
        for want in (GLOWING, MOLTEN_PH):
            assert wait_phase(pb, 0, want, hold_hp=20), (rec, want)
        assert wait_phase(pb, 0, CRUST, hold_hp=20)
        assert wait_phase(pb, 0, GLOWING, hold_hp=20)
        glow_frames = 0
        while swells(pb)[0]["phase"] == GLOWING:
            step(pb, hold_hp=20)
            glow_frames += 1
        rec["glow_frames"] = glow_frames
        assert glow_frames >= 45, rec

        # Burn: feet on the molten middle, full hearts, no i-frames.
        step(pb, 3)
        pb.memory[PL + 2] = 20
        pb.memory[PL + 15] = 0
        park_hero(pb, sx + 1, sy + 1)
        hurt_at = None
        for f in range(30):
            step(pb)
            if f % 2 == 0:
                grab(pb)
            if pb.memory[PL + 2] < 20 and hurt_at is None:
                hurt_at = f
                break
        step(pb, 20)
        for _ in range(8):
            grab(pb)
            step(pb, 3)
        after = dict(hp=pb.memory[PL + 2], feet=feet(pb),
                     feet_tile=world_tile(pb, *feet(pb)), hurt_at=hurt_at)
        rec["burn"] = after
        assert hurt_at is not None and after["hp"] == 18, rec
        assert after["feet_tile"] != MOLTEN, rec

        # The crust is safe to cross.
        assert wait_phase(pb, 0, CRUST)
        step(pb, 2)
        pb.memory[PL + 2] = 20
        pb.memory[PL + 15] = 0
        park_hero(pb, sx + 1, sy + 1)
        for _ in range(40):
            step(pb)
        rec["crust_hp"] = pb.memory[PL + 2]
        assert rec["crust_hp"] == 20 or swells(pb)[0]["phase"] != CRUST, rec

        # Two hearts left: molten lava is death.
        assert wait_phase(pb, 0, MOLTEN_PH, hold_hp=20)
        park_hero(pb, sx - 2, sy)
        step(pb, 3)
        pb.memory[PL + 15] = 0
        pb.memory[PL + 2] = 2
        park_hero(pb, sx + 1, sy + 1)
        for _ in range(10):
            step(pb)
        rec["death_hp"] = pb.memory[PL + 2]
        assert rec["death_hp"] == 0, rec
    generated_room(EMBER_ROOM[0], seed=EMBER_ROOM[1], local_room=EMBER_ROOM[2], probe=probe)


def later_stage_and_never():
    def keep(pb, _tiles):
        ss = swells(pb)
        records.append(dict(case="shadow-keep", swells=ss))
        assert len(ss) >= 1 and all(s["w"] >= 2 and s["h"] >= 2 for s in ss), ss
        # From Shadow Keep the shapes include the 4x4 pool.
        assert any(s["w"] == 4 and s["h"] == 4 for s in ss), ss
    generated_room(KEEP_ROOM[0], seed=KEEP_ROOM[1], local_room=KEEP_ROOM[2], probe=keep)

    def frost(pb, _tiles):
        records.append(dict(case="frost", count=pb.memory[COUNT]))
        assert pb.memory[COUNT] == 0
    generated_room(FROST_ROOM[0], seed=FROST_ROOM[1], local_room=FROST_ROOM[2], probe=frost)

    def descent(pb, addrs):
        pb.memory[addrs["_run_state"] + 11] = DESCENT_FROST[3]   # bosses_beaten

    def descent_frost(pb, _tiles):
        records.append(dict(case="descent-frost", count=pb.memory[COUNT]))
        assert pb.memory[COUNT] == 0, "swells in the post-win descent's Frost Vault"
    generated_room(DESCENT_FROST[0], seed=DESCENT_FROST[1], local_room=DESCENT_FROST[2],
                   probe=descent_frost, pre_cross=descent)


try:
    placement()
    beat_and_burn()
    later_stage_and_never()
    print("[trap-magma] PASS swells place clear of doors and spawns, glow before "
          "they melt, burn a heart, sink back on the beat; none in Frost Vault, descent included")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
    if args.gif and gif_frames:
        args.gif.parent.mkdir(parents=True, exist_ok=True)
        big = [f.resize((f.width * 2, f.height * 2), 0) for f in gif_frames]
        big[0].save(args.gif, save_all=True, append_images=big[1:],
                    duration=100, loop=0, optimize=True)
        print(f"[trap-magma] GIF {args.gif} ({len(big)} frames)")
