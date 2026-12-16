#!/usr/bin/env python3
"""The Rift Sink (#1380): a 2x2 rune seal that rests, pulses as a warning,
then pulls the hero toward its centre for a window.

Checks, on real generated Shadow Keep and later rooms:
  - placement: the seal is 2x2 (BGT_SINK..+3), on plain floor, at least the
    pull's reach plus a tile from every door, clear of the hero's arrival
    and of every enemy the room spawned; its tiles draw from VRAM bank 1 in
    the crystal palette with the generated art;
  - the beat: rest, then a warning of at least a second whose art flips
    between the rest and pulse frames, then the pull with the whirlpool
    frames, then rest again;
  - the pull: a hero standing in reach is drawn toward the centre at half
    their walking rate; nothing pulls while the seal rests;
  - escape: walking away during the pull always gains ground, even at the
    lowest SPD (1) and under Slow; Stop suspends the pull;
  - the centre costs one heart and flings the hero out of the core; with
    one heart left it kills;
  - never in the Frost Vault or Toxic Mire (before Shadow Keep).

The seal state is the WRAM struct _trap_sink (src/game/trap_sink.h): x is
the top-left tile + 1 (0 = none), then y, phase, timer, acc.
Writes builds/trap-rift-sink-<sha>/ with stills and capture.json; --gif PATH
assembles a capture GIF.
"""
import argparse
import hashlib
import json
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import EN, PL, addr, clear_entities, put16, world_tile

ap = argparse.ArgumentParser()
ap.add_argument("--gif", type=Path, help="also write the capture GIF here")
args = ap.parse_args()

BGT_DOOR, BGT_SINK, BGA_SINK = 3, 45, 0x0A
FLOORS = (1, 19, 20)
REST, WARN, PULL = 0, 1, 2
PULL_TILES, CORE_PX = 5, 4
TS = addr("_trap_sink")
SKIND, STICKS = addr("_player_status_kind"), addr("_player_status_ticks")
Q_SLOW, Q_STOP = 3, 4   # status.h enum
# (stage, seed, cell) of real generated rooms with a seal (found by sweeping
# generated_room over stages 3..8 and three seeds; none below stage 5).
# On the floor-hazard stack (#1397 wheels, #1407 thorns) a seal never
# shares a room with a swell, wheel or pod, and #1406's Shadow Keep cell 8
# and Void Sanctum cell 5 roll spike wheels there; these two keep a seal.
KEEP_ROOM = (6, 0xCAFE1234, 16)   # Golden Temple
VOID_ROOM = (8, 0x1374BEEF, 3)    # no pit field here (#1379 fields exclude a seal)
NONE_ROOMS = [(3, 0xCAFE1234, c) for c in (2, 6, 9, 16)] + \
    [(4, 0xCAFE1234, c) for c in (2, 6, 9, 16)]

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path("builds") / f"trap-rift-sink-{sha[:8]}"
out.mkdir(parents=True, exist_ok=True)
records = []
gif_frames = []
ART_H = Path("src/game/trap_sink_art.h").read_text()


def art(name, count=1):
    """64-byte frames of `name` from trap_sink_art.h."""
    body = ART_H[ART_H.index(name):]
    nums = [int(t.rstrip(","), 16) for t in body.replace(",", " ").split()
            if t.startswith("0x")]
    return [nums[i * 64:(i + 1) * 64] for i in range(count)]


REST_ART = art("sink_rest_art")[0]
PULSE_ART = art("sink_pulse_art")[0]
SWIRL_ART = art("sink_swirl_art", 4)


def get16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def sink(pb):
    m = pb.memory
    return dict(x=m[TS] - 1, y=m[TS + 1], phase=m[TS + 2], timer=m[TS + 3],
                live=m[TS] != 0)


def centre(s):
    return s["x"] * 8 + 8, s["y"] * 8 + 8


def feet_px(pb):
    return get16(pb, PL + 9) + 8, get16(pb, PL + 11) + 12


