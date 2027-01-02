#!/usr/bin/env python3
"""The dungeon Compass does not give away the dungeon's edges (#328).

The 6x5 layout sits at a seed-and-stage offset inside a 9x8 frame and the
screen follows the hero. Checked on the cartridge, for every hero cell of a
dungeon under several run seeds:

  * the hero's node is on screen, in the centre cell of the view unless the
    view has reached the edge of the frame;
  * a cell outside the dungeon and an unexplored cell inside it are the same
    tile on the same palette, and the same pixels;
  * a revealed room and its corridors show what they did before, moved by
    the view shift and nothing else, whichever cell the hero is in;
  * a row's depth mark is its row in the frame, so it changes with the
    seed's vertical offset and a "1" does not mean the top of the dungeon;
  * the heading and legend stay where they were;
  * the offset follows the run seed and the stage: different seeds and
    different stages put the layout in different places.

Pass --shots DIR to save 4x screenshots.
"""
import sys
from pathlib import Path

import quintra_map_view as mv
from quintra_topology import STAGE_START, dungeon_size
from test_compass_map import (
    BGT_AREA_A, BGT_AREA_M, BGT_MAP_BIG_GOAL, BGT_MAP_BIG_HERE, BGT_MAP_BIG_ROOM,
    BGT_MAP_CACHE, BGT_MAP_HERE, BGT_MAP_BOSS, BGT_MAP_LABEL_P,
    BGT_MAP_LABEL_S, BGT_MAP_PATH_H, BGT_MAP_PATH_V, BGT_MAP_SIGIL,
    BGT_VOID, HUD_DIGIT_0, close_compass, open_compass,
)
from test_stage_archetypes import PL, RS, addr, generated_room

SCREEN = addr("_loop_current_screen")
# map_slide_n: slide_state.n in intro_pal (#572), which is the spawn flood's
# queue bytes 64..127 (spawn_reach.h SCRATCH_INTRO_PAL, #1499)
SLIDE_N = addr("_reach_queue") + 64 + 62
GOAL = addr("_reach_queue") + 184 + 9   # map_view_goal (map_frame.h)
BGT_MAP_SHOP = 127
SEEN = (20, 29, 31, 33)             # run_state dungeon_seen bytes, 8 cells each
BLANK = (BGT_VOID, 0)               # an undrawn tile: void on the ground palette
HOME = 1                            # local cell the fixture really stands in
SEEDS = (0xCAFE1234, 0x1A71C0DE, 0x00000007, 0x5EED0B0E)


def grab(pb):
    """Every on-screen map tile as (tile, palette)."""
    return {(x, y): (pb.memory[0, 0x9800 + y * 32 + x],
                     pb.memory[1, 0x9800 + y * 32 + x] & 7)
            for y in range(18) for x in range(20)}


def node(tiles, xy):
    x, y = xy
    return tuple(tiles[(x + i, y + j)] for j in (0, 1) for i in (0, 1))


def block(image, xy):
    """Pixels of a node plus the corridor tiles to its east."""
    x, y = xy
    return image.crop((x * 8, y * 8, (x + 3) * 8, (y + 2) * 8)).tobytes()


class Fixture:
    def __init__(self, stage, shots):
        self.stage = stage
        self.size = dungeon_size(stage)
        self.shots = shots
        self.pb = generated_room(stage, SEEDS[0], local_room=HOME,
                                 keep_running=True)
        assert self.pb.memory[RS + 11] == stage, f"not in stage {stage}"
        self.real_seed = bytes(self.pb.memory[RS + 2 + i] for i in range(4))

    def view(self, seed, here, seen, shot=None):
        """Open the Compass as if the hero stood in `here` under `seed`."""
        pb = self.pb
        for i, byte in enumerate(seed.to_bytes(4, "little")):
            pb.memory[RS + 2 + i] = byte
        pb.memory[RS + 1] = STAGE_START[self.stage] + here
        for i, offset in enumerate(SEEN):
            pb.memory[RS + offset] = (seen >> (8 * i)) & 0xFF
        open_compass(pb, SCREEN)
        tiles = grab(pb)
        image = pb.screen.image.convert("RGB")
        shift = mv.view_shift(pb)
        where = {cell: mv.node_xy(pb, cell) for cell in range(self.size)}
        shared = pb.memory[SLIDE_N]
        self.goal = pb.memory[GOAL]
        if shot and self.shots:
            image.resize((640, 576), 0).save(self.shots / shot)
        # Leave through the room the fixture really stands in.
        for i, byte in enumerate(self.real_seed):
            pb.memory[RS + 2 + i] = byte
        pb.memory[RS + 1] = STAGE_START[self.stage] + HOME
        close_compass(pb, SCREEN, PL)
        return tiles, image, shift, where, shared

    def stop(self):
        self.pb.stop(save=False)


