#!/usr/bin/env python3
"""ROM contract (#1545): the post-win descent's Colossus hit share.

The descent (bosses_beaten >= 9) hits at its full damage tier, and once
#1523 made its first lap winnable, an average-tier hero lived 10-90 s in
it. fight_colossus_soak (fight_relief.c) now keeps descent_hit_pct of each
raw descent hit, one slot per silhouette (bosses_beaten % 9), with the
remainder carried like the campaign share.

This measures the share of one hostile shot at each first-lap descent
Colossus and at lap 2's Harkstone, for every hero, and on Easy and in
Boss Rush. The per-hero and Easy cuts and the Rush exemption of stages
1-9 are not applied there, so each reads the plain share, and Rush the full
hit. Stages 1-9 stay pinned by test_colossus_relief.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import PL, enter_boss  # noqa: E402
from test_colossus_relief import (EASY, RS_BOSSES, RS_DIFFICULTY, RUN_STATE,  # noqa: E402
                                  RUSH_LIVE, RUSH_STATE, measure)

DESCENT_STAGE = 9
VOID_LORD_STAGE = 8                    # its arena (room 220) hosts the descent
# content/src/stages.rs descent_hit_pct, per silhouette (bosses_beaten % 9)
DESCENT_HIT_PCT = (30, 30, 30, 8, 6, 8, 20, 18, 20)


def share(pb):
    raw, lost, carry = measure(pb)
    assert raw > 0, "the control shot did no damage"
    return raw, (100 * lost + carry) / raw


def main():
    bad = []
    for d in list(range(9)) + [9]:
        beaten = DESCENT_STAGE + d
        want = DESCENT_HIT_PCT[beaten % 9]
        pb, _ = enter_boss(VOID_LORD_STAGE, keep_open=True, beaten=beaten)
        try:
            mem = pb.memory
            assert mem[RUN_STATE + RS_BOSSES] == beaten, "run_state layout moved"
            home = mem[PL]
            for cls in range(5):
                mem[PL] = cls
                raw, pct = share(pb)
                ok = pct == want
                print(f"[descent-hit] Colossus {d} class {cls} raw {raw}: {pct:g}% "
                      f"(want {want}%) {'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"Colossus {d} class {cls} {pct:g}% != {want}%")
            mem[PL] = home
            if d in (0, 4, 8):
                diff = mem[RUN_STATE + RS_DIFFICULTY]
                mem[RUN_STATE + RS_DIFFICULTY] = EASY
                raw, pct = share(pb)
                mem[RUN_STATE + RS_DIFFICULTY] = diff
                ok = pct == want
                print(f"[descent-hit] Colossus {d} Easy raw {raw}: {pct:g}% "
                      f"(want {want}%) {'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"Colossus {d} Easy {pct:g}% != {want}%")
                mem[RUSH_STATE] = RUSH_LIVE
                raw, pct = share(pb)
                mem[RUSH_STATE] = 0
                ok = pct == 100
                print(f"[descent-hit] Colossus {d} Rush raw {raw}: {pct:g}% "
                      f"(want 100%) {'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"Colossus {d} Rush {pct:g}% != 100%")
        finally:
            pb.stop(save=False)
    if bad:
        print(f"[descent-hit] FAIL {bad}")
        return 1
    print("[descent-hit] PASS descent hit share, first lap and lap 2's Harkstone, "
          "every hero, Easy alike, Boss Rush exempt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