def park_feet(pb, fx, fy):
    put16(pb, PL + 9, fx - 8)
    put16(pb, PL + 11, fy - 12)


def vram_art(pb):
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
    if base == 0x9000 and BGT_SINK < 128:
        start = 0x9000 + 16 * BGT_SINK
    else:
        start = 0x8000 + 16 * BGT_SINK
    return [pb.memory[1, start + i] for i in range(64)]


def seal_attrs(pb):
    """(tile, attr) for every BG map cell that holds a seal id."""
    bg = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    found = []
    for i in range(1024):
        t = pb.memory[0, bg + i]
        if BGT_SINK <= t < BGT_SINK + 4:
            found.append((t, pb.memory[1, bg + i]))
    return found


def grab(pb):
    gif_frames.append(pb.screen.image.copy().convert("RGB"))


def step(pb, n=1, hp=20):
    for _ in range(n):
        pb.tick()
        clear_entities(pb)
        pb.memory[PL + 2] = hp


def wait_phase(pb, want, limit=900, grab_every=0):
    for f in range(limit):
        if sink(pb)["phase"] == want:
            return True
        step(pb)
        if grab_every and f % grab_every == 0:
            grab(pb)
    return False


def open_side(pb, s):
    """A direction (dx, dy) from the seal along which both of its rows (or
    columns) are floor for four tiles past its edge: room to stand in reach
    and to walk away."""
    x, y = s["x"], s["y"]
    ok_tiles = FLOORS
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        cells = []
        for k in range(1, 5):
            for lane in (0, 1):
                if dx:
                    cells.append((x + 1 + k if dx > 0 else x - k, y + lane))
                else:
                    cells.append((x + lane, y + 1 + k if dy > 0 else y - k))
        if all(world_tile(pb, tx, ty) in ok_tiles for tx, ty in cells):
            return dx, dy
    raise AssertionError(f"no open side round the seal {s}")


def placement(room):
    def probe(pb, _tiles):
        s = sink(pb)
        W = pb.memory[addr("_room_world_width")] >> 3
        H = pb.memory[addr("_room_world_height")] >> 3
        fx, fy = feet_px(pb)
        enemies = []
        for i in range(32):
            e = EN + 28 * i
            if pb.memory[e + 1] & 1 and pb.memory[e] == 2:
                enemies.append((get16(pb, e + 3), get16(pb, e + 7)))
        rec = dict(case="placement", room=[room[0], hex(room[1]), room[2]],
                   sink=s, hero_feet=(fx, fy), enemies=enemies)
        records.append(rec)
        assert s["live"] and s["phase"] == REST, rec
        x, y = s["x"], s["y"]
        assert [world_tile(pb, x + i, y + j) for j in (0, 1) for i in (0, 1)] \
            == [BGT_SINK, BGT_SINK + 1, BGT_SINK + 2, BGT_SINK + 3], rec
        gap = PULL_TILES + 1
        for ty in range(max(0, y - gap), min(H, y + 2 + gap)):
            for tx in range(max(0, x - gap), min(W, x + 2 + gap)):
                assert world_tile(pb, tx, ty) != BGT_DOOR, (rec, "door", tx, ty)
        cx, cy = centre(s)
        assert max(abs(fx - cx), abs(fy - cy)) > PULL_TILES * 8 + 8, (rec, "arrival")
        for ex, ey in enemies:
            # No enemy's 16x16 box within two tiles of the seal.
            assert not (ex + 16 > (x - 2) * 8 and ex < (x + 4) * 8
                        and ey + 16 > (y - 2) * 8 and ey < (y + 4) * 8), (rec, "spawn")
        assert vram_art(pb) == REST_ART, (rec, "art")
        # Bring the seal on screen: the camera streams rows and columns in
        # through tiles_area.c, which must give the ids their attribute.
        park_feet(pb, cx + 3 * 8, cy)
        step(pb, 30)
        attrs = seal_attrs(pb)
        rec["attrs"] = attrs
        assert len(attrs) >= 4 and all(a & 0x0F == BGA_SINK for _t, a in attrs), rec
        pb.screen.image.save(str(out / f"placed-stage{room[0]}.png"))
    generated_room(room[0], seed=room[1], local_room=room[2], probe=probe)


