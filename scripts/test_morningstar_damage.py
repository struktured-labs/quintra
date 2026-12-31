#!/usr/bin/env python3
"""#2052 follow-up: the Morningstar's damage is ATK + BONUS[Will tier].

balance_tool_parity.py (ward out of every arm) found the Morningstar
clearing rooms 5.2 s faster than Sauran holding it unused, more than the
other heroes' 2.2-2.9 s; the elemental rider adds nothing measurable. The
bonus was cut from 3, 3, 4, 5 to 0, 0, 1, 2; the Will tiers keep their steps. This pins it:
per Will tier (test_will_b_weapons' setups), a swing's head carries
ATK + BONUS[tier], for two ATK values. Reach and life are pinned by
test_will_b_weapons; they are unchanged.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_morningstar_damage.py
"""
import sys

from test_will_b_weapons import AUX_STAR, ITEM_STAR, P, fire_b, scene, set_will, shots

BONUS = (0, 0, 1, 2)            # secondary_heavy.c mstar_bonus, by Will tier (was 3, 3, 4, 5)
SETUPS = ((0, 0, 0, 0), (0, 30, 0, 1), (1, 0, 7, 2), (1, 90, 0, 3))  # level, charge, gear, tier
ATK = 5                          # player_state_t.atk


def swing_damage(level, charge, gear, atk):
    pb = scene(ITEM_STAR)
    try:
        pb.memory[P + ATK] = atk
        set_will(pb, level, charge, gear)
        fire_b(pb)
        for _ in range(8):
            live = shots(pb, AUX_STAR)
            if live:
                return pb.memory[live[0] + 26]
            pb.tick()
        return None
    finally:
        pb.stop(save=False)


def main() -> int:
    fails = []
    for atk in (4, 9):
        for level, charge, gear, tier in SETUPS:
            got = swing_damage(level, charge, gear, atk)
            want = atk + BONUS[tier]
            print(f"[mstar-damage] ATK {atk} tier {tier}: {got} (want {want})")
            if got != want:
                fails.append(f"ATK {atk} tier {tier}: damage {got}, want {want}")
    if fails:
        print("[mstar-damage] FAIL", fails)
        return 1
    print(f"[mstar-damage] PASS ATK + {list(BONUS)} by Will tier")
    return 0


if __name__ == "__main__":
    sys.exit(main())
