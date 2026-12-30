#!/usr/bin/env python3
"""The Farfold Cache is another room every time (#1820).

Carmelo: the guarded item always lay in the bottom right corner. Now the run
seed and the stage pick one of four corners, one of six framings, one of five
sets of large walls and how the whole inside is turned (src/game/cache_court.c).

- Over 400 seeds and nine stages each corner comes up about a quarter of the
  time and each framing about a sixth; no run keeps one corner or meets the
  same large walls in the same turn twice.
- The framings and walls in the C file are the ones in the Rust reference,
  which tests their geometry in every combination (cargo test cache_court).
- On the live ROM, for every stage: the relic is where the seed says, the
  framing and the room's own large walls are on the map unbroken, every door,
  the relic, every guard and every bit of floor a body fits on is reached from where the hero comes in, no body stands in a wall, no guard
  stands in the doorway, and the room is the same when the hero comes back,
  and after a power-off and CONTINUE. The same holds for a run that starts in
  this room, with the hero in its middle.

  python scripts/test_cache_court.py [--seeds N] [--jobs N] [--sheet out.png]
"""
import argparse
import io
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from quintra_topology import (
    STAGE_START, cache_court, dungeon_cache_cell, dungeon_maze_neighbor,
    dungeon_size,
)

ROOT = Path(__file__).resolve().parent.parent
FRAME_W, FRAME_H, APRON = 8, 7, 2
FLOOR, WALL, DOOR, PILLAR, CRYSTAL, RUBBLE, SPIKES, SWITCH = (
    1, 2, 3, 21, 22, 23, 31, 33)
WALKABLE = {FLOOR, DOOR, 19, 20, RUBBLE, SPIKES, SWITCH}
RELIC = 19
CORNERS = ("NW", "NE", "SW", "SE")
CI_SEEDS = 4
DOORWAY = 32
WALKERS, FACET_RAM, FLUTTERBAT = (0, 2, 3, 13, 32), 33, 12


def law_face(m, x, y, expected):
    """Only a complete #2007 face may replace floor on the west lane."""
    return (expected == FLOOR and x in (3, 4) and y in (8, 9)
            and all(m[j][i] == SWITCH for j in (8, 9) for i in (3, 4)))


def walks_like_the_hero(kind):
    """procgen_spawn.c: these bodies need the hero's feet box; the others
    need their own square, 8 or 16 px by hitbox."""
    return kind in WALKERS or kind >= FACET_RAM


def spawn_points(body):
    kind, box = body[17], body[25]
    if walks_like_the_hero(kind):
        return [(i, j) for i in (4, 11) for j in (8, 14)]
    right = 14 if box >> 4 >= 10 or kind == FLUTTERBAT else 6
    down = 14 if box & 15 >= 10 or kind == FLUTTERBAT else 6
    return [(i, j) for i in (1, right) for j in (1, down)]


def seeds(n):
    return [(k * 2654435761 ^ 0x1820) & 0xFFFFFFFF for k in range(1, n + 1)]


def court(seed, stage):
    return cache_court(seed, stage, dungeon_cache_cell(
        dungeon_size(stage), seed, stage))


def frames_from(path):
    """(art, relic, pockets) as plain lists from the C or the Rust file."""
    text = (ROOT / path).read_text()
    text = re.sub(r"//.*", "", text)
    if path.endswith(".c"):
        art, relic, pocket = (
            text[text.index(f"{name}["):] for name in
            ("frame_art", "relic_at", "pocket_at"))
    else:
        art, relic, pocket = (
            text[text.index(name):] for name in
            ("pub const FRAME:", "pub const RELIC:", "pub const POCKET:"))
    cut = lambda t: t[t.index("=") + 1:t.index(";\n", t.index("="))]
    rows = re.findall(r'"([^"]+)"', cut(art))
    nums = lambda t: [int(n) for n in re.findall(r"\d+", cut(t))]
    return rows, nums(relic), nums(pocket)


