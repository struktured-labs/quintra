#!/usr/bin/env python3
"""ROM contract (#1535): the Worldglass shows a village's hidden Duskwild.

For both villages (room 63 after stage 3, room 136 after stage 6):
  * without the Worldglass, SELECT+B leaves the village as it is;
  * with it, SELECT+B shifts the village into Duskwild: the active bit
    (run_state.village_dusk bit 0) is set, the BG palettes are the Hollow's
    (riftwild_phase.c hollow_palettes), the Hollow score plays and no
    resident, townsperson or ware remains; it holds through doors;
  * the village's reward (room 63: an Iron Heart in the green's dry well;
    room 136: a Hollow relic where the grove's hut stood) is reachable on
    foot from the screen's door and is claimed once: its bit is set, the
    hero gains it, and after a door's suspend a CONTINUE keeps the claim
    and the reward does not come back;
  * SELECT+B again returns the waking village, with its townsfolk;
  * the north gate leaves Duskwild for the next stage in the waking world,
    with the Riftwild Hollow byte unchanged throughout;
  * no text in the ROM names Duskwild (the secret goes unannounced).
"""
import io
import re
import sys
from pathlib import Path

from pyboy import PyBoy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_village_size as v  # noqa: E402
from quintra_sram import sram_battery, suspend_complete  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
S = v.S
RS, PL, EN = v.RS, v.PL, v.EN
DUSK = 97                    # run_state.village_dusk (appended after stage_perks)
ACTIVE, HEART, RELIC = 0x01, 0x02, 0x04
RIFTWILD_SHADOW = 57
WAYGEAR_OWNED, WORLDGLASS = 44, 1 << 3
INVENTORY = 24               # player_state_t.inventory[16]
BG_SHADOW, VEIL = S["_palette_bg_shadow"], S["_palette_veil"]
MUSIC = S["_music_track_id"]
MUSIC_VILLAGE, MUSIC_HOLLOW = 21, 23
PICKUP_ITEM, PICKUP_HOLLOW_RELIC = 3, 25          # game/pickup.h
# Wares (4), elder, merchant, smith, apothecary, chartwright, waykeeper,
# lorekeeper and the Bellkeeper's kind (townsfolk) (game/pickup.h).
RESIDENT_KINDS = {4, 7, 8, 9, 10, 12, 15, 17, 18}
ITEM_ID_IRON_HEART = 20
RELIC_IDS = {42, 43, 44}      # Mirror Shard, Blast Seed, Rift Lens
HP_CAP = 16
# Duskwild rewards (town_layout.c): village -> (route from the arrival,
# screen, x, y, claim bit).
REWARD = {
    3: (["south"], 4, 72, 56, HEART),
    6: (["south", "east", "south", "west", "west", "north"], 3, 112, 88, RELIC),
}


def table(name):
    src = (ROOT / "src/game/riftwild_phase.c").read_text()
    body = src.split(f"{name}[5][4] = {{", 1)[1].split("};", 1)[0]
    colours = [int(r) | (int(g) << 5) | (int(b) << 10)
               for r, g, b in re.findall(r"BGR555\((\d+),\s*(\d+),\s*(\d+)\)", body)]
    assert len(colours) == 20
    return [colours[i * 4:i * 4 + 4] for i in range(5)]


HOLLOW, WAKING = table("hollow_palettes"), table("waking_palettes")


def shown(pb):
    return [[pb.memory[BG_SHADOW + s * 8 + c * 2]
             | (pb.memory[BG_SHADOW + s * 8 + c * 2 + 1] << 8)
             for c in range(4)] for s in range(5)]


def chord(pb, frames=600):
    """SELECT+B and the whole shift: (whether the Duskwild bit flipped)."""
    before = pb.memory[RS + DUSK] & ACTIVE
    pb.button_press("b")
    pb.tick()
    pb.button_press("select")
    pb.tick()
    pb.button_release("select")
    pb.button_release("b")
    flipped = False
    for _ in range(frames):
        pb.tick()
        if (pb.memory[RS + DUSK] & ACTIVE) != before:
            flipped = True
        if flipped and pb.memory[0xFF40] & 0x80 and not pb.memory[VEIL]:
            break
    for _ in range(60):
        pb.tick()
    return flipped


def pickups(pb):
    out = []
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e + 1] & 1 and pb.memory[e] == 3:
            out.append((pb.memory[e + 17], pb.memory[e + 18]))
    return out


def reach(tiles, start, goal):
    """Hero (2x2 tiles) from `start` to `goal` on walkable tiles."""
    def ok(x, y):
        return all(0 <= x + dx < v.ROOM_W and 0 <= y + dy < v.ROOM_H
                   and v.walkable(tiles[(y + dy) * v.ROOM_W + x + dx])
                   for dx in (0, 1) for dy in (0, 1))
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        if (x, y) == goal:
            return True
        for dx, dy in v.STEP.values():
            n = (x + dx, y + dy)
            if n not in seen and ok(*n):
                seen.add(n)
                todo.append(n)
    return False


