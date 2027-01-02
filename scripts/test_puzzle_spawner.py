#!/usr/bin/env python3
"""Puzzle-room spawn sources (#1280).

Every unsolved puzzle room carries one or two sources that keep sending stage
enemies until the puzzle is solved, on every stage (#1771):

* every kind (push seal, rune sequence, Sun Lattice, switch row) on several
  stages, Normal and Easy: with the hero at the puzzle and killing whatever
  comes, bodies keep arriving, reach the hero, and never pass the room's cap;
  Easy sends fewer. A prism chamber has its own burrows (test_prism_burrows);

* stage 5: a source is placed on a 5x5 floor apron, telegraphs every body
  (a muzzle flash on the crystal), sends bodies tagged in x_frac, never
  lands one within 28 px of the hero on both axes, and stops while the
  stage's cap of bodies is near the hero;
* a source is its own tile (#1337): BGT_SPAWN_LIVE drawn from VRAM bank 1 in
  the door palette with the generated art, solid to the hero, untouched by a
  point-blank volley (a crystal would shatter), and its art comes back after
  the Pack overwrites it;
* solving the puzzle seals it to the walkable BGT_SPAWN_DORMANT (floor
  palette, bank 1), clears the state, and no further body arrives;
* a Trial already solved when the room is entered never has one.

* #2102 (calm_rules): a cap on live spawned bodies, the first body after a
  whole period, and a clock that rests during switch work (by a rune plate,
  or a Prism chamber's strike clock).

Run: uv run --with pyboy python scripts/test_puzzle_spawner.py
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_puzzles as tp  # noqa: E402
from quintra_topology import puzzle_slot_kind  # noqa: E402
from quintra_vram import vram, vram_write  # noqa: E402
from test_will_max import SCREEN, press  # noqa: E402

ST = tp.addr("_puzzle_spawner_state")
CL = tp.addr("_puzzle_spawner_clock")
TAG = 0xA5
ENT_ENEMY, ENT_FX = 2, 4
SPR_FX_MUZZLE = 32
BGT_SPAWN_DORMANT, BGT_SPAWN_LIVE = 123, 124     # render/tiles.h
ATTR_LIVE, ATTR_DORMANT = 0x08 | 3, 0x08 | 0     # bank 1 | BGPAL_DOOR / FLOOR
ROOT = Path(__file__).resolve().parent.parent
SCREEN_ROOM = 5
VEIL = tp.addr("_palette_veil")
CURVE = (ROOT / "src/game/stat_curve.h").read_text()


def curve(name):
    row = re.search(rf"#define {name}\s+(.*)", CURVE).group(1)
    nums = [int(v) for v in re.findall(r"\d+", row)]
    return nums if "{" in row else nums[0]


CAP, PERIOD = curve("SPAWNER_CAP"), curve("SPAWNER_PERIOD")
LIVE_CAP, WORK = curve("SPAWN_LIVE_CAP"), curve("SPAWN_WORK_FRAMES")
PRISM_PERIOD = curve("PRISM_SPAWN_PERIOD")
NEAR, FAR = curve("SPAWNER_NEAR"), curve("SPAWNER_FAR")
# puzzle_spawner.c site_x / site_y: one screen, then a 31x31 court (outer
# strips, each apron touching a cardinal lane).
SITES = (
    ((3, 3), (16, 3), (3, 13), (16, 13), (6, 4), (13, 4), (6, 12), (13, 12)),
    ((5, 17), (16, 17), (12, 11), (17, 12), (7, 3), (12, 6), (21, 21), (17, 24)),
)
COUNT = tp.addr("_entity_enemy_count")
EXT = tp.addr("_room_world_extension")       # rows 0..16, columns 20..30
BOTTOM = tp.addr("_room_world_bottom")       # rows 17..30, 31 columns
HERO = (10, 9)                          # the room's centre, in tiles
SHOTS = os.environ.get("QUINTRA_SPAWNER_SHOTS")


def sources(pb):
    st = pb.memory[ST]
    table = SITES[pb.memory[tp.WORLD_W] == 248]
    return [table[c] for c in (st & 7, (st >> 3) & 7)[:st >> 6]]


def tile(pb, x, y):
    if y < 17:
        return pb.memory[tp.TM + y * 20 + x] if x < 20 \
            else pb.memory[EXT + y * 11 + x - 20]
    return pb.memory[BOTTOM + (y - 17) * 31 + x]


def hero_px(pb):
    return (pb.memory[tp.PL + 9] | pb.memory[tp.PL + 10] << 8,
            pb.memory[tp.PL + 11] | pb.memory[tp.PL + 12] << 8)


def enemies(pb):
    out = []
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] == ENT_ENEMY and pb.memory[ep + 1] & 1 \
                and pb.memory[ep + 19] != 0xB7:
            x = pb.memory[ep + 3] | pb.memory[ep + 4] << 8
            y = pb.memory[ep + 7] | pb.memory[ep + 8] << 8
            out.append((i, pb.memory[ep + 2] == TAG, x, y))
    return out


def muzzles(pb):
    out = []
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] == ENT_FX and pb.memory[ep + 12] == SPR_FX_MUZZLE:
            out.append((pb.memory[ep + 3] | pb.memory[ep + 4] << 8,
                        pb.memory[ep + 7] | pb.memory[ep + 8] << 8))
    return out


def park(pb):
    pb.memory[tp.PL + 2] = 14
    tp.put16(pb, tp.PL + 9, HERO[0] * 8 - 8)
    tp.put16(pb, tp.PL + 11, HERO[1] * 8 - 12)


def sync_count(pb):
    """Zeroing slots by hand skips entity_kill, so recount the live bodies
    (the source refuses at 10, as the Cantor does)."""
    pb.memory[COUNT] = sum(
        1 for i in range(32)
        if pb.memory[tp.EN + i * 28] == ENT_ENEMY
        and pb.memory[tp.EN + i * 28 + 1] & 1)


def kill(pb, slot):
    ep = tp.EN + slot * 28
    pb.memory[ep] = pb.memory[ep + 1] = 0
    sync_count(pb)


def shot(pb, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pb.screen.image.save(Path(SHOTS) / f"{name}.png")


def art_bytes():
    """The 32 bytes of puzzle_spawner_art.inc (dormant, then live)."""
    text = (ROOT / "src/game/puzzle_spawner_art.inc").read_text()
    return bytes(int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", text.split("{", 1)[1]))


def tile_data(pb, tile):
    base = 0x8000 + tile * 16 if pb.memory[0xFF40] & 0x10 else 0x9000 + tile * 16
    return bytes(vram(pb, 1, base, base + 16))


def map_cells(pb, tile, attr):
    """BG map cells showing `tile` with attribute `attr` (palette + bank bits)."""
    base = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    tiles = vram(pb, 0, base, base + 0x400)
    attrs = vram(pb, 1, base, base + 0x400)
    return sum(1 for t, a in zip(tiles, attrs) if t == tile and (a & 0x0F) == attr)


def art_drawn(pb, tile, attr, n, label):
    art = art_bytes()
    want = art[:16] if tile == BGT_SPAWN_DORMANT else art[16:]
    assert tile_data(pb, tile) == want, f"{label}: bank-1 tile {tile} is not the source art"
    cells = map_cells(pb, tile, attr)
    assert cells >= n, f"{label}: {cells} map cell(s) draw tile {tile} with attr {attr:#x}, want {n}"


def set_tile(pb, x, y, t):
    if y < 17:
        if x < 20:
            pb.memory[tp.TM + y * 20 + x] = t
        else:
            pb.memory[EXT + y * 11 + x - 20] = t
    else:
        pb.memory[BOTTOM + (y - 17) * 31 + x] = t


def attr_tables():
    """Every C attribute source for room terrain names both source ids: the
    compact draw (room_render.c), the courts' table (tiles_area.c) and the
    slides' and crate repaint's (room.c attr_for_tile). One that forgets them
    draws the bank-0 tile of the same number."""
    want = {
        "src/game/room_render.c": ("case BGT_SPAWN_LIVE:", "case BGT_SPAWN_DORMANT:"),
        "src/render/tiles_area.c": ("[BGT_SPAWN_LIVE] = BGA_SPAWN_LIVE", "[BGT_SPAWN_DORMANT] = BGA_SPAWN_DORMANT"),
        "src/game/room.c": ("case BGT_SPAWN_LIVE:", "case BGT_SPAWN_DORMANT:"),
    }
    for f, needles in want.items():
        text = (ROOT / f).read_text()
        for n in needles:
            assert n in text, f"{f} has no {n!r}: the source would draw from bank 0"
    print("  attribute tables: compact, court and slide paths all name both ids")


def place(pb, x, y, facing):
    pb.memory[tp.PL + 2] = 14
    tp.put16(pb, tp.PL + 9, x)
    tp.put16(pb, tp.PL + 11, y)
    pb.memory[tp.PL + 13] = facing


def walk_into(pb, sx, sy):
    """Start 20 px west of the source on its row and hold right: how far east
    the hero's left edge got, relative to the source tile's left edge."""
    place(pb, sx * 8 - 20, sy * 8 - 8, 1)
    pb.button_press("right")
    for _ in range(40):
        pb.memory[tp.PL + 2] = 14
        pb.tick()
    pb.button_release("right")
    pb.tick()
    return (pb.memory[tp.PL + 9] | pb.memory[tp.PL + 10] << 8) - sx * 8


def volley(pb, sx, sy):
    """Point-blank attacks east into the source for 120 frames, holding right
    (the swing and the shots follow the pad, not the stored facing)."""
    place(pb, sx * 8 - 18, sy * 8 - 8, 1)
    pb.button_press("right")
    for _ in range(15):
        pb.memory[tp.PL + 2] = 14
        for slot, tagged, *_ in enemies(pb):
            if tagged:
                kill(pb, slot)
        pb.button_press("a")
        for _ in range(3):
            pb.tick()
        pb.button_release("a")
        for _ in range(5):
            pb.tick()
    pb.button_release("right")
    pb.tick()


def pack_round_trip(pb):
    press(pb, "start", held=4, released=40)
    assert pb.memory[SCREEN] != SCREEN_ROOM, "Pack did not open"
    press(pb, "start", held=4, released=40)
    for _ in range(240):
        if pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[VEIL] == 0:
            break
        pb.tick()
    assert pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[VEIL] == 0, "Pack did not close"


def live_stage5():
    pb = tp.load(5)
    try:
        src = sources(pb)
        assert src, f"stage 5 Trial has no source (state {pb.memory[ST]:#x})"
        assert pb.memory[tp.LOCKED] == 1
        for x, y in src:
            assert tile(pb, x, y) == BGT_SPAWN_LIVE, (x, y, tile(pb, x, y))
        art_drawn(pb, BGT_SPAWN_LIVE, ATTR_LIVE, len(src), "entry")
        for slot, *_ in enemies(pb):   # the room's guards (not tp's
            kill(pb, slot)             # clear, which mutes the source)
        sync_count(pb)
        park(pb)
        cap = CAP[4]
        seen, told, peak, frame = set(), 0, 0, 0
        sent = []
        while frame < 4800 and len(sent) < 6:
            park(pb)
            pb.tick()
            frame += 1
            if muzzles(pb):
                told = frame
            live = enemies(pb)
            peak = max(peak, len(live))
            hx, hy = hero_px(pb)
            for slot, tagged, x, y in live:
                if not tagged or slot in seen:
                    continue
                seen.add(slot)
                assert told and frame - told <= 60, \
                    f"body {slot} at frame {frame} was not told (last {told})"
                assert abs(x - hx) >= 28 or abs(y - hy) >= 28, \
                    f"body {slot} landed on the hero: {(x, y)} vs {(hx, hy)}"
                near = min(max(abs(x - sx * 8), abs(y - sy * 8)) for sx, sy in src)
                assert near <= 16, f"body {slot} far from its crystal {x, y}"
                sent.append(frame)
                if len(sent) == 1:
                    shot(pb, "before_solve_first_body")
            # The hero kills the oldest body once the cap is round them (or
            # the source's own live cap is out, #2102), so the source has to
            # keep the room topped up.
            if len(close_by(pb)) >= cap or len(live) >= cap + FAR \
                    or sum(1 for e in live if e[1]) >= LIVE_CAP[4]:
                kill(pb, live[0][0])
                seen.discard(live[0][0])
        assert len(sent) >= 6, f"only {len(sent)} bodies in {frame} frames: {sent}"
        assert peak <= cap + FAR, f"{peak} alive over the room's cap {cap + FAR}"
        print(f"  stage 5: {len(src)} source(s), bodies at {sent}, peak {peak}")

        # #1337: unkillable, solid, and its art survives the Pack.
        sx, sy = src[0]
        # Control: a crystal in the source's own cell shatters under the same
        # volley, so the volley below really reaches the tile.
        set_tile(pb, sx, sy, 22)                    # BGT_CRYSTAL
        volley(pb, sx, sy)
        assert tile(pb, sx, sy) != 22, "the control crystal survived the volley"
        set_tile(pb, sx, sy, BGT_SPAWN_LIVE)
        volley(pb, sx, sy)
        assert tile(pb, sx, sy) == BGT_SPAWN_LIVE, \
            f"a volley changed the source to tile {tile(pb, sx, sy)}"
        assert pb.memory[ST] >> 6 == len(src), "a volley ended the source"
        live_reach = walk_into(pb, sx, sy)
        assert live_reach <= -12, f"the hero walked into a live source ({live_reach})"
        for t in (BGT_SPAWN_DORMANT, BGT_SPAWN_LIVE):
            base = 0x8000 + t * 16 if pb.memory[0xFF40] & 0x10 else 0x9000 + t * 16
            vram_write(pb, 1, base, bytes(16))
        pack_round_trip(pb)
        art_drawn(pb, BGT_SPAWN_LIVE, ATTR_LIVE, len(src), "after the Pack")
        print(f"  stage 5: volley-proof, solid (reach {live_reach}), art back after the Pack")

        # Solve: the crystals crack, the state clears, nothing more comes.
        shot(pb, "before_solve")
        pb.memory[tp.LOCKED] = 0
        for _ in range(4):
            pb.tick()
        assert pb.memory[ST] == 0, f"state {pb.memory[ST]:#x} after solve"
        for x, y in src:
            assert tile(pb, x, y) == BGT_SPAWN_DORMANT, (x, y, tile(pb, x, y))
        art_drawn(pb, BGT_SPAWN_DORMANT, ATTR_DORMANT, len(src), "solved")
        dormant_reach = walk_into(pb, *src[0])
        assert dormant_reach >= live_reach + 8, \
            f"a dormant source is not walkable ({dormant_reach} vs live {live_reach})"
        for slot, *_ in enemies(pb):
            kill(pb, slot)
        for _ in range(1800):
            park(pb)
            pb.tick()
            assert not enemies(pb), "a body arrived after the solve"
            assert not muzzles(pb), "a telegraph after the solve"
        shot(pb, "after_solve")
        print(f"  stage 5 solved: dormant (reach {dormant_reach}), quiet for 1800 frames")
    finally:
        pb.stop(save=False)


def close_by(pb):
    hx, hy = hero_px(pb)
    return [e for e in enemies(pb) if abs(e[2] - hx) < NEAR and abs(e[3] - hy) < NEAR]


def cap_holds(stage, easy=False):
    """With the cap standing by the hero, nothing more comes; one fewer, and
    the next body does."""
    pb = tp.load(stage + 1)
    try:
        pb.memory[tp.RS + 26] = int(easy)
        cap = max(1, CAP[stage] - easy)
        pen = []
        for slot, *_ in enemies(pb)[cap:]:
            kill(pb, slot)
        pen = [e[0] for e in enemies(pb)]
        assert len(pen) == cap, f"stage {stage + 1} needs {cap} guards, has {len(pen)}"

        def stand(n):
            park(pb)
            pb.memory[tp.PL + 15] = 60
            for k, slot in enumerate(pen[:n]):
                ep = tp.EN + slot * 28
                tp.put16(pb, ep + 3, 36 + 24 * k)
                tp.put16(pb, ep + 7, 20)
        for _ in range(3 * PERIOD[stage]):
            stand(cap)
            pb.tick()
            assert not [e for e in enemies(pb) if e[1]], "a body came over the cap"
        kill(pb, pen.pop())
        for _ in range(3 * PERIOD[stage]):
            stand(cap - 1)
            pb.tick()
            if [e for e in enemies(pb) if e[1]]:
                break
        else:
            raise AssertionError("no body came with room under the cap")
        print(f"  stage {stage + 1}{' Easy' if easy else ''}: {cap} near the hero hold the next")
    finally:
        pb.stop(save=False)


def enter_kind(stage, kind):
    """A real entry into a room of that puzzle, on any seed that has one."""
    if kind == SWITCH_ROW:
        addrs = tp.symbol_addresses(tp.ROM)
        tp.select_rom_topology(tp.ROM)
        pb, _ram, _entry = tp.boot_to_stage(tp.ROM, addrs, stage, "normal", 0)
        seed = sum(pb.memory[tp.RS + 2 + i] << (8 * i) for i in range(4))
        cell = tp.mission_graph(tp.dungeon_size(stage), seed, stage)["deep_switch"]
        tp.enter_cell(pb, addrs, stage, seed, cell)
        for _ in range(90):
            pb.tick()
        return pb
    return tp.enter_mission_cell(stage + 1, "trial", want_kind=kind)


def pressure(stage, kind, name, easy=False, frames=3600, need_source=True, phase=0):
    """The hero works at the puzzle and kills what comes within 24 px. Bodies
    sent, how many came that close, and the percentage of the time that one
    was within SPAWNER_NEAR px. `phase` starts the watch that many frames later."""
    pb = enter_kind(stage, kind)
    try:
        m = pb.memory
        assert m[tp.KIND] == kind, f"{name}: kind {m[tp.KIND]}"
        if need_source:
            assert m[ST] >> 6 in (1, 2), f"{name}: no source on stage {stage + 1} ({m[ST]:#x})"
        m[tp.RS + 26] = int(easy)
        # The room's guards live through the wait: their moves draw from the
        # RNG, and without them a later start replays the very same minute.
        for _ in range(phase):
            park(pb)
            pb.tick()
        for slot, *_ in enemies(pb):
            kill(pb, slot)
        sent = reached = peak = busy = 0
        alive = set()
        # Standing at the plates is switch work, which rests the source
        # (#2102): the hero waits across the room instead.
        away = away_stand(pb) if kind in (RUNES, SWITCH_ROW) else None
        for frame in range(frames):
            if away:
                m[tp.PL + 2] = 14
                tp.put16(pb, tp.PL + 9, away[0] * 8)
                tp.put16(pb, tp.PL + 11, away[1] * 8)
            else:
                park(pb)
            m[tp.PL + 15] = 60
            pb.tick()
            hx, hy = hero_px(pb)
            live = enemies(pb)
            peak = max(peak, len(live))
            now = {e[0] for e in live if e[1]}
            sent += len(now - alive)
            busy += any(abs(x - hx) < NEAR and abs(y - hy) < NEAR for _, _, x, y in live)
            for slot, tagged, x, y in live:
                if abs(x - hx) < 24 and abs(y - hy) < 24:
                    reached += tagged
                    kill(pb, slot)
                    now.discard(slot)
            alive = now
            if frame == 1200:
                shot(pb, f"{name}-stage{stage + 1}")
        assert m[ST] or not need_source, f"{name}: the source ended by itself"
        assert peak <= CAP[stage] + FAR, f"{name}: {peak} bodies"
        return sent, reached, 100 * busy // frames
    finally:
        pb.stop(save=False)


PUSH, RUNES, SWITCH_ROW, LATTICE = 1, 2, 3, 5
# % of a minute with a body within SPAWNER_NEAR px. #2102 halved the rate
# and capped the live bodies: still dangerous, no longer a stream.
BUSY_FLOOR = 10


def every_kind():
    for stage, kind, name in ((0, PUSH, "push seal"), (0, RUNES, "runes"),
                              (0, SWITCH_ROW, "switch row"), (1, PUSH, "push seal"),
                              (1, RUNES, "runes"), (2, LATTICE, "lattice"),
                              (3, SWITCH_ROW, "switch row"), (4, RUNES, "runes"),
                              (8, LATTICE, "lattice")):
        runs = [pressure(stage, kind, name)]
        # One body that stops just out of reach can hold a whole run down:
        # stage 2's push seal reads 23% from one start and 82-97% from the
        # nine others up to 36 frames later (57b24601f). So a run under the
        # floor is judged by the median of three starts.
        if runs[0][2] < BUSY_FLOOR:
            runs += [pressure(stage, kind, name, phase=p) for p in (4, 8)]
        sent, reached, busy = sorted(runs, key=lambda r: r[2])[len(runs) // 2]
        # Stages 1-3 allow one live body (SPAWN_LIVE_CAP): one that never
        # reaches the hero holds the source, as it should (#2102).
        want = 1
        print(f"  stage {stage + 1} {name}: {sent} bodies a minute, {reached} touched the hero, "
              f"one within {NEAR} px {busy}% of the time (median of {len(runs)})",
              flush=True)
        assert sent >= want, f"stage {stage + 1} {name}: only {sent} bodies a minute"
        # Dangerous still: bodies keep coming near the hero, or reach them
        # (the test kills what reaches it, so few bodies can read as "rarely
        # near" while every one of them got there).
        assert busy >= BUSY_FLOOR or reached, (
            f"stage {stage + 1} {name}: a body near the hero {busy}% of the time, none reached")
    # Where the period, not the live cap, sets the rate (stage 1's one live
    # body hides the Easy period, #2102): stage 5's runes, over two minutes.
    normal = pressure(4, RUNES, "runes", frames=7200)
    easy = pressure(4, RUNES, "runes", easy=True, frames=7200)
    assert 0 < easy[0] < normal[0], f"Easy {easy} is no slower than Normal {normal}"
    print(f"  stage 5 runes, Easy: {easy[0]} bodies in two minutes (Normal {normal[0]})")


# Rooms the first table of cells left without a source: stage index, kind,
# role, first seed.
HARD_ROOMS = ((4, 5, 'waystone', 0x369d035),
              (6, 5, 'waystone', 0x48d159c),
              (6, 5, 'waystone', 0x6d3a06a),
              (7, 2, 'trial', 0x5b05b03),
              (7, 2, 'waystone', 0x369d035),
              (8, 5, 'waystone', 0x369d035),
              (8, 5, 'waystone', 0x6d3a06a),
              (8, 2, 'trial', 0x48d159c),
              (8, 2, 'trial', 0x6d3a06a))


def no_room_without():
    """Rooms full of beams, plates and pillars still have a source."""
    for stage, kind, role, seed in HARD_ROOMS:
        while puzzle_slot_kind(seed, stage, int(role == "waystone")) != kind:
            seed += 1
        pb = tp.enter_mission_cell(stage + 1, role, seed=seed, want_kind=kind)
        try:
            tp.enter_cell(pb, tp.symbol_addresses(tp.ROM), stage, seed,
                          tp.mission_graph(tp.dungeon_size(stage), seed, stage)[role])
            for _ in range(30):
                pb.tick()
            assert pb.memory[tp.KIND] == kind and pb.memory[tp.LOCKED]
            assert sources(pb), f"no source: stage {stage + 1} kind {kind} {role} {seed:#x}"
        finally:
            pb.stop(save=False)
    print(f"  {len(HARD_ROOMS)} crowded rooms all have a source")


def pays_nothing():
    """The fifth kill heals through a Vampiric Sigil and scores; a source's
    body, of which there is no end, does neither and drops no heart."""
    import test_vampiric_sigil as vs
    pb = tp.load(1)
    clear = vs.clear_entities
    try:
        m = pb.memory
        m[ST] = 0
        m[tp.PL + 24] = vs.ITEM_VAMPIRIC_SIGIL
        got = {}
        for tag in (0, TAG):
            def tagged(pb_, tag=tag):
                clear(pb_)
                pb_.memory[tp.EN + 2] = tag
            vs.clear_entities = tagged
            healed = scored = hearts = 0
            for _ in range(24):
                m[tp.RS + 16], m[tp.RS + 35] = 4, 0       # this kill is the fifth
                m[tp.PL + 1], m[tp.PL + 2] = 14, 5
                m[tp.PL + 15] = 200
                score = m[tp.RS + 14] | m[tp.RS + 15] << 8
                vs.lethal_crawler(pb)
                healed += m[tp.PL + 2] > 5
                scored += (m[tp.RS + 14] | m[tp.RS + 15] << 8) != score
                hearts += sum(m[tp.EN + i * 28] == 3 and m[tp.EN + i * 28 + 17] == 0
                              for i in range(32))
            got[tag] = healed, scored, hearts
        assert got[0][:2] == (24, 24), f"the control kills did not pay: {got}"
        assert got[TAG] == (0, 0, 0), f"a source's bodies pay: {got}"
        print(f"  24 fifth kills (healed, scored, hearts): ordinary {got[0]}, a source's {got[TAG]}")
    finally:
        vs.clear_entities = clear
        pb.stop(save=False)


def solved_before_entry():
    def solve(pb):
        pb.memory[tp.RS + 27] |= 1          # RUN_TRIAL_BIT
    pb = tp.load(5, before_cross=solve)
    try:
        assert pb.memory[tp.LOCKED] == 0, "pre-solved Trial is still locked"
        assert pb.memory[ST] == 0, f"pre-solved state {pb.memory[ST]:#x}"
        for _ in range(600):
            pb.tick()
            assert not [e for e in enemies(pb) if e[1]], "pre-solved spawn"
        print("  stage 5 pre-solved: no source")
    finally:
        pb.stop(save=False)


def art_fresh():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_spawn_source_art.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    print("  art: puzzle_spawner_art.inc matches assets/spawn_source")


def away_stand(pb):
    """The open 2x2 stand (tile corner) farthest from every rune or switch-row
    plate: no switch work there (#2102)."""
    m = pb.memory
    plates = [(m[tp.addr("_room_rune_x") + i], m[tp.addr("_room_rune_y") + i])
              for i in range(m[tp.addr("_room_rune_count")])]
    stands = [(x, y) for y in range(2, 15) for x in range(2, 17)
              if all(tile(pb, x + i, y + j) == 1 for i in range(2) for j in range(2))]
    return max(stands, key=lambda c: min(max(abs(c[0] - px), abs(c[1] - py))
                                         for px, py in plates))


def calm_rules():
    """#2102: switch rooms stay dangerous, but calmer.

    * left alone (room guards gone, bodies never killed), no more than the
      stage's SPAWN_LIVE_CAP spawned bodies are ever alive, the cap is
      reached, and the first body waits a whole period;
    * standing by a rune plate (switch work) holds the clock: nothing is
      told or sent for two periods; stepping away lets the next one come;
    * a Prism chamber's burrows hold still while the strike clock runs.
    """
    for stage, kind, name in ((0, PUSH, "push seal"), (8, LATTICE, "lattice")):
        pb = enter_kind(stage, kind)
        try:
            m = pb.memory
            assert m[ST] >> 6 in (1, 2), f"{name}: no source"
            for slot, *_ in enemies(pb):
                kill(pb, slot)
            peak = first = 0
            for frame in range(4 * PERIOD[stage] + 600):
                park(pb)
                m[tp.PL + 2] = 14
                m[tp.PL + 15] = 60
                pb.tick()
                n = sum(1 for e in enemies(pb) if e[1])
                if n and not first:
                    first = frame
                peak = max(peak, n)
            cap = LIVE_CAP[stage]
            assert peak <= cap, f"stage {stage + 1} {name}: {peak} spawned alive, cap {cap}"
            assert peak == cap, f"stage {stage + 1} {name}: only {peak} of {cap} ever came"
            # enter_kind already ran 90 frames of the room, and the room is
            # prepared a little before those: allow a quarter period. Before
            # #2102 the first body came at half a period.
            first += 90
            assert first >= PERIOD[stage] * 3 // 4, (
                f"stage {stage + 1} {name}: the first body {first} frames in, "
                f"before a whole period ({PERIOD[stage]})")
            print(f"  stage {stage + 1} {name}: first body at frame {first}, "
                  f"at most {peak} alive (cap {cap})")
        finally:
            pb.stop(save=False)

    pb = enter_kind(0, RUNES)
    try:
        m = pb.memory
        assert m[ST] >> 6 in (1, 2), "runes: no source"
        for slot, *_ in enemies(pb):
            kill(pb, slot)
        rx, ry = m[tp.addr("_room_rune_x")], m[tp.addr("_room_rune_y")]
        # Feet 16 px beside plate 0: by it, not on it (no note is played).
        spot = (rx * 8 + 4 + 16 - 8, ry * 8 + 4 - 12)
        if spot[0] + 8 > 150:
            spot = (rx * 8 + 4 - 16 - 8, spot[1])

        def stand(at):
            m[tp.PL + 2] = 14
            tp.put16(pb, tp.PL + 9, at[0])
            tp.put16(pb, tp.PL + 11, at[1])
        clock = m[CL]
        for _ in range(2 * PERIOD[0]):
            stand(spot)
            pb.tick()
            assert not [e for e in enemies(pb) if e[1]], "a body came during switch work"
            assert not muzzles(pb), "a body was told during switch work"
        assert m[CL] == clock, f"the clock moved during switch work ({clock} -> {m[CL]})"
        ax, ay = away_stand(pb)
        for frame in range(PERIOD[0] + WORK + 600):
            stand((ax * 8, ay * 8))
            pb.tick()
            if [e for e in enemies(pb) if e[1]]:
                break
        else:
            raise AssertionError("no body came once the hero left the plates")
        print(f"  stage 1 runes: quiet for {2 * PERIOD[0]} frames by a plate, "
              f"a body {frame} frames after stepping away")
    finally:
        pb.stop(save=False)

    import test_prism_toggle as tpt
    seed, _role, cell = tpt.find_case(3)
    pb = tpt.generated_room(3, seed, local_room=cell, keep_running=True)
    try:
        m = pb.memory
        secs = tp.addr("_prism_seconds")
        pb.tick(60)
        assert m[ST], "the stage 4 chamber has no burrows"
        before = m[CL]
        for _ in range(PRISM_PERIOD[3] + 200):
            m[secs] = 9            # the strike clock runs
            pb.tick()
        assert m[CL] == before, f"burrows counted during the strike clock ({before} -> {m[CL]})"
        m[secs] = 0
        pb.tick(80)
        assert m[CL] != before, "the burrow clock never moved again"
        print(f"  stage 4 prism: burrow clock held at {before} through the strike clock")
    finally:
        pb.stop(save=False)


def main():
    calm_rules()
    art_fresh()
    attr_tables()
    live_stage5()
    cap_holds(0)
    cap_holds(4)
    cap_holds(4, easy=True)
    no_room_without()
    every_kind()
    pays_nothing()
    solved_before_entry()
    print("test_puzzle_spawner: PASS")


if __name__ == "__main__":
    main()
