#!/usr/bin/env python3
"""Live-ROM contract (#1276): heart containers come from secrets.

docs/balance/heart-sources.md is the table. This test fails if a non-secret
source grants max HP again, or the regional vault stops paying one:

  * A Colossus kill leaves its class relic and no heart container, for every
    hero (no class pool holds the Iron Heart either).
  * A director boon pair never offers the Iron Heart, across the whole pool.
  * The Riftwild regional vault pays a heart container that waits until it
    is taken (leaving first does not lose it), adds 2 max HP when taken, and
    is gone for the region after that.

The market shelf and the Blood Sigil are covered by test_town.py (Phoenix
Thread on the old Iron Heart shelf; the Sigil adds ATK only), and the
stat-relic roll's zero Iron Heart weight outside a Boss Rush by
test_stat_drop_curve.py, the exact oracle for pickup_map_stat_relic.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_boss_rewards import setup_projectile  # noqa: E402
import test_riftwild_dens as rw  # noqa: E402

ENTITY_SIZE = 28
ENT_PICKUP, PICKUP_ITEM, PICKUP_BOON_CHOICE = 3, 3, 20
IRON_HEART = 10           # items[] index
HP_CAP = 16
VAULT_SCREEN = 30         # the ZELDA_CELL_VAULT field (zelda_overworld.c)
VAULT_STAIRS = 5          # the cave entrance whose stairs lead there
RS = addr("_run_state")
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


def tick(pb, n=1):
    for _ in range(n):
        pb.tick()


def pickups(pb, kind):
    out = []
    for i in range(32):
        a = EN + i * ENTITY_SIZE
        if (pb.memory[a] == ENT_PICKUP and pb.memory[a + 1] & 1
                and pb.memory[a + 17] == kind):
            out.append(a)
    return out


def kill_colossus(class_id):
    pb, boss = enter_boss(0, keep_open=True)
    pb.memory[PL] = class_id
    pb.memory[boss + 14] = 1
    shot = next(EN + k * ENTITY_SIZE for k in range(32)
                if EN + k * ENTITY_SIZE != boss)
    setup_projectile(pb, shot, pb.memory[boss + 3], pb.memory[boss + 7],
                     player_owned=True)
    pb.memory[PL + 9] = 144
    pb.memory[PL + 11] = 112
    tick(pb, 20)
    return pb


def check_colossus():
    got = {}
    for cls, name in enumerate(NAMES):
        pb = kill_colossus(cls)
        try:
            items = [pb.memory[a + 18] for a in pickups(pb, PICKUP_ITEM)]
            assert len(items) == 1, f"{name}: Colossus left items {items}"
            assert IRON_HEART not in items, (
                f"{name}: a Colossus left a heart container {items}")
            got[name] = items[0]
        finally:
            pb.stop(save=False)
    return got


def check_boons():
    """Kill an elite in an ordinary director room (test_dungeon_director's
    elite contract) and read the boon pair it releases. The roll is
    room_counter + run_seed + class_id, so four heroes cover the whole pool."""
    import test_dungeon_director as dd
    offered = set()
    for cls in range(4):
        pair = []

        def probe(pb, _tiles, cls=cls, pair=pair):
            assert pb.memory[dd.KIND] == 3 and pb.memory[dd.SEALED] == 1
            pb.memory[PL] = cls
            dd.erase(pb, [EN + pb.memory[dd.TARGET] * ENTITY_SIZE])
            for _ in range(60):
                dd.tick_safe(pb, 1)
                if pb.memory[dd.SEALED] == 0:
                    break
            pair.extend(pb.memory[a + 18] for a in pickups(pb, PICKUP_BOON_CHOICE))

        dd.generated_room(0, dd.seed_for(5), local_room=dd.DIRECTOR_ROOM,
                          probe=probe)
        assert len(pair) == 2, f"{NAMES[cls]}: elite boon pair {pair}"
        offered.update(pair)
    assert IRON_HEART not in offered, f"a boon offered the Iron Heart: {offered}"
    assert offered == {13, 14, 15, 16}, f"boon pool drifted: {sorted(offered)}"
    return offered


def take_vault_stairs(pb):
    """Step on cell 5's staircase: riftwild_take_portal sends the hero down
    to its vault (zelda_overworld.c: cave entrance 5, stairs=30), as a real
    player's walk would. The portal tile is planted under the feet, the
    dev shortcut test_riftwild_dens.teleport_field uses."""
    pb.memory[RS + rw.RS_WSCREEN] = VAULT_STAIRS
    for _ in range(60):
        rw.at(pb, 72, 60)
        pb.memory[rw.TM + 9 * 20 + 10] = rw.PORTAL
        pb.tick()
        if rw.ws(pb) == VAULT_SCREEN:
            break
    tick(pb, 150)
    assert rw.ws(pb) == VAULT_SCREEN, (
        f"the cell {VAULT_STAIRS} stairs did not reach the vault ({rw.ws(pb)})")


def leave_vault(pb):
    """Step on the vault's own stairs: they return to cell 5."""
    for _ in range(60):
        rw.at(pb, 72, 60)
        pb.memory[rw.TM + 9 * 20 + 10] = rw.PORTAL
        pb.tick()
        if rw.ws(pb) == VAULT_STAIRS:
            break
    tick(pb, 150)
    assert rw.ws(pb) == VAULT_STAIRS, f"the vault stairs led to {rw.ws(pb)}"


def vault_hearts(pb):
    return [a for a in pickups(pb, PICKUP_ITEM) if pb.memory[a + 18] == IRON_HEART]


def check_vault():
    pb = rw.PyBoy(str(rw.ROM), window="null", cgb=True)
    try:
        rw.enter_riftwild(pb)
        rw.calm(pb)
        take_vault_stairs(pb)
        items = [pb.memory[a + 18] for a in pickups(pb, PICKUP_ITEM)]
        assert len(vault_hearts(pb)) == 1, (
            f"the regional vault paid no heart container: items {items}")
        # Leaving without it keeps the heart for the region (the review of
        # #1288: the used bit was set when the room was built).
        leave_vault(pb)
        take_vault_stairs(pb)
        assert len(vault_hearts(pb)) == 1, (
            "leaving the vault lost the region's heart container")
        a = vault_hearts(pb)[0]
        x, y = pb.memory[a + 3], pb.memory[a + 7]
        pb.memory[PL + 1] = 8
        pb.memory[PL + 2] = 5
        for _ in range(40):
            rw.at(pb, max(0, x - 4), max(0, y - 6))
            pb.tick()
            if not pb.memory[a + 1] & 1:
                break
        tick(pb, 4)
        assert not pb.memory[a + 1] & 1, "the hero could not take the vault heart"
        got = (pb.memory[PL + 1], pb.memory[PL + 2])
        assert got == (10, 7), f"the vault heart gave {got}, expected (10, 7)"
        # Taken once, it is gone for the region.
        rw.at(pb, 20, 20)
        leave_vault(pb)
        take_vault_stairs(pb)
        assert not vault_hearts(pb), "the vault paid its heart twice"
        return items
    finally:
        pb.stop(save=False)


def main():
    relics = check_colossus()
    boons = check_boons()
    vault = check_vault()
    print(f"[heart-sources] PASS Colossus relics {relics} (no heart); boons "
          f"{sorted(boons)} only; regional vault {vault} pays the heart (8->10)")


if __name__ == "__main__":
    main()