def view_cells():
    return [(vc, vr) for vr in range(mv.VIEW_ROWS)
            for vc in range(mv.VIEW_COLS)]


def check_hero(fx, seed, here, tiles, shift, where):
    """Hero on screen, centred unless the view is at the frame's edge."""
    tag = f"stage {fx.stage} seed {seed:08x} hero {here}"
    want = mv.expected_shift(seed, fx.stage, here, fx.goal)
    assert shift == (want[0] * 3, want[1] * 3), (
        f"{tag}: cartridge shift {shift} is not the seed's {want} cells")
    spots = [xy for xy, (tile, _a) in tiles.items()
             if tile == BGT_MAP_BIG_HERE]
    assert where[here] is not None, f"{tag}: the hero's cell is off screen"
    assert spots == [where[here]], (
        f"{tag}: hero node drawn at {spots}, expected {where[here]}")
    assert node(tiles, where[here]) == tuple(
        (BGT_MAP_BIG_HERE + k, 7) for k in range(4)), (
        f"{tag}: the hero node is not the whole hero icon on its palette")
    ox, oy = mv.frame_offset(seed, fx.stage)
    col, row = mv.col_row(here)
    vc = mv.BASE_GX.index(where[here][0])
    vr = mv.BASE_GY.index(where[here][1])
    goal = mv.col_row(fx.goal) if fx.goal < fx.size else None
    # View origin on each axis, from where the hero actually is on screen.
    for axis, hero_frame, hero_view, goal_frame in (
            ("column", col + ox, vc, goal and goal[0] + ox),
            ("row", row + oy, vr, goal and goal[1] + oy)):
        origin = hero_frame - hero_view
        size = mv.VIEW_COLS if axis == "column" else mv.VIEW_ROWS
        assert 0 <= origin <= mv.FRAME_PAD, (
            f"{tag}: the view left the frame ({axis} origin {origin})")
        centred = hero_view == mv.VIEW_LEAD
        pinned = (origin == 0 and hero_view < mv.VIEW_LEAD) or (
            origin == mv.FRAME_PAD and hero_view > mv.VIEW_LEAD)
        # #436: the opening view moves just enough to show the ! goal.
        pulled = goal_frame is not None and (
            goal_frame == origin or goal_frame == origin + size - 1)
        assert centred or pinned or pulled, (
            f"{tag}: hero at view {axis} {hero_view} with origin {origin}: "
            f"neither centred, held by the frame edge, nor showing the !")
    return ox, oy


def check_fixed_text(fx, tag, tiles):
    heading = [tiles[(x, 0)][0] for x in (6, 7, 9, 10, 11)]
    assert heading == [BGT_MAP_LABEL_S, HUD_DIGIT_0 + fx.stage + 1,
                       BGT_AREA_M, BGT_AREA_A, BGT_MAP_LABEL_P], (
        f"{tag}: the S{fx.stage + 1} MAP heading moved: {heading}")
    assert [tiles[(x, 17)][0] for x in (0, 4, 9, 14)] == [
        BGT_MAP_HERE, BGT_MAP_SIGIL, BGT_MAP_BOSS, BGT_MAP_CACHE], (
        f"{tag}: the YOU / GOAL / BOSS / LOOT legend moved")
    assert tiles[(0, 16)][0] == BGT_MAP_SHOP, f"{tag}: the SHOP key moved"
    assert all(tiles[(x, 17)][0] != BGT_VOID for x in range(19)), (
        f"{tag}: the legend row has a hole")