def beat_pull_escape_hurt():
    def probe(pb, _tiles):
        s = sink(pb)
        cx, cy = centre(s)
        dx, dy = open_side(pb, s)
        spd = pb.memory[PL + 7]
        rec = dict(case="beat", sink=s, side=(dx, dy), spd=spd)
        records.append(rec)
        # Watch from just outside the pull's reach on the open side.
        far = (PULL_TILES + 2) * 8

        def park_far():
            park_feet(pb, cx + dx * far, cy + dy * far)
        park_far()
        step(pb, 4)
        phases, warn_art, pull_art, warn_len = [], set(), set(), 0
        for f in range(1000):
            park_far()
            step(pb)
            ph = sink(pb)["phase"]
            if not phases or phases[-1] != ph:
                phases.append(ph)
            if f % 4 == 0:
                grab(pb)
            v = vram_art(pb)
            if ph == WARN:
                warn_len += 1
                warn_art.add("pulse" if v == PULSE_ART else "rest" if v == REST_ART else "other")
                if warn_len == 20:
                    pb.screen.image.save(str(out / "warn.png"))
            if ph == PULL:
                pull_art.add(SWIRL_ART.index(v) if v in SWIRL_ART else "other")
            if len(phases) >= 4:
                break
        rec.update(phases=phases, warn_len=warn_len, warn_art=sorted(warn_art),
                   pull_art=sorted(map(str, pull_art)))
        assert phases[:4] == [REST, WARN, PULL, REST], rec
        assert warn_len >= 60, rec
        assert warn_art == {"pulse", "rest"}, rec
        assert pull_art == {0, 1, 2, 3}, rec

        # Rest: a hero in reach stays put.
        near = 3 * 8
        park_feet(pb, cx + dx * near, cy + dy * near)
        step(pb, 30)
        rec["rest_feet"] = feet_px(pb)
        assert feet_px(pb) == (cx + dx * near, cy + dy * near), rec

        # Pull, standing still: drawn toward the centre at half the hero's
        # walking rate (SPD fifths of a pixel a frame, halved).
        assert wait_phase(pb, PULL)
        pb.memory[PL + 15] = 0
        park_feet(pb, cx + dx * near, cy + dy * near)
        before = feet_px(pb)
        # 15 passes: short of the core from three tiles out at any SPD up to
        # the cap (12), so this measures the pull alone, with no hit.
        step(pb, 15)
        after = feet_px(pb)
        moved = (before[0] - after[0]) * dx + (before[1] - after[1]) * dy
        side = (after[0] - before[0]) * dy + (after[1] - before[1]) * dx
        expect = 15 * spd // 10
        rec["pull"] = dict(before=before, after=after, moved=moved, expect=expect,
                           iframes=pb.memory[PL + 15])
        assert abs(moved - expect) <= 1 and side == 0, rec
        assert pb.memory[PL + 15] == 0, rec
        pb.screen.image.save(str(out / "pull.png"))
        for _ in range(6):
            grab(pb)
            step(pb, 3)

        # Escape: walking away gains ground during the pull, at the hero's
        # SPD, at SPD 1, and under Slow (which masks the D-pad every other
        # frame instead of lowering SPD).
        button = {(1, 0): "right", (-1, 0): "left", (0, 1): "down", (0, -1): "up"}[(dx, dy)]
        for slow, status in ((spd, 0), (1, 0), (spd, Q_SLOW), (1, Q_SLOW)):
            assert wait_phase(pb, REST) and wait_phase(pb, PULL)
            pb.memory[PL + 7] = slow
            pb.memory[PL + 15] = 0
            park_feet(pb, cx + dx * near, cy + dy * near)
            step(pb, 1)
            start = feet_px(pb)
            pb.button_press(button)
            for f in range(90):
                pb.memory[SKIND] = status
                pb.memory[STICKS] = 40 if status else 0
                step(pb)
                if slow == spd and not status and f % 3 == 0:
                    grab(pb)
            pb.button_release(button)
            pb.memory[SKIND] = pb.memory[STICKS] = 0
            end = feet_px(pb)
            gained = (end[0] - start[0]) * dx + (end[1] - start[1]) * dy
            rec.setdefault("escape", []).append(dict(spd=slow, status=status, gained=gained,
                                                     still_pull=sink(pb)["phase"] == PULL))
            assert gained > 0, rec
            pb.memory[PL + 7] = spd

        # Stop takes the D-pad away: the seal lets go while it lasts.
        assert wait_phase(pb, REST) and wait_phase(pb, PULL)
        pb.memory[PL + 15] = 0
        park_feet(pb, cx + dx * near, cy + dy * near)
        before = feet_px(pb)
        for _ in range(30):
            pb.memory[SKIND] = Q_STOP
            pb.memory[STICKS] = 40
            step(pb)
        pb.memory[SKIND] = pb.memory[STICKS] = 0
        rec["stop"] = dict(before=before, after=feet_px(pb))
        assert feet_px(pb) == before, rec

        # The centre: one heart, then flung clear of the core.
        assert wait_phase(pb, PULL)
        pb.memory[PL + 15] = 0
        park_feet(pb, cx, cy)
        hurt_at = None
        for f in range(10):
            pb.tick()
            clear_entities(pb)
            if f % 2 == 0:
                grab(pb)
            if pb.memory[PL + 2] < 20:
                hurt_at = f
                break
        step(pb, 4, hp=pb.memory[PL + 2])
        fx, fy = feet_px(pb)
        rec["hurt"] = dict(hp=pb.memory[PL + 2], at=hurt_at, feet=(fx, fy),
                           iframes=pb.memory[PL + 15])
        assert hurt_at is not None and pb.memory[PL + 2] == 18, rec
        assert max(abs(fx - cx), abs(fy - cy)) > CORE_PX, rec
        for _ in range(8):
            grab(pb)
            step(pb, 3, hp=18)

        # One heart left: the centre kills.
        assert wait_phase(pb, REST) and wait_phase(pb, PULL)
        pb.memory[PL + 15] = 0
        pb.memory[PL + 2] = 2
        park_feet(pb, cx, cy)
        for _ in range(6):
            pb.tick()
            clear_entities(pb)
        rec["death_hp"] = pb.memory[PL + 2]
        assert rec["death_hp"] == 0, rec
    generated_room(KEEP_ROOM[0], seed=KEEP_ROOM[1], local_room=KEEP_ROOM[2], probe=probe)


def never():
    for room in NONE_ROOMS:
        def probe(pb, _tiles, room=room):
            records.append(dict(case="none", room=[room[0], hex(room[1]), room[2]],
                                sink=sink(pb)))
            assert not sink(pb)["live"], room
        generated_room(room[0], seed=room[1], local_room=room[2], probe=probe)


try:
    placement(KEEP_ROOM)
    placement(VOID_ROOM)
    beat_pull_escape_hurt()
    never()
    print("[trap-rift-sink] PASS the seal sits clear of doors, arrival and spawns, "
          "warns for a second, pulls at half walking pace (escapable at SPD 1), "
          "costs a heart at its centre; none before Shadow Keep")
finally:
    (out / "capture.json").write_text(json.dumps(
        dict(rom_sha256=sha, records=records), indent=2))
    if args.gif and gif_frames:
        args.gif.parent.mkdir(parents=True, exist_ok=True)
        big = [f.resize((f.width * 2, f.height * 2), 0) for f in gif_frames]
        big[0].save(args.gif, save_all=True, append_images=big[1:],
                    duration=100, loop=0, optimize=True)
        print(f"[trap-rift-sink] GIF {args.gif} ({len(big)} frames)")
