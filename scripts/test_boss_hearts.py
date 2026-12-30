#!/usr/bin/env python3
"""A boss fight drops at most its heart budget (#2011).

Carmelo: bosses dropped too many hearts. Every half-heart that drops in a
live boss fight (a minion's roll, an elite's recovery, a Kilnback, a broken
idol, a phase gift) comes out of one budget a fight: BOSS_HEARTS_NORMAL, or
BOSS_HEARTS_EASY on Easy (boss_hearts.h). A stacked Kilnback heal counts as
a heart. The budget refills on every room entry (the next arena in a rush, a
CONTINUE retry, Hexa Dragmar's sanctum). The Colossus spoils are not in it: the two spoil hearts
still drop after a spent budget.

The Kiln King is the probe: his pack and transform pay 5 + 2 heals, more
than either budget, so the cap is what the floor shows.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_cinder_phase_heal import HP, heart_pickups
from test_hexa_dragmar import (
    boot_room, enter_sanctum, offer_victory, skip_to_results,
)
from test_colossal_cinder import (
    CINDER_ALIVE, CINDER_PHASE, KILN_DEAD, KILN_DOOR, KILN_MODE, KILN_ON,
    KILN_T, KILN_TX, KILN_TY, clear_hostiles, keep_alive, place_player_shot,
)

HEADER = (Path(__file__).resolve().parent.parent
          / "src/game/boss_hearts.h").read_text()
NORMAL = int(re.search(r"#define BOSS_HEARTS_NORMAL (\d+)", HEADER).group(1))
EASY = int(re.search(r"#define BOSS_HEARTS_EASY (\d+)", HEADER).group(1))
USED = addr("_boss_hearts_used")
STACK = 17 + 2                   # ai_data[2]: extra heals stacked on a heart
KILNBACKS = 5
MAX_HP = 23
PACK_HEALS = KILNBACKS + 2       # main's Kiln King: five kills + the pair


def park(pb):
    # Bottom-left, away from every drop, so nothing is picked up or pulled.
    put16(pb, PL + 9, 8)
    put16(pb, PL + 11, 112)
    pb.memory[PL + 1] = pb.memory[PL + 2] = 255
    pb.memory[PL + 15] = 255


def hero_shots(pb):
    return sum(1 for i in range(32)
               if pb.memory[EN + i * 28] == 1
               and pb.memory[EN + i * 28 + 1] & 0x11 == 0x11)


def heals(pb):
    return sum(1 + pb.memory[ep + STACK] for ep in heart_pickups(pb))


def clear_pack(pb, boss):
    """Kill the five Kilnbacks one at a time, then let the transform play."""
    max_hp = pb.memory[boss + MAX_HP]
    step = (max_hp >> 2) // KILNBACKS
    for kill in range(1, KILNBACKS + 1):
        park(pb)
        clear_hostiles(pb)
        pb.memory[boss + HP] = max_hp - step * kill
        for _ in range(80):
            park(pb)
            keep_alive(pb, 1)
            if (pb.memory[CINDER_ALIVE] == KILNBACKS - kill
                    or pb.memory[CINDER_PHASE] == 1):
                break
    assert pb.memory[CINDER_PHASE] == 1, "the pack did not begin its transform"
    for _ in range(90):           # the pair follows the 40-frame phase beat
        park(pb)
        clear_hostiles(pb)
        keep_alive(pb, 1)


def fight(easy):
    budget = EASY if easy else NORMAL
    pb, boss = enter_boss(2, keep_open=True, authored_hp=240, easy=easy)
    mode = "Easy" if easy else "Normal"
    assert pb.memory[USED] == 0, (
        f"{mode}: {pb.memory[USED]} hearts counted on entry, expected 0")
    park(pb)
    clear_hostiles(pb)
    keep_alive(pb, 2)
    assert not heart_pickups(pb), f"{mode}: hearts on the floor before a kill"
    clear_pack(pb, boss)
    got = heals(pb)
    want = min(budget, PACK_HEALS)
    assert got == want, f"{mode}: {got} heals dropped, budget {budget} allows {want}"
    assert pb.memory[USED] == want, (
        f"{mode}: {pb.memory[USED]} hearts counted, {want} on the floor")
    return pb, boss, got


def spoils_after_spent_budget(pb, boss, before):
    """The kill's two spoil hearts drop although the budget is spent. The
    kill is test_colossal_cinder's: the fused kiln at 1 HP, a door hit."""
    for _ in range(120):
        if pb.memory[CINDER_PHASE] == 2:
            break
        park(pb)
        keep_alive(pb, 1)
    assert pb.memory[CINDER_PHASE] == 2, "the pack did not fuse"
    keep_alive(pb, 2)
    clear_hostiles(pb)
    pb.memory[boss + HP] = 1
    pb.memory[KILN_MODE], pb.memory[KILN_T] = 2, 0    # a backdraft: door open
    for _ in range(600):
        park(pb)
        if pb.memory[KILN_ON] and pb.memory[KILN_MODE] != 2:
            pb.memory[KILN_MODE], pb.memory[KILN_T] = 2, 0
        # One shot in flight at a time: a shot every frame fills the entity
        # table, and then the spoils have no slot to land in.
        if (pb.memory[KILN_ON] and pb.memory[KILN_DOOR]
                and not hero_shots(pb)):
            bx, by = pb.memory[KILN_TX] * 8, pb.memory[KILN_TY] * 8
            place_player_shot(pb, bx + 31, by + 35)
        keep_alive(pb, 1)
        if pb.memory[KILN_DEAD]:
            break
    assert pb.memory[KILN_DEAD] == 1, "the Kiln King never fell"
    for _ in range(30):
        park(pb)
        keep_alive(pb, 1)
    after = heals(pb)
    assert after == before + 2, (
        f"spoils: {after - before} hearts dropped at the kill, expected 2; "
        f"floor {[(ep, pb.memory[ep + 3], pb.memory[ep + 7], pb.memory[ep + STACK]) for ep in heart_pickups(pb)]} "
        f"counted {pb.memory[USED]}")


def sanctum_refills():
    """Hexa Dragmar's sanctum (post-win, Boss Rush's tenth fight) is entered
    on room_enter's early path, which skips hexa_boss_clear: it refills too."""
    pb = boot_room()
    offer_victory(pb, reaper=True, companion=True)
    skip_to_results(pb)
    pb.memory[USED] = 2               # what the last fight left
    enter_sanctum(pb)
    got = pb.memory[USED]
    pb.stop(save=False)
    assert got == 0, f"sanctum: {got} hearts already counted on entry"


def main():
    pb, boss, normal = fight(easy=False)
    spoils_after_spent_budget(pb, boss, normal)
    pb.stop(save=False)
    pb, _, easy = fight(easy=True)
    pb.stop(save=False)
    sanctum_refills()
    print(f"[boss-hearts] PASS Kiln King drops {normal} heals on Normal "
          f"(budget {NORMAL}) and {easy} on Easy (budget {EASY}) of main's "
          f"{PACK_HEALS}; the spoils' two hearts still drop; Hexa's sanctum "
          f"starts a fresh count")


if __name__ == "__main__":
    main()