def plans_from(path):
    """Every block of every set of large walls, as [[x, y, w, h], ...]."""
    text = re.sub(r"//.*", "", (ROOT / path).read_text())
    if path.endswith(".c"):
        found = re.findall(r"plan_\w+\[\] = \{(.*?)\b0 \};", text, re.S)
    else:
        text = text[text.index("pub const PLAN:"):]
        start = text.index("= [") + 3
        text = text[start:text.index("];", start)]
        found = re.findall(r"&\[(.*?)\]", text, re.S)
    nums = [[int(n) for n in re.findall(r"\d+", t)] for t in found]
    return [[tuple(n[i:i + 4]) for i in range(0, len(n), 4)] for n in nums]


def own_walls(corner, turn, plan, plans):
    """Tiles that must be pillars: the plan, turned, less lanes and framing."""
    framing = {at(corner, u, v) for v in range(FRAME_H + APRON)
               for u in range(FRAME_W + APRON)}
    out = set()
    for x0, y0, w, h in plans[plan - 1] if plan else ():
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                out.add((30 - x if turn & 1 else x, 30 - y if turn & 2 else y))
    return {(x, y) for x, y in out - framing
            if x not in (9, 10) and y not in (7, 8, 9)}


def at(corner, u, v, size=1):
    far = lambda bit, k: 30 - k - size if corner & bit else 1 + k
    return far(1, u), far(2, v)


def expected_tiles(corner, frame, stage, rows):
    accent = SPIKES if stage % 9 in (2, 4, 7) else RUBBLE
    key = {"#": PILLAR, "c": CRYSTAL, "x": accent, "r": RUBBLE, "s": SWITCH,
           ".": FLOOR}
    out = {}
    for v in range(FRAME_H + APRON):
        for u in range(FRAME_W + APRON):
            c = (rows[frame * FRAME_H + v][u]
                 if u < FRAME_W and v < FRAME_H else ".")
            out[at(corner, u, v)] = key[c]
    return out


def shares():
    corners, frames, shapes = Counter(), Counter(), Counter()
    for seed in seeds(400):
        run = [court(seed, stage) for stage in range(9)]
        assert len({r[0] for r in run}) > 1, f"{seed:08x} keeps one corner"
        shape = [r[2:] for r in run]
        assert all(shape.count(s) == 1 for s in shape if s != (0, 0)), (
            f"{seed:08x} repeats a plan: {shape}")
        corners.update(r[0] for r in run)
        frames.update(r[1] for r in run)
        shapes.update(r[2:] for r in run)
    total = sum(corners.values())
    assert all(0.21 < corners[c] / total < 0.29 for c in range(4)), corners
    assert all(0.14 < frames[f] / total < 0.20 for f in range(6)), frames
    assert len(shapes) == 20 and max(shapes.values()) / total < 0.17, shapes
    print("[cache-court] ok   corners "
          + ", ".join(f"{CORNERS[c]} {corners[c] / total:.1%}"
                      for c in range(4))
          + f"; framings {min(frames.values()) / total:.1%} to "
          f"{max(frames.values()) / total:.1%}; 20 turned plans "
          f"{min(shapes.values()) / total:.1%} to "
          f"{max(shapes.values()) / total:.1%} over {total} rooms")