ENTRY = {"north": (9, 15), "south": (9, 0), "east": (0, 8), "west": (18, 8)}


def continue_and_walk(battery, route_back, route_out):
    """CONTINUE on this battery, walk route_out, return what is there."""
    pb = PyBoy(str(v.ROM), window="null", cgb=True, sound_emulated=False,
               ram_file=io.BytesIO(battery))
    try:
        for _ in range(2400):
            pb.tick()
            if pb.memory[v.SCREEN] == 1:
                break
        for _ in range(90):
            pb.tick()
        pb.button("a")
        for _ in range(600):
            pb.tick()
            if pb.memory[v.SCREEN] == 5 and not pb.memory[VEIL]:
                break
        for _ in range(60):
            pb.tick()
        dusk = pb.memory[RS + DUSK]
        for d in route_out:
            v.leave(pb, d)
        return dusk, pb.memory[RS + 19], pickups(pb), shown(pb)
    finally:
        pb.stop(save=False)


def run_village(pb, after_stage):
    town = v.VILLAGE_ROOM[after_stage]
    seed = int.from_bytes(bytes(pb.memory[RS + 2:RS + 6]), "little")
    next_room = v.dungeon_entry_room(after_stage, seed)
    shadow0 = pb.memory[RS + RIFTWILD_SHADOW]
    route, screen, rx, ry, bit = REWARD[after_stage]
    assert not pb.memory[RS + DUSK], f"room {town}: a fresh village starts in Duskwild"
    assert shown(pb) == WAKING, f"room {town}: the waking village has other colours"

    # Without the Worldglass the chord changes nothing here.
    pb.memory[PL + WAYGEAR_OWNED] &= ~WORLDGLASS & 0xFF
    base = v.snapshot(pb)
    assert not chord(pb, 240), f"room {town}: Duskwild opened without the Worldglass"
    assert shown(pb) != HOLLOW
    v.restore(pb, base)
    for _ in range(4):
        pb.tick()

    # With it: Duskwild.
    pb.memory[PL + WAYGEAR_OWNED] |= WORLDGLASS
    assert chord(pb), f"room {town}: the Worldglass chord did not shift the village"
    assert pb.memory[RS + DUSK] & ACTIVE
    assert pb.memory[v.SCREEN] == 5, f"room {town}: the chord left the room (screen {pb.memory[v.SCREEN]})"
    assert shown(pb) == HOLLOW, f"room {town}: Duskwild is not in the Hollow's colours"
    assert pb.memory[MUSIC] == MUSIC_HOLLOW, f"room {town}: Duskwild plays track {pb.memory[MUSIC]}"
    left = [p for p in pickups(pb) if p[0] in RESIDENT_KINDS]
    assert not left, f"room {town}: residents remain in Duskwild {left}"

    # All nine screens: Hollow colours, no one about, every door reachable
    # and the gate the only exit (test_village_size.explore's checks).
    here = v.snapshot(pb)
    tour = v.explore(pb, after_stage, dusk=True)
    v.restore(pb, here)
    for _ in range(4):
        pb.tick()
    hollow = bytes(b for row in HOLLOW for c in row for b in (c & 0xFF, c >> 8))
    for s in range(v.SCREENS):
        assert tour["pals"][s] == hollow, f"room {town} screen {s}: not in Duskwild's colours"
        assert not set(tour["kinds"][s]) & RESIDENT_KINDS, \
            f"room {town} screen {s}: residents {tour['kinds'][s]}"

    # Walk to the reward; Duskwild holds through every door.
    for d in route:
        v.leave(pb, d)
        assert pb.memory[RS + DUSK] & ACTIVE, f"room {town}: a door ended Duskwild"
        assert shown(pb) == HOLLOW, f"room {town}: a door brought back the waking colours"
    assert pb.memory[RS + 19] == screen, f"room {town}: route ended on {pb.memory[RS + 19]}"
    tiles = bytes(pb.memory[v.TM:v.TM + v.ROOM_W * v.ROOM_H])
    assert reach(tiles, ENTRY[route[-1]], (rx // 8, ry // 8)), \
        f"room {town}: the reward at ({rx},{ry}) is walled off"
    want = PICKUP_ITEM if bit == HEART else PICKUP_HOLLOW_RELIC
    assert any(p[0] == want for p in pickups(pb)), f"room {town}: no reward {pickups(pb)}"
    hp_max = pb.memory[PL + 1]
    inv = bytes(pb.memory[PL + INVENTORY:PL + INVENTORY + 16])
    item = next(p[1] for p in pickups(pb) if p[0] == want)   # ai_data[1]
    pb.memory[PL + 2] = 1      # hurt, so the heart is taken even at the cap
    for i in range(240):
        # Pickup magnetism draws the reward toward the hero, so stand on
        # wherever it is now (entity x at +3, y at +7).
        for slot in range(32):
            e = EN + slot * 28
            if pb.memory[e + 1] & 1 and pb.memory[e] == 3 and pb.memory[e + 17] == want:
                for off, value in ((9, pb.memory[e + 3]), (10, 0),
                                   (11, pb.memory[e + 7]), (12, 0)):
                    pb.memory[PL + off] = value
        pb.tick()
        if pb.memory[RS + DUSK] & bit:
            break
    assert pb.memory[RS + DUSK] & bit, f"room {town}: the reward was not claimed"
    # Any reward card closes with B; the hero must be back in the room.
    for _ in range(300):
        pb.tick()
        if pb.memory[v.SCREEN] != 5:
            pb.button("b")
    for _ in range(30):
        pb.tick()
    assert pb.memory[v.SCREEN] == 5, f"room {town}: stuck on screen {pb.memory[v.SCREEN]}"
    if bit == HEART:
        assert pb.memory[PL + 1] > hp_max or hp_max >= HP_CAP, \
            f"room {town}: max HP {hp_max} -> {pb.memory[PL + 1]}"
    else:
        assert item in RELIC_IDS and item not in inv, \
            f"room {town}: offered relic {item} (Pack {list(inv)})"
        pack = list(pb.memory[PL + INVENTORY:PL + INVENTORY + 16])
        assert item in pack, f"room {town}: relic {item} not in the Pack {pack}"
    for _ in range(60):
        pb.tick()

    # A door writes the suspend; CONTINUE there and walk back: no reward.
    back = {"north": "south", "south": "north", "east": "west", "west": "east"}
    v.leave(pb, back[route[-1]])
    battery = sram_battery(pb)
    assert suspend_complete(battery[:8192])
    dusk, at, there, colours = continue_and_walk(battery, None, [route[-1]])
    assert dusk & bit and dusk & ACTIVE, f"room {town}: CONTINUE lost Duskwild state {dusk:#x}"
    assert at == screen, f"room {town}: CONTINUE walk ended on screen {at}"
    assert colours == HOLLOW, f"room {town}: CONTINUE lost the Duskwild colours"
    again = [p for p in there if p[0] == want]
    assert not again, f"room {town}: the claimed reward came back {again}"

    # SELECT+B again: the waking village and its people.
    assert chord(pb), f"room {town}: the Worldglass did not shift back"
    assert not pb.memory[RS + DUSK] & ACTIVE
    assert shown(pb) == WAKING, f"room {town}: waking colours did not return"
    assert pb.memory[MUSIC] == MUSIC_VILLAGE
    assert any(p[0] == 18 for p in pickups(pb)), f"room {town}: the townsfolk did not return"

    # Back to the arrival square (the suspend step already took the last
    # leg back), into Duskwild again; the north gate leaves it.
    for d in [back[d] for d in reversed(route[:-1])]:
        v.leave(pb, d)
    assert pb.memory[RS + 19] == v.ARRIVAL
    assert chord(pb)
    assert pb.memory[RS + DUSK] & ACTIVE
    v.leave(pb, "north")
    assert pb.memory[RS + 1] == next_room, f"room {town}: the gate led to {pb.memory[RS + 1]}"
    assert not pb.memory[RS + DUSK] & ACTIVE, f"room {town}: Duskwild followed the hero out"
    assert pb.memory[RS + DUSK] & bit, f"room {town}: leaving lost the claim"
    for _ in range(60):                  # the room is drawn behind the veil
        if not pb.memory[VEIL]:
            break
        pb.tick()
    assert shown(pb) != HOLLOW, f"room {town}: the next stage kept the Hollow colours"
    assert pb.memory[RS + RIFTWILD_SHADOW] == shadow0, \
        f"room {town}: Riftwild Hollow byte {shadow0:#x} -> {pb.memory[RS + RIFTWILD_SHADOW]:#x}"
    return pb.memory[RS + DUSK]


def main():
    rom = v.ROM.read_bytes()
    for word in (b"DUSKWILD", b"DUSK WILD"):
        assert word not in rom, f"the ROM names {word!r}"
    pb = v.boot()
    report = []
    try:
        start = v.snapshot(pb)
        for after_stage in sorted(v.VILLAGE_ROOM):
            v.restore(pb, start)
            v.enter_village(pb, after_stage)
            dusk = run_village(pb, after_stage)
            report.append(f"room {v.VILLAGE_ROOM[after_stage]} (claims {dusk:#x})")
    finally:
        pb.stop(save=False)
    print("[duskwild] PASS hidden without the Worldglass; Hollow colours + score, empty"
          " streets, one reward claimed once and kept over CONTINUE, waking on the"
          " way back and through the gate: " + ", ".join(report))


if __name__ == "__main__":
    main()