def check_unknown(fx, seed, here, ox, oy):
    """Outside the dungeon looks exactly like an unexplored room."""
    tag = f"stage {fx.stage} seed {seed:08x} hero {here} (unexplored)"
    tiles, image, _shift, where, _n = fx.view(seed, here, 1 << here)
    check_fixed_text(fx, tag, tiles)
    on_screen = {xy: cell for cell, xy in where.items() if xy is not None}
    outside, unexplored, drawn = [], [], []
    for vc, vr in view_cells():
        xy = (mv.BASE_GX[vc], mv.BASE_GY[vr])
        got = node(tiles, xy)
        if xy not in on_screen:
            outside.append(xy)
            assert set(got) == {BLANK}, (
                f"{tag}: cell outside the dungeon at {xy} is drawn: {got}")
        elif set(got) == {BLANK}:
            unexplored.append(xy)
        else:
            drawn.append(on_screen[xy])
    # Only the hero, the earned GOAL and (from the room before it) the boss
    # may show on a map with nothing else explored.
    assert here in drawn and len(drawn) <= 3, (
        f"{tag}: unexplored map shows rooms {drawn}")
    # Nothing between the nodes either: no corridor, no frame, no border,
    # but the one door the route lights out of the hero's room (#2073), a
    # door the hero can see, in the ! colour.
    hx, hy = where[here]
    doors = {((hx + 2, hy), (BGT_MAP_PATH_H, 2)), ((hx + 2, hy + 1), (BGT_MAP_PATH_H, 2)),
             ((hx - 1, hy), (BGT_MAP_PATH_H, 2)), ((hx - 1, hy + 1), (BGT_MAP_PATH_H, 2)),
             ((hx, hy + 2), (BGT_MAP_PATH_V, 2)), ((hx + 1, hy + 2), (BGT_MAP_PATH_V, 2)),
             ((hx, hy - 1), (BGT_MAP_PATH_V, 2)), ((hx + 1, hy - 1), (BGT_MAP_PATH_V, 2))}
    door = []
    for (x, y), got in tiles.items():
        if 1 <= y <= 15 and x < 19 and got != BLANK:
            owner = [c for c in drawn
                     if where[c][0] <= x <= where[c][0] + 1
                     and where[c][1] <= y <= where[c][1] + 1]
            if not owner and ((x, y), tuple(got)) in doors:
                door.append((x, y))
                continue
            assert owner, f"{tag}: stray tile {got} at {(x, y)}"
    assert len(door) in (0, 2), f"{tag}: a broken route door at {door}"
    if door:
        (ax, ay), (bx, by) = sorted(door)
        assert abs(ax - bx) + abs(ay - by) == 1, f"{tag}: two route doors {door}"
    # Same tile and palette, hence the same pixels, corridors included; the
    # route door is the hero's, not the blank cell's, so it is painted out.
    if door:
        image = image.copy()
        assert tiles[(0, 1)] == BLANK, f"{tag}: no blank tile to paint with"
        blank = image.crop((0, 8, 8, 16))
        for x, y in door:
            image.paste(blank, (x * 8, y * 8))
    looks = {block(image, xy) for xy in outside + unexplored}
    assert len(looks) <= 1, (
        f"{tag}: blank cells do not all look alike ({len(looks)} looks)")
    return len(outside), len(unexplored)


def check_revealed(fx, seed, here, canon):
    """A charted dungeon shows the same rooms and corridors from any cell."""
    tag = f"stage {fx.stage} seed {seed:08x} hero {here} (charted)"
    everything = (1 << fx.size) - 1
    shot = None
    if seed == SEEDS[0] and here in (0, 8, fx.size - 2):
        shot = f"after-stage{fx.stage + 1}-charted-hero{here}.png"
    tiles, _image, shift, where, shared = fx.view(seed, here, everything, shot)
    check_fixed_text(fx, tag, tiles)
    rows = {mv.col_row(c)[1] for c in range(fx.size)}
    for vr in range(mv.VIEW_ROWS):
        row = vr - shift[1] // 3
        digit = tiles[(19, mv.BASE_GY[vr])][0]
        # Depth marks count frame rows, so they move with the seed's offset.
        want = (HUD_DIGIT_0 + mv.depth_mark(seed, fx.stage, row)
                if row in rows else BGT_VOID)
        if row == 0 and row in rows:
            canon.setdefault("top mark", {}).setdefault(digit - HUD_DIGIT_0, here)
        assert digit == want, (
            f"{tag}: depth mark beside view row {vr} is {digit}, not {want}")
    on_screen = {xy: cell for cell, xy in where.items() if xy is not None}
    lit_rooms = []
    for vc, vr in view_cells():
        xy = (mv.BASE_GX[vc], mv.BASE_GY[vr])
        got = node(tiles, xy)
        if xy not in on_screen:
            assert set(got) == {BLANK}, (
                f"{tag}: cell outside the dungeon at {xy} is drawn: {got}")
            continue
        cell = on_screen[xy]
        assert BLANK not in got, f"{tag}: charted room {cell} is not drawn"
        if cell == here:
            continue
        # A room that holds two marks takes turns, and the GOAL is routed
        # from the hero's cell, so those two are not fixed properties of a
        # room. Everything else about a room must not depend on the view.
        # The next room on the route to the ! wears its colour (#2073): a
        # mark of the hero's cell too, and only ever one room.
        nxt = got[0][0] == BGT_MAP_BIG_ROOM and all(pal == 2 for _t, pal in got)
        if nxt:
            lit_rooms.append(cell)
        seen_as = canon.setdefault(("room", cell), {})
        moving = shared or got[0][0] == BGT_MAP_BIG_GOAL or nxt
        seen_as.setdefault("moving" if moving else got, here)
    assert len(lit_rooms) <= 1, f"{tag}: rooms {lit_rooms} all lit as the next room"
    # Corridors between two rooms that are both on screen.
    for a in range(fx.size):
        for b in range(a + 1, fx.size):
            (ca, ra), (cb, rb) = mv.col_row(a), mv.col_row(b)
            if abs(ca - cb) + abs(ra - rb) != 1:
                continue
            if where[a] is None or where[b] is None:
                continue
            x, y = min(where[a], where[b])
            spots = ([(x + 2, y), (x + 2, y + 1)] if ra == rb
                     else [(x, y + 2), (x + 1, y + 2)])
            got = tuple(tiles[s][0] for s in spots)
            path = BGT_MAP_PATH_H if ra == rb else BGT_MAP_PATH_V
            assert got in ((path, path), (BGT_VOID, BGT_VOID)), (
                f"{tag}: corridor {a}-{b} is half drawn: {got}")
            canon.setdefault(("link", a, b), {}).setdefault(got, here)
    return shift