class Stage:
    """One booted stage; every seed starts from the same saved state."""

    def __init__(self, stage):
        import make_stage_states as M
        import test_stage_archetypes as A
        from quintra_maxwill import pin_full_art
        self.A, self.stage = A, stage
        A.select_rom_topology(A.ROM)
        self.addrs = M.symbol_addresses(A.ROM)
        self.pb, *_ = M.boot_to_stage(A.ROM, self.addrs, stage, "normal", 0,
                                      full_art=True)
        pin_full_art(self.pb, A.ROM)
        self.shot = None
        self.watch()
        self.state = io.BytesIO()
        self.pb.save_state(self.state)

    def watch(self):
        draw = self.A.addr("_room_draw_tilemap")
        self.pb.hook_register(draw >> 16, draw & 0xFFFF, self.built, None)

    def resumed(self):
        """Power off in the room, power on, CONTINUE. The last call."""
        from pyboy import PyBoy
        for _ in range(60):
            self.pb.tick()
        battery = io.BytesIO()
        self.pb.stop(save=True, ram_file=battery)
        battery.seek(0)
        self.shot = None
        self.pb = PyBoy(str(self.A.ROM), window="null", cgb=True,
                        ram_file=battery)
        for _ in range(240):
            self.pb.tick()
        self.watch()
        self.pb.button_press("a")
        self.pb.tick(4)
        self.pb.button_release("a")
        for _ in range(240):
            self.pb.tick()
            if self.shot:
                break
        return self.shot

    def built(self, _):
        """The finished room, before anything in it has moved."""
        A, m = self.A, self.pb.memory
        ext, low = A.addr("_room_world_extension"), A.addr("_room_world_bottom")
        self.shot = {
            "map": [[(m[A.TM + y * 20 + x] if x < 20
                      else m[ext + y * 11 + x - 20]) if y < 17
                     else m[low + (y - 17) * 31 + x] for x in range(31)]
                    for y in range(31)],
            "hero": (m[A.PL + 9] | m[A.PL + 10] << 8,
                     m[A.PL + 11] | m[A.PL + 12] << 8),
            "bodies": [bytes(m[A.EN + i * 28:A.EN + i * 28 + 28])
                       for i in range(32)],
        }

    def room(self, seed):
        self.state.seek(0)
        self.pb.load_state(self.state)
        size = dungeon_size(self.stage)
        self.cell = dungeon_cache_cell(size, seed, self.stage)
        self.seed = seed
        self.shot = None
        self.A.enter_cell(self.pb, self.addrs, self.stage, seed, self.cell)
        return self.shot

    def again(self):
        """Out through the room's one door, and back."""
        size = dungeon_size(self.stage)
        way, cell = next(
            (d, c) for d in range(4) for c in [dungeon_maze_neighbor(
                self.cell, size, d, self.seed, self.stage)] if c is not None)
        self.A.enter_cell(self.pb, self.addrs, self.stage, self.seed, cell,
                          source=(self.cell, way))
        self.shot = None
        self.A.enter_cell(self.pb, self.addrs, self.stage, self.seed,
                          self.cell, source=(cell, way ^ 2))
        return self.shot


def position(body):
    return body[3] | body[4] << 8, body[7] | body[8] << 8


