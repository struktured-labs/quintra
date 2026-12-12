#!/usr/bin/env python3
"""A dropped pact or shop relic shows its own glyph on the floor (#972).

Relics with no items[] entry (the seven pacts and the shop relics) are
dropped from the Pack as a PICKUP_DROPPED entity. It used to keep pickup_spawn's default coin tile, so
every one of them lay on the floor as the same generic glyph. Each is now
drawn with the same icon the PACK SLOTS grid shows for it (slot_icon).

For each such id: the Pack holds only that item, it is dropped with a held
A through the real Pack screen, and the floor entity's sprite tile must be
that item's icon (never SPR_COIN).
"""
import re
from pathlib import Path

from test_pack_drop import close_pack, open_pack, tap
from test_shop_surge import EN, PL, boot_shop, inventory, put16, shop_wares

ROOT = Path(__file__).resolve().parents[1]
TILES = (ROOT / "src/render/tiles.h").read_text()


def spr(name):
    m = re.search(rf"#define\s+{name}\s+(\d+)", TILES)
    assert m, name
    return int(m.group(1))


INV = 24
ENT_PICKUP, PICKUP_DROPPED = 3, 29
SPR_COIN = spr("SPR_COIN")
PACT_ICONS = [spr(n) for n in (
    "SPR_ITEM_SWIFT_FANG", "SPR_ITEM_PHOENIX", "SPR_ITEM_ECHO",
    "SPR_ITEM_RICOCHET", "SPR_ITEM_THORN", "SPR_ITEM_DRUM", "SPR_ITEM_FLASK")]
# Pack id -> the icon slot_icon gives it (src/game/inventory_slots.c).
EXPECT = {32 + i: t for i, t in enumerate(PACT_ICONS)}      # Glass Fang..Moon Flask
EXPECT.update({43: spr("SPR_ITEM_BLAST_SEED"), 44: spr("SPR_ITEM_RIFT_LENS")})
# Only ids that really take the PICKUP_DROPPED path: no items[] entry.
CONTENT_IDS = {int(i) for i in re.findall(
    r"\.id=(\d+)", (ROOT / "src/generated/items.c").read_text())}
EXPECT = {k: v for k, v in EXPECT.items() if k not in CONTENT_IDS}
assert set(range(32, 39)) <= set(EXPECT), "a pact gained an items[] entry"


def dropped_entities(pb):
    out = []
    for i in range(32):
        e = EN + i * 28
        if (pb.memory[e] == ENT_PICKUP and pb.memory[e + 1] & 1
                and pb.memory[e + 17] == PICKUP_DROPPED):
            out.append(e)
    return out


def drop_only(pb, item_id):
    """Hold A on the Pack's lone item until it leaves; True when dropped."""
    for slot in range(16):
        pb.memory[PL + INV + slot] = 0xFF
    pb.memory[PL + INV] = item_id
    open_pack(pb)
    for _ in range(8):
        pb.button_press("a")
        pb.tick(70)
        pb.button_release("a")
        pb.tick(10)
        if item_id not in inventory(pb):
            break
        tap(pb, "right")
    close_pack(pb)
    pb.tick(20)
    return item_id not in inventory(pb)


def main():
    pb = boot_shop(3)
    try:
        # Stand well clear of the shelf so a drop never lands on a ware.
        ware = next(iter(shop_wares(pb).values()))
        put16(pb, PL + 9, (pb.memory[ware + 3] - 40) & 0xFF)
        pb.tick(8)
        seen = {}
        for item_id, icon in EXPECT.items():
            pb.memory[PL + 1] = pb.memory[PL + 2] = 16   # Glass Fang lowers max HP
            assert drop_only(pb, item_id), f"item {item_id} was not dropped"
            ents = [e for e in dropped_entities(pb) if pb.memory[e + 18] == item_id]
            assert len(ents) == 1, f"item {item_id}: {len(ents)} dropped entities"
            tile = pb.memory[ents[0] + 12]
            seen[item_id] = tile
            assert tile != SPR_COIN, f"item {item_id} still drops as the coin glyph"
            assert tile == icon, f"item {item_id}: tile {tile}, Pack icon {icon}"
            pb.memory[ents[0]] = pb.memory[ents[0] + 1] = 0   # clear the floor
            pb.tick(2)
        print(f"[pack-drop-icon] PASS {len(seen)} dropped relics wear their "
              f"Pack glyph: " + " ".join(f"{k}:{v}" for k, v in seen.items()))
        return 0
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    raise SystemExit(main())
