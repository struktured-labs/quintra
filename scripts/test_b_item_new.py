#!/usr/bin/env python3
"""Live-ROM: a new B item tells you how to equip it (#71).

  * Picking up a floor Boomerang names it (BOOMER) and then says START.
    The pickup does not equip it.
  * The next START opens the Pack straight on B ITEMS, whose line 2 reads
    NEW BOOMERANG. The d-pad equips it there.
  * After that page has been shown once, START opens the main Pack page
    again.
  * The Gear page focus shares that save byte: its low nibble survives the
    NEW bits.
"""

from test_b_item_picker import (
    ACTIVE, CLASS_POWER, ITEM_BOOMERANG, PLAYER, SCREEN, SCREEN_INVENTORY,
    SCREEN_ROOM, decode_row, press,
)
from test_performance import boot_room
from test_pickup_notices import (
    PICKUP_ITEM, clear_entities, prep, record, spawn_on_player, text,
    wait_quiet,
)

BOOMERANG_IDX = 27        # items[] index of the Boomerang (id 45)
OWNED, NEW_BITS = PLAYER + 44, PLAYER + 45
BOOM_BIT = 0x10


def open_pack(pb):
    press(pb, "start", held=8, released=16)
    pb.tick(16)
    assert pb.memory[SCREEN] == SCREEN_INVENTORY, (
        f"START did not open the Pack ({pb.memory[SCREEN]})")
    return decode_row(pb, 0, 1, 18).strip()


def resume(pb):
    press(pb, "b")
    pb.tick(30)
    assert pb.memory[SCREEN] == SCREEN_ROOM, (
        f"B did not resume the room ({pb.memory[SCREEN]})")


def main():
    pb = boot_room()
    try:
        m = pb.memory
        assert not m[OWNED] & 0xF0, "fresh run already owns a B item"
        # Gear page focus 1 (Raft) in the low nibble must survive.
        m[NEW_BITS] = 0x01
        head = open_pack(pb)
        assert "QUINTRA" in head, f"no B item: START opened {head!r}"
        resume(pb)

        # 1. Floor Boomerang: named, then START. Not auto-equipped.
        prep(pb)
        spawn_on_player(pb, PICKUP_ITEM, BOOMERANG_IDX)
        seen = record(pb, 1500)
        clear_entities(pb)
        wait_quiet(pb)
        assert m[OWNED] & BOOM_BIT, "Boomerang not owned after pickup"
        assert seen[:2] == [text("BOOMER"), text("START")], seen
        assert m[ACTIVE] == CLASS_POWER, "pickup auto-equipped the Boomerang"
        assert m[NEW_BITS] & BOOM_BIT and m[NEW_BITS] & 0x0F == 0x01, (
            f"NEW bit / gear focus byte {m[NEW_BITS]:#04x}")

        # 2. START opens B ITEMS with the arrival named; RIGHT equips it.
        head = open_pack(pb)
        assert "B ITEMS" in head, f"START opened {head!r}, not B ITEMS"
        line = decode_row(pb, 2, 1, 18)
        assert "NEW BOOMERANG" in line, line
        assert m[NEW_BITS] == 0x01, f"NEW bit not cleared ({m[NEW_BITS]:#04x})"
        press(pb, "right")
        pb.tick(8)
        assert m[ACTIVE] == ITEM_BOOMERANG, m[ACTIVE]
        resume(pb)

        # 3. Seen: START is the main Pack page again.
        head = open_pack(pb)
        assert "QUINTRA" in head, f"START still opens {head!r}"
        resume(pb)
    finally:
        pb.stop(save=False)

    print("[b-item-new] PASS floor Boomerang says BOOMER then START; START "
          "opens B ITEMS on NEW BOOMERANG once; no auto-equip")


if __name__ == "__main__":
    main()