def judge(shot, corner, frame, stage, rows, relic_at, walls=()):
    """Every rule of the finished room; a list of faults."""
    m, bad = shot["map"], []
    live = [b for b in shot["bodies"] if b[1] & 1]
    relics = [position(b) for b in live if b[17] == RELIC and b[0] == 3]
    foes = [b for b in live if b[0] == 2]
    guards = [position(b) for b in foes]
    want = tuple(8 * t for t in at(corner, relic_at[2 * frame],
                                   relic_at[2 * frame + 1], 2))
    if relics != [want]:
        bad.append(f"relic at {relics}, not {want}")
    off = [(xy, m[xy[1]][xy[0]], t) for xy, t in
           expected_tiles(corner, frame, stage, rows).items()
           if m[xy[1]][xy[0]] != t and not law_face(m, *xy, t)]
    gone = [xy for xy in walls if m[xy[1]][xy[0]] != PILLAR]
    if gone:
        bad.append(f"large walls broken at {gone[:4]} ({len(gone)} tiles)")
    if off:
        bad.append(f"framing broken at {off[:4]} ({len(off)} tiles)")

    clear = lambda x, y: all(
        0 <= x + i < 31 and 0 <= y + j < 31 and m[y + j][x + i] in WALKABLE
        for i in (0, 1) for j in (0, 1))
    hx, hy = shot["hero"]
    seen, todo = set(), [(min(max((hx + 4) >> 3, 1), 28),
                          min(max((hy + 4) >> 3, 1), 28))]
    while todo:
        x, y = todo.pop()
        if (x, y) in seen or not clear(x, y):
            continue
        seen.add((x, y))
        todo += [(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)]
    lost = [(x, y) for y in range(1, 29) for x in range(1, 29)
            if clear(x, y) and (x, y) not in seen]
    if lost:
        bad.append(f"floor cut off at {lost[:4]} ({len(lost)} places)")
    near = lambda px, py, d=1: any(
        (x, y) in seen for x in range((px >> 3) - d, (px >> 3) + d + 1)
        for y in range((py >> 3) - d, (py >> 3) + d + 1))
    for name, tiles, stand in (
            ("north", ((9, 0), (10, 0)), (9, 1)),
            ("east", ((30, 8), (30, 9)), (28, 8)),
            ("south", ((9, 30), (10, 30)), (9, 28)),
            ("west", ((0, 8), (0, 9)), (1, 8))):
        if all(m[y][x] == DOOR for x, y in tiles) and stand not in seen:
            bad.append(f"{name} door not reached")
    if (want[0] >> 3, want[1] >> 3) not in seen:
        bad.append("relic not reached")
    if any(m[(hy + j) >> 3][(hx + i) >> 3] in (WALL, PILLAR)
           for i in (0, 15) for j in (0, 15)):
        bad.append(f"the hero arrives in a pillar at {hx},{hy}")
    if len(guards) < 4:
        bad.append(f"only {len(guards)} guards")
    for b in foes:
        x, y = position(b)
        if not near(x, y):
            bad.append(f"guard at {x},{y} not reached")
        if any(m[(y + j) >> 3][(x + i) >> 3] in (WALL, PILLAR, CRYSTAL)
               for i, j in spawn_points(b)):
            bad.append(f"guard {b[17]} at {x},{y} in a wall")
        if abs(x - hx) < DOORWAY and abs(y - hy) < DOORWAY:
            bad.append(f"guard {b[17]} at {x},{y} on the hero at {hx},{hy}")
    return bad


def run_stage(job):
    stage, some, returns, pictures = job
    rows, relic_at, _ = frames_from("src/game/cache_court.c")
    plans = plans_from("src/game/cache_court.c")
    s = Stage(stage)
    out, shots = [], []
    try:
        for k, seed in enumerate(some):
            corner, frame, turn, plan = court(seed, stage)
            walls = own_walls(corner, turn, plan, plans)
            shot = s.room(seed)
            assert shot, f"stage {stage + 1} {seed:08x}: the room never drew"
            bad = judge(shot, corner, frame, stage, rows, relic_at, walls)
            if k < pictures:
                shots.append((stage, corner, frame, plan, turn,
                              whole(s, shot)))
            if k < returns:
                back = s.again()
                if back["map"] != shot["map"]:
                    bad.append("another room on the way back")
                bad += [f"return: {b}" for b in judge(
                    back, corner, frame, stage, rows, relic_at, walls)
                    if "relic" in b or "broken" in b]
            if some and k == len(some) - 1 and not pictures:
                back = s.resumed()
                bad += [f"CONTINUE: {b}" for b in (judge(
                    back, corner, frame, stage, rows, relic_at, walls)
                    if back else ["framing never drawn"])
                    if "relic" in b or "broken" in b]
            out.append((stage, seed, corner, frame, bad))
    finally:
        s.pb.stop(save=False)
    return out, shots


