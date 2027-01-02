#!/usr/bin/env python3
"""Live-ROM contract: SELECT renders the explored dungeon as a tile grid."""
import re
from pathlib import Path

from pyboy import PyBoy
import quintra_map_view
from quintra_vram import vram
from make_stage_states import cross_graph_edge, normalize_compact_source
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, dungeon_cache_cell,
    dungeon_maze_neighbor, dungeon_predecessor, dungeon_size, mission_graph,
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
    # Bank 0 explicitly: the game flips VBK to the attribute bank mid-draw
    # (e.g. a slideshow turn's put_attr), and PyBoy can stop between those
    # writes, so an unbanked read could return the node's palette instead of
    # its tile depending on which frame is sampled (#572).
    return pb.memory[0, 0x9800 + y * 32 + x]


def map_hero_mini(class_id: int) -> bytes:
    """The YOU key art for one class, from hero_helper.c's table."""
    source = (ROOT / "src/render/hero_helper.c").read_text()
    table = source[source.index("hero_mini[6][16] = {"):]
    table = table[:table.index("};")]
    rows = re.findall(r"\{([^{}]+)\}", table)
    assert len(rows) == 6, "hero_mini table shape changed"
    return bytes(int(v, 0) for v in rows[class_id].replace("\n", " ").split(",")
                 if v.strip())


def node_tile(pb: PyBoy, cell: int) -> int:
    # The dungeon view follows the hero (#328): ask where the cell is drawn.
    # A cell outside the view is not drawn, which is what the player sees.
    xy = quintra_map_view.node_xy(pb, cell)
    return BGT_VOID if xy is None else map_tile(pb, *xy)


def open_compass(pb: PyBoy, screen: int, wait_lcd: bool = False) -> None:
    """Hold SELECT until the cartridge completes the real screen handoff."""
    pb.button_press("select")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[screen] == SCREEN_MAP:
                # loop_current_screen flips before the banked map_enter has
                # finished loading its tile atlas, attributes, and full 6x5
                # grid. Let that transaction finish before sampling VRAM.
                # It runs with the LCD off; this test's synthetic stage jumps
                # also build the new stage's graph there, which can take
                # well over 90 frames, so wait for the LCD first. Opt-in:
                # test_map_padding imports this helper and samples on the
                # historical 90-frame settle.
                # The flip can land a tick before map_enter's DISPLAY_OFF
                # (it waits for VBlank), so an LCD still on at the flip does
                # not mean the atlas is done: watch a few frames for the off
                # edge, then wait for the LCD to come back on.
                if wait_lcd:
                    for _ in range(4):
                        if not pb.memory[0xFF40] & 0x80:
                            break
                        pb.tick()
                for _ in range(600 if wait_lcd else 0):
                    if pb.memory[0xFF40] & 0x80:
                        break
                    pb.tick()
                else:
                    if wait_lcd:
                        raise AssertionError(
                            "Spirit Compass never turned the LCD on")
                for _ in range(90):
                    pb.tick()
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


