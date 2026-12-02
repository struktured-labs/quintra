#!/usr/bin/env python3
"""Live-ROM contract: SELECT renders the explored dungeon as a tile grid."""
import re
from pathlib import Path

from pyboy import PyBoy
import quintra_map_view
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, dungeon_cache_cell, dungeon_entry_room,
    dungeon_maze_neighbor, dungeon_size, mission_graph,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

SCREEN_ROOM = 5
SCREEN_MAP = 8
BGT_VOID = 0
BGT_FLOOR = 1
BGT_WALL = 2
HUD_DIGIT_0 = 9
BGT_MAP_ROOM = 49
BGT_MAP_HERE = 50
PLAYER_CLASS_ID = 0  # player_t.class_id is the first field
BGT_MAP_BOSS = 51
BGT_MAP_SIGIL = 52
BGT_MAP_PATH_H = 53
BGT_MAP_PATH_V = 54
BGT_MAP_LABEL_Y = 64
BGT_MAP_LABEL_S = 67
BGT_MAP_LABEL_I = 68
BGT_MAP_LABEL_B = 71
BGT_MAP_RIFT = 90
BGT_MAP_LABEL_R = 91
BGT_MAP_LABEL_F = 92
BGT_MAP_LABEL_T = 93
BGT_AREA_M = 87
BGT_AREA_A = 84
BGT_MAP_LABEL_P = 94
BGT_MAP_UNKNOWN = 95
BGT_MAP_PATH_H_DIM = 100
BGT_MAP_PATH_V_DIM = 101
BGT_MAP_BIG_ROOM = 102
BGT_MAP_BIG_SHOP = 106
BGT_MAP_BIG_UNKNOWN = 106  # retired; shop reuses the slot
BGT_MAP_BIG_HERE = 110
BGT_MAP_BIG_GOAL = 114
BGT_MAP_BIG_BOSS = 118
BGT_MAP_CACHE = 122
BGT_MAP_BIG_CACHE = 123
SPR_CLASS_ASCENDED_BASE = 102
ASCENDED_TILE_COUNT = 20
GX = (1, 4, 7, 10, 13, 16,
      16, 13, 10, 7, 4, 1,
      1, 4, 7, 10, 13, 16,
      16, 13, 10, 7, 4, 1,
      1, 4, 7, 10, 13, 16)
GY = (2, 2, 2, 2, 2, 2,
      5, 5, 5, 5, 5, 5,
      8, 8, 8, 8, 8, 8,
      11, 11, 11, 11, 11, 11,
      14, 14, 14, 14, 14, 14)


def addr(name: str) -> int:
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def map_tile(pb: PyBoy, x: int, y: int) -> int:
    # `set_bkg_tiles` writes the 0x9800 map. The Compass owns this map while
    # SELECT is open, so inspecting it proves a real tile-built grid rather
    # than a text-only status page or a host screenshot interpretation.
    return pb.memory[0x9800 + y * 32 + x]


def node_tile(pb: PyBoy, cell: int) -> int:
    # The dungeon view follows the hero (#328): ask where the cell is drawn.
    # A cell outside the view is not drawn, which is what the player sees.
    xy = quintra_map_view.node_xy(pb, cell)
    return BGT_VOID if xy is None else map_tile(pb, *xy)


def node_px(pb: PyBoy, cell: int) -> tuple[int, int]:
    """Top-left tile of an on-screen cell's node; fails if it is off view."""
    xy = quintra_map_view.node_xy(pb, cell)
    assert xy is not None, f"cell {cell} is outside the Compass view"
    return xy


def grid_tile(pb: PyBoy, x: int, y: int) -> int:
    """A tile given in the old fixed-grid coordinates, moved by the view."""
    sx, sy = quintra_map_view.shifted(pb, x, y)
    if not (0 <= sx < 20 and 0 <= sy < 18):
        return BGT_VOID
    return map_tile(pb, sx, sy)