def walk(job):
    """The PyBoy pilot's own route from the door to the relic, guards gone.
    (Neither pilot picks this relic as a target by itself.)"""
    import tempfile
    import run_pyboy_checkpoints as pilot
    from quintra_pyboy_env import QuintraPyBoyEnv
    from quintra_tmp import tmp_root
    stage, picks = job
    s, out = Stage(stage), []
    A = s.A
    env = QuintraPyBoyEnv(A.ROM)
    try:
        for seed, corner, frame in picks:
            s.room(seed)
            with tempfile.NamedTemporaryFile(dir=tmp_root()) as f:
                s.pb.save_state(f)
                f.flush()
                env.load_state(Path(f.name), require_manifest=False)
            m, took = env.pb.memory, None
            pilot.reset_pilot()
            for n in range(1500):
                for i in range(32):
                    if m[A.EN + i * 28] == 2:
                        m[A.EN + i * 28] = m[A.EN + i * 28 + 1] = 0
                obs = env.observe()
                if m[A.RS + 28] & 2:             # RUN_FARFOLD_CACHE_BIT
                    took = n
                    break
                relic = [q for q in obs["pickups"] if q["kind"] == RELIC]
                env._set_action(pilot.route_to_pickup(obs, relic[0])
                                if relic else 0)
                env.pb.tick()
            out.append((stage, seed, corner, frame, took))
    finally:
        s.pb.stop(save=False)
        env.pb.stop(save=False)
    return out


def walk_jobs(n):
    """n corner and framing pairs over the stages, each corner in turn."""
    pairs = [(c, (f + c) % 6) for f in range(6) for c in range(4)][:n]
    jobs = {}
    for i, pair in enumerate(pairs):
        stage = i % 9
        # Every set of walls and every turn comes up along the way.
        want = (*pair, i % 4, i % 5)
        seed = next(s for s in seeds(40000) if court(s, stage) == want)
        jobs.setdefault(stage, []).append((seed, *pair))
    return sorted(jobs.items())


def first_room(clock):
    """A new run, when it begins in its relic room (one in five does): there
    the hero stands in the middle of the room, not at a door."""
    from pyboy import PyBoy
    import test_stage_archetypes as A
    from quintra_vignettes import reach_title
    from test_will_max import press
    s = Stage.__new__(Stage)
    s.A, s.stage, s.shot = A, 0, None
    pb = s.pb = PyBoy(str(A.ROM), window="null", cgb=True)
    try:
        reach_title(pb, A.ROM)
        press(pb, "start")
        pb.tick(30)
        s.watch()
        counter = A.addr("_loop_frame_counter")
        pb.memory[counter], pb.memory[counter + 1] = clock & 255, clock >> 8
        press(pb, "a")
        for f in range(900):
            pb.tick()
            if s.shot:
                break
            if f % 40 == 20:
                press(pb, "start", 2, 2)
        assert s.shot, f"clock {clock}: the first room never drew"
        seed = sum(pb.memory[A.RS + 2 + i] << 8 * i for i in range(4))
        if pb.memory[A.RS + 1] != dungeon_cache_cell(dungeon_size(0), seed, 0):
            return None
        corner, frame, turn, plan = court(seed, 0)
        rows, relic_at, _ = frames_from("src/game/cache_court.c")
        return seed, (turn, plan), judge(
            s.shot, corner, frame, 0, rows, relic_at, own_walls(
                corner, turn, plan, plans_from("src/game/cache_court.c")))
    finally:
        pb.stop(save=False)


