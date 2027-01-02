#!/usr/bin/env python3
"""A roulette showing the Hero Clones face draws one 8x8 tile (#2080).

Carmelo, beta261: as he took a roulette capsule, a garbled copy of his hero
showed where it stood. The clones face is tile 228 (SPR_HERO_CLONES_ICON, the
hero's mini), and the pickup draw counted 208..231 as 16x16 actors, so it drew
228..231: the mini and three tiles nobody loads.

On the live ROM, for every hero: a roulette held on the clones face draws
tile 228 once and no cell shows 229..231; the hero then takes it, the clones
come out, and through the collect no cell shows 229..231 either.

  uv run --with pyboy python scripts/test_clones_face_one_tile.py
"""
from test_will_max import PLAYER, addr, boot, clear_arena, put16

EN = addr("_entities")
TEST_CMD = addr("_powerup_test_cmd")
WORLD_LIVE = addr("_powerup_world_live")
POWERUP_ID = addr("_powerup_id")
CLONES_N = addr("_hero_clones_n")
OAM = 0xFE00
ENT_PICKUP, PICKUP_ROULETTE, POWERUP_CLONES = 3, 28, 9
ICON = 228
SPARE = {229, 230, 231}
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


def check(label, ok, detail=""):
    assert ok, f"{label}: {detail}"
    print(f"[clones-face] ok   {label}{' ' + str(detail) if detail else ''}")


def cells(pb):
    """(tile, prop) of every OAM cell on the screen."""
    out = []
    for i in range(40):
        y, x, t, a = (pb.memory[OAM + i * 4 + k] for k in range(4))
        if 0 < y < 160 and 0 < x < 168:
            out.append((t, a))
    return out


def roulette(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == ENT_PICKUP and pb.memory[e + 1] & 1 \
                and pb.memory[e + 17] == PICKUP_ROULETTE:
            return e
    return None


def hold_clones(pb, e):
    # Face and latch on the clones (ai_data[1], [2]), tile and colours as
    # powerup_roulette_apply_face sets them, and the face timer at its start.
    pb.memory[e + 18] = pb.memory[e + 19] = POWERUP_CLONES
    pb.memory[e + 12] = ICON
    pb.memory[e + 13] = 1
    pb.memory[e + 15] = 0


def hero(cid):
    name = NAMES[cid]
    pb = boot(cid)
    try:
        clear_arena(pb)
        # The hook runs from status_tick, which sleeps unless something is live.
        pb.memory[WORLD_LIVE] = 1
        pb.memory[TEST_CMD] = 1             # a roulette 40 px right of the hero
        for _ in range(8):
            pb.tick()
        e = roulette(pb)
        check(f"{name}: a roulette is out", e is not None)
        icons = spare = 0
        for _ in range(30):
            hold_clones(pb, e)
            pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
            pb.tick()
            seen = cells(pb)
            icons = max(icons, sum(t == ICON for t, _ in seen))
            spare += sum(t in SPARE for t, _ in seen)
        check(f"{name}: the clones face is one tile", icons == 1, f"{icons} cells of {ICON}")
        check(f"{name}: no cell shows 229..231 beside it", not spare, f"{spare} cells")
        # Take it: the hero stands on the capsule until the award.
        x = pb.memory[e + 3] | pb.memory[e + 4] << 8
        y = pb.memory[e + 7] | pb.memory[e + 8] << 8
        spare = 0
        for _ in range(90):
            if not pb.memory[POWERUP_ID]:
                hold_clones(pb, e)
                put16(pb, PLAYER + 9, x - 4)
                put16(pb, PLAYER + 11, y - 8)
            pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
            pb.tick()
            spare += sum(t in SPARE for t, _ in cells(pb))
        check(f"{name}: the clones came out", pb.memory[POWERUP_ID] == POWERUP_CLONES
              and pb.memory[CLONES_N] >= 3,
              f"power-up {pb.memory[POWERUP_ID]}, clones {pb.memory[CLONES_N]}")
        check(f"{name}: no cell shows 229..231 through the collect", not spare, f"{spare} cells")
    finally:
        pb.stop(save=False)


def main():
    for cid in range(5):
        hero(cid)
    print("[clones-face] PASS the clones face is one tile, every hero")


if __name__ == "__main__":
    main()
