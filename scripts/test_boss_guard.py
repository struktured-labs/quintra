#!/usr/bin/env python3
"""#323: stage Colossi no longer fold from a few hits.

Live ROM. Each case holds the Colossus still and has the hero stand under
its core firing every 6 frames (scripts/measure_boss_hits.py). Checks:

  * no single accepted hit removes more than the per-hit cap (4 on Crystal
    and Verdant, 3 from Ember on), and no frame more than two capped hits
    (four for a full-Will MAX volley, which keeps its own limiter);
  * the guard credit holds sustained damage near 8.6 HP/s, so burst kits
    (Corvin, Vespine) at max ATK, and every class's full-Will MAX spammed
    each press, need at least 15 s of free damage on the 150-HP Blood Hydra;
  * a steady hitter under the guard rate (Wolfkin at stage ATK) keeps its
    pre-guard pace on the Hydra (about 24 s; about 26 s on the huge
    Hydra's heads since #1306).
"""
from measure_boss_hits import measure

HYDRA = 7
FLOOR_FRAMES = 15 * 60


def check(stage, cls, atk, will, cap, floor=FLOOR_FRAMES, ceiling=None,
          phases=(0,)):
    # A steady hitter's time swings ~3 s with the frame its first press
    # lands on (main fe641615: 20.6-23.7 s for Wolfkin on the Hydra over 12
    # start phases), so a floor near that spread judges the median of a few
    # phases; every phase still meets the per-hit cap.
    runs = []
    for phase in phases:
        r = measure(stage, cls, atk, will=will, phase=phase)
        assert r['max_drop'] <= (4 if will else 2) * cap, ('too many capped hits in a frame', r)
        runs.append(r)
    runs.sort(key=lambda r: r['frames'])
    r = runs[len(runs) // 2]
    # Ordinary fire: two capped hits a frame at most (guard credit). A MAX
    # volley skips the guard but its limiter allows four hits per giant.
    print(f"[boss-guard] stage {stage + 1} class {cls} atk {r['atk']} will={will}: "
          f"{r['hits']} hits, {r['frames'] / 60:.1f}s (median of {len(runs)}), max drop {r['max_drop']}", flush=True)
    assert r['killed'], ('boss did not die in the window', r)
    assert r['max_drop'] <= (4 if will else 2) * cap, ('too many capped hits in a frame', r)
    assert r['frames'] >= floor, ('Colossus folded too fast', r)
    if ceiling:
        assert r['frames'] <= ceiling, ('guard slowed a steady hitter', r)
    return r


def main():
    check(HYDRA, 2, 15, False, 3)            # Corvin, max ATK
    check(HYDRA, 4, 15, False, 3)            # Vespine, max ATK
    for cls in range(5):
        check(HYDRA, cls, 0, True, 3)        # full-Will MAX every press
    # #1306: the huge Hydra is hit on a swaying 16x16 head, not the old
    # 32x32 core. The same 56 hits land about 2 s later (main fdaa9a4b:
    # 20.6/23.6/23.6 s; huge Hydra 25.6/25.9/25.8 s over phases 0-2, at 12,
    # 18 and 24 px from the head alike), so the ceiling moves 26 -> 28 s.
    # #1797: the fight has since drifted to within 2 frames of 28 s, and the
    # median of three phases tipped over on a cycle-only change. Frames over
    # phases 0-11, 1647-1685 on every build: median 1673 before the Hydra's
    # curtains (fa29668ef), 1678 with them. So six phases, and 28.5 s: 0.5 s
    # over the measured pace, where 28 s once left 2 s.
    check(HYDRA, 0, 0, False, 3, floor=20 * 60, ceiling=57 * 30, phases=range(6))
    check(0, 0, 15, False, 4, floor=20 * 60, phases=(0, 1, 2))  # Crystal: was uncapped
    print('[boss-guard] PASS')


if __name__ == '__main__':
    main()