def whole(s, shot):
    """The full 248 x 248 room, from the tiles and the live palettes."""
    from PIL import Image
    pb, A = s.pb, s.A
    parts = Image.new("RGB", (248, 248))
    hero = [A.PL + k for k in (9, 10, 11, 12)]
    put = lambda x, y: [pb.memory.__setitem__(a, v) for a, v in zip(
        hero, (x & 255, x >> 8, y & 255, y >> 8))]
    for cy in (0, 112):
        for cx in (0, 88):
            # Walk the camera: stand the hero still in each quarter, alone.
            for f in range(150):
                for i in range(32):
                    e = A.EN + i * 28
                    if f > 20 and pb.memory[e] in (1, 2, 4):
                        pb.memory[e] = pb.memory[e + 1] = 0
                put(cx + 72 if cx else 72, cy + 60)
                pb.memory[A.PL + 15] = 200
                pb.memory[A.PL + 2] = pb.memory[A.PL + 1]
                pb.tick()
            x, y = (pb.memory[A.addr("_room_camera_x")],
                    pb.memory[A.addr("_room_camera_y")])
            view = pb.screen.image.convert("RGB").crop((0, 0, 160, 136))
            parts.paste(view, (x, y))
    return parts.tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=CI_SEEDS)
    ap.add_argument("--returns", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--walks", type=int, default=8)
    ap.add_argument("--starts", type=int, default=24)
    ap.add_argument("--sheet")
    a = ap.parse_args()
    if not a.sheet:
        shares()
        assert (frames_from("src/game/cache_court.c") == frames_from(
            "tools/crates/quintra-procgen/src/cache_court.rs")), (
            "the C and the Rust framings differ")
        assert (plans_from("src/game/cache_court.c") == plans_from(
            "tools/crates/quintra-procgen/src/cache_court.rs")
            and len(plans_from("src/game/cache_court.c")) == 4), (
            "the C and the Rust large walls differ")
        print("[cache-court] ok   C and Rust hold the same six framings and "
              "four sets of large walls")
    # The sheet is two whole runs, so it shows what one run meets.
    jobs = [(stage, seeds(2) if a.sheet else seeds(a.seeds + stage)[stage:],
             a.returns, 2 if a.sheet else 0) for stage in range(9)]
    rooms, shots = [], []
    with ProcessPoolExecutor(a.jobs) as pool:
        for out, pics in pool.map(run_stage, jobs):
            rooms += out
            shots += pics
            faults = [r for r in out if r[4]]
            print(f"[cache-court] {'BAD ' if faults else 'ok  '} stage "
                  f"{out[0][0] + 1}: {len(out)} rooms, "
                  f"{len({r[2] for r in out})} corners, "
                  f"{len({r[3] for r in out})} framings", flush=True)
            for _, seed, corner, frame, bad in faults[:6]:
                print(f"  {seed:08x} {CORNERS[corner]} framing {frame}: "
                      f"{'; '.join(bad[:4])}")
    if a.sheet:
        from PIL import Image, ImageDraw
        sheet = Image.new("RGB", (9 * 256, 2 * 266), (40, 40, 40))
        for i, (stage, corner, frame, plan, turn, data) in enumerate(
                shots[0::2] + shots[1::2]):
            x, y = i % 9 * 256 + 4, i // 9 * 266 + 14
            sheet.paste(Image.frombytes("RGB", (248, 248), data), (x, y))
            ImageDraw.Draw(sheet).text(
                (x, y - 12), f"stage {stage + 1}  {CORNERS[corner]}  "
                f"framing {frame}  walls {plan}  turn {turn}", fill=(255, 255, 255))
        sheet.save(a.sheet)
        return
    assert len({r[2] for r in rooms}) == 4, "a corner never came up"
    bad = sum(bool(r[4]) for r in rooms)
    if bad:
        sys.exit(f"[cache-court] FAIL {bad} of {len(rooms)} rooms")
    with ProcessPoolExecutor(a.jobs) as pool:
        walks = [w for out in pool.map(walk, walk_jobs(a.walks)) for w in out]
    lost = [f"stage {st + 1} {seed:08x} {CORNERS[c]} framing {f}"
            for st, seed, c, f, took in walks if took is None]
    assert not lost, f"the pilot never reached the relic: {lost}"
    print(f"[cache-court] ok   the pilot walks to the relic in {len(walks)} "
          f"rooms, {min(w[4] for w in walks)} to {max(w[4] for w in walks)} "
          "frames")
    with ProcessPoolExecutor(a.jobs) as pool:
        firsts = [r for r in pool.map(
            first_room, range(3, 3 + 37 * a.starts, 37)) if r]
    wrong = [(hex(seed), bad) for seed, _, bad in firsts if bad]
    assert firsts and not wrong, f"a run that starts in the relic room: {wrong}"
    print(f"[cache-court] ok   {len(firsts)} of {a.starts} new runs start in "
          f"the relic room, on {len({t for _, t, _ in firsts})} of the 20 plans")
    print(f"[cache-court] PASS {len(rooms)} rooms: the relic lies in every "
          "corner, reached, framed and guarded")


if __name__ == "__main__":
    main()
