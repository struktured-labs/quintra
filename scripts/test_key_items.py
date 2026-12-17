#!/usr/bin/env python3
"""Key items take no Pack slot (#302).

The four permanent B tools (Boomerang 45, Hookshot 46, Morningstar 47,
Bomb Bag 48) are owned, not carried: one bit each in the high nibble of
player.waygear_owned, beside the Waygear. The 16 Pack slots are left for
relics and consumable tools.

  * A merchant sells a B tool to a hero whose Pack is completely full, the
    tool works, and no slot changes.
  * A Pack slot never receives a key item id.
  * A suspend saved by an older build, with the tools still in slots, loads
    with the tools owned and those slots free.
"""
import io
import shutil
import tempfile
from pathlib import Path

from pyboy import PyBoy

from test_shop_surge import EN, PL, ROM, boot_shop, buy, inventory, shop_wares

INV, OWNED, ACTIVE = 24, 44, 18
KEY_FIRST = 45
RIFT_BOMB = 40                      # a consumable tool: one slot per copy
WARES = ((36, 18, 45, 30), (42, 19, 46, 35), (48, 20, 47, 30), (54, 21, 48, 30))
NAMES = {45: "Boomerang", 46: "Hookshot", 47: "Morningstar", 48: "Bomb Bag"}
PLAYER_SIZE = 53                    # + Solmar's byte (#1302)


def key_bit(item):
    return 0x10 << (item - KEY_FIRST)


def full_pack_purchases():
    for seed, ware, item, price in WARES:
        pb = boot_shop(seed)
        try:
            for slot in range(16):
                pb.memory[PL + INV + slot] = RIFT_BOMB
            gear = pb.memory[PL + OWNED] & 0x0F
            shelf = shop_wares(pb)[ware]
            assert pb.memory[shelf + 19] == price
            buy(pb, ware)
            coins = pb.memory[PL + 16] | (pb.memory[PL + 17] << 8)
            assert coins == 99 - price, f"{NAMES[item]}: coins {coins}"
            assert pb.memory[PL + OWNED] & key_bit(item), (
                f"{NAMES[item]} bought with a full Pack is not owned")
            assert pb.memory[PL + OWNED] & 0x0F == gear, "Waygear bits changed"
            assert inventory(pb) == (RIFT_BOMB,) * 16, (
                f"{NAMES[item]} changed the Pack: {inventory(pb)}")
        finally:
            pb.stop(save=False)


def old_suspend_migrates():
    """Rewrite a real suspend the way the previous build saved it."""
    with tempfile.TemporaryDirectory(prefix="quintra-keys-") as tmp:
        cart = Path(tmp) / "quintra.gbc"
        shutil.copyfile(ROM, cart)
        noi = Path(tmp) / "quintra.noi"
        shutil.copyfile(ROM.with_suffix(".noi"), noi)
        first = PyBoy(str(cart), window="null", cgb=True)
        for _ in range(240):
            first.tick()
        first.button("start")
        for _ in range(30):
            first.tick()
        first.button("a")
        for _ in range(300):
            first.tick()
        battery = io.BytesIO()
        first.stop(save=True, ram_file=battery)
        image = bytearray(battery.getvalue())
        assert image[0:2] == b"QS", "no suspend record was written"
        rs_len, pl_len = image[3], image[4]
        assert pl_len == PLAYER_SIZE, f"player record is {pl_len} bytes"
        body = slice(5, 5 + rs_len + pl_len)
        assert image[body.stop] == sum(image[body]) & 0xFF, (
            "the suspend checksum is not the byte sum this test assumes")
        player = 5 + rs_len
        # Slots 0..3 hold the four tools, a relic sits behind them, and no
        # key bit is set: exactly what a pre-#302 build wrote.
        for n in range(4):
            image[player + INV + n] = KEY_FIRST + n
        image[player + INV + 4] = 20                    # Iron Heart
        image[player + OWNED] &= 0x0F
        image[player + ACTIVE] = 46                     # Hookshot on B
        image[body.stop] = sum(image[body]) & 0xFF

        second = PyBoy(str(cart), window="null", cgb=True,
                       ram_file=io.BytesIO(bytes(image)))
        try:
            for _ in range(240):
                second.tick()
            second.button("a")                          # CONTINUE
            for _ in range(90):
                second.tick()
            assert second.memory[PL + OWNED] & 0xF0 == 0xF0, (
                f"old suspend's tools are not owned: "
                f"{second.memory[PL + OWNED]:#04x}")
            pack = inventory(second)
            assert pack[:4] == (0xFF,) * 4, f"tool slots were not freed: {pack}"
            assert pack[4] == 20, "the relic behind the tools moved"
            assert not any(KEY_FIRST <= i <= KEY_FIRST + 3 for i in pack)
            assert second.memory[PL + ACTIVE] == 46, "the B selection was lost"
        finally:
            second.stop(save=False)


def main():
    full_pack_purchases()
    old_suspend_migrates()
    print("[key-items] PASS a full Pack still buys all four B tools, no slot "
          "is used, and an old suspend's tools move out of the Pack")


if __name__ == "__main__":
    main()
