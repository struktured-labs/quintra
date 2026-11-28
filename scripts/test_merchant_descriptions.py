#!/usr/bin/env python3
"""Every merchant answers A with a catalogue of what the wares do (#295).

The Veil Trader's vault never marked itself as a room with someone to talk
to, so A beside that keeper fired the weapon and the wares stayed a mystery.
This walks each kind of merchant the game has and requires the same thing
of all of them: A opens the merchant's dialogue, and its second page names
an effect and a price for every ware on the shelves.

  * the dungeon shop room,
  * the village market,
  * a Veil Trader vault (stage 4, the pushed-cairn one from the report),
  * a Riftwild cave merchant.
"""
from pyboy import PyBoy

import test_riftwild_dens as dens
from test_dialogue import (
    DIALOG_KIND, DIALOG_PAGE, SCREEN, SCREEN_DIALOG, SCREEN_ROOM,
    clear_hostiles, pickups, tap, tick,
)
from test_merchant_stock import walk_town
from test_secret_merchants import (
    CAVE_BASE, CAVE_FIELDS, CAVE_TX, CAVE_TY, GOLDEN, RS_CAVES, STONE,
    VEIL_KIND, dismiss, mirror_host, reveal_stone,
)
from test_shop_surge import boot_shop
from test_stage_archetypes import PL, RS, generated_room, put16

PICKUP_SHOP, PICKUP_MERCHANT = 4, 8
FACE_S, FACE_E, FACE_N, FACE_W = 0, 1, 2, 3
BLANK = 0
VEIL_STAGE = 3          # "stage 4" in the report; its tell is the cairn


def xy(pb, entity):
    return (pb.memory[entity + 3] | (pb.memory[entity + 4] << 8),
            pb.memory[entity + 7] | (pb.memory[entity + 8] << 8))


def coins(pb):
    return pb.memory[PL + 16] | (pb.memory[PL + 17] << 8)


def row(pb, y, x0, x1):
    return bytes(pb.memory[0, 0x9800 + y * 32 + x] for x in range(x0, x1))


def open_dialogue(pb, label):
    """Stand beside the keeper, clear of the shelves, and press A."""
    keepers = pickups(pb, PICKUP_MERCHANT)
    assert keepers, f"{label}: no merchant in the room"
    kx, ky = xy(pb, keepers[0])
    # Behind, then either side: never the shelf side, where touch buys.
    for dx, dy, facing in ((0, -20, FACE_S), (-20, 0, FACE_E),
                           (20, 0, FACE_W)):
        x, y = kx + dx, ky + dy
        if not (8 <= x <= 136 and 8 <= y <= 112):
            continue
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
        pb.memory[PL + 13] = facing
        pb.memory[PL + 15] = 200
        tick(pb, 4)
        tap(pb, "a")
        if pb.memory[SCREEN] == SCREEN_DIALOG:
            return
        tick(pb, 20)
    raise AssertionError(
        f"{label}: A beside the merchant did not open a dialogue")


def catalogue(pb, label):
    clear_hostiles(pb)
    wares = pickups(pb, PICKUP_SHOP)
    assert wares, f"{label}: no wares on the shelves"
    purse, room = coins(pb), pb.memory[RS + 1]
    open_dialogue(pb, label)
    assert pb.memory[DIALOG_KIND] == PICKUP_MERCHANT, (
        f"{label}: dialogue kind {pb.memory[DIALOG_KIND]}")
    assert pb.memory[DIALOG_PAGE] == 0
    tap(pb, "a")
    assert (pb.memory[SCREEN] == SCREEN_DIALOG
            and pb.memory[DIALOG_PAGE] == 1), (
        f"{label}: A did not turn to the wares page")
    assert any(b != BLANK for b in row(pb, 3, 1, 20)), (
        f"{label}: the wares page has no heading")
    shown = min(len(wares), 5)
    for k in range(shown):
        y = 5 + 2 * k
        assert any(b != BLANK for b in row(pb, y, 1, 14)), (
            f"{label}: ware {k + 1} of {shown} has no description")
        assert any(b != BLANK for b in row(pb, y, 15, 19)), (
            f"{label}: ware {k + 1} of {shown} has no price")
    tap(pb, "b")
    tick(pb, 22)
    assert pb.memory[SCREEN] == SCREEN_ROOM, f"{label}: B did not close it"
    assert pb.memory[RS + 1] == room, f"{label}: the room changed"
    assert coins(pb) == purse, f"{label}: asking cost coins"
    return shown


def dungeon_and_town():
    pb = boot_shop(0)
    try:
        counts = [catalogue(pb, "dungeon shop")]
        pb.memory[RS + 19] = 0
        walk_town(pb, 1, 1)
        counts.append(catalogue(pb, "village market"))
    finally:
        pb.stop(save=False)
    return counts


def veil_vault():
    assert VEIL_KIND[VEIL_STAGE] == STONE
    seed = GOLDEN[1]
    host = mirror_host(seed, VEIL_STAGE)
    pb = generated_room(VEIL_STAGE, seed, local_room=host, keep_running=True)
    try:
        reveal_stone(pb)
        # The mouth opened in the north wall behind the cairn: step past it.
        put16(pb, PL + 9, 52)
        put16(pb, PL + 11, 20)
        pb.button_press("up")
        for _ in range(240):
            pb.tick()
            if pb.memory[RS + 13] == 2:
                break
        pb.button_release("up")
        assert pb.memory[RS + 13] == 2, "the cairn's mouth did not lead in"
        dismiss(pb)
        return catalogue(pb, "Veil Trader vault (stage 4)")
    finally:
        pb.stop(save=False)


def riftwild_cave():
    pb = PyBoy(str(dens.ROM), window="null", cgb=True)
    try:
        dens.enter_riftwild(pb)
        dens.teleport_field(pb, 2)      # any field caches the cave list
        field = pb.memory[CAVE_FIELDS]
        # Mark cave 0's mouth as already opened, then arrive in its field:
        # the field stamps an open mouth, and stepping on it enters the cave.
        caves = RS + RS_CAVES
        pb.memory[caves] |= 1 << 3
        dens.teleport_field(pb, field)
        dens.calm(pb)
        assert dens.wide_tile(pb, CAVE_TX, CAVE_TY) == dens.PORTAL, (
            "an opened cave mouth was not stamped")
        dens.feet_on(pb, CAVE_TX, CAVE_TY)
        dens.tick(pb, 150)
        assert dens.ws(pb) == CAVE_BASE, f"not in the cave: {dens.ws(pb)}"
        dismiss(pb)
        return catalogue(pb, "Riftwild cave merchant")
    finally:
        pb.stop(save=False)


def main():
    shop, market = dungeon_and_town()
    vault = veil_vault()
    cave = riftwild_cave()
    print(f"[merchant-descriptions] PASS A opens the wares page for every "
          f"merchant: dungeon shop ({shop} wares), village market "
          f"({market}), Veil Trader vault ({vault}), Riftwild cave ({cave})")


if __name__ == "__main__":
    main()