def sweep(stage, shots):
    fx = Fixture(stage, shots)
    offsets, counts, top_marks = {}, [0, 0], {}
    seeds = SEEDS if stage == 1 else SEEDS[:1]
    for seed in seeds:
        canon, positions = {}, set()
        for here in range(fx.size):
            tiles, _img, shift, where, _n = fx.view(
                seed, here, 1 << here,
                f"after-stage{stage + 1}-fresh-hero{here}.png"
                if seed == SEEDS[0] and here in (0, 8, fx.size - 2) else None)
            ox, oy = check_hero(fx, seed, here, tiles, shift, where)
            positions.add(where[here])
            outside, unexplored = check_unknown(fx, seed, here, ox, oy)
            counts[0] += outside
            counts[1] += unexplored
            check_revealed(fx, seed, here, canon)
            # Read the offset back off the screen alone: from the layout's
            # east column the hero sits ox cells right of centre, and the
            # top and bottom rows give oy between them.
            col, row = mv.col_row(here)
            vc = mv.BASE_GX.index(where[here][0])
            vr = mv.BASE_GY.index(where[here][1])
            seen = offsets.setdefault(seed, {})
            # A view pulled over to show the ! (#436) no longer centres the
            # hero; read the offset only from views that were not pulled.
            if mv.expected_shift(seed, stage, here) != mv.expected_shift(
                    seed, stage, here, fx.goal):
                continue
            if col == mv.GRID_W - 1:
                seen.setdefault("ox", set()).add(vc - mv.VIEW_LEAD)
            if row == 0:
                seen.setdefault("top", set()).add(vr)
        top_marks[seed] = set(canon.pop("top mark"))
        for key, looks in canon.items():
            looks.pop("moving", None)
            assert len(looks) <= 1, (
                f"stage {stage} seed {seed:08x}: {key} changes with the "
                f"hero's cell: {looks}")
        # The hero is not parked in one spot: the frame edge moves the view.
        assert len(positions) > 1, f"seed {seed:08x}: the view never moved"
        ox, oy = mv.frame_offset(seed, stage)
        assert offsets[seed]["ox"] == {ox}, (seed, offsets[seed], ox)
        assert offsets[seed]["top"] == {min(oy, mv.VIEW_LEAD)}, (
            seed, offsets[seed], oy)
    assert counts[0] and counts[1], (
        f"stage {stage}: the sweep never compared an outside cell with an "
        f"unexplored one: {counts}")
    fx.stop()
    # The dungeon's top row wears its frame row, read off the screen: one
    # number per seed, and not the same number for every seed.
    for seed, marks in top_marks.items():
        assert marks == {mv.frame_offset(seed, stage)[1] + 1}, (
            f"stage {stage} seed {seed:08x}: top row is marked {marks}")
    if len(top_marks) > 1:
        assert len({min(m) for m in top_marks.values()}) > 1, (
            f"the top row's depth mark is the same for every seed: {top_marks}")
    return {seed: (min(o["ox"]), min(o["top"])) for seed, o in offsets.items()}


def main():
    shots = None
    if "--shots" in sys.argv:
        shots = Path(sys.argv[sys.argv.index("--shots") + 1])
        shots.mkdir(parents=True, exist_ok=True)
    second = sweep(1, shots)
    third = sweep(2, shots)
    # Different seeds put the layout in different places, as read off the
    # screen, and so does the next stage of the same run.
    assert len(set(second.values())) >= 3, (
        f"run seeds do not move the layout: {second}")
    assert second[SEEDS[0]] != third[SEEDS[0]], (
        f"the stage does not move the layout: {second[SEEDS[0]]}")
    assert len({mv.frame_offset(seed, 1) for seed in SEEDS}) == len(SEEDS)
    assert len({mv.frame_offset(SEEDS[0], s) for s in range(9)}) == 9
    print(f"[map-padding] PASS hero on screen and centred unless the frame "
          f"holds the view; outside == unexplored; charted rooms, corridors "
          f"and depth marks only move with the view; offsets on screen "
          f"{ {f'{s:08x}': o for s, o in second.items()} } (stage 2), "
          f"{third[SEEDS[0]]} (stage 3)")


if __name__ == "__main__":
    main()
