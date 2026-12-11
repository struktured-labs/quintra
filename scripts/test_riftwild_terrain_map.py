#!/usr/bin/env python3
"""The Riftwild Compass charts each visited field's real terrain (#291).

A field's terrain exists only while the hero stands in it, so every field
entry records a three-tile summary in cart SRAM bank 2: the dominant
water, mountain, tree, reeds, stone, stump, flower or sinkhole of the
field's north half and of its SW and SE quadrants. The world Compass draws those tiles in the three
other cells of each node's 2x2 block. It draws them before the node grid,
so the grid is unchanged.

Checks, on a real handoff into the Riftwild and six seeded fields
(one per climate zone):
  * each record matches a host mirror of the field's tilemap at the moment
    riftwild_chart_record runs (the end of riftwild_terrain_apply), taken
    by a hook: landmarks stamped later (a pool, a well ring) are not
    terrain and are not charted;
  * the Compass draws exactly those tiles, on the base or water palette;
    a sinkhole shows its bank-1 north lip in the crack palette (slice 4),
    a mountain the field's bank-1 lone crag (slice 5), and the seeded
    fields chart at least one of each.
    Nodes and walked paths are byte-identical to the Compass with no chart;
    every tile that differs is a chart cell that used to be blank;
  * the borrowed mountain/reed art equals the field art, and the field
    art is back after the Compass closes (twice: reopening reads it again);
  * a record from another run seed is ignored.
"""
import re
from pathlib import Path

from pyboy import PyBoy

import test_riftwild_dens as D
from test_compass_map import close_compass, open_compass

ROOT = Path(__file__).resolve().parents[1]
GRASS, TREE = 35, 39
FLOWER, WATER, STONE, STUMP = 96, 97, 98, 99
HOLE, MOUNTAIN, REEDS = 108, 109, 110
FEATURES = (WATER, MOUNTAIN, TREE, REEDS, STONE, STUMP, FLOWER, HOLE)
HOLE_MARK, BGPAL_CRACK = 22, 4   # riftwild_art.h RWA_HOLE_N
CRAG_MARK = 27                   # riftwild_art.h RWA_CRAG_LONE (slice 5)
TREE_MARK = 26                   # riftwild_art.h RWA_TREE_LONE (slice 6)
ART_SLOT = 114
MIN_SAMPLES = 6
CHART_BANK, CHART_DATA = 2, 16
BGPAL_FLOOR, BGPAL_DOOR = 0, 3
# Plus field 0: a plain field per climate zone; 33 holds sinkholes. (Not 31:
# its walked edge from 25 would cover the only mud mark.)
FIELDS = (7, 14, 20, 25, 33, 35)
RS_SEED = 2                    # run_state.run_seed (u32)


def area_feature(pb, x0, y0, w):
    count = dict.fromkeys(FEATURES, 0)
    for y in range(0, 14, 2):
        for x in range(0, w, 2):
            tile = D.wide_tile(pb, x0 + x, y0 + y)
            if tile in count:
                count[tile] += 1
    best, best_n = 0, MIN_SAMPLES - 1
    for tile in FEATURES:
        if count[tile] > best_n:
            best, best_n = tile, count[tile]
    return best


def expected_record(pb):
    rec = [area_feature(pb, 1, 1, 28), area_feature(pb, 1, 16, 14),
           area_feature(pb, 16, 16, 14)]
    if not any(rec):
        rec[2] = GRASS
    return rec


def sram(pb, offset):
    return pb.memory[CHART_BANK, 0xA000 + offset]


def record(pb, field):
    base = CHART_DATA + field * 3
    return [sram(pb, base + i) for i in range(3)]


def bg_map(pb):
    # Palette plus the VRAM bank bit: climate marks are bank-1 tiles.
    return [(pb.memory[0, 0x9800 + y * 32 + x],
             pb.memory[1, 0x9800 + y * 32 + x] & 0x0F)
            for y in range(18) for x in range(20)]


def vram_tiles(pb, slot, count):
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
    return bytes(pb.memory[0, base + slot * 16 + i] for i in range(count * 16))


def climate_art():
    """Mountain and reeds art as tiles.c defines it."""
    src = (ROOT / "src/render/tiles.c").read_text()
    body = src[src.index("bgt_wild_climate[6][16] = {"):]
    body = body[body.index("{") + 1:body.index("};")]
    body = re.sub(r"//[^\n]*", "", body)
    rows = re.findall(r"\{([^{}]*)\}", body)
    assert len(rows) == 6, "bgt_wild_climate shape changed"
    tiles = []
    for row in rows:
        vals = [int(v, 0) for v in row.replace("\n", " ").split(",")
                if v.strip()]
        tiles.append(bytes(vals + [0] * (16 - len(vals))))
    return b"".join(tiles[4:6])


# Climate ground marks (#291 slice 3): zone row -> (bank-1 id, palette).
# riftwild_art.h RWA_SNOW_DRIFT / RWA_MUD_PUDDLE / RWA_SAND_SHELL.
CLIMATE_MARK = {0: (3, BGPAL_DOOR), 4: (7, BGPAL_FLOOR), 5: (5, 5)}