def open_compass(pb: PyBoy, screen: int) -> None:
    """Hold SELECT until the cartridge completes the real screen handoff."""
    pb.button_press("select")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[screen] == SCREEN_MAP:
                # loop_current_screen flips before the banked map_enter has
                # finished loading its tile atlas, attributes, and full 6x5
                # grid; a thirty-room grid takes longer than ninety frames.
                # Wait until the grid is drawn and holds for 8 frames. The
                # slideshow (#264) only swaps icons every half second.
                def grid():
                    return bytes(pb.memory[0x9800 + y * 32 + x]
                                 for y in range(2, 16) for x in range(20))
                last, steady = None, 0
                for _ in range(90):
                    pb.tick()
                for _ in range(240):
                    pb.tick()
                    now = grid()
                    steady = steady + 1 if now == last and any(now) else 0
                    last = now
                    if steady >= 8:
                        break
                return
    finally:
        pb.button_release("select")
    raise AssertionError("SELECT did not enter Spirit Compass")


def close_compass(pb: PyBoy, screen: int, player: int) -> None:
    """Return through room_enter and let its banked resume work finish."""
    pb.button_press("b")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[screen] == SCREEN_ROOM:
                break
        else:
            raise AssertionError("B did not return from Spirit Compass")
    finally:
        pb.button_release("b")
    # loop_current_screen changes before room_enter's sprite/palette restore
    # has necessarily returned. Keep this map-rendering fixture safe while
    # that real transaction settles instead of guessing it still takes the
    # historical fixed 30 frontend frames.
    for _ in range(90):
        pb.memory[player + 2] = 14
        pb.memory[player + 15] = 60
        pb.tick()