def enter_fresh_cell0(pb: PyBoy, rs: int, player: int, seed: int) -> None:
    """Stand in cell 0 as if the run had just arrived there.

    Foyers are seeded (#78), so the run opens elsewhere. Cross cell 0's real
    maze edge, then forget the walk there so the Compass shows a first
    visit: cell 0 seen and visited, every other cell unknown.
    """
    if pb.memory[rs + 1] != STAGE_START[0]:
        source, direction = dungeon_predecessor(0, dungeon_size(0), seed, 0)
        for slot in range(32):
            base = addr("_entities") + slot * 28
            pb.memory[base] = pb.memory[base + 1] = 0
        pb.memory[addr("_room_combat_sealed")] = 0
        pb.memory[addr("_room_puzzle_locked")] = 0
        pb.memory[rs + 1] = STAGE_START[0] + source
        normalize_compact_source(pb, {name: addr(name) for name in (
            "_procgen_current_room_is_large", "_room_world_width",
            "_room_world_height", "_room_camera_x", "_room_camera_y")})
        name = ("up", "right", "down", "left")[direction]
        cross_graph_edge(pb, player, addr("_room_tilemap"), name)
        for _ in range(180):
            pb.memory[player + 15] = 120
            pb.tick()
            if pb.memory[rs + 1] == STAGE_START[0]:
                break
        pb.button_release(name)
        assert pb.memory[rs + 1] == STAGE_START[0], "could not enter cell 0"
        for _ in range(90):
            pb.memory[player + 15] = 120
            pb.tick()
    # dungeon_seen (20, 29, 31, 33), queued reveals (25, 30, 32, 34) and
    # dungeon_visited (53..56): only cell 0 is known.
    for offset in (29, 31, 33, 25, 30, 32, 34, 54, 55, 56):
        pb.memory[rs + offset] = 0
    pb.memory[rs + 20] = 1
    pb.memory[rs + 53] = 1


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
    enter_fresh_cell0(pb, rs, player, seed)
    graph0 = mission_graph(dungeon_size(0), seed, 0)
    ascended_before = bytes(pb.memory[
        0x8000 + SPR_CLASS_ASCENDED_BASE * 16:
        0x8000 + (SPR_CLASS_ASCENDED_BASE + ASCENDED_TILE_COUNT) * 16])

    open_compass(pb, screen, wait_lcd=True)
    assert pb.memory[screen] == SCREEN_MAP, "SELECT did not enter Spirit Compass"

    # Unvisited rooms and their doors stay blank. The current room and the
    # one earned GOAL are the only marks until you walk or buy a chart.
    assert node_tile(pb, 0) == BGT_MAP_BIG_HERE, \
        "Compass lost its full-size current-room node"
    assert node_tile(pb, graph0["trial"]) == BGT_MAP_BIG_GOAL, \
        "Compass did not expose the generated opening Trial"
    assert node_tile(pb, graph0["sigil"]) == BGT_VOID, \
        "Compass exposed a later Sigil before the Trial"
    assert map_tile(pb, 3, 2) == BGT_VOID, \
        "Compass drew the unwalked path toward the active objective"
    assert map_tile(pb, 3, 3) == BGT_VOID, \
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
    # Depth numbers sit beside each row of the padded frame and count frame
    # rows, not dungeon rows (#328): ask the view where row 0 is drawn.
    band_y = quintra_map_view.node_xy(pb, 0)[1]
    assert map_tile(pb, 19, band_y) == (
        HUD_DIGIT_0 + quintra_map_view.depth_mark(seed, 0, 0)), \
        "Compass hid the depth band of the room you are standing in"
    other_bands = [quintra_map_view.node_xy(pb, row * 6) for row in (1, 2, 3)]
    assert all(map_tile(pb, 19, xy[1]) == BGT_VOID
               for xy in other_bands if xy is not None), \
        "Compass numbered depth bands you have not entered"
    assert node_tile(pb, 20) == BGT_VOID, \
        "opening Compass leaked an inactive late-stage node"
    # HERE is the hero (#264): the YOU key is the class's own mini head,
    # loaded over the old pin tile, and owns palette 7 rather than borrowing
    # the cyan door/cache language. Pin both its small legend art and the
    # live current-node attribute in cartridge VRAM.
    expected_pin = map_hero_mini(pb.memory[player])
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    tile_base = 0x8000 if lcdc & 0x10 else 0x9000
    assert bytes(vram(pb, 0, tile_base + BGT_MAP_HERE * 16,
                      tile_base + (BGT_MAP_HERE + 1) * 16)) == expected_pin, \
        "Compass current marker reverted from the unambiguous map pin"
    here_x, here_y = quintra_map_view.node_xy(pb, 0)
    assert vram(pb, 1, 0x9800 + here_y * 32 + here_x) == 7, \
        "Compass current node lost its dedicated player palette"
    assert vram(pb, 1, 0x9800 + 17 * 32) == 7, \
        "Compass YOU key does not match the current-node palette"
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
    open_compass(pb, screen, wait_lcd=True)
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
    if GX[step] == GX[1]:
        link_x, link_y, link_tile = GX[1], min(GY[1], GY[step]) + 2, BGT_MAP_PATH_V
    else:
        link_x, link_y, link_tile = min(GX[1], GX[step]) + 2, GY[1], BGT_MAP_PATH_H
    # The view follows the hero (#328): move fixed grid positions with it.
    link_x, link_y = quintra_map_view.shifted(pb, link_x, link_y)
    # The hero stands in room one and can see that door (#2073): the route
    # lights it in the ! colour and stops there; the room past it stays blank.
    assert map_tile(pb, link_x, link_y) == link_tile and \
        vram(pb, 1, 0x9800 + link_y * 32 + link_x) & 7 == 2, (
        f"Compass did not light the door toward the Sigil via {step}: "
        f"{map_tile(pb, link_x, link_y)}")
    assert step == graph0["sigil"] or node_tile(pb, step) == BGT_VOID, \
        f"Compass drew unwalked room {step} past the lit door"
    # Explored rooms keep a filled interior. Unvisited rooms are blank, the
    # same color as the empty margin, not a dashed ghost of the maze.
    junction_image = pb.screen.image
    visited_x, visited_y = quintra_map_view.shifted(pb, GX[0], GY[0])
    unknown_x, unknown_y = quintra_map_view.shifted(pb, GX[10], GY[10])
    visited_fill_rgb = junction_image.getpixel((
        visited_x * 8 + 2, visited_y * 8 + 1))[:3]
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
    open_compass(pb, screen, wait_lcd=True)
    assert node_tile(pb, 18) == BGT_MAP_BIG_HERE, \
        (f"sanctuary current marker is misplaced: room={pb.memory[rs + 1]} "
         f"bosses={pb.memory[rs + 11]} tile={map_tile(pb, *quintra_map_view.shifted(pb, GX[18], GY[18]))} "
         f"here={[(x, y) for y in range(17) for x in range(20) if map_tile(pb, x, y) == BGT_MAP_BIG_HERE]}")
    assert node_tile(pb, 19) == BGT_MAP_BIG_BOSS, \
        "Compass did not hint the boss node from the sanctuary"
    assert map_tile(pb, *quintra_map_view.shifted(pb, 15, 11)) == BGT_VOID, \
        "Compass connected the sanctuary to a boss room you have not entered"
    assert node_tile(pb, graph0["sigil"]) == BGT_MAP_BIG_GOAL, \
        "Compass did not place the Rift Sigil in its owning room"
    # The view follows the hero (#328), so from the sanctuary the opening
    # cells can sit outside the window. Judge the first visited ordinary
    # room that is actually drawn.
    special = {18, 19, cache, *graph0["sequence"]}
    drawn = [cell for cell in range(18) if cell not in special
             and quintra_map_view.node_xy(pb, cell) is not None]
    assert drawn and node_tile(pb, drawn[0]) == BGT_MAP_BIG_ROOM, \
        f"visited room lost its square glyph: {drawn[:1]}"
    vertical_links = []
    for source in range(dungeon_size(0)):
        target = dungeon_maze_neighbor(
            source, dungeon_size(0), 2, seed, 0)
        if (target is not None and source < 19 and target < 19
                and quintra_map_view.node_xy(pb, source) is not None
                and quintra_map_view.node_xy(pb, target) is not None):
            vertical_links.append(quintra_map_view.shifted(
                pb, GX[source], min(GY[source], GY[target]) + 2))
    assert len(vertical_links) >= 2, vertical_links
    assert all(map_tile(pb, x, y) == BGT_MAP_PATH_V
               for x, y in vertical_links), \
        f"Compass did not render generated vertical folds: {vertical_links}"
    assert map_tile(pb, 0, 2) == BGT_VOID and map_tile(pb, 18, 11) == BGT_VOID, \
        "dungeon graph escaped its active lattice"

    # Semantic nodes must be distinguishable in the rendered CGB image, not
    # merely assigned nominally different attribute bytes that all load the
    # same palette. Each glyph's center is a color-3 pixel.
    image = pb.screen.image
    # Sample authored interior strokes rather than the common outline.
    def node_px(cell, x, y):
        tx, ty = quintra_map_view.shifted(pb, GX[cell], GY[cell])
        return tx * 8 + x, ty * 8 + y
    here_rgb = image.getpixel(node_px(18, 6, 6))[:3]
    boss_rgb = image.getpixel(node_px(19, 3, 5))[:3]
    # The objective is a large centered exclamation mark. Sample its stem,
    # not the empty left interior retained inside the common node outline.
    sigil_rgb = image.getpixel(node_px(graph0["sigil"], 6, 5))[:3]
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
    open_compass(pb, screen, wait_lcd=True)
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
        # Grid positions move with the hero-following view (#328).
        return {name: map_tile(pb, *quintra_map_view.shifted(pb, x, y))
                == BGT_MAP_RIFT for name, (x, y)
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
    open_compass(pb, screen, wait_lcd=True)
    assert rift_marks() == {"room2": False, "gap": False, "room8": False}, \
        f"lone rift endpoint drew a marker off its room: {rift_marks()}"
    assert node_tile(pb, 2) == BGT_MAP_BIG_HERE
    assert rift_key() != RIFT_KEY, "RIFT key shown with no diamond to explain"

    # One room away, still only one end known: the diamond sits on room 2.
    close_compass(pb, screen, player)
    pb.memory[rs + 1] = STAGE_START[1] + 1
    open_compass(pb, screen, wait_lcd=True)
    assert rift_marks() == {"room2": True, "gap": False, "room8": False}, (
        f"a single known rift end must mark its own room, not the gap: "
        f"{rift_marks()} room={pb.memory[rs + 1]} "
        f"bosses={pb.memory[rs + 11]} seen={pb.memory[rs + 20]:02x}")
    assert rift_key() == RIFT_KEY, f"dungeon legend lacks RIFT: {rift_key()}"
    pb.screen.image.save(ROOT / "tmp" / "compass-rift-one-end.png")

    # Both ends known, hero elsewhere: a three-diamond diagonal joins them.
    close_compass(pb, screen, player)
    pb.memory[rs + 29] = 0x01    # cell 8 seen
    open_compass(pb, screen, wait_lcd=True)
    assert rift_marks() == {"room2": True, "gap": True, "room8": True}, \
        f"Compass did not join the discovered rift shortcut: {rift_marks()}"
    assert rift_key() == RIFT_KEY
    # The diamond is intentionally hollow at its exact centre; sample one of
    # its authored lit pixels rather than mistaking that hole for palette loss.
    # Grid marks move with the hero-following view (#328); the key does not.
    for x, y in (*(quintra_map_view.shifted(pb, gx, gy)
                   for gx, gy in ((8, 3), (9, 4), (10, 5))), (6, 16)):
        rift_rgb = pb.screen.image.getpixel((x * 8 + 2, y * 8 + 3))[:3]
        assert rift_rgb == sigil_rgb, (
            f"rift mark at {(x, y)} lost its violet semantic color: "
            f"{rift_rgb} != {sigil_rgb}")
    pb.screen.image.save(ROOT / "tmp" / "compass-rift-link.png")

    # Standing on the far end: its node is YOU, the rest of the link stays.
    close_compass(pb, screen, player)
    pb.memory[rs + 1] = STAGE_START[1] + 8
    open_compass(pb, screen, wait_lcd=True)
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
    open_compass(pb, screen, wait_lcd=True)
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
    open_compass(pb, screen, wait_lcd=True)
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
    open_compass(pb, screen, wait_lcd=True)
    assert node_tile(pb, 28) == BGT_MAP_BIG_HERE, \
        f"extra-byte sanctuary marker is misplaced: {node_tile(pb, 28)} vs {BGT_MAP_BIG_HERE}, cell {pb.memory[rs + 1]}"
    assert node_tile(pb, 29) == BGT_MAP_BIG_BOSS, \
        "thirty-room Compass lost the final boss hint"
    assert map_tile(pb, 7, 0) == HUD_DIGIT_0 + 9, \
        "final Compass heading did not identify stage nine"
    # The view follows the hero (#328): every explored cell inside the
    # window must be drawn, and the window must reach the extra-byte rows.
    drawn = [i for i in range(30) if quintra_map_view.node_xy(pb, i) is not None]
    assert any(i >= 24 for i in drawn) and all(
        node_tile(pb, i) != BGT_VOID for i in drawn), \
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
    open_compass(pb, screen, wait_lcd=True)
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
