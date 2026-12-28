#!/usr/bin/env python3
"""Through a rift ahead (#1926).

From the first and the second rift, over a few seeds: two A presses show the
gear page, then the entrance of the dungeon the plan names. On the way the hero
got, for each stage skipped, its boss's relic, ATK, coins and sigil, a heart
container where one is due, the Warden's Waygear not yet owned, and no tool,
relic or Echo a second time; no score. He keeps what he had. The room there is
the one a Riftwild gate would build. Continue brings him back there, with the
rift used; back in the old room there is no dial.

    uv run --with pyboy python scripts/test_warp_travel.py
"""
import os

from quintra_sram import SUSPEND_BANK, sram_bank, sram_battery, suspend_complete
from quintra_topology import STAGE_START
from test_stage_archetypes import PL, RS, dungeon_entry_cell, dungeon_size, mission_graph
from test_warp_rift import OPEN, RIFT, ROOM, SCREEN, VEIL, ZONE, dial_at, enter, page, reference, run, shot, tap
from test_warp_save import resume

REWARDS = (22, 27, 29)          # Power Stone, Swift Fang, Blood Sigil, boss by boss
SEEDS = tuple(int(s, 16) for s in os.environ.get(
    "QUINTRA_RIFT_SEEDS", "1A2B3C4D,00C0FFEE,73CF256D,CAFE1234").split(","))


INV, GEAR = 24, 44              # player.inventory, player.waygear_owned


def state(m):
    return bytes(m[RS + i] for i in range(117)), bytes(m[PL + i] for i in range(53))


def u16(b, i):
    return b[i] | b[i + 1] << 8


def arrive(pb):
    """Leave the gear page and wait for the room; frames of black on the way."""
    m = pb.memory
    pb.button_press("a")
    run(pb, 5)
    pb.button_release("a")
    black = quiet = 0
    for _ in range(2000):
        run(pb, 1)
        black += m[VEIL] != 0
        quiet = quiet + 1 if m[SCREEN] == ROOM and not m[VEIL] and m[RIFT] == 0 and m[RS + 37] == 0xA5 else 0
        if quiet > 90:
            return black
    raise AssertionError("no room on the other side")


def gear(what, bb, target, r0, r1, p0, p1):
    n = target - bb
    old, new = list(p0[INV:INV + 16]), list(p1[INV:INV + 16])
    assert [x for x in old if x != 255] == new[:16 - old.count(255)], f"{what}: lost something: {old} {new}"
    got = [x for x in new if x != 255][16 - old.count(255):]
    boss = [REWARDS[i % 3] for i in range(bb, target)]
    assert got[:n] == boss, f"{what}: the bosses' relics: {got}, not {boss}"
    rest = [x for x in got[n:] if x < 40]
    assert len(set(rest)) == len(rest) and not set(rest) & set(old), f"{what}: a relic twice: {got} on {old}"
    assert len(rest) <= 1 and len(got) - n - len(rest) <= 1, f"{what}: too much: {got}"
    assert p1[5] == min(15, p0[5] + n), f"{what}: ATK {p0[5]} to {p1[5]}"
    assert p1[7] == min(12, p0[7] + boss.count(27)), f"{what}: SPD {p0[7]} to {p1[7]}"
    hearts = 2 * sum(i in (4, 7) for i in range(bb, target))
    assert p1[1] == min(16, p0[1] + hearts), f"{what}: hearts {p0[1]} to {p1[1]}"
    assert u16(p1, 16) == u16(p0, 16) + 8 * n, f"{what}: coins {u16(p0, 16)} to {u16(p1, 16)}"
    assert p1[40:42] == p0[40:42], f"{what}: score for nobody beaten"
    way = (1 << min(3, target)) - 1
    assert p1[GEAR] & 7 == p0[GEAR] & 7 | way, f"{what}: Waygear {p1[GEAR]:02x}"
    tools = bin(p1[GEAR] >> 4).count("1") - bin(p0[GEAR] >> 4).count("1")
    assert p1[GEAR] & p0[GEAR] == p0[GEAR] and 0 <= tools <= 2, f"{what}: tools {p0[GEAR]:02x} {p1[GEAR]:02x}"
    assert u16(r1, 23) == u16(r0, 23) | sum(1 << i for i in range(bb, target)), f"{what}: sigils"
    return tools, len(rest), len(got) - n - len(rest)


def main():
    totals = []
    for seed in SEEDS:
        for bb, way in sorted(reference(seed).items()):
            pb = enter(bb, seed, way[0])
            m = pb.memory
            here = ((m[RIFT] - 1) * 8, m[RIFT + 1] * 8)
            target = m[ZONE + 5]
            run(pb, 40)
            page(pb, "select", held=here)
            assert m[RIFT + 2] & OPEN
            run(pb, 6, held=here)
            r0, p0 = state(m)
            tap(pb, "a", 10)
            pb.button_press("a")
            run(pb, 5)
            pb.button_release("a")
            for _ in range(60):
                run(pb, 1)
            what = f"{seed:08X}, stage {bb + 1} to {target + 1}"
            assert m[RS + 11] == target, f"{what}: at stage {m[RS + 11] + 1}"
            shot(pb, f"gear-{seed:08X}-{bb}")
            black = arrive(pb)
            shot(pb, f"there-{seed:08X}-{bb}")
            r1, p1 = state(m)
            size = dungeon_size(target)
            want = STAGE_START[target] + dungeon_entry_cell(size, seed, target)
            assert r1[1] == want, f"{what}: room {r1[1]}, the entrance is {want}"
            jobs = mission_graph(size, seed, target)["sequence"]
            here = set(r1[39:46])
            assert set(jobs) <= here | {want - STAGE_START[target]}, f"{what}: key rooms {jobs}, the game {here}"
            totals.append(gear(what, bb, target, r0, r1, p0, p1) + (black,))
            assert black < 40, f"{what}: {black} black frames"
            for _ in range(400):
                if suspend_complete(sram_bank(pb, SUSPEND_BANK)):
                    break
                run(pb, 1)
            battery = sram_battery(pb)
            pb.stop(save=False)
            _, _, there = resume(battery, 1)     # the power goes, and Continue
            assert there == (want, target, tuple(seed >> 8 * i & 255 for i in range(4))), f"{what}: Continue: {there}"
            old = battery[5:5 + 117]
            assert old[98] & (8 if bb >= 4 else 4), f"{what}: the rift is not marked as used"
            pb = enter(bb, seed, way[0], used=old[98])
            assert not dial_at(pb.memory), f"{what}: a used rift is still there"
            pb.stop(save=False)
    n = len(totals)
    print(f"[warp-travel] PASS {n} trips: the entrance named, the skipped stages' gear and nothing twice, "
          f"Continue, each rift once; tools/relics/charges {'/'.join(f'{sum(t[i] for t in totals) / n:.1f}' for i in range(3))}, "
          f"at most {max(t[3] for t in totals)} black frames")


if __name__ == "__main__":
    main()
