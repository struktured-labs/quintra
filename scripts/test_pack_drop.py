#!/usr/bin/env python3
"""Drop a Pack item to free a slot, even beside a merchant (#300).

A full Pack used to be a hard lockout: nothing could be picked up or bought
and nothing could be put down. On the Pack's first page LEFT/RIGHT now steps
through the relics as well as the tools, the page shows slots in use, and
holding A drops the selected item in front of the hero.

  * Full Pack at a merchant: the Echo Prism is refused and nothing is
    charged. Drop the Iron Heart from the Pack, and the same purchase works.
  * The dropped relic takes its bonus with it and gives it back when it is
    picked up again; it lands in front of the hero, not under them.
  * A tap of A still uses a tool.
"""
from test_shop_surge import (
    EN, PL, addr, boot_shop, inventory, near, put16, shop_wares, touch_ware,
)

SCREEN = addr("_loop_current_screen")
SELECTED = addr("_selected_tool")
SCREEN_ROOM, SCREEN_PACK = 5, 9
INV, HP_MAX, HP = 24, 1, 2
RIFT_BOMB, IRON_HEART, ECHO_PRISM = 40, 20, 34
PICKUP_ITEM = 3
WARE_ECHO = 12
BLANK = 0


def tap(pb, key, hold=4, after=10):
    pb.button_press(key)
    pb.tick(hold)
    pb.button_release(key)
    pb.tick(after)


def coins(pb):
    return pb.memory[PL + 16] | (pb.memory[PL + 17] << 8)


def row(pb, y, x0, x1):
    return bytes(pb.memory[0, 0x9800 + y * 32 + x] for x in range(x0, x1))


def open_pack(pb):
    tap(pb, "start", after=30)
    assert pb.memory[SCREEN] == SCREEN_PACK, "START did not open the Pack"


def close_pack(pb):
    tap(pb, "b", after=40)
    assert pb.memory[SCREEN] == SCREEN_ROOM, "B did not close the Pack"


def dropped(pb):
    """Floor pickups that are a dropped item (persistent PICKUP_ITEM)."""
    return [EN + i * 28 for i in range(32)
            if pb.memory[EN + i * 28] == 3 and pb.memory[EN + i * 28 + 1] & 1
            and pb.memory[EN + i * 28 + 17] == PICKUP_ITEM]


def main():
    pb = boot_shop(3)
    try:
        ware = shop_wares(pb)[WARE_ECHO]
        price = pb.memory[ware + 19]
        for slot in range(15):
            pb.memory[PL + INV + slot] = RIFT_BOMB
        pb.memory[PL + INV + 15] = IRON_HEART
        pb.memory[PL + HP_MAX] = 16
        pb.memory[PL + HP] = 16

        # 1. Full Pack: the sale is refused and nothing is charged.
        touch_ware(pb, ware)
        assert pb.memory[ware] == 3, "a full Pack still bought the Echo Prism"
        assert coins(pb) == 99, "the refused sale charged coins"
        near(pb, ware)

        # 2. The Pack shows 16/16 and steps from the tools to the relic.
        # Stand well to the side of the shelf: the drop lands one tile in
        # front of the hero and must not sit on the ware.
        put16(pb, PL + 9, (pb.memory[ware + 3] - 40) & 0xFF)
        pb.tick(8)
        open_pack(pb)
        full = row(pb, 13, 9, 19)
        assert any(b != BLANK for b in full), "the Pack shows no slot count"
        for _ in range(4):
            tap(pb, "right")
        assert pb.memory[SELECTED] == 4, f"selector at {pb.memory[SELECTED]}"
        gear = row(pb, 15, 3, 19)
        assert any(b != BLANK for b in gear[5:]), "the relic has no name on the row"

        # 3. Hold A: the Iron Heart leaves the Pack and its +2 max HP with it.
        pb.button_press("a")
        pb.tick(30)
        assert IRON_HEART in inventory(pb), "a short hold already dropped it"
        pb.tick(30)
        pb.button_release("a")
        pb.tick(10)
        assert IRON_HEART not in inventory(pb), "holding A did not drop the relic"
        assert inventory(pb).count(0xFF) == 1
        assert pb.memory[PL + HP_MAX] == 14, f"max HP {pb.memory[PL + HP_MAX]}"
        assert pb.memory[PL + HP] <= 14
        assert row(pb, 13, 9, 19) != full, "the slot count did not change"
        assert pb.memory[SCREEN] == SCREEN_PACK, "the drop closed the Pack"
        close_pack(pb)

        # 4. It lies on the floor in front of the hero, not under them.
        pb.tick(20)
        floor = dropped(pb)
        assert len(floor) == 1, f"dropped relic on the floor: {len(floor)}"
        heart = floor[0]
        pb.tick(300)
        assert pb.memory[heart] == 3 and pb.memory[heart + 1] & 1, (
            "the dropped relic expired")
        hx, hy = pb.memory[heart + 3], pb.memory[heart + 7]

        # 5. The slot it freed lets the same purchase through.
        touch_ware(pb, ware)
        # (The ware's entity slot can be reused at once, so ask the Pack.)
        assert ECHO_PRISM in inventory(pb), "the sale still fails after a drop"
        assert coins(pb) == 99 - price, f"coins {coins(pb)}"

        # 6. Picking the relic back up (with a slot free) restores its bonus.
        pb.memory[PL + INV + 0] = 0xFF
        put16(pb, PL + 9, (hx - 4) & 0xFF)
        put16(pb, PL + 11, (hy - 4) & 0xFF)
        for _ in range(30):
            pb.tick()
            if IRON_HEART in inventory(pb):
                break
        assert IRON_HEART in inventory(pb), (
            f"the dropped relic could not be re-taken: alive "
            f"{pb.memory[heart]},{pb.memory[heart + 1]:#x} at "
            f"{pb.memory[heart + 3]},{pb.memory[heart + 7]} guard "
            f"{pb.memory[heart + 23]:#x} hero "
            f"{pb.memory[PL + 9]},{pb.memory[PL + 11]} hp "
            f"{pb.memory[PL + HP]}/{pb.memory[PL + HP_MAX]}")
        # pickup.c stores the relic in the Pack, then applies its stats a few
        # instructions later. PyBoy's tick() can return between the two
        # (it stops at VBlank, mid-code), so give the bonus a frame or so.
        for _ in range(4):
            if pb.memory[PL + HP_MAX] == 16:
                break
            pb.tick()
        assert pb.memory[PL + HP_MAX] == 16, f"max HP {pb.memory[PL + HP_MAX]}"

        # 7. A tap still uses a tool: one Rift Bomb is spent and play resumes.
        bombs = inventory(pb).count(RIFT_BOMB)
        open_pack(pb)
        while pb.memory[SELECTED] != 0:
            tap(pb, "left")
        tap(pb, "a", after=40)
        assert inventory(pb).count(RIFT_BOMB) == bombs - 1, "a tap did not use the tool"
        assert pb.memory[SCREEN] == SCREEN_ROOM, "using a tool did not resume play"
    finally:
        pb.stop(save=False)
    print("[pack-drop] PASS full Pack at a merchant: refused, drop a relic by "
          "holding A, buy succeeds; the relic's bonus leaves and returns; a "
          "tap still uses a tool")


if __name__ == "__main__":
    main()
