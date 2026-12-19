#!/usr/bin/env python3
"""ROM contract (#1523): the post-win descent's Colossus HP ramp.

The descent (bosses_beaten >= 9) used to open every Colossus at its endless
cap (150..255 HP). An average-tier hero with a stage-9 kit survived 10-90 s
of what was a 22-27 minute fight (0 of 90 wins). Now descent Colossus d
(0 = the first, bosses_beaten 9) spawns with its silhouette's first-lap HP
(content descent_boss_hp) plus 1/25 of it (4%) per descent Colossus before
it, never above the endless cap (colossus_spawn_hp in boss_rush.c).

This pins the spawn HP and the latched max (ai_data[6]) of the whole first
lap, the second lap's Harkstone (the ramp), and a late Colossus held at
its endless cap. Campaign HP for stages 1-9 is pinned by
test_boss_identity.py and test_colossus_relief.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import enter_boss  # noqa: E402

DESCENT_STAGE = 9
VOID_LORD_STAGE = 8                    # its arena (room 220) hosts the descent
# content/src/stages.rs, per silhouette (skin = bosses_beaten % 9)
DESCENT_BOSS_HP = (36, 90, 110, 255, 200, 140, 230, 118, 220)
ENDLESS_CAP = (255, 255, 240, 255, 255, 255, 230, 150, 220)
RAMP_DIV = 25


def expected(d):
    skin = (DESCENT_STAGE + d) % 9
    base = DESCENT_BOSS_HP[skin]
    return min(base + base * d // RAMP_DIV, ENDLESS_CAP[skin])


def spawn_hp(d):
    pb, boss = enter_boss(VOID_LORD_STAGE, keep_open=True, beaten=DESCENT_STAGE + d)
    try:
        return pb.memory[boss + 14], pb.memory[boss + 23]
    finally:
        pb.stop(save=False)


def main():
    cases = list(range(9)) + [9, 200]
    got = {}
    for d in cases:
        hp, latched = spawn_hp(d)
        want = expected(d)
        assert hp == want, (f"descent Colossus {d} (bosses_beaten {DESCENT_STAGE + d}) "
                            f"spawned with {hp} HP, want {want}")
        assert latched == want, f"descent Colossus {d} latched max {latched}, want {want}"
        got[d] = hp
    assert got[9] > got[0], "the second lap's Harkstone does not ramp above the first"
    assert got[200] == ENDLESS_CAP[(DESCENT_STAGE + 200) % 9], "the ramp passed the endless cap"
    print("[descent-hp] PASS first lap " + ", ".join(str(got[d]) for d in range(9))
          + f"; second-lap Harkstone {got[9]}; Colossus 200 held at its cap {got[200]}")


if __name__ == "__main__":
    main()