def main() -> None:
    screen = addr("_loop_current_screen")
    rs = addr("_run_state")
    player = addr("_player")
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start")
    for _ in range(30):
        pb.tick()
    pb.button("a")
    for _ in range(90):
        pb.tick()
    assert pb.memory[screen] == SCREEN_ROOM, "could not reach a live dungeon room"
    seed = sum(pb.memory[rs + 2 + i] << (i * 8) for i in range(4))
    graph0 = mission_graph(dungeon_size(0), seed, 0)
    # The run opens in its seed-chosen entry cell. The first-room view below
    # pins cell 0's geometry, so place the hero there the same way the later
    # sections do: one visited room, nothing else seen.
    assert pb.memory[rs + 1] == dungeon_entry_room(0, seed), (
        f"run opened in room {pb.memory[rs + 1]}, "
        f"seeded entry is {dungeon_entry_room(0, seed)}")
    pb.memory[rs + 1] = STAGE_START[0]
    pb.memory[rs + 20] = 0x01
    pb.memory[rs + 29] = pb.memory[rs + 31] = pb.memory[rs + 33] = 0
    ascended_before = bytes(pb.memory[
        0x8000 + SPR_CLASS_ASCENDED_BASE * 16:
        0x8000 + (SPR_CLASS_ASCENDED_BASE + ASCENDED_TILE_COUNT) * 16])

    open_compass(pb, screen)
    assert pb.memory[screen] == SCREEN_MAP, "SELECT did not enter Spirit Compass"

    # Unvisited rooms and their doors stay blank. The current room and the
    # one earned GOAL are the only marks until you walk or buy a chart.
    assert node_tile(pb, 0) == BGT_MAP_BIG_HERE, \
        "Compass lost its full-size current-room node"
    assert node_tile(pb, graph0["trial"]) == BGT_MAP_BIG_GOAL, \
        "Compass did not expose the generated opening Trial"
    assert node_tile(pb, graph0["sigil"]) == BGT_VOID, \
        "Compass exposed a later Sigil before the Trial"
    assert grid_tile(pb, 3, 2) == BGT_VOID, \
        "Compass drew the unwalked path toward the active objective"
    assert grid_tile(pb, 3, 3) == BGT_VOID, \
        "Compass route cue leaked below the unwalked path"
    assert node_tile(pb, 19) == BGT_VOID, \
        "Compass revealed the boss before the sanctuary was found"
    assert map_tile(pb, 0, 0) == BGT_VOID, "Compass retained text-page background"
    assert (map_tile(pb, 6, 0), map_tile(pb, 7, 0),
            map_tile(pb, 9, 0), map_tile(pb, 10, 0),
            map_tile(pb, 11, 0)) == (
                BGT_MAP_LABEL_S, HUD_DIGIT_0 + 1,
                BGT_AREA_M, BGT_AREA_A, BGT_MAP_LABEL_P), \
        "Compass lost its tile-native S1 MAP heading"
    assert map_tile(pb, 0, 17) == BGT_MAP_HERE, "Compass lost YOU key icon"
    assert map_tile(pb, 1, 17) == BGT_MAP_LABEL_Y, "Compass lost YOU key"
    assert map_tile(pb, 4, 17) == BGT_MAP_SIGIL, "Compass lost GOAL key icon"
    assert map_tile(pb, 9, 17) == BGT_MAP_BOSS, "Compass lost BOSS key icon"
    assert map_tile(pb, 10, 17) == BGT_MAP_LABEL_B, "Compass lost BOSS key"
    assert map_tile(pb, 14, 17) == BGT_MAP_CACHE, "Compass lost LOOT key icon"
    cache = dungeon_cache_cell(dungeon_size(0), seed, 0)
    assert node_tile(pb, cache) == BGT_VOID, \
        f"Compass revealed unvisited cache cell {cache}"
    assert sum(node_tile(pb, i) == BGT_MAP_BIG_SHOP for i in range(20)) == 0, \
        "Compass marked the merchant before that room was visited"
    assert sum(node_tile(pb, i) not in (BGT_VOID, BGT_MAP_BIG_HERE, BGT_MAP_BIG_GOAL)
               for i in range(20)
               if i not in (0, graph0["trial"])) == 0, \
        "Compass still ghosts unvisited rooms"
    # Depth marks count frame rows, so they move with the seed's offset.
    here_y = node_px(pb, 0)[1]
    assert map_tile(pb, 19, here_y) == \
        HUD_DIGIT_0 + quintra_map_view.depth_mark(seed, 0, 0), \
        "Compass hid the depth band of the room you are standing in"
    assert all(map_tile(pb, 19, y) == BGT_VOID
               for y in quintra_map_view.BASE_GY if y != here_y), \
        "Compass numbered depth bands you have not entered"
    assert node_tile(pb, 20) == BGT_VOID, \
        "opening Compass leaked an inactive late-stage node"
    # HERE is the current hero's one-tile mini icon (#264), not the former
    # directional arrow or pin, and owns palette 7 rather than borrowing the
    # cyan door/cache language. Pin both its legend art (read from the
    # cartridge source, per class) and the live current-node attribute.
    minis = re.findall(
        r"\{((?:\s*0x[0-9A-Fa-f]{2},?){16})\s*\}, // (\w+)",
        (ROOT / "src/game/map_slides.c").read_text())
    assert len(minis) == 5, f"map_hero_mini table not found: {len(minis)}"
    class_id = pb.memory[player + PLAYER_CLASS_ID]
    expected_pin = bytes(int(b, 16) for b in
                         re.findall(r"0x([0-9A-Fa-f]{2})", minis[class_id][0]))
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    pb.memory[0xFF4F] = 0
    tile_base = 0x8000 if lcdc & 0x10 else 0x9000
    assert bytes(pb.memory[tile_base + BGT_MAP_HERE * 16:
                           tile_base + (BGT_MAP_HERE + 1) * 16]) == expected_pin, \
        f"Compass YOU mark is not the {minis[class_id][1]} hero mini"
    pb.memory[0xFF4F] = 1
    here_x, here_y = node_px(pb, 0)
    assert pb.memory[0x9800 + here_y * 32 + here_x] == 7, \
        "Compass current node lost its dedicated player palette"
    assert pb.memory[0x9800 + 17 * 32] == 7, \
        "Compass YOU key does not match the current-node palette"
    pb.memory[0xFF4F] = 0
    pb.memory[0xFF40] = lcdc
    pb.screen.image.save(ROOT / "tmp" / "compass-first-room.png")

    close_compass(pb, screen, player)
    assert pb.memory[screen] == SCREEN_ROOM, "B did not return from Spirit Compass"
    ascended_after = bytes(pb.memory[
        0x8000 + SPR_CLASS_ASCENDED_BASE * 16:
        0x8000 + (SPR_CLASS_ASCENDED_BASE + ASCENDED_TILE_COUNT) * 16])
    assert ascended_after == ascended_before, \
        "SELECT return did not restore the five transformation sprite atlases"

    # Room one is the dungeon's first true junction. The Sigil wing continues
    # east while the deeper route branches south to room ten. Both real doors
    # must appear as equally clear hollow frontier squares, proving that this
    # is an abstract spatial map rather than a decorated linear room counter.
    pb.memory[rs + 1] = STAGE_START[0] + 1
    pb.memory[rs + 20] = 0x03
    pb.memory[rs + 29] = 0
    pb.memory[rs + 31] = 0
    pb.memory[rs + 33] = 0
    pb.memory[rs + 27] |= 1 << 0  # opening Trial completed
    if graph0["order"]:
        pb.memory[rs + 27] |= 1 << 3  # seed orders Warden before Sigil
    open_compass(pb, screen)
    assert node_tile(pb, 1) == BGT_MAP_BIG_HERE, \
        "Compass lost current marker at objective-wing junction"
    assert node_tile(pb, graph0["sigil"]) == BGT_MAP_BIG_GOAL, \
        "Compass lost the generated Sigil objective"
    assert node_tile(pb, 10) == BGT_VOID, \
        "Compass revealed an unvisited deep-route room"
    # Resolve the cartridge's first BFS step so this remains valid across all
    # eight seed-selected folds rather than assuming the old eastward room 2.
    parents, queue = {1: None}, [1]
    for cell in queue:
        if cell == graph0["sigil"]:
            break
        for direction in range(4):
            neighbor = dungeon_maze_neighbor(
                cell, dungeon_size(0), direction, seed, 0)
            if neighbor is not None and neighbor not in parents:
                parents[neighbor] = cell
                queue.append(neighbor)
    step = graph0["sigil"]
    while parents[step] != 1:
        step = parents[step]
    (x1, y1), (xs, ys) = node_px(pb, 1), node_px(pb, step)
    if xs == x1:
        link_x, link_y, link_tile = x1, min(y1, ys) + 2, BGT_MAP_PATH_V
    else:
        link_x, link_y, link_tile = min(x1, xs) + 2, y1, BGT_MAP_PATH_H
    assert map_tile(pb, link_x, link_y) == BGT_VOID, (
        f"Compass highlighted an unwalked Sigil route via {step}: "
        f"{map_tile(pb, link_x, link_y)}")
    # Explored rooms keep a filled interior. Unvisited rooms are blank, the
    # same color as the empty margin, not a dashed ghost of the maze.
    junction_image = pb.screen.image
    visited_x, visited_y = node_px(pb, 0)
    visited_fill_rgb = junction_image.getpixel((
        visited_x * 8 + 2, visited_y * 8 + 1))[:3]
    # Any unvisited room inside the view (room 10 when it is on screen).
    unknown = next(c for c in [10] + list(range(2, 20))
                   if c != graph0["sigil"]
                   and quintra_map_view.node_xy(pb, c) is not None)
    unknown_x, unknown_y = node_px(pb, unknown)
    unknown_fill_rgb = junction_image.getpixel((
        unknown_x * 8 + 2, unknown_y * 8 + 1))[:3]
    margin_rgb = junction_image.getpixel((0, 2 * 8))[:3]
    assert visited_fill_rgb != unknown_fill_rgb, (
        f"explored room lost its filled interior: "
        f"{visited_fill_rgb} == {unknown_fill_rgb}")
    assert unknown_fill_rgb == margin_rgb, (
        f"unvisited room is still drawn: {unknown_fill_rgb} != {margin_rgb}")
    pb.screen.image.save(ROOT / "tmp" / "compass-objective-junction.png")
    close_compass(pb, screen, player)
    assert pb.memory[screen] == SCREEN_ROOM, \
        "B did not return from objective-wing Compass"

    # Visiting the sanctuary cell reveals the adjacent danger node and the
    # connecting line before the player commits to the boss room.
    pb.memory[rs + 1] = STAGE_BOSS_ROOM[0] - 1
    pb.memory[rs + 20] = 0xFF
    pb.memory[rs + 29] = 0xFF
    pb.memory[rs + 31] = 0x07
    pb.memory[rs + 33] = 0
    open_compass(pb, screen)
    assert node_tile(pb, 18) == BGT_MAP_BIG_HERE, \
        (f"sanctuary current marker is misplaced: room={pb.memory[rs + 1]} "
         f"bosses={pb.memory[rs + 11]} tile={map_tile(pb, GX[18], GY[18])} "
         f"here={[(x, y) for y in range(17) for x in range(20) if map_tile(pb, x, y) == BGT_MAP_BIG_HERE]}")
    assert node_tile(pb, 19) == BGT_MAP_BIG_BOSS, \
        "Compass did not hint the boss node from the sanctuary"
    assert grid_tile(pb, 15, 11) == BGT_VOID, \
        "Compass connected the sanctuary to a boss room you have not entered"
    assert node_tile(pb, graph0["sigil"]) == BGT_MAP_BIG_GOAL, \
        "Compass did not place the Rift Sigil in its owning room"
    # Room 0 can sit outside the hero-following view from here (#328), so
    # check the first visited, non-objective room that is on screen.
    visited = next(c for c in range(18)
                   if c != graph0["sigil"]
                   and quintra_map_view.node_xy(pb, c) is not None)
    assert node_tile(pb, visited) == BGT_MAP_BIG_ROOM, \
        f"visited room {visited} lost its square glyph"
    vertical_links = []
    for source in range(dungeon_size(0)):
        target = dungeon_maze_neighbor(
            source, dungeon_size(0), 2, seed, 0)
        if target is not None and source < 19 and target < 19:
            a = quintra_map_view.node_xy(pb, source)
            b = quintra_map_view.node_xy(pb, target)
            if a is not None and b is not None:
                vertical_links.append((a[0], min(a[1], b[1]) + 2))
    assert len(vertical_links) >= 3, vertical_links
    assert all(map_tile(pb, x, y) == BGT_MAP_PATH_V
               for x, y in vertical_links), \
        f"Compass did not render generated vertical folds: {vertical_links}"
    assert grid_tile(pb, 0, 2) == BGT_VOID and grid_tile(pb, 18, 11) == BGT_VOID, \
        "dungeon graph escaped its active lattice"

    # Semantic nodes must be distinguishable in the rendered CGB image, not
    # merely assigned nominally different attribute bytes that all load the
    # same palette. Each glyph's center is a color-3 pixel.
    image = pb.screen.image
    # Sample authored interior strokes rather than the common outline.
    (hx, hy), (bx, by) = node_px(pb, 18), node_px(pb, 19)
    here_rgb = image.getpixel((hx * 8 + 6, hy * 8 + 6))[:3]
    boss_rgb = image.getpixel((bx * 8 + 3, by * 8 + 5))[:3]
    # The objective is a large centered exclamation mark. Sample its stem,
    # not the empty left interior retained inside the common node outline.
    sx, sy = node_px(pb, graph0["sigil"])
    sigil_rgb = image.getpixel((sx * 8 + 6, sy * 8 + 5))[:3]
    assert len({here_rgb, boss_rgb, sigil_rgb}) == 3, (
        f"Compass semantic colors collapsed: here={here_rgb} "
        f"boss={boss_rgb} sigil={sigil_rgb}")
    shot = ROOT / "tmp" / "compass-semantic-colors.png"
    image.save(shot)

    # Once collected, the Rift Sigil room returns to an ordinary explored
    # node. A stale GOAL marker used to keep sending players back to a
    # completed fixture.
    close_compass(pb, screen, player)
    pb.memory[rs + 23] |= 1
    open_compass(pb, screen)
    assert node_tile(pb, graph0["sigil"]) == BGT_MAP_BIG_ROOM, \
        "completed Rift Sigil remained marked as an active GOAL"

    # Later dungeons own a reversible nonlinear link between local rooms 2
    # and 8. Each known end wears a violet diamond in the corner of its own
    # node that faces the other end; the gap between the rooms stays empty
    # until both are known, when a third diamond completes the diagonal
    # (#265: a lone diamond in the gap read as an unexplained marker). The
    # legend names it RIFT whenever a diamond is shown.
    RIFT_KEY = [BGT_MAP_RIFT, BGT_MAP_LABEL_R, BGT_MAP_LABEL_I,
                BGT_MAP_LABEL_F, BGT_MAP_LABEL_T]

    def rift_marks():
        return {name: grid_tile(pb, x, y) == BGT_MAP_RIFT for name, (x, y)
                in (("room2", (8, 3)), ("gap", (9, 4)), ("room8", (10, 5)))}

    def rift_key():
        return [map_tile(pb, 6 + i, 16) for i in range(5)]

    # Standing in room 2 with room 8 unknown: the hero's node keeps its
    # full YOU mark and nothing floats in the gap.
    close_compass(pb, screen, player)
    pb.memory[rs + 11] = 1
    pb.memory[rs + 37] = 0
    pb.memory[rs + 1] = STAGE_START[1] + 2
    pb.memory[rs + 20] = 0x07    # cells 0, 1, and 2 seen
    pb.memory[rs + 29] = 0
    open_compass(pb, screen)
    assert rift_marks() == {"room2": False, "gap": False, "room8": False}, \
        f"lone rift endpoint drew a marker off its room: {rift_marks()}"
    assert node_tile(pb, 2) == BGT_MAP_BIG_HERE
    assert rift_key() != RIFT_KEY, "RIFT key shown with no diamond to explain"

    # One room away, still only one end known: the diamond sits on room 2.
    close_compass(pb, screen, player)
    pb.memory[rs + 1] = STAGE_START[1] + 1
    open_compass(pb, screen)
    assert rift_marks() == {"room2": True, "gap": False, "room8": False}, (
        f"a single known rift end must mark its own room, not the gap: "
        f"{rift_marks()} room={pb.memory[rs + 1]} "
        f"bosses={pb.memory[rs + 11]} seen={pb.memory[rs + 20]:02x}")
    assert rift_key() == RIFT_KEY, f"dungeon legend lacks RIFT: {rift_key()}"
    pb.screen.image.save(ROOT / "tmp" / "compass-rift-one-end.png")

    # Both ends known, hero elsewhere: a three-diamond diagonal joins them.
    close_compass(pb, screen, player)
    pb.memory[rs + 29] = 0x01    # cell 8 seen
    open_compass(pb, screen)
    assert rift_marks() == {"room2": True, "gap": True, "room8": True}, \
        f"Compass did not join the discovered rift shortcut: {rift_marks()}"
    assert rift_key() == RIFT_KEY
    # The diamond is intentionally hollow at its exact centre; sample one of
    # its authored lit pixels rather than mistaking that hole for palette loss.
    rift_tiles = [quintra_map_view.shifted(pb, x, y)
                  for x, y in ((8, 3), (9, 4), (10, 5))] + [(6, 16)]
    for x, y in rift_tiles:
        rift_rgb = pb.screen.image.getpixel((x * 8 + 2, y * 8 + 3))[:3]
        assert rift_rgb == sigil_rgb, (
            f"rift mark at {(x, y)} lost its violet semantic color: "
            f"{rift_rgb} != {sigil_rgb}")
    pb.screen.image.save(ROOT / "tmp" / "compass-rift-link.png")

    # Standing on the far end: its node is YOU, the rest of the link stays.
    close_compass(pb, screen, player)
    pb.memory[rs + 1] = STAGE_START[1] + 8
    open_compass(pb, screen)
    assert rift_marks() == {"room2": True, "gap": True, "room8": False}, \
        f"Compass did not preserve the discovered rift shortcut: {rift_marks()}"

    # Back-half fixtures are revealed one at a time instead of allowing the
    # player to cut diagonally from the first Warden to the sanctuary.
    close_compass(pb, screen, player)
    pb.memory[rs + 11] = 2
    pb.memory[rs + 37] = 0
    pb.memory[rs + 1] = STAGE_START[2] + 4
    pb.memory[rs + 20] = 0x1F
    pb.memory[rs + 23] |= 1 << 2
    pb.memory[rs + 27] = (1 << 0) | (1 << 3)
    pb.memory[rs + 28] = 0
    open_compass(pb, screen)
    graph2 = mission_graph(dungeon_size(2), seed, 2)
    assert node_tile(pb, graph2["waystone"]) == BGT_MAP_BIG_GOAL, \
        "completed first Warden did not reveal the Waystone puzzle"

    close_compass(pb, screen, player)
    pb.memory[rs + 11] = 5
    pb.memory[rs + 37] = 0
    pb.memory[rs + 1] = STAGE_START[5] + 7
    pb.memory[rs + 20] = 0xFF
    pb.memory[rs + 23] |= 1 << 5
    pb.memory[rs + 27] = (1 << 0) | (1 << 3) | (1 << 7)
    pb.memory[rs + 28] = 0
    open_compass(pb, screen)
    graph5 = mission_graph(dungeon_size(5), seed, 5)
    # A Law Lock (Stage 2+) may close a doorway on the way: the Compass then
    # names the altar the route must flip at as the next GOAL instead.
    waypoint = pb.memory[addr("_law_lock_waypoint")]
    altars = [pb.memory[addr("_ll_altar") + i]
              for i in range(pb.memory[addr("_ll_altar_n")])]
    goal5 = graph5["deep_warden"]
    if waypoint != goal5:
        assert waypoint in altars, (
            f"Law Lock waypoint {waypoint} is neither the deep Warden nor an altar")
        goal5 = waypoint
    assert node_tile(pb, goal5) == BGT_MAP_BIG_GOAL, \
        "completed Waystone did not reveal the deep Warden (or its Law altar)"

    # The final dungeon must exercise all four explored-room bytes. A fully
    # explored sanctuary shows all thirty cells, the extra-byte current
    # marker, and the adjacent Void boss hint.
    close_compass(pb, screen, player)
    pb.memory[rs + 11] = 8
    pb.memory[rs + 37] = 0
    pb.memory[rs + 1] = STAGE_BOSS_ROOM[8] - 1
    pb.memory[rs + 20] = 0xFF
    pb.memory[rs + 29] = 0xFF
    pb.memory[rs + 31] = 0xFF
    pb.memory[rs + 33] = 0x1F
    open_compass(pb, screen)
    assert node_tile(pb, 28) == BGT_MAP_BIG_HERE, \
        f"extra-byte sanctuary marker is misplaced: {node_tile(pb, 28)} vs {BGT_MAP_BIG_HERE}, cell {pb.memory[rs + 1]}"
    assert node_tile(pb, 29) == BGT_MAP_BIG_BOSS, \
        "thirty-room Compass lost the final boss hint"
    assert map_tile(pb, 7, 0) == HUD_DIGIT_0 + 9, \
        "final Compass heading did not identify stage nine"
    # The view is a 6x5 window on a 9x8 frame (#328): every explored cell
    # inside it is drawn.
    assert all(node_tile(pb, i) != BGT_VOID for i in range(30)
               if quintra_map_view.node_xy(pb, i) is not None), \
        "thirty-room Compass failed to render explored extra-byte cells"
    pb.screen.image.save(ROOT / "tmp" / "compass-thirty-room.png")

    # Riftwild's legend shares VRAM slots 90..92 with in-play district
    # lettering. The Compass atlas must load last: the previous order left
    # the visible key reading PNIHT instead of RIFT.
    close_compass(pb, screen, player)
    pb.memory[rs + 17] = 1       # world_mode
    pb.memory[rs + 18] = 0       # world_screen
    pb.memory[rs + 21] = 0xFF    # world_seen low
    pb.memory[rs + 22] = 0xFF    # world_seen high
    open_compass(pb, screen)
    assert tuple(map_tile(pb, x, 8) for x in range(14, 18)) == (
        BGT_MAP_LABEL_R, BGT_MAP_LABEL_I,
        BGT_MAP_LABEL_F, BGT_MAP_LABEL_T), \
        "Riftwild Compass lost its RIFT legend tile ids"
    world_image = pb.screen.image
    letter_rgb = world_image.getpixel((15 * 8 + 3, 8 * 8))[:3]
    r_diagonal_rgb = world_image.getpixel((14 * 8 + 4, 8 * 8 + 4))[:3]
    f_bar_rgb = world_image.getpixel((16 * 8 + 3, 8 * 8))[:3]
    # The old shared-slot corruption rendered PNIHT. R's lower diagonal is
    # absent from P, while F's broad top bar is absent from H.
    assert r_diagonal_rgb == letter_rgb, \
        f"RIFT R still renders as P: {r_diagonal_rgb} != {letter_rgb}"
    assert f_bar_rgb == letter_rgb, \
        f"RIFT F still renders as H: {f_bar_rgb} != {letter_rgb}"
    world_image.save(ROOT / "tmp" / "compass-riftwild-legend.png")
    pb.stop(save=False)
    print(f"[compass-map] PASS 20→30 room 6x5 screen-filling pocket grid "
          f"+ dotted explored rooms + blank unvisited rooms "
          f"+ earned GOAL only + walked corridors only + staged cues "
          f"+ semantic colors "
          f"here={here_rgb} sigil/rift={sigil_rgb} boss={boss_rgb} "
          "+ nonlinear link + high-byte exploration + RIFT legend + sprite restore")


if __name__ == "__main__":
    main()
