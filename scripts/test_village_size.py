#!/usr/bin/env python3
"""ROM contract (#1533, #1534): each village is a connected 3x3 grid of screens.

For both villages (room 63 after stage 3, room 136 after stage 6) this
walks the door graph breadth-first from the arrival square. Each screen is
left through each edge by planting the hero on its door, as test_town.py
does, and the screen it lands on (world_return_screen) is the edge.
Asserts:
  * 9 screens are reachable, every link is two-way (so each screen leads
    back to the arrival square), and there are no other exits;
  * only the arrival's north gate leaves the village, into the next stage;
  * on every screen each door reaches every other door on foot (the hero's
    2x2-tile body over the game's walkable tiles, room_world.c), so no
    street traps the hero;
  * the six new streets carry their visual-only townsfolk (the Bellkeeper's
    kind; topics 1..7 in room 63, 8..14 in room 136) and no wares; the
    arrival square, market and quarter keep their residents and wares
    (test_town.py pins those in detail);
  * the suspend record written on entering each screen CONTINUEs (a fresh
    boot on that battery, A at the title) into the same village and screen.
test_village_second_visit.py pins how the two villages differ.
A contact sheet of the nine screens per village is saved for review.
"""
import io
import sys
from collections import deque
from pathlib import Path

from PIL import Image
from pyboy import PyBoy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_sram import sram_battery, suspend_complete  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402
from quintra_topology import (  # noqa: E402
    STAGE_BOSS_ROOM, VILLAGE_ROOM, dungeon_entry_room)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
SYM = ROM.with_suffix(".noi")

ROOM_W, ROOM_H = 20, 17
SCREENS = 9
ARRIVAL = 0
# Grid cell of each screen (town_layout.c cell_of): row * 3 + column.
CELL = (1, 2, 0, 3, 4, 5, 6, 7, 8)
DIRS = ("north", "east", "south", "west")
STEP = {"north": (0, -1), "east": (1, 0), "south": (0, 1), "west": (-1, 0)}
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east"}
DOOR_TILES = {
    "north": ((9, 0), (10, 0)), "east": ((19, 8), (19, 9)),
    "south": ((9, 16), (10, 16)), "west": ((0, 8), (0, 9)),
}
EXIT_AT = {"north": (72, 0), "east": (144, 60), "south": (72, 120), "west": (0, 60)}
PICKUP_SHOP, PICKUP_BELLKEEPER = 4, 18   # game/pickup.h
# Townsfolk topics per village (town_layout.c folk[]).
FOLK_TOPICS = {3: range(1, 8), 6: range(8, 15)}
BGT_DOOR = 3


def symbols():
    out = {}
    for line in SYM.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "DEF":
            out[parts[1]] = int(parts[2], 16)
    return out


S = symbols()
RS, PL, EN, TM = S["_run_state"], S["_player"], S["_entities"], S["_room_tilemap"]
SCREEN, VEIL = S["_loop_current_screen"], S["_palette_veil"]
BG_SHADOW = S["_palette_bg_shadow"]


def walkable(t):
    """room_world.c room_tile_walkable for the tiles a village uses."""
    return (t in (1, 3) or 9 <= t <= 20 or t == 23 or t == 31
            or 33 <= t <= 36 or t == 96 or 105 <= t <= 107)


def door_reach(tiles):
    """Every door of the screen reaches every other door on foot."""
    def ok(x, y):
        return all(0 <= x + dx < ROOM_W and 0 <= y + dy < ROOM_H
                   and walkable(tiles[(y + dy) * ROOM_W + x + dx])
                   for dx in (0, 1) for dy in (0, 1))
    starts = {"north": (9, 0), "east": (18, 8), "south": (9, 15), "west": (0, 8)}
    doors = [d for d in DIRS
             if all(tiles[y * ROOM_W + x] == BGT_DOOR for x, y in DOOR_TILES[d])]
    if not doors:
        return doors, []
    seen = {starts[doors[0]]}
    queue = deque(seen)
    while queue:
        x, y = queue.popleft()
        for dx, dy in STEP.values():
            n = (x + dx, y + dy)
            if n not in seen and ok(*n):
                seen.add(n)
                queue.append(n)
    return doors, [d for d in doors if starts[d] not in seen]