def climate_mark_art():
    """The climate marks' and the sinkhole lip's bank-1 art, as
    riftwild_art.c defines it."""
    src = (ROOT / "src/render/riftwild_art.c").read_text()
    body = src[src.index("rw_terrain["):]
    body = body[body.index("{") + 1:body.index("};")]
    vals = [int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", body)]
    return {i: bytes(vals[i * 16:(i + 1) * 16])
            for i in (3, 5, 7, HOLE_MARK, CRAG_MARK, TREE_MARK)}


def bank1_tile(pb, tile):
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
    return bytes(pb.memory[1, base + tile * 16 + i] for i in range(16))


def chart_cells(records):
    """Map (x, y) -> (tile, attr) the chart should draw."""
    cells = {}
    for field, rec in records.items():
        r, c = divmod(field, 6)
        x, y = 1 + 2 * c, 2 + 2 * r
        if not any(rec):
            continue
        for (dx, dy), tile in zip(((1, 0), (0, 1), (1, 1)), rec):
            if tile in (0, GRASS):
                if r in CLIMATE_MARK:
                    mark, pal = CLIMATE_MARK[r]
                    cells[(x + dx, y + dy)] = (mark, pal | 0x08)
                continue
            if tile == HOLE:
                cells[(x + dx, y + dy)] = (HOLE_MARK, BGPAL_CRACK | 0x08)
                continue
            if tile in (MOUNTAIN, TREE):
                mark = CRAG_MARK if tile == MOUNTAIN else TREE_MARK
                cells[(x + dx, y + dy)] = (mark, BGPAL_FLOOR | 0x08)
                continue
            attr = BGPAL_DOOR if tile == WATER else BGPAL_FLOOR
            shown = tile - MOUNTAIN + ART_SLOT if tile == REEDS else tile
            cells[(x + dx, y + dy)] = (shown, attr)
    return cells


def main():
    pb = PyBoy(str(D.ROM), window="null", cgb=True)
    seen = {}

    def on_record(_):
        # The field is fully painted when the cart samples it.
        seen[pb.memory[D.RS + 18]] = expected_record(pb)

    hook = D.addr("_riftwild_chart_record")
    pb.hook_register(hook >> 16, hook & 0xFFFF, on_record, None)
    D.enter_riftwild(pb)
    assert 0 in seen, "riftwild_chart_record never ran for field 0"
    records = {0: seen[0]}
    assert record(pb, 0) == records[0], (
        f"field 0 record {record(pb, 0)} != its terrain {records[0]}")
    assert [sram(pb, i) for i in range(3)] == [ord("Q"), ord("T"), 1]
    for field in FIELDS:
        D.calm(pb)
        D.teleport_field(pb, field)
        assert field in seen, f"riftwild_chart_record never ran for {field}"
        records[field] = seen[field]
        assert record(pb, field) == records[field], (
            f"field {field} record {record(pb, field)} != its terrain "
            f"{records[field]}")
    named = {t for rec in records.values() for t in rec if t not in (0, GRASS)}
    assert len(named) >= 3, f"six climate zones named only {named}"
    assert records[0] == record(pb, 0), "a later field overwrote field 0"

    art = climate_art()
    assert vram_tiles(pb, MOUNTAIN, 2) == art, "field art differs from tiles.c"
    D.calm(pb)
    open_compass(pb, D.SCREEN, wait_lcd=True)
    charted = bg_map(pb)
    assert vram_tiles(pb, ART_SLOT, 2) == art, (
        "Compass chart slots do not hold the mountain/reed art")
    for mark, want in climate_mark_art().items():
        assert bank1_tile(pb, mark) == want, (
            f"Compass VRAM bank 1 tile {mark} is not its chart mark")
    pb.screen.image.save(ROOT / "tmp" / "compass-riftwild-terrain.png")
    close_compass(pb, D.SCREEN, D.PL)
    assert vram_tiles(pb, MOUNTAIN, 2) == art, "Compass left the field art broken"

    # Reopen with the record keyed to another run: no chart at all.
    seed = [pb.memory[D.RS + RS_SEED + i] for i in range(4)]
    pb.memory[D.RS + RS_SEED] ^= 0x5A
    open_compass(pb, D.SCREEN, wait_lcd=True)
    plain = bg_map(pb)
    close_compass(pb, D.SCREEN, D.PL)
    for i, b in enumerate(seed):
        pb.memory[D.RS + RS_SEED + i] = b

    expect = chart_cells(records)
    drawn = set()
    for i, (got, base) in enumerate(zip(charted, plain)):
        xy = (i % 20, i // 20)
        if got == base:
            continue
        assert xy in expect, (
            f"chart changed non-chart cell {xy}: {base} -> {got}")
        assert base[0] == 0, f"chart covered a drawn Compass tile at {xy}"
        assert got == expect[xy], f"chart cell {xy} is {got}, want {expect[xy]}"
        drawn.add(xy)
    for xy in set(expect) - drawn:
        # Only a walked path (drawn by the grid, after the chart) may cover
        # a chart cell.
        assert plain[xy[1] * 20 + xy[0]][0] in (53, 54), (
            f"chart cell {xy} missing: {charted[xy[1] * 20 + xy[0]]}")
    assert drawn, "the Compass drew no terrain"
    marks = {got for xy, got in ((xy, charted[xy[1] * 20 + xy[0]]) for xy in drawn)
             if got[1] & 0x08}
    assert {m[0] for m in marks} == {3, 5, 7, HOLE_MARK, CRAG_MARK, TREE_MARK}, (
        f"bank-1 marks drawn {sorted(marks)}: want snow, mud, sand, a "
        "sinkhole, a crag and a tree")

    # Second visit: the field art must be re-read correctly.
    open_compass(pb, D.SCREEN, wait_lcd=True)
    assert bg_map(pb) == charted, "the chart changed on a second open"
    assert vram_tiles(pb, ART_SLOT, 2) == art
    close_compass(pb, D.SCREEN, D.PL)
    pb.stop(save=False)
    print(f"[riftwild-terrain-map] PASS 6 fields recorded from their terrain at record time "
          f"({sorted(named)}); {len(drawn)} chart cells drawn, nodes and "
          f"paths unchanged, snow/mud/sand marks, other-run record ignored")


if __name__ == "__main__":
    main()