def settle(pb, limit=240):
    for _ in range(limit):
        pb.tick()
        if pb.memory[SCREEN] == 5 and not pb.memory[VEIL]:
            break
    for _ in range(60):         # past the door's palette fade-in
        pb.tick()


def snapshot(pb):
    buf = io.BytesIO()
    pb.save_state(buf)
    buf.seek(0)
    return buf.getvalue()


def restore(pb, blob):
    pb.load_state(io.BytesIO(blob))


def leave(pb, direction):
    x, y = EXIT_AT[direction]
    for off, value in ((9, x), (10, 0), (11, y), (12, 0)):
        pb.memory[PL + off] = value
    room, screen = pb.memory[RS + 1], pb.memory[RS + 19]
    for _ in range(120):
        pb.tick()
        if pb.memory[RS + 1] != room or pb.memory[RS + 19] != screen:
            break
    settle(pb)


def continue_from(battery):
    """Boot on this battery and CONTINUE: (room, village screen)."""
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False,
               ram_file=io.BytesIO(battery))
    try:
        for _ in range(2400):
            pb.tick()
            if pb.memory[SCREEN] == 1:
                break
        for _ in range(90):
            pb.tick()
        pb.button("a")
        for _ in range(600):
            pb.tick()
            if pb.memory[SCREEN] == 5 and not pb.memory[VEIL]:
                break
        return pb.memory[RS + 1], pb.memory[RS + 19]
    finally:
        pb.stop(save=False)


def residents(pb):
    out = []
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e + 1] & 1 and pb.memory[e] == 3:
            out.append((pb.memory[e + 17], pb.memory[e + 18], pb.memory[e + 12]))
    return out


def enter_village(pb, after_stage):
    """test_town.py's enter_from_previous for a village: the third arch of
    the region's Riftwild is the handoff."""
    target = VILLAGE_ROOM[after_stage]
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 2:
            pb.memory[e] = pb.memory[e + 1] = 0
    pb.memory[RS + 1] = STAGE_BOSS_ROOM[after_stage - 1]
    pb.memory[RS + 11] = after_stage
    pb.memory[RS + 17] = 1
    pb.memory[RS + 18] = 34
    pb.memory[RS + 19] = 0
    pb.memory[TM + 8 * 20 + 10] = 34
    for off, value in ((9, 72), (10, 0), (11, 52), (12, 0)):
        pb.memory[PL + off] = value
    for _ in range(240):
        pb.tick()
        if pb.memory[RS + 1] == target:
            break
    assert pb.memory[RS + 1] == target, f"could not enter village {target}"
    # The portal raises the veil after the counter flips (~100 ticks on a
    # village arrival, test_town.py): let the arrival finish first.
    for _ in range(150):
        pb.tick()
    settle(pb, 300)
    assert not pb.memory[VEIL], "village arrival is still behind the veil"
    assert pb.memory[RS + 19] == ARRIVAL, "village did not open on its arrival square"


def explore(pb, after_stage, check_continue=False, dusk=False):
    """Walk every screen. dusk: the village is in Duskwild (#1535), where
    no one lives; the sheet is saved as village-<room>-dusk.png."""
    town = VILLAGE_ROOM[after_stage]
    seed = int.from_bytes(bytes(pb.memory[RS + 2:RS + 6]), "little")
    next_room = dungeon_entry_room(after_stage, seed)
    start = snapshot(pb)
    states, links, gates, shots, continued = {ARRIVAL: start}, {}, [], {}, []
    maps, kinds, pals = {}, {}, {}
    queue = deque([ARRIVAL])
    while queue:
        s = queue.popleft()
        restore(pb, states[s])
        for _ in range(4):      # a restored state redraws on its next frames
            pb.tick()
        tiles = bytes(pb.memory[TM:TM + ROOM_W * ROOM_H])
        maps[s] = tiles
        pals[s] = bytes(pb.memory[BG_SHADOW:BG_SHADOW + 40])   # BG slots 0-4
        doors, cut = door_reach(tiles)
        assert not cut, f"village {town} screen {s}: doors {cut} unreachable from {doors[0]}"
        shots[s] = pb.screen.image.copy()
        if check_continue:
            battery = sram_battery(pb)
            assert suspend_complete(battery[:8192]), \
                f"village {town} screen {s}: no suspend record on entry"
            got = continue_from(battery)
            assert got == (town, s), \
                f"village {town} screen {s}: CONTINUE resumed room/screen {got}"
            continued.append(s)
        folk = residents(pb)
        kinds[s] = sorted({r[0] for r in folk})
        wares = [r for r in folk if r[0] == PICKUP_SHOP]
        if s >= 3 and not dusk:
            assert not wares, f"village {town} street {s} sells wares {wares}"
            topics = [r[1] for r in folk if r[0] == PICKUP_BELLKEEPER]
            assert topics and all(t in FOLK_TOPICS[after_stage] for t in topics), \
                f"village {town} street {s} lacks its townsfolk: {folk}"
        for d in DIRS:
            if d not in doors:
                continue
            restore(pb, states[s])
            leave(pb, d)
            if pb.memory[RS + 1] != town:
                gates.append((s, d, pb.memory[RS + 1]))
                continue
            t = pb.memory[RS + 19]
            assert t != s, f"village {town} screen {s}: the {d} door went nowhere"
            links[(s, d)] = t
            if t not in states:
                states[t] = snapshot(pb)
                queue.append(t)
    assert len(states) == SCREENS, f"village {town}: {len(states)} screens, want {SCREENS}"
    for (s, d), t in links.items():
        assert links.get((t, OPPOSITE[d])) == s, \
            f"village {town}: {s} {d} -> {t} has no way back"
        sr, sc = divmod(CELL[s], 3)
        tr, tc = divmod(CELL[t], 3)
        assert (tc - sc, tr - sr) == STEP[d], f"village {town}: {s} {d} -> {t} off the grid"
    assert gates == [(ARRIVAL, "north", next_room)], \
        f"village {town}: exits {gates}, want only the arrival's north gate to {next_room}"
    sheet = Image.new("RGB", (160 * 3 + 8, 144 * 3 + 8), (20, 20, 20))
    for s, img in shots.items():
        r, c = divmod(CELL[s], 3)
        sheet.paste(img.convert("RGB"), (c * 164, r * 148))
    out = tmp_path(f"village-{town}-{'dusk' if dusk else 'contact'}.png")
    sheet.save(out)
    if check_continue:
        assert sorted(continued) == list(range(SCREENS)), continued
    return {"links": links, "maps": maps, "kinds": kinds, "pals": pals,
            "shots": shots, "sheet": out}


def boot():
    """A fresh New Game in a run, ready for enter_village."""
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start")
    for _ in range(30):
        pb.tick()
    pb.button("a")
    for _ in range(60):
        pb.tick()
    assert pb.memory[SCREEN] == 5, "run did not start"
    return pb


def main():
    pb = boot()
    try:
        start = snapshot(pb)
        report = []
        for after_stage in sorted(VILLAGE_ROOM):
            restore(pb, start)
            enter_village(pb, after_stage)
            got = explore(pb, after_stage, check_continue=True)
            report.append(f"room {VILLAGE_ROOM[after_stage]}: 9 screens,"
                          f" {len(got['links']) // 2} two-way streets,"
                          f" CONTINUE restores each ({got['sheet'].name})")
    finally:
        pb.stop(save=False)
    print("[village-size] PASS " + "; ".join(report))


if __name__ == "__main__":
    main()
